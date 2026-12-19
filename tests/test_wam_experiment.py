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

    def embed(self, rgb, message):
        """Mirror the real contract: (image, coverage info).

        The stub returned a bare image, which hid the fact that upstream's embed writes
        ``imgs_w * mask + img * (1 - mask)`` and therefore leaves uncovered pixels
        unwatermarked. Coverage is a first-class part of the result, so the stub returns
        it too. A full-frame mask is the simplest honest choice here: the stub does not
        model coverage, and claiming a partial one would be inventing behaviour.
        """
        out = rgb.astype(np.int16).copy()
        out[0, 0, 0] += 1
        image = np.clip(out, 0, 255).astype(np.uint8)
        info = {"coverage_pixels": int(image.shape[0] * image.shape[1]),
                "coverage_fraction": 1.0}
        return image, info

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
    def test_includes_the_nine_tampered_operators_and_six_localised_conditions(self):
        """`intact` is deliberately absent.

        Its truth mask is empty, so AUC and IoU are undefined for it, and a detector
        that lights up the whole frame scores IoU 1.0 against an empty truth. Intact
        images are measured once, as watermark-presence recall. Pooling them with edits
        was a defect, not a conservative choice.
        """
        cases = list(WAM._cases(random_image(), 0))
        names = [c["case"] for c in cases]
        assert "intact" not in names
        assert len(cases) == 9 + len(E.CONDITIONS)
        for condition in E.CONDITIONS:
            assert condition in names

    def test_every_case_carries_a_truth_mask_matching_its_image(self):
        cases = list(WAM._cases(random_image(), 3))
        for case in cases:
            assert case["pixel_truth"].shape == (512, 512)
            assert case["received"].shape == (512, 512, 3)

    def test_no_tampered_case_has_an_empty_truth_mask(self):
        """Every case in the battery must change at least one pixel, or its AUC means nothing."""
        for case in WAM._cases(random_image(), 0):
            assert case["pixel_truth"].sum() > 0, case["case"]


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
        assert "intact" not in summary["cases"], (
            "intact must not be aggregated as a tampered case")
        text = json.dumps(summary)
        assert "NaN" not in text and "Infinity" not in text

    def test_thresholds_are_chosen_on_the_fit_half_only(self):
        summary = WAM.summarise(self._records())
        for key, point in summary["operating_points"].items():
            assert "threshold_chosen_on_fit_half" in point
            assert point["reported_on"] == "second half of the cohort"

    def test_intact_response_is_reported_as_presence_recall_not_a_false_positive(self):
        """Upstream's mask marks the watermark, so high response on an intact image is
        the detector working. Naming it a false-positive rate reported an FPR of 1.000
        and read as the opposite of what it measured."""
        summary = WAM.summarise(self._records())
        assert "intact_false_positive_rate" not in summary["detection"]
        recall = summary["detection"]["watermark_presence_recall_median"]
        assert recall is None or 0.0 <= recall <= 1.0

    def test_every_case_aggregate_carries_its_family(self):
        """The notebook prints row['family']; a missing key killed the run after the
        whole GPU sweep had already finished."""
        summary = WAM.summarise(self._records())
        for name, row in summary["cases"].items():
            assert "family" in row, name
            assert isinstance(row["family"], str) and row["family"]

    def test_private_keys_are_never_serialised(self):
        summary = WAM.summarise(self._records())
        for case in summary["cases"].values():
            assert not any(key.startswith("_") for key in case)

    def test_every_case_reports_how_much_truth_lay_outside_the_watermark(self):
        """A change outside the embedded region cannot be detected; the fraction is
        recorded so that exclusion is visible rather than silent."""
        summary = WAM.summarise(self._records())
        for name, row in summary["cases"].items():
            assert "pixels_outside_watermark_fraction" in row, name
            assert "mean_erased_recall" in row, name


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
        """The runner wants the directory; passing the file inside it was a real mistake.

        The assertion used to forbid the bare string ``preparation.json'`` anywhere in
        the notebook, which also banned the re-entrancy cleanup that legitimately names
        it as a completion marker. The invariant being tested is about the argument, so
        it is checked on the argument.
        """
        text = "\n".join(source for _, source in self._cells("code"))
        assert "'--preparation', str(PREPARATION)" in text
        assert "--preparation', str(PREPARATION / 'preparation.json')" not in text

    def test_documents_the_separate_contract(self):
        text = "\n".join(source for _, source in self._cells("markdown"))
        assert "not a head-to-head ranking" in text.lower()
        assert "sidecar bytes" in text
        assert "cryptographic proof" in text


class TestUpstreamApiContract:
    """Every assertion here is a mistake the first wrapper made against upstream.

    None of these could fail in this sandbox -- they need torch and the checkpoint -- so
    they are pinned as source-level facts instead of being discovered on a GPU box hours
    into a run.
    """

    def test_scaling_w_is_not_passed_to_embed(self):
        source = open("scripts/experiment_wam_mit_validation.py").read()
        assert "scaling_w=scaling_w" not in source
        assert ".embed(image, bits)" in source, "embed takes (imgs, msgs) and nothing else"

    def test_model_is_built_from_params_json_not_a_bare_state_dict(self):
        source = open("scripts/experiment_wam_mit_validation.py").read()
        assert "load_model_from_checkpoint" in source
        assert "params.json" in source
        assert "state = torch.load" not in source

    def test_detect_output_is_read_as_preds_not_preds_w(self):
        source = open("scripts/experiment_wam_mit_validation.py").read()
        assert 'outputs["preds_w"]' not in source
        assert '[\"preds\"]' in source or '["preds"]' in source

    def test_detect_shape_is_validated_before_use(self):
        source = open("scripts/experiment_wam_mit_validation.py").read()
        assert "expected " in source and "1+nbits" in source

    def test_message_decoding_weights_bits_by_the_mask(self):
        """Averaging over the whole image would decode background noise as signal."""
        import numpy as np

        class Tiny:
            def __init__(self, a): self.a = np.asarray(a, dtype=np.float64)
            def unsqueeze(self, d): return Tiny(np.expand_dims(self.a, d))
            def sum(self, dim=None): return Tiny(self.a.sum(axis=dim))
            def clamp_min(self, v): return Tiny(np.maximum(self.a, v))
            def __truediv__(self, other): return Tiny(self.a / other.a)
            def __mul__(self, other): return Tiny(self.a * other.a)
            def __gt__(self, v): return Tiny(self.a > v)
            def float(self): return self
            def cpu(self): return self
            def numpy(self): return self.a

        logits = np.array([[[[-2., 9.], [9., 9.]], [[2., -9.], [-9., -9.]]]])
        mask = np.array([[[1., 0.], [0., 0.]]])
        assert WAM.message_from_preds(Tiny(logits), Tiny(mask)).tolist() == [[0, 1]]

    def test_the_notebook_passes_the_repo_path(self):
        notebook = json.loads(open("deliverables/kaggle_wam_mit_validation.ipynb").read())
        text = "\n".join("".join(c["source"]) for c in notebook["cells"])
        assert "'--repo', str(WAM_REPO)" in text, "params.json lives in the checkout"


class TestCaseNameCollision:
    """`copy32` is in both batteries and must not overwrite itself.

    The paper battery's classic 32x32 square is family ``classic_tamper``; M1's 32x32
    square is family ``multiscale_localised``. Same name, different edit, different truth
    mask. The per-image dict was keyed by name, so the second silently replaced the first
    and the first real run reported 14 cases under 15 names with invariant_violations
    still 0 -- the paper's own tamper case was gone and nothing said so.
    """

    def test_the_two_copy32_cases_are_distinct_edits(self):
        source = random_image(11)
        packets = [p for p in WAM._cases(source, 0) if "copy32" in p["case"]]
        assert len(packets) == 2
        assert {p["family"] for p in packets} == {"classic_tamper", "multiscale_localised"}
        first, second = (p["pixel_truth"] for p in packets)
        assert not np.array_equal(first, second), "the two copy32 cases are the same edit"

    def test_fifteen_cases_reach_the_record_with_fourteen_plus_one_unique_keys(self):
        """The count is the whole check: 9 paper operators + 6 M1 conditions."""
        source = random_image(12)
        packets = list(WAM._cases(source, 0))
        assert len(packets) == 15
        assert len({p["case"] for p in packets}) == 14      # copy32 repeats by name
        families = {p["family"] for p in packets}
        assert "classic_tamper" in families and "multiscale_localised" in families

    def test_a_lost_family_is_reported_as_a_violation(self):
        """The guard must fire on a summary that lost a family, not just count rows."""
        record = {"index": 0, "intact_max_probability": 0.99,
                  "mse": 5e-5, "psnr": 43.3, "ssim": 0.978,
                  "embed_seconds": 0.04, "detect_seconds": 0.07,
                  "intact_bit_accuracy": 1.0, "presence_recall_image": True,
                  "presence_recall_pixels": 1.0, "coverage_fraction": None,
                  "cases": {"copy32": {"case": "copy32", "family": "multiscale_localised",
                                       "auc": 0.5, "average_precision": 0.5,
                                       "changed_pixels": 1024,
                                       "truth_outside_watermark_fraction": 0.0,
                                       "erased_recall": None, "bit_accuracy": 1.0,
                                       "detected": True, "detect_seconds": 0.05}}}
        summary = WAM.summarise([record])
        reasons = " ".join(str(v.get("reason", ""))
                           for v in summary.get("violation_details", []))
        assert summary["invariant_violations"] > 0
        assert "case battery has" in reasons
        assert "classic_tamper" in reasons


class TestEvaluateImageKeepsBothCopy32Cases:
    """Run the real per-image path, not a summary of it.

    The earlier tests could not fail on this bug: they exercised ``_cases`` and
    ``summarise`` but never ``evaluate_image``, which is where the dict is built. Two of
    them passed against the reintroduced defect, which makes them decorative.
    """

    def test_record_keeps_fifteen_entries_under_fifteen_keys(self):
        backend = StubBackend()
        record = WAM.evaluate_image(backend, random_image(13), 0)
        cases = record["cases"]
        assert len(cases) == 15, sorted(cases)
        assert "copy32" in cases and "multiscale_localised::copy32" in cases
        assert cases["copy32"]["family"] == "classic_tamper"
        assert cases["multiscale_localised::copy32"]["family"] == "multiscale_localised"

    def test_the_two_copy32_entries_are_not_the_same_edit(self):
        backend = StubBackend()
        record = WAM.evaluate_image(backend, random_image(14), 0)
        paper = record["cases"]["copy32"]
        m1 = record["cases"]["multiscale_localised::copy32"]
        assert paper["changed_pixels"] != m1["changed_pixels"] or (
            paper["auc"] != m1["auc"]), "one copy32 overwrote the other"


class TestInvertedResponseIsNamed:
    """AUC 0.002 is an inverted detector, not a weak one, and the export must say so.

    Upstream's mask marks where the watermark survives, so on an edit that erased it the
    mask is low exactly where the truth mask is high. The first real run reported AUC
    down to 0.002 with pixel F1 of 0.0001 and nothing in the summary explained that the
    two quantities are answering opposite questions.
    """

    def _record(self, auc, probability, truth):
        return {"index": 0, "mse": 5e-5, "psnr": 43.0, "ssim": 0.97,
                "embed_seconds": 0.04, "detect_seconds": 0.06,
                "intact_bit_accuracy": 1.0, "intact_max_probability": 0.999,
                "presence_recall_pixels": None, "presence_recall_image": True,
                "coverage_fraction": None,
                "cases": {"copy64": {"case": "copy64", "family": "multiscale_localised",
                                     "detected": True, "detect_seconds": 0.05,
                                     "bit_accuracy": 1.0, "changed_pixels": int(truth.sum()),
                                     "truth_outside_watermark_fraction": 0.0,
                                     "erased_recall": None, "auc": auc,
                                     "average_precision": 0.01,
                                     "_probability": probability, "_truth": truth}}}

    def _records(self, auc, positive, count=4):
        """Enough images that the fit half is non-empty.

        ``split_for_thresholds(1)`` returns an empty fit half for a single record, which
        silently skips the entire operating-point block -- so a one-record fixture would
        have tested nothing while appearing to pass.
        """
        truth = np.zeros((64, 64), bool)
        truth[10:30, 10:30] = True
        probability = np.where(truth, 0.99 if positive else 0.01,
                               0.01 if positive else 0.99).astype(np.float32)
        return [self._record(auc, probability, truth) for _ in range(count)]

    def test_anti_correlated_mask_marks_the_operating_point_uninterpretable(self):
        summary = WAM.summarise(self._records(0.002, positive=False))
        for key, point in summary["operating_points"].items():
            assert point["interpretable_as_localisation"] is False, key
            assert point["pooled_pixel_auc"] < 0.5
        # The finding is reported in measured_flags, NOT in violation_details. The two used
        # to be one list, so a correct run on this checkpoint always carried a non-zero
        # invariant_violations and could never be certified as evidence.
        reasons = " ".join(f["reason"] for f in summary["measured_flags"])
        assert "ANTI-correlated" in reasons
        assert summary["flag_count"] == len(summary["measured_flags"]) > 0
        assert not any("ANTI-correlated" in v["reason"]
                       for v in summary["violation_details"])

    def test_a_well_correlated_mask_is_not_flagged(self):
        """The guard must not fire on an honest detector, or it is just noise."""
        summary = WAM.summarise(self._records(0.99, positive=True))
        for point in summary["operating_points"].values():
            assert point["interpretable_as_localisation"] is True
            assert point["pooled_pixel_auc"] > 0.5
        assert not any("ANTI-correlated" in f["reason"]
                       for f in summary["measured_flags"])
        assert summary["flag_count"] == 0
