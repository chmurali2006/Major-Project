import hashlib
import importlib.util
import json
from pathlib import Path
import shutil
import zipfile

import numpy as np
import pytest
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]


def load_module(name, path):
    spec = importlib.util.spec_from_file_location(name, ROOT / path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


preparer = load_module("adapted_validation_v2_preparer", "scripts/prepare_adapted_validation_v2.py")
runner = load_module("adapted_validation_v2", "scripts/experiment_adapted_validation_v2.py")
auditor = load_module("adapted_validation_v2_auditor", "scripts/review_adapted_validation_v2.py")
packager = load_module("validation_packager", "scripts/package_validation_results.py")


def fixture(tmp_path):
    preparation = tmp_path / "preparation"
    prepared = preparation / "prepared"
    prepared.mkdir(parents=True)
    rgb = np.random.default_rng(777).integers(0, 256, (512, 512, 3), dtype=np.uint8)
    Image.fromarray(rgb).save(prepared / "fixture.png")
    selected = [
        {"image_id": "train-fixture", "lesion_id": "lesion-train", "split": "train"},
        {"image_id": "fixture", "lesion_id": "lesion-fixture", "split": "validation"},
        {"image_id": "test-fixture", "lesion_id": "lesion-test", "split": "test"},
    ]
    cohort = tmp_path / "cohort.json"
    cohort.write_text(json.dumps({"selected": selected}), encoding="utf-8")
    receipt = {
        "cohort_sha256": hashlib.sha256(cohort.read_bytes()).hexdigest(),
        "ready_for_validation": True,
        "prepared_split": "validation",
        "authorization_attestations": {
            "source_image_license_reviewed": True,
            "validation_preparation_authorized": True,
        },
        # Only validation RGB is materialized. TRAIN/TEST entries are metadata;
        # this runner must not open either partition's image path.
        "selected": [selected[0], {**selected[1], "prepared_rgb_sha256": hashlib.sha256(rgb.tobytes()).hexdigest()}, selected[2]],
    }
    (preparation / "preparation.json").write_text(json.dumps(receipt), encoding="utf-8")
    return preparation, cohort


def run_synthetic(preparation, cohort, output):
    return runner.run(
        preparation, cohort, output, expected_images=1,
        expected_cohort_sha256=hashlib.sha256(cohort.read_bytes()).hexdigest(),
        expected_split_counts={"train": 1, "validation": 1, "test": 1},
        authorization={"source_image_license_reviewed": True, "validation_run_authorized": True},
    )


def package_result(tmp_path, output, cohort, preparation):
    code = tmp_path / "code"
    for relative in runner._source_hashes():
        source = {
            "runner": ROOT / "scripts/experiment_adapted_validation_v2.py",
            "preparation": ROOT / "scripts/prepare_adapted_validation_v2.py",
            "reviewer": ROOT / "scripts/review_adapted_validation_v2.py",
            "packager": ROOT / "scripts/package_validation_results.py",
            "binary_signed_grid": ROOT / "src/binary_signed_grid.py",
            "bounded_syndrome": ROOT / "src/bounded_syndrome.py",
            "bounded_acceleration": ROOT / "src/bounded_acceleration.py",
            "index_syndrome": ROOT / "src/index_syndrome.py",
            "sparse_refinement": ROOT / "src/sparse_refinement.py",
            "signed_manifest": ROOT / "src/signed_manifest.py",
            "paper_aligned_operators": ROOT / "src/paper_aligned_operators.py",
            "src_package_init": ROOT / "src/__init__.py",
            "paired_coding_analysis": ROOT / "src/paired_coding_analysis.py",
        }[relative]
        destination = code / source.relative_to(ROOT)
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, destination)
    shutil.copyfile(cohort, code / "cohort.json")
    return packager.package(output, code, preparation, limit=90_000_000)


def test_v2_runner_and_reviewer_cover_all_five_grid_controls(tmp_path):
    preparation, cohort = fixture(tmp_path)
    # The manifest has TRAIN/TEST rows, but those pixels are intentionally absent.
    assert not (preparation / "prepared" / "train-fixture.png").exists()
    assert not (preparation / "prepared" / "test-fixture.png").exists()
    output = tmp_path / "run"
    summary = run_synthetic(preparation, cohort, output)
    assert summary["schema"] == "adapted-validation-v2-summary"
    assert summary["rows"] == 50 and summary["methods"] == 5
    assert summary["invariant_violations"] == 0

    rows = [json.loads(line) for line in (output / "rows.jsonl").read_text().splitlines()]
    assert len(rows) == 50
    sizes = {"full4": 524378, "full8": 131162, "full16": 32858, "full32": 8282, "bounded289": 18620}
    for row in rows:
        assert row["evidence_bytes"] == sizes[row["method"]]
        assert row["invariant_violation"] is False
        if row["method"].startswith("full"):
            assert row["fine_map_available"] is True
    assert all(not row["fine_map_available"] for row in rows
               if row["method"] == "bounded289" and row["case"] == "jpeg70")

    parts = package_result(tmp_path, output, cohort, preparation)
    audit = auditor.review(
        [tmp_path / part["name"] for part in parts], cohort, tmp_path / "audit",
        expected_images=1, expected_cohort_sha256=hashlib.sha256(cohort.read_bytes()).hexdigest(),
        expected_split_counts={"train": 1, "validation": 1, "test": 1},
    )
    assert audit["images"] == 1 and audit["rows"] == 50
    assert audit["signatures_checked"] == 5
    analysis = audit["descriptive_analysis"]
    assert len(analysis["groups"]) == 50
    assert len(analysis["paired_comparisons"]) == 40
    assert analysis["resampling_unit"] == "paired source image NOT patient"
    assert analysis["paired_comparisons"][-1]["bounded_bytes_reduction_percent"] < 0
    assert (tmp_path / "audit/metrics.csv").is_file()
    assert (tmp_path / "audit/paired_comparisons.csv").is_file()
    assert audit["independent_pixel_replay"] is False
    assert audit["issuer_identity_authenticated"] is False


def test_v2_runner_rejects_hash_mismatch_before_output(tmp_path):
    preparation, cohort = fixture(tmp_path)
    Image.new("RGB", (512, 512), (0, 0, 0)).save(preparation / "prepared" / "fixture.png")
    output = tmp_path / "must-not-exist"
    with pytest.raises(ValueError, match="prepared RGB mismatch"):
        run_synthetic(preparation, cohort, output)
    assert not output.exists()


def test_v2_runner_refuses_overwrite_and_nonvalidation_count(tmp_path):
    preparation, cohort = fixture(tmp_path)
    output = tmp_path / "existing"
    output.mkdir()
    with pytest.raises(FileExistsError, match="new output"):
        run_synthetic(preparation, cohort, output)
    with pytest.raises(ValueError, match="exactly 2"):
        runner.run(
            preparation, cohort, tmp_path / "wrong-count", expected_images=2,
            expected_cohort_sha256=hashlib.sha256(cohort.read_bytes()).hexdigest(),
            expected_split_counts={"train": 1, "validation": 1, "test": 1},
            authorization={"source_image_license_reviewed": True, "validation_run_authorized": True},
        )
    assert not (tmp_path / "wrong-count").exists()


def test_v2_auditor_rejects_modified_returned_row(tmp_path):
    preparation, cohort = fixture(tmp_path)
    output = tmp_path / "run"
    run_synthetic(preparation, cohort, output)
    rows_path = output / "rows.jsonl"
    rows = [json.loads(line) for line in rows_path.read_text().splitlines()]
    rows[0]["evidence_bytes"] += 1
    rows_path.write_text("\n".join(json.dumps(row) for row in rows) + "\n", encoding="utf-8")
    parts = package_result(tmp_path, output, cohort, preparation)
    with pytest.raises(ValueError, match="summary mismatch|row byte/time|packet size"):
        auditor.review(
            [tmp_path / part["name"] for part in parts], cohort, tmp_path / "audit",
            expected_images=1, expected_cohort_sha256=hashlib.sha256(cohort.read_bytes()).hexdigest(),
            expected_split_counts={"train": 1, "validation": 1, "test": 1},
        )
    assert not (tmp_path / "audit").exists()


def test_v2_preparer_opens_validation_only_and_keeps_train_test_metadata(tmp_path):
    images = tmp_path / "images"
    images.mkdir()
    Image.new("RGB", (13, 17), (11, 22, 33)).save(images / "fixture.png")
    # If either non-validation file is opened/decoded, Pillow will raise.
    (images / "train-fixture.jpg").write_bytes(b"must-not-open-train")
    (images / "test-fixture.jpg").write_bytes(b"must-not-open-test")
    selected = [
        {"image_id": "train-fixture", "lesion_id": "lesion-train", "split": "train"},
        {"image_id": "fixture", "lesion_id": "lesion-fixture", "split": "validation"},
        {"image_id": "test-fixture", "lesion_id": "lesion-test", "split": "test"},
    ]
    manifest = tmp_path / "cohort.json"
    manifest.write_text(json.dumps({"selected": selected}), encoding="utf-8")
    digest = hashlib.sha256(manifest.read_bytes()).hexdigest()
    output = tmp_path / "prepared-v2"
    result = preparer.prepare(
        manifest, images, output, expected_cohort_sha256=digest,
        expected_split_counts={"train": 1, "validation": 1, "test": 1},
        authorization={"source_image_license_reviewed": True,
                       "validation_preparation_authorized": True},
    )
    assert result["ready_for_validation"] is True
    assert result["prepared_images"] == 1
    assert set(path.name for path in (output / "prepared").iterdir()) == {"fixture.png"}
    assert result["selected"][0] == selected[0]
    assert result["selected"][2] == selected[2]
    assert "prepared_rgb_sha256" in result["selected"][1]


def test_v2_entry_points_require_explicit_permission_attestations(tmp_path):
    preparation, cohort = fixture(tmp_path)
    with pytest.raises(PermissionError, match="explicit source-license review"):
        runner.run(preparation, cohort, tmp_path / "no-auth-run")
    assert not (tmp_path / "no-auth-run").exists()

    images = tmp_path / "empty-images"
    images.mkdir()
    with pytest.raises(PermissionError, match="explicit source-license review"):
        preparer.prepare(
            cohort, images, tmp_path / "no-auth-preparation",
            expected_cohort_sha256=hashlib.sha256(cohort.read_bytes()).hexdigest(),
            expected_split_counts={"train": 1, "validation": 1, "test": 1},
        )
    assert not (tmp_path / "no-auth-preparation").exists()
