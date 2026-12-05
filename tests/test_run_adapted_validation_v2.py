"""Launcher contract: preconditions fail closed, and a fixture run is attested."""
import hashlib
import importlib.util
import json
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location(
    "run_adapted_validation_v2", ROOT / "scripts" / "run_adapted_validation_v2.py"
)
LAUNCHER = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(LAUNCHER)


def fixture(tmp_path):
    prepared = tmp_path / "src-preparation"
    (prepared / "prepared").mkdir(parents=True)
    rgb = np.random.default_rng(4242).integers(0, 256, (512, 512, 3), dtype=np.uint8)
    Image.fromarray(rgb).save(prepared / "prepared" / "v1.png")
    selected = [
        {"image_id": "t1", "lesion_id": "L-t", "split": "train"},
        {"image_id": "v1", "lesion_id": "L-v", "split": "validation"},
        {"image_id": "e1", "lesion_id": "L-e", "split": "test"},
    ]
    cohort = tmp_path / "cohort.json"
    cohort.write_text(json.dumps({"selected": selected}), encoding="utf-8")
    (prepared / "preparation.json").write_text(json.dumps({
        "cohort_sha256": hashlib.sha256(cohort.read_bytes()).hexdigest(),
        "ready_for_validation": True,
        "authorization_attestations": {"source_image_license_reviewed": True,
                                       "validation_preparation_authorized": True},
        "selected": [selected[0], {**selected[1],
                                   "prepared_rgb_sha256": hashlib.sha256(rgb.tobytes()).hexdigest()},
                     selected[2]],
    }), encoding="utf-8")
    cohort_digest = hashlib.sha256(cohort.read_bytes()).hexdigest()
    return prepared, cohort, cohort_digest


def test_launcher_rejects_wrong_cohort_digest_before_touching_pixels(tmp_path, monkeypatch):
    prepared, cohort, _ = fixture(tmp_path)
    monkeypatch.setattr(LAUNCHER, "FIXED_COHORT_SHA256", "0" * 64)
    args = LAUNCHER.build_parser().parse_args([
        "--manifest", str(cohort), "--images", str(tmp_path), "--out", str(tmp_path / "out"),
        "--preparation", str(prepared), "--reuse-prepared",
        "--source-image-license-reviewed", "--authorize-validation-only-run",
    ])
    with pytest.raises(ValueError, match="does not match the frozen authorized cohort"):
        LAUNCHER.run(args)


def test_launcher_never_overwrites_an_existing_output(tmp_path, monkeypatch):
    prepared, cohort, _ = fixture(tmp_path)
    monkeypatch.setattr(LAUNCHER, "FIXED_COHORT_SHA256", hashlib.sha256(cohort.read_bytes()).hexdigest())
    out = tmp_path / "out"
    out.mkdir()
    args = LAUNCHER.build_parser().parse_args([
        "--manifest", str(cohort), "--images", str(tmp_path), "--out", str(out),
        "--preparation", str(prepared), "--reuse-prepared",
        "--source-image-license-reviewed", "--authorize-validation-only-run",
    ])
    with pytest.raises(FileExistsError, match="refusing to overwrite"):
        LAUNCHER.run(args)


def test_launcher_attests_environment_and_key_fingerprint(tmp_path, monkeypatch):
    import importlib.util as ilu

    prepared, cohort, digest = fixture(tmp_path)
    monkeypatch.setattr(LAUNCHER, "FIXED_COHORT_SHA256", digest)
    monkeypatch.setattr(LAUNCHER, "EXPECTED_IMAGES", 1)
    monkeypatch.setattr(LAUNCHER, "EXPECTED_ROWS", 50)
    # Reuse the real runner but shrink the expected split counts for the fixture.
    preparer, runner = LAUNCHER._imports()
    real_run = runner.run

    overrides = {"expected_images": 1, "expected_cohort_sha256": digest,
                 "expected_split_counts": {"train": 1, "validation": 1, "test": 1}}

    def fixture_run(*args, **kwargs):
        merged = {**kwargs, **overrides}
        return real_run(*args, **merged)

    monkeypatch.setattr(runner, "run", fixture_run)
    monkeypatch.setattr(LAUNCHER, "_imports", lambda: (preparer, runner))
    args = LAUNCHER.build_parser().parse_args([
        "--manifest", str(cohort), "--images", str(tmp_path), "--out", str(tmp_path / "out"),
        "--preparation", str(prepared), "--reuse-prepared",
        "--source-image-license-reviewed", "--authorize-validation-only-run",
    ])
    attestation = LAUNCHER.run(args)
    assert attestation["test_accessed"] is False
    assert attestation["invariant_violations"] == 0
    assert attestation["observed_rows"] == 50
    assert len(attestation["public_key"]["sha256"]) == 64
    run_dir = tmp_path / "out" / "run"
    for name in ("public-key.sha256", "environment.json", "attestation.json"):
        assert (run_dir / name).is_file()
    assert attestation["locator_backend"] in ("python", "numba")
    assert (run_dir / "public-key.sha256").read_text().split()[0] == attestation["public_key"]["sha256"]
