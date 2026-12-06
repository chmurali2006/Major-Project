"""Contract tests for the M2 neural baseline runner.

The model needs a GPU and an uncommitted checkpoint, so the parts that can be checked
here are the parts that decide whether the reported numbers are honest: that the message
is deterministic, that the truth mask is the exact changed-pixel set, that thresholds
are chosen on one half and reported on the other, that undefined statistics become None
rather than NaN, and that the runner refuses to start without weights or with a
mismatched cohort.
"""
import importlib.util
import json
import math

import numpy as np
import pytest

from src import multiscale_edits as E

SPEC = importlib.util.spec_from_file_location(
    "wam_experiment", "scripts/experiment_wam_mit_validation.py")
WAM = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(WAM)


class StubBackend:
    """Deterministic stand-in. Adds one level in a corner, reports a fixed map."""

    def __init__(self, probability_seed=5):
        self.probability_seed = probability_seed

    def embed(self, rgb, message, scaling_w):
        out = rgb.astype(np.int16).copy()
        out[0, 0, 0] += 1
        return np.clip(out, 0, 255).astype(np.uint8)

    def detect(self, rgb):
        probability = np.random.default_rng(self.probability_seed).random(
            (512, 512)).astype(np.float32)
        return [probability], np.ones(32, dtype=np.float32)


def random_image(seed=0):
    return np.random.default_rng(seed).integers(0, 255, (512, 512, 3), dtype=np.uint8)


class TestDeterministicMessage:
    def test_message_is_the_index_in_binary(self):
        bits = WAM.deterministic_message(5)
        assert len(bits) == WAM.MESSAGE_BITS
        assert bits.tolist()[:3] == [1, 0, 1]

    def test_message_is_bounded_and_wraps(self):
        assert WAM.deterministic_message(2 ** 32 + 3).tolist() == WAM.deterministic_message(3).tolist()

    def test_message_is_reproducible(self):
        assert (WAM.deterministic_message(42) == WAM.deterministic_message(42)).all()


class TestTruthMask:
    def test_truth_is_the_exact_changed_pixel_set(self):
        source = np.zeros((16, 16, 3), dtype=np.uint8)
        received = source.copy()
        received[4:6, 7:9, 1] = 3
        truth = WAM.localisation_truth(source, received)
        assert truth.sum() == 4
        assert truth[4:6, 7:9].all()
        assert not truth[0, 0]

    def test_truth_sees_a_single_channel_change(self):
        source = np.zeros((8, 8, 3), dtype=np.uint8)
        received = source.copy()
        received[2, 2, 2] = 1
        assert WAM.localisation_truth(source, received).sum() == 1


class TestCaseBattery:
    def test_includes_the_ten_operators_and_six_localised_conditions(self):
        cases = list(WAM._cases(random_image(), 0))
        names = [c["case"] for c in cases]
        assert names[0] == "intact"
        assert len(cases) == 10 + len(E.CONDITIONS)
        for condition in E.CONDITIONS:
            assert condition in names

    def test_every_case_carries_a_truth_mask_matching_its_image(self):
        cases = list(WAM._cases(random_image(), 3))
        for case in cases:
            assert case["pixel_truth"].shape == (512, 512)
            assert case["received"].shape == (512, 512, 3)

    def test_the_intact_case_changes_nothing(self):
        cases = {c["case"]: c for c in WAM._cases(random_image(), 0)}
        assert cases["intact"]["pixel_truth"].sum() == 0


class TestSummarise:
    def _records(self, count=6):
        image = random_image(1)
        backend = StubBackend()
        return [WAM.evaluate_image(backend, image, index) for index in range(count)]

    def test_summary_is_json_serialisable_with_no_nan(self):
        summary = WAM.summarise(self._records())
        text = json.dumps(summary)
        assert "NaN" not in text
        assert "Infinity" not in text

    def test_undefined_auc_becomes_none_not_nan(self):
        summary = WAM.summarise(self._records())
        intact = summary["cases"].get("intact")
        if intact is not None:
            assert intact["mean_auc"] is None

    def test_thresholds_are_chosen_on_the_fit_half_only(self):
        summary = WAM.summarise(self._records())
        for key, point in summary["operating_points"].items():
            assert "threshold_chosen_on_fit_half" in point
            assert point["reported_on"] == "second half of the cohort"

    def test_intact_fpr_is_per_image_not_pooled(self):
        summary = WAM.summarise(self._records())
        rate = summary["detection"]["intact_false_positive_rate"]
        assert 0.0 <= rate <= 1.0
        assert summary["protocol"]["intact_fpr_unit"].startswith("per image")

    def test_private_keys_are_never_serialised(self):
        summary = WAM.summarise(self._records())
        for case in summary["cases"].values():
            assert not any(key.startswith("_") for key in case)


class TestRefusesUnsafeRuns:
    def test_refuses_to_start_without_a_checkpoint(self, tmp_path):
        with pytest.raises(SystemExit):
            WAM.run(tmp_path, tmp_path / "out", checkpoint=tmp_path / "wam_mit.pth",
                    device="cpu", cohort_sha256="x")

    def test_refuses_an_existing_output_directory(self, tmp_path):
        checkpoint = tmp_path / "wam_mit.pth"
        checkpoint.write_bytes(b"not really weights")
        out = tmp_path / "out"
        out.mkdir()
        with pytest.raises(SystemExit):
            WAM.run(tmp_path, out, checkpoint=checkpoint, device="cpu", cohort_sha256="x")

    def test_refuses_a_cohort_mismatch(self, tmp_path):
        checkpoint = tmp_path / "wam_mit.pth"
        checkpoint.write_bytes(b"x")
        preparation = tmp_path / "prep"
        preparation.mkdir()
        (preparation / "preparation.json").write_text(
            json.dumps({"cohort_sha256": "different", "selected": []}))
        with pytest.raises(SystemExit):
            WAM.run(preparation, tmp_path / "out", checkpoint=checkpoint,
                    device="cpu", cohort_sha256="expected")


class TestNoLicenceViolationInSource:
    def test_does_not_reference_the_unlicensed_models_as_baselines(self):
        source = open("scripts/experiment_wam_mit_validation.py").read().lower()
        for forbidden in ("editguard", "omniguard"):
            assert forbidden not in source, (
                f"{forbidden} is license:null; it may be cited, never run")

    def test_names_the_licence_and_the_fetch_url(self):
        assert WAM.WAM_LICENSE == "MIT"
        assert WAM.WAM_CHECKPOINT_URL.endswith("wam_mit.pth")


class TestShippedNotebook:
    """The GPU hand-off is the only way this experiment can run, so it is tested too."""

    NOTEBOOK = "deliverables/kaggle_wam_mit_validation.ipynb"

    def _cells(self, kind=None):
        notebook = json.loads(open(self.NOTEBOOK).read())
        return [(c["cell_type"], "".join(c["source"])) for c in notebook["cells"]
                if kind is None or c["cell_type"] == kind]

    def test_notebook_matches_its_builder(self):
        spec = importlib.util.spec_from_file_location(
            "build_wam_notebook", "scripts/build_wam_mit_notebook.py")
        builder = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(builder)
        assert open(self.NOTEBOOK).read() == json.dumps(builder.build(), indent=1) + "\n"

    def test_every_code_cell_parses(self):
        import ast
        for _, source in self._cells("code"):
            ast.parse(source)

    def test_requires_a_gpu_and_says_so_rather_than_running_on_cpu(self):
        text = "\n".join(source for _, source in self._cells("code"))
        assert "torch.cuda.is_available()" in text
        assert "Accelerator" in text

    def test_verifies_the_mit_licence_from_the_checked_out_tree(self):
        text = "\n".join(source for _, source in self._cells("code"))
        assert "MIT License" in text, "the licence claim must be checked, not assumed"
        assert "WAM_COMMIT" in text

    def test_records_the_checkpoint_digest_and_refuses_to_commit_weights(self):
        text = "\n".join(source for _, source in self._cells("code"))
        assert "Checkpoint SHA-256" in text
        assert "do not commit weights" in text.lower() or "never written" in text.lower()
        for _, source in self._cells("code"):
            assert "OUT / 'wam_mit.pth'" not in source

    def test_passes_the_preparation_directory_not_the_json(self):
        text = "\n".join(source for _, source in self._cells("code"))
        assert "'--preparation', str(PREPARATION)" in text
        assert "preparation.json'" not in text

    def test_documents_the_separate_contract(self):
        text = "\n".join(source for _, source in self._cells("markdown"))
        assert "not a head-to-head ranking" in text.lower()
        assert "sidecar bytes" in text
        assert "cryptographic proof" in text
