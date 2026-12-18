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
        # and the multicolumn summary lines. The table also includes one detached
        # reference row and the extra WAM/copy64/ellipse cases appended after the
        # primary operator rows.
        from scripts.build_classifier_table import EXTRA_CASES
        table = self._table()
        data_rows = [line for line in table.splitlines()
                     if line.count("&") >= 5 and "multicolumn" not in line
                     and not line.startswith("Operator &")]
        expected = len(C.OPERATOR_ORDER) + 1 + len(EXTRA_CASES)
        assert len(data_rows) == expected, data_rows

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
        # Same allowance as tests/test_conference_gates.py, and for the same reason:
        # the estimator cannot see how efficiently a table* float fills a column.
        assert abs(payload["estimate_vs_measured_pages"]) <= 2.0, (
            payload["estimate_vs_measured_pages"])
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


class TestNotebookPathContradiction:
    """The Kaggle failure: OUT was created by the preparation step nested inside it.

    Both runners refuse an existing output directory, correctly, and both notebooks
    wrote preparation to OUT/preparation, which created OUT first. Every fresh session
    aborted before a single image was edited. The guard is the assertion that the two
    layouts cannot come back.
    """

    def _notebooks(self):
        import json
        from pathlib import Path
        return {name: json.loads((Path("deliverables") / name).read_text())
                for name in ("kaggle_multiscale_edits_v3.ipynb",
                             "kaggle_wam_mit_validation.ipynb")}

    def test_preparation_is_not_nested_inside_the_output_directory(self):
        for name, notebook in self._notebooks().items():
            code = "\n".join("".join(cell["source"]) for cell in notebook["cells"]
                             if cell["cell_type"] == "code")
            assert "PREPARATION = OUT /" not in code, (
                f"{name} nests PREPARATION inside OUT; the preparation step would create "
                "OUT and the runner would then refuse to start")
            assert "PREPARATION = " in code, name

    def test_the_notebook_is_re_entrant_after_a_partial_run(self):
        for name, notebook in self._notebooks().items():
            code = "\n".join("".join(cell["source"]) for cell in notebook["cells"]
                             if cell["cell_type"] == "code")
            # A rerun must be able to clear a half-written preparation, and must not
            # delete a completed result.
            assert "preparation.json" in code, name
            assert "shutil.rmtree" in code, name

    def test_runner_names_the_nesting_cause_before_the_generic_refusal(self):
        for rel in ("scripts/experiment_multiscale_edits_v3.py",
                    "scripts/experiment_wam_mit_validation.py"):
            source = open(rel).read()
            nested = source.index("is inside the preparation directory")
            generic = source.index("refusing to overwrite")
            assert nested < generic, f"{rel} checks exists() before diagnosing the cause"


class TestPinnedCommitIsReal:
    """A fabricated SHA cost a GPU session. It must not be possible to re-introduce one."""

    PINNED = "2c08af04d037d5667c02f6ddebbda9ff04581c3e"

    def test_every_mention_of_a_wam_commit_uses_the_verified_sha(self):
        import re, pathlib
        paths = ["scripts/experiment_wam_mit_validation.py",
                 "scripts/build_wam_mit_notebook.py",
                 "deliverables/kaggle_wam_mit_validation.ipynb"]
        for path in paths:
            text = pathlib.Path(path).read_text()
            for found in set(re.findall(r"\b[0-9a-f]{40}\b", text)):
                assert found == self.PINNED, f"{path} pins an unverified SHA {found}"

    def test_the_commit_exists_upstream(self):
        """SKIPPED offline: verifies the pin against GitHub when the network allows."""
        import json, urllib.request, urllib.error
        url = f"https://api.github.com/repos/facebookresearch/watermark-anything/commits/{self.PINNED}"
        try:
            with urllib.request.urlopen(url, timeout=20) as response:
                payload = json.loads(response.read())
        except (urllib.error.URLError, TimeoutError, OSError) as error:
            pytest.skip(f"no network to verify the pin: {error}")
        assert payload["sha"] == self.PINNED
        assert payload["commit"]["committer"]["date"], "a commit with no date is not a commit"

    def test_the_notebook_checks_out_and_verifies_the_revision(self):
        import json
        notebook = json.loads(open("deliverables/kaggle_wam_mit_validation.ipynb").read())
        code = "\n".join("".join(c["source"]) for c in notebook["cells"] if c["cell_type"] == "code")
        assert "rev-parse" in code and "checkout" in code, (
            "the notebook must both check out the pin and verify the result, because a "
            "resumed session can hold a clone at the wrong revision")
        assert "WAM_COMMIT" in code


class TestWamInstallPathIsReal:
    """Upstream ships no setup.py or pyproject.toml, so an editable install cannot work.

    A `pip install -e` on the checkout failed on Kaggle with "does not appear to be a
    Python project" and cost another session. The notebook must import the package from
    the checkout, which is what upstream's own README does after installing requirements.
    """

    NOTEBOOK = "deliverables/kaggle_wam_mit_validation.ipynb"
    BUILDER = "scripts/build_wam_mit_notebook.py"

    def _code(self):
        """Executable lines only. The comments explain these failures by name, so a
        check against raw text would fire on its own documentation."""
        import json
        notebook = json.loads(open(self.NOTEBOOK).read())
        text = "\n".join("".join(c["source"]) for c in notebook["cells"]
                         if c["cell_type"] == "code")
        return "\n".join(line for line in text.splitlines()
                         if not line.lstrip().startswith("#"))

    def test_no_editable_install_anywhere(self):
        for path in (self.NOTEBOOK, self.BUILDER):
            assert "'-e'" not in open(path).read(), (
                f"{path} still requests an editable install; upstream has no packaging "
                "metadata at the pinned commit")

    def test_the_checkout_is_put_on_sys_path(self):
        assert "sys.path.insert(0, str(WAM_REPO))" in self._code()

    def test_every_module_the_runner_imports_is_asserted(self):
        code = self._code()
        # These are what inference actually needs beyond torch: omegaconf and einops
        # from the package, the rest from notebooks/inference_utils.py.
        for module in ("omegaconf", "einops", "matplotlib", "sklearn", "skimage"):
            assert module in code, f"{module} is not mentioned in the notebook"

    def test_torch_is_asserted_not_installed(self):
        """Replacing torch inside a running kernel is not safe; absence must be fatal early."""
        code = self._code()
        assert "import torch, torchvision" in code
        installed = [line for line in code.splitlines()
                     if "pip" in line and "install" in line]
        assert not any("torch" in line and "-e" not in line for line in installed
                       if "'torch'" in line or '"torch"' in line), (
            "torch must not be pip-installed into the running kernel: " + str(installed))

    def test_no_pip_install_from_upstream_requirements(self):
        """requirements.txt pins numpy-era versions that would downgrade the image."""
        code = self._code()
        assert not any("requirements.txt" in line and "pip" in line and "install" in line
                       for line in code.splitlines()), (
            "install the named dependencies, not upstream's pinned requirements.txt")


class TestRunnerIsExecutableAsAScript:
    """The notebook launches each runner as a subprocess, not as an import.

    `python <bundle>/scripts/<runner>.py` puts <bundle>/scripts on sys.path and not
    <bundle>, so a bare `from src import ...` fails with ModuleNotFoundError before any
    pixel is opened. The WAM runner shipped without the bootstrap and failed on Kaggle
    for exactly that reason; the existing tests missed it because they import the module
    with the repository root already on sys.path.
    """

    RUNNERS = ("scripts/experiment_wam_mit_validation.py",
               "scripts/experiment_multiscale_edits_v3.py")

    @pytest.mark.parametrize("runner", RUNNERS)
    def test_bootstraps_the_bundle_root_onto_sys_path(self, runner):
        source = open(runner).read()
        assert "sys.path.insert(0, str(ROOT))" in source, (
            f"{runner} does not put its bundle root on sys.path, so it cannot be run as "
            "a script from the embedded bundle")
        # The bootstrap must come before the first real `from src` import, or it is
        # useless. Match a line start: the comment explaining this failure quotes the
        # import, and an unanchored search would find the prose instead of the code.
        import re
        bootstrap = source.index("sys.path.insert(0, str(ROOT))")
        first_import = re.search(r"^from src import", source, re.M).start()
        assert bootstrap < first_import

    @pytest.mark.parametrize("runner", RUNNERS)
    def test_runs_from_a_bundle_that_is_not_the_repository(self, runner, tmp_path):
        """Copy the bundle elsewhere and execute it there: the real subprocess layout."""
        import shutil, subprocess, sys
        from pathlib import Path
        root = Path(__file__).resolve().parents[1]
        bundle = tmp_path / "bundle"
        (bundle / "scripts").mkdir(parents=True)
        shutil.copytree(root / "src", bundle / "src",
                        ignore=shutil.ignore_patterns("__pycache__"))
        shutil.copy2(root / runner, bundle / "scripts" / Path(runner).name)
        result = subprocess.run([sys.executable, str(bundle / "scripts" / Path(runner).name),
                                 "--help"], capture_output=True, text=True, cwd=str(tmp_path))
        assert "ModuleNotFoundError" not in result.stderr, (
            "the runner cannot find its own package when executed as a script:\n"
            + result.stderr[-800:])
        assert result.returncode == 0, result.stderr[-800:]


class TestNotebookPrinterSurvivesARealSummary:
    """The run died with KeyError: 'family' *after* the whole GPU sweep had finished.

    The summary printer in the notebook read row['family'] and the runner never put a
    family on the aggregate. Losing a completed run to a print statement is the worst
    possible failure mode, so the printer is executed here against a real summarise()
    output rather than eyeballed.
    """

    def _summary(self):
        import importlib.util, sys
        import numpy as np
        from pathlib import Path
        sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
        spec = importlib.util.spec_from_file_location(
            "wam_runner", "scripts/experiment_wam_mit_validation.py")
        runner = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(runner)

        class Stub:
            def embed(self, rgb, message):
                out = rgb.astype(np.int16).copy(); out[0, 0, 0] += 1
                image = np.clip(out, 0, 255).astype(np.uint8)
                return image, {"coverage_pixels": 512 * 512, "coverage_fraction": 1.0,
                               "coverage_mask": np.ones((512, 512), bool)}
            def detect(self, rgb):
                rng = np.random.default_rng(5)
                return [rng.random((512, 512)).astype(np.float32)], np.ones(32, np.float32)

        image = np.random.default_rng(0).integers(0, 255, (512, 512, 3), dtype=np.uint8)
        records = [runner.evaluate_image(Stub(), image, i) for i in range(4)]
        return runner, runner.summarise(records)

    def test_the_printer_runs(self):
        runner, summary = self._summary()
        import io, json, contextlib
        notebook = json.loads(open("deliverables/kaggle_wam_mit_validation.ipynb").read())
        blocks = ["".join(c["source"]) for c in notebook["cells"] if c["cell_type"] == "code"
                  and "PER CASE" in "".join(c["source"])]
        assert blocks, "the summary printer cell is missing from the notebook"
        source = blocks[0].replace("json.loads((OUT / 'summary.json').read_text())",
                                   "json.loads(__SUMMARY_JSON__)") \
                          .replace("assert summary['invariant_violations'] == 0", "pass")
        from pathlib import Path
        namespace = {"__SUMMARY_JSON__": json.dumps(summary), "OUT": Path("/nonexistent"),
                     "print": print}
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            exec(compile(source, "<printer>", "exec"), namespace)
        printed = output.getvalue()
        assert "PER CASE" in printed
        assert "KeyError" not in printed
        # Every tampered case must actually appear in the table, with a real family.
        # Asserting only "no KeyError" was not enough: the printer was written with a
        # .get('family', '?') fallback, so it survived the very bug it exists to catch.
        for case, row in summary["cases"].items():
            assert "family" in row, f"{case} aggregate has no family"
            assert row["family"] and "?" not in printed.split(case, 1)[-1].split("\n")[0], (
                f"{case} printed a placeholder family: "
                + printed.split(case, 1)[-1].split("\n")[0])
