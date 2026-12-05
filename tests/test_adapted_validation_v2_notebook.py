"""The Kaggle hand-off must stay self-contained and refuse unsafe defaults."""
import ast
import hashlib
import importlib.util
import json
import zipfile
from io import BytesIO
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location(
    "build_adapted_validation_v2_notebook",
    ROOT / "scripts" / "build_adapted_validation_v2_notebook.py",
)
BUILDER = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(BUILDER)


def cells(kind=None):
    notebook = json.loads((ROOT / "deliverables/kaggle_adapted_validation_v2.ipynb").read_text())
    return [(c["cell_type"], "".join(c["source"])) for c in notebook["cells"]
            if kind is None or c["cell_type"] == kind]


def test_every_code_cell_compiles():
    code = cells("code")
    assert len(code) == 6
    for _, source in code:
        ast.parse(source)


def test_notebook_pins_cohort_and_declares_no_test_access():
    text = "\n".join(source for _, source in cells())
    assert "c524a43fce2951dbd68514a94d60610a8daa4f88fd40b8b93c53ee1f03f5aa42" in text
    assert "test_accessed = False" in text
    assert "--authorize-validation-only-run" in text
    assert "--source-image-license-reviewed" in text
    assert "never overwrites earlier results" in text


def test_embedded_bundle_is_verifiable_and_contains_no_pixels_or_weights():
    raw = BUILDER.bundle()
    with zipfile.ZipFile(BytesIO(raw)) as archive:
        names = archive.namelist()
        assert "cohort.json" in names
        assert "scripts/run_adapted_validation_v2.py" in names
        assert "src/bounded_acceleration.py" in names
        for name in names:
            assert Path(name).suffix.lower() not in {".jpg", ".png", ".pth", ".zip", ".npz"}
        assert hashlib.sha256(archive.read("cohort.json")).hexdigest() == BUILDER.COHORT_SHA256


def test_notebook_requires_packaging_and_records_key_fingerprint():
    text = "\n".join(source for _, source in cells("code"))
    assert "package_validation_results.py" in text
    assert "PUBLIC_KEY_FINGERPRINT" in text
    assert "does NOT authenticate the issuer identity" in text
