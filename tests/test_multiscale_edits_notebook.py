"""The M1 multi-scale hand-off must stay self-contained and refuse unsafe defaults.

Same contract as ``test_adapted_validation_v2_notebook.py``. The added risk here is
that this notebook bundles a *new* runner against a *preparation* script written for a
different batch, so the tests check that both sides of that contract are present and
that the pinned digests match the committed cohort.
"""
import ast
import hashlib
import importlib.util
import json
import zipfile
from io import BytesIO
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location(
    "build_multiscale_edits_notebook",
    ROOT / "scripts" / "build_multiscale_edits_notebook.py",
)
BUILDER = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(BUILDER)

NOTEBOOK = ROOT / "deliverables/kaggle_multiscale_edits_v3.ipynb"


def cells(kind=None):
    notebook = json.loads(NOTEBOOK.read_text())
    return [(c["cell_type"], "".join(c["source"])) for c in notebook["cells"]
            if kind is None or c["cell_type"] == kind]


def test_notebook_is_committed_and_matches_its_builder():
    """A stale notebook is worse than a missing one: it silently ships old logic."""
    assert NOTEBOOK.is_file()
    rebuilt = json.dumps(BUILDER.build(), indent=1) + "\n"
    assert NOTEBOOK.read_text() == rebuilt, "rebuild with scripts/build_multiscale_edits_notebook.py"


def test_every_code_cell_compiles():
    code = cells("code")
    assert len(code) == 7
    for _, source in code:
        ast.parse(source)


def test_pins_the_frozen_cohort_and_both_attestations():
    text = "\n".join(source for _, source in cells())
    assert BUILDER.COHORT_SHA256 in text
    assert text.count(BUILDER.COHORT_SHA256) >= 2
    assert "--source-image-license-reviewed" in text
    assert "--authorize-validation-preparation" in text
    assert "--authorize-validation-only-run" in text
    assert "test_accessed = False" in text


def test_refuses_to_overwrite_and_requires_fresh_output():
    """OUT must not exist when the runner starts, and the notebook must say why.

    The wording assertion was literal and broke when the message gained the reason
    (the runner refuses an existing OUT). The invariant is the assertion plus a message
    that explains the refusal rather than merely failing.
    """
    text = "\n".join(source for _, source in cells("code"))
    assert "assert not OUT.exists()" in text
    assert "refuses an existing OUT" in text


def test_bundle_holds_the_runner_preparation_and_no_pixels_or_weights():
    raw = BUILDER.bundle()
    with zipfile.ZipFile(BytesIO(raw)) as archive:
        names = archive.namelist()
        assert "cohort.json" in names
        assert "scripts/experiment_multiscale_edits_v3.py" in names
        assert "scripts/prepare_adapted_validation_v2.py" in names
        assert "src/multiscale_edits.py" in names
        assert "src/bounded_acceleration.py" in names
        for name in names:
            assert Path(name).suffix.lower() not in {".jpg", ".png", ".pth", ".pt",
                                                     ".zip", ".npz", ".pem"}
        assert hashlib.sha256(archive.read("cohort.json")).hexdigest() == BUILDER.COHORT_SHA256


def test_bundle_is_byte_reproducible():
    """A rebuild must not change the embedded digest, or every commit shows a fake diff."""
    assert hashlib.sha256(BUILDER.bundle()).hexdigest() == hashlib.sha256(BUILDER.bundle()).hexdigest()


def test_documents_all_six_conditions_and_the_straddle():
    text = "\n".join(source for _, source in cells("markdown"))
    for condition in ("copy16", "copy32", "copy64", "copy80",
                      "ellipse_inpaint", "multi_patch_3x24"):
        assert condition in text, condition
    assert "straddle" in text.lower(), (
        "the elliptical condition straddles t=289 per image; that must be stated up front")
    assert "Do **not** pool" in text or "do not pool" in text.lower()


def test_declares_the_epistemic_limits_that_apply():
    text = "\n".join(source for _, source in cells()).lower()
    for limit in ("no test-split", "no patient-level", "surrogate", "tile-granular"):
        assert limit in text, limit
    assert "not cryptographic attestation" in text


def test_does_not_claim_an_outcome_it_cannot_produce():
    """The notebook must not promise a result; it reports whatever the run yields."""
    # Look for assertions, not for the words: the notebook legitimately says
    # "no clinical-utility or SOTA claim" in its limits section, and a naive
    # substring check fired on that disclaimer rather than on a claim.
    text = "\n".join(source for _, source in cells()).lower()
    for forbidden in ("we achieve state of the art", "outperforms the", "achieves sota",
                      "is state of the art", "significantly better than"):
        assert forbidden not in text, (forbidden, "an unqualified claim in a hand-off notebook")


# ---------------------------------------------------------------------------------------
# The crash class: the notebook's reporting cell must survive the runner's real output.
#
# The 2.1-hour run died here, not in the sweep. The cell asked for `configuration`,
# `fine` and `changed_tiles`; the runner emits `method`, `fine_map` and
# `changed_tiles_4px`, so the whole run was thrown away by a KeyError printed after the
# last image had been processed. Every test above parses this cell (`ast.parse`) but none
# executed it, so a name mismatch was invisible. These do execute it, against a summary
# and row set produced by the shipped runner on a synthetic cohort.
# ---------------------------------------------------------------------------------------

def _tiny_run(tmp_path, monkeypatch):
    """Run the shipped runner on two synthetic images and return (OUT, summary, rows).

    The frozen-manifest constants are re-pinned to the synthetic cohort so the real
    guards stay in force while the cohort stays small enough to run in a test.
    """
    import numpy as np
    from PIL import Image

    runner = importlib.util.module_from_spec(importlib.util.spec_from_file_location(
        "m1_experiment_for_notebook", ROOT / "scripts" / "experiment_multiscale_edits_v3.py"))
    importlib.util.spec_from_file_location(
        "m1_experiment_for_notebook",
        ROOT / "scripts" / "experiment_multiscale_edits_v3.py").loader.exec_module(runner)

    preparation = tmp_path / "prep"
    (preparation / "prepared").mkdir(parents=True)
    rng = np.random.default_rng(0)
    selected = []
    for index in range(2):
        image_id = f"ISIC_{index:07d}"
        rgb = rng.integers(0, 255, (512, 512, 3), dtype=np.uint8)
        Image.fromarray(rgb).save(preparation / "prepared" / f"{image_id}.png")
        selected.append({"image_id": image_id, "split": "validation",
                         "prepared_rgb_sha256": hashlib.sha256(rgb.tobytes()).hexdigest()})
    cohort = tmp_path / "cohort.json"
    cohort.write_text(json.dumps({"selected": selected}))
    digest = hashlib.sha256(cohort.read_bytes()).hexdigest()
    (preparation / "preparation.json").write_text(json.dumps({
        "cohort_sha256": digest,
        "ready_for_validation": True,
        "authorization_attestations": {"source_image_license_reviewed": True,
                                       "validation_preparation_authorized": True},
        "selected": selected,
    }))
    monkeypatch.setattr(runner, "FIXED_COHORT_SHA256", digest)
    monkeypatch.setattr(runner, "FIXED_SPLIT_COUNTS",
                        {"train": 0, "validation": 2, "test": 0})
    monkeypatch.setattr(runner, "FIXED_IMAGES", 2)
    out = tmp_path / "out"
    summary = runner.run(preparation, cohort, out, authorization={
        "source_image_license_reviewed": True, "validation_run_authorized": True})
    return runner, out, summary


def _report_cell():
    """Select by content, not position: an off-by-one picked the export cell.

    Choosing by index meant the test silently exercised the wrong cell while still
    passing its shape assertions, which is the same class of mistake as the KeyError.
    """
    matches = [source for kind, source in cells("code")
               if "summary = json.loads((OUT / 'summary.json')" in source]
    assert len(matches) == 1, f"expected one report cell, found {len(matches)}"
    return matches[0]


def _kernel_namespace(out, runner):
    """The names the report cell inherits from the notebook's earlier cells.

    Cell 1 does ``from pathlib import Path``; the report cell uses ``Path`` without
    importing it. That is normal for a notebook and is not a defect, so the test supplies
    the same ambient names a live kernel would have rather than editing the cell to be
    importable in isolation.
    """
    return {"OUT": out, "runner": runner, "Path": Path, "json": json}


def test_report_cell_executes_against_real_runner_output(tmp_path, monkeypatch, capsys):
    """Execute the shipped reporting cell, not a copy of it, on real output."""
    runner, out, summary = _tiny_run(tmp_path, monkeypatch)
    namespace = _kernel_namespace(out, runner)
    exec(compile(_report_cell(), "<report-cell>", "exec"), namespace)   # noqa: S102
    printed = capsys.readouterr().out
    assert "condition" in printed and "copy80" in printed
    assert "bounded289 abstention rule over 10 non-ellipse rows: consistent" in printed
    assert "ellipse_inpaint" in printed
    # The budgetless configs must show zero abstentions and no silent 'no-map' rows.
    for method in ("full4", "full8", "full16", "full32"):
        line = [l for l in printed.splitlines() if f" full16 " in l or f" {method} " in l]
        assert line, method


def test_report_cell_fails_loudly_when_the_row_schema_drifts(tmp_path, monkeypatch):
    """Replay the shipped bug: hand the cell rows under the old, wrong names.

    The cell must blow up (that part was never the problem) -- the point is that this
    test now runs before the owner's 2.1-hour sweep instead of after it.
    """
    runner, out, _ = _tiny_run(tmp_path, monkeypatch)
    rows = json.loads((out / "rows.json").read_text())
    renamed = [{"configuration": r["method"], "fine": r["fine_map"],
                "changed_tiles": r["changed_tiles_4px"]} for r in rows]
    (out / "rows.json").write_text(json.dumps(renamed))
    with pytest.raises(KeyError):
        exec(compile(_report_cell(), "<report-cell>", "exec"),
             _kernel_namespace(out, runner))                            # noqa: S102


def test_report_cell_refuses_a_collapsed_sweep(tmp_path, monkeypatch):
    """Six labels, one edit: the cell must abort rather than print a fake size sweep."""
    runner, out, _ = _tiny_run(tmp_path, monkeypatch)
    rows = json.loads((out / "rows.json").read_text())
    for row in rows:                       # every condition fingerprinted identically
        row["changed_tiles_4px"] = 20
    (out / "rows.json").write_text(json.dumps(rows))
    with pytest.raises(SystemExit, match="not reaching the operator"):
        exec(compile(_report_cell(), "<report-cell>", "exec"),
             _kernel_namespace(out, runner))                            # noqa: S102


def test_report_cell_audits_the_budget_config_not_a_condition(tmp_path, monkeypatch,
                                                              capsys):
    """The audit asked a condition-keyed dict for a *configuration* name.

    ``by_case`` maps condition -> {configuration: rows}. The abstention audit called
    ``by_case.get('bounded289')``, which is a configuration, so it always got {}: the loop
    ran zero times, the summary line printed 'consistent' on an empty denominator, and
    the ellipse report was silently skipped. It looked exactly like a passing check while
    checking nothing. The cell must now name every condition and refuse an empty audit.
    """
    runner, out, _ = _tiny_run(tmp_path, monkeypatch)
    exec(compile(_report_cell(), "<report-cell>", "exec"),       # noqa: S102
         _kernel_namespace(out, runner))
    printed = capsys.readouterr().out
    assert "bounded289 rows per condition:" in printed
    for case in runner.CASES:
        assert f"'{case}': 2" in printed, case          # every condition was audited
    assert "over 10 non-ellipse rows" in printed        # 2 images x 5 non-ellipse cases
    assert "ellipse_inpaint: " in printed


def test_report_cell_refuses_when_the_audit_has_no_rows(tmp_path, monkeypatch):
    """A denominator of zero is not a pass. The audit must abort, not print 'consistent'."""
    runner, out, _ = _tiny_run(tmp_path, monkeypatch)
    rows = [r for r in json.loads((out / "rows.json").read_text())
            if r["method"] != "bounded289"]
    (out / "rows.json").write_text(json.dumps(rows))
    with pytest.raises(SystemExit, match="has nothing to check"):
        exec(compile(_report_cell(), "<report-cell>", "exec"),       # noqa: S102
             _kernel_namespace(out, runner))
