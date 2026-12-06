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
