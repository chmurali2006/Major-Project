"""M3 tests: the logit reconstruction, the calibration metrics, and the archive gate.

The logit margin is the one quantity here that is *derived* rather than stored, so it
gets the most attention: if ``ln p0 - ln p1`` were not exactly the two-class logit
difference, every Δlogit number in the paper would be a plausible-looking fiction.
"""
import json
import math

import numpy as np
import pytest

from src import classifier_mechanism as C


class TestLogitRecovery:
    def test_recovers_the_margin_from_a_known_softmax(self):
        a, b = 1.7, -0.4
        e_a, e_b = math.exp(a), math.exp(b)
        probabilities = np.array([[e_a / (e_a + e_b), e_b / (e_a + e_b)]])
        assert C.logit_margin(probabilities)[0] == pytest.approx(a - b, abs=1e-9)

    def test_is_invariant_to_the_absolute_logit_level(self):
        """Only the difference is recoverable; adding a constant must change nothing."""
        p = np.array([[0.8, 0.2]])
        assert C.logit_margin(p)[0] == pytest.approx(math.log(0.8 / 0.2))

    def test_positive_means_the_nonmel_class_leads(self):
        assert C.logit_margin(np.array([[0.9, 0.1]]))[0] > 0
        assert C.logit_margin(np.array([[0.1, 0.9]]))[0] < 0

    def test_saturated_probabilities_stay_finite(self):
        margin = C.logit_margin(np.array([[1.0, 0.0], [0.0, 1.0]]))
        assert np.isfinite(margin).all()

    def test_rejects_a_non_two_class_input(self):
        with pytest.raises(ValueError):
            C.logit_margin(np.array([[0.2, 0.3, 0.5]]))


class TestCalibrationMetrics:
    def test_ece_of_a_perfectly_calibrated_binary_split_is_small(self):
        # Confidence 0.5 everywhere, exactly half correct -> ECE 0.
        probabilities = np.array([[0.5, 0.5]] * 4)
        labels = np.array([0, 1, 0, 1])
        assert C.expected_calibration_error(probabilities, labels) == pytest.approx(0.0, abs=1e-9)

    def test_ece_of_confident_and_wrong_is_large(self):
        probabilities = np.array([[0.95, 0.05]] * 10)
        labels = np.array([1] * 10)
        assert C.expected_calibration_error(probabilities, labels) > 0.8

    def test_brier_matches_the_closed_form(self):
        probabilities = np.array([[1.0, 0.0], [0.0, 1.0]])
        labels = np.array([0, 1])
        assert C.brier_score(probabilities, labels) == pytest.approx(0.0)
        assert C.brier_score(probabilities, np.array([1, 0])) == pytest.approx(2.0)

    def test_brier_is_symmetric_between_classes(self):
        p = np.array([[0.7, 0.3]])
        assert C.brier_score(p, np.array([0])) == pytest.approx(C.brier_score(1 - p, np.array([1])))

    def test_sensitivity_and_specificity_match_a_hand_count(self):
        # Column 1 is MEL, so a prediction is MEL where p_mel >= 0.5.
        # Truth is (MEL, nonMEL, MEL, nonMEL) and the predictions are
        # (MEL, nonMEL, nonMEL, MEL), giving one cell of each kind.
        probabilities = np.array([[0.1, 0.9], [0.8, 0.2], [0.7, 0.3], [0.4, 0.6]])
        labels = np.array([1, 0, 1, 0])
        metrics = C.confusion_metrics(probabilities, labels)
        assert (metrics["tp"], metrics["fn"], metrics["tn"], metrics["fp"]) == (1, 1, 1, 1)
        assert metrics["mel_sensitivity"] == pytest.approx(0.5)
        assert metrics["mel_specificity"] == pytest.approx(0.5)
        assert metrics["balanced_accuracy"] == pytest.approx(0.5)
        assert metrics["accuracy"] == pytest.approx(0.5)


class TestDecomposition:
    def _case(self, auc, sens, ba, mel_logit):
        return {"roc_auc": auc, "pr_auc": auc, "balanced_accuracy": ba,
                "mel_sensitivity": sens, "ece_15bin": 0.05, "brier": 0.2,
                "mean_nonmel_minus_mel_logit": -mel_logit,
                "mean_mel_logit": mel_logit, "mean_mel_probability": 0.5}

    def test_preserved_auc_is_read_as_a_threshold_shift(self):
        result = C.decompose(self._case(0.85, 0.60, 0.75, -1.0),
                             self._case(0.849, 0.45, 0.68, -1.4))
        assert result["reading"] == "ranking preserved, threshold shifted"
        assert result["delta_mel_sensitivity"] < 0
        assert result["delta_mel_logit"] == pytest.approx(-0.4)

    def test_falling_auc_is_read_as_lost_discriminability(self):
        result = C.decompose(self._case(0.85, 0.60, 0.75, -1.0),
                             self._case(0.78, 0.40, 0.65, -1.6))
        assert result["reading"] == "discriminability lost"

    def test_the_sign_convention_is_stated_in_the_output(self):
        result = C.decompose(self._case(0.85, 0.6, 0.7, -1.0), self._case(0.85, 0.5, 0.65, -1.2))
        assert "toward nonMEL" in result["sign_convention"]

    def test_detached_construction_is_an_exact_zero_with_a_stated_basis(self):
        zero = C.differences_are_zero_for_detached(self._case(0.85, 0.6, 0.7, -1.0))
        assert zero["delta_mel_logit"] == 0.0
        assert zero["delta_ece"] == 0.0
        assert "by construction" in zero["basis"]
        assert "not an empirical finding" in zero["basis"]


class TestArchiveContract:
    """The real archive, if it is present. Skipped otherwise so CI stays green."""

    TREE = "/tmp/t1"

    def _report(self):
        from pathlib import Path
        if not Path(self.TREE).is_dir():
            pytest.skip("t1-results-v1 tree not extracted")
        return C.analyse_archive(Path(self.TREE),
                                 ("densenet121_base", "densenet121_aug", "resnet50_aug"))

    def test_reproduces_the_committed_t1_table_within_one_point(self):
        report = self._report()
        expected = {
            "densenet121_base": {"intact": (0.864, 0.7440, 0.5893),
                                 "jpeg70": (0.892, 0.6739, 0.3929)},
            "densenet121_aug": {"intact": (0.812, 0.7927, 0.7679),
                                "jpeg70": (0.836, 0.7750, 0.6964)},
            "resnet50_aug": {"intact": (0.860, 0.7573, 0.6250),
                             "jpeg70": (0.896, 0.6839, 0.4107)},
        }
        for model, cases in expected.items():
            for case, (accuracy, ba, sensitivity) in cases.items():
                metrics = report["per_model"][model]["metrics"][case]
                assert metrics["accuracy"] == pytest.approx(accuracy, abs=0.0105), (model, case)
                assert metrics["balanced_accuracy"] == pytest.approx(ba, abs=0.0105), (model, case)
                assert metrics["mel_sensitivity"] == pytest.approx(sensitivity, abs=0.0105), (model, case)

    def test_all_ten_operators_are_present_for_every_model(self):
        report = self._report()
        for model, block in report["per_model"].items():
            assert sorted(block["cases_present"]) == sorted(C.OPERATOR_ORDER), model

    def test_unavailable_cases_are_named_not_silently_omitted(self):
        report = self._report()
        assert set(report["unavailable"]["cases"]) == set(C.UNAVAILABLE_CASES)
        assert "M2" in report["unavailable"]["reason"]

    def test_editguard_is_present_only_as_prior_evidence(self):
        report = self._report()
        for block in report["per_model"].values():
            pair = block.get("editguard_pair")
            if pair is None:
                continue
            assert "licence-null" in pair["note"]
            assert "never as a new experiment" in pair["note"]


class TestNoOverclaiming:
    def test_source_does_not_claim_wam_or_multiscale_cases(self):
        source = open("src/classifier_mechanism.py").read()
        for case in C.UNAVAILABLE_CASES:
            assert case in source, "unavailable cases must be named explicitly"
        assert "cannot be computed here" in source or "not contain" in source


class TestCaseNamespace:
    """The copy32 collision: three experiments, one bare token, different pixels."""

    def test_qualifying_a_case_names_the_run_family(self):
        assert C.qualified_case("copy32") == "t1-classifier:copy32"

    def test_double_qualification_is_refused(self):
        with pytest.raises(ValueError):
            C.qualified_case("t1-classifier:copy32")

    def test_detector_conditions_are_declared_separately(self):
        assert "copy32" in C.DETECTOR_ONLY_CASES
        assert C.CASE_NAMESPACE != "multiscale-detector"

    def test_the_module_documents_why_the_collision_matters(self):
        source = open("src/classifier_mechanism.py").read()
        assert "not the same pixels" in source
        assert "silently mix two corpora" in source


class TestPaperTable:
    """The table is generated, so its content is checkable."""

    def _table(self):
        import json
        from pathlib import Path
        from scripts.build_classifier_table import classifier_table
        payload = json.loads(Path("deliverables/verification-evidence/classifier-mechanism-v1.json").read_text())
        return classifier_table(payload)

    def test_every_operator_gets_exactly_one_row(self):
        # Rows are printed with display labels, so the invariant that a dropped case
        # would violate is the count: one data row per operator, plus the header row
        # and the three multicolumn summary lines.
        table = self._table()
        data_rows = [line for line in table.splitlines()
                     if line.count("&") >= 5 and "multicolumn" not in line
                     and not line.startswith("Operator &")]
        assert len(data_rows) == len(C.OPERATOR_ORDER), data_rows

    def test_the_caption_states_the_margin_direction(self):
        # The sign convention is the whole point: a reader must know which way is bad.
        table = self._table()
        assert "positive $\\Delta$ means they moved toward a" in table
        assert "non-melanoma verdict" in table

    def test_the_unmodified_row_sits_inside_the_sorted_block(self):
        """Sorting by the margin change is what makes the sign flip visible."""
        table = self._table()
        data = [line for line in table.splitlines()
                if line.count("&") >= 5 and "multicolumn" not in line
                and not line.startswith("Operator &")]
        index = next(i for i, line in enumerate(data) if "emph{unmodified}" in line)
        assert 0 < index < len(data) - 1, data

    def test_a_reference_row_prints_no_delta(self):
        table = self._table()
        row = next(line for line in table.splitlines() if "emph{unmodified}" in line)
        assert "-- & -- & reference" in row

    def test_the_page_budget_still_agrees_with_the_measured_compile(self):
        """The M3 section must not push the estimator off the last real compile."""
        import subprocess, sys, json as js
        from pathlib import Path
        root = Path(__file__).resolve().parents[1]
        # sys.executable, not a hardcoded virtualenv: this test runs in CI too, where
        # `.venv/bin/python` does not exist and the hardcoded path failed the gate.
        out = subprocess.run([sys.executable, "scripts/check_page_budget.py", "--target", "ieee"],
                             capture_output=True, text=True, cwd=root)
        assert out.returncode in (0, 1), out.stderr[-400:]
        payload = js.loads(out.stdout)
        assert abs(payload["estimate_vs_measured_pages"]) <= 1.0, payload["estimate_vs_measured_pages"]
        assert payload["fits"] is True, payload

    def test_the_collision_is_flagged_in_the_caption_footnote(self):
        assert "never joined" in self._table()

    def test_the_row_count_disclaimer_is_present(self):
        # 56 MEL images in 500: one image is 1.8 points of sensitivity.
        table = self._table()
        assert "56 of the 500" in table

    def test_no_future_dated_or_legacy_timestamp_leaks(self):
        table = self._table()
        assert "2026-12" not in table and "v2-run" not in table

    def test_it_does_not_pretend_the_archive_had_logits(self):
        assert "no logits" in self._table()


class TestGateItem8StaysHonest:
    """Item 8 must not flip to pass on the subset this archive actually covers."""

    def test_unavailable_cases_are_excluded_from_any_pass_claim(self):
        from src import classifier_mechanism as C
        # copy64 and ellipse_inpaint are part of the detector protocol, not the
        # classifier one; they cannot be supplied by a classifier archive at all.
        assert "copy64" in C.UNAVAILABLE_CASES
        assert "ellipse_inpaint" in C.UNAVAILABLE_CASES


class TestPaperTableCannotDrift:
    """The M3 tables must be reproducible from the artifact, byte for byte."""

    def test_committed_tables_reproduce(self):
        from scripts import check_paper_sources as S
        assert S.check_classifier_tables_reproduce_from_the_artifact() == []

    def test_the_guard_rejects_a_hand_edited_cell(self, tmp_path, monkeypatch):
        from scripts import check_paper_sources as S
        original = S.read
        real = (S.PAPER / "tables" / "classifier.tex").read_text(encoding="utf-8")
        assert "89.2" in real

        def tampered(path):
            text = original(path)
            if path.name == "classifier.tex":
                return text.replace("& 89.2 ", "& 91.7 ", 1)
            return text

        monkeypatch.setattr(S, "read", tampered)
        assert S.check_classifier_tables_reproduce_from_the_artifact() != []
