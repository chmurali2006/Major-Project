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


# --- Regression tests for the launcher contract -------------------------------
# The first shipped notebook pre-built the preparation directory with
# prepare_adapted_isic_cohort.py, whose output has ready_for_training/cohort and
# no authorization attestations. The launcher requires ready_for_validation plus
# both attestations, so cell 4 could never have succeeded. These tests pin the
# contract so that failure mode cannot return silently.

import re


def _bundle_members():
    source = "\n".join(src for _, src in cells("code"))
    match = re.search(r"b64decode\('([A-Za-z0-9+/=]+)'\)", source)
    assert match, "embedded source bundle missing"
    return zipfile.ZipFile(BytesIO(__import__("base64").b64decode(match.group(1)))).namelist()


def test_bundle_omits_the_preparer_the_launcher_rejects():
    members = _bundle_members()
    assert "scripts/prepare_adapted_validation_v2.py" in members, \
        "the launcher imports this preparer; it must ship"
    assert "scripts/prepare_adapted_isic_cohort.py" not in members, (
        "this produces ready_for_training/cohort without attestations; bundling it "
        "invites a pre-built preparation the launcher will reject")


def test_notebook_never_prebuilds_the_preparation_directory():
    source = "\n".join(src for _, src in cells("code"))
    assert "prepare_adapted_isic_cohort.py" not in source
    assert "PREPARATION = OUT / 'preparation'" in source
    # The launcher creates it; a pre-existing directory makes it refuse to run.
    assert "Do not pre-build it" in source or "created by the launcher" in source


def launcher_flags():
    """Flags passed to run_adapted_validation_v2.py specifically.

    Other cells call the packager, which legitimately takes --preparation and --code,
    so scanning every subprocess call would produce false failures.
    """
    used = set()
    for _, source in cells("code"):
        for node in ast.walk(ast.parse(source)):
            if not (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
                    and node.func.attr == "run" and node.args
                    and isinstance(node.args[0], ast.List)):
                continue
            # String constants may be nested inside str(CODE / '...'), so walk the
            # whole call rather than only its top-level list elements.
            texts = [n.value for n in ast.walk(node)
                     if isinstance(n, ast.Constant) and isinstance(n.value, str)]
            if not any("run_adapted_validation_v2.py" in text for text in texts):
                continue
            DIRECTIVES = {"sys.executable"}
            for element in node.args[0].elts:
                if isinstance(element, ast.Constant) and isinstance(element.value, str) \
                        and element.value.startswith("--"):
                    used.add(element.value.lstrip("-"))
    return used


def test_launcher_flags_match_the_launcher_parser():
    """--reuse-prepared must accompany an existing --preparation, and nothing stale."""
    spec = importlib.util.spec_from_file_location(
        "run_v2", ROOT / "scripts" / "run_adapted_validation_v2.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    accepted = set()
    for action in module.build_parser()._actions:
        accepted |= {option.lstrip("-") for option in action.option_strings}
    accepted -= {"help", "-h"}
    used = launcher_flags()
    assert used <= accepted, f"notebook passes flags the launcher does not define: {used - accepted}"
    # --reuse-prepared makes the launcher skip preparation. The notebook does not
    # pre-build one, so passing it (with or without --preparation) would fail with
    # preconditions_unmet. The launcher must be allowed to build OUT/preparation.
    assert "reuse-prepared" not in used, (
        "--reuse-prepared tells the launcher to skip a preparation that nothing built")
    assert "preparation" not in used


def test_notebook_requires_the_accelerated_backend_dependency():
    source = "\n".join(src for _, src in cells("code"))
    # bounded289 is registered with backend="accelerated"; without numba it silently
    # degrades to the pure-Python locator and the attestation records 'python'.
    assert "import numba" in source
    assert "locator_backend" in source


def test_notebook_checks_every_validation_id_is_present():
    """A file-count check is too weak: it can pass while named IDs are missing."""
    source = "\n".join(src for _, src in cells("code"))
    assert "rglob('ISIC_*')" in source
    assert "_wanted - _present" in source
    assert "assert not _missing" in source
    assert ">= 2500" not in source, "counting files does not prove the fixed IDs exist"


def test_rebuild_is_byte_identical():
    """A rebuild must not change the artifact, or every rebuild looks like a diff
    and the embedded digest records a build time instead of a content identity."""
    import shutil
    import tempfile
    from pathlib import Path as _Path

    committed = (ROOT / "deliverables" / "kaggle_adapted_validation_v2.ipynb").read_bytes()
    first = BUILDER.bundle()
    second = BUILDER.bundle()
    assert first == second
    assert hashlib.sha256(first).hexdigest() in committed.decode("utf-8", "ignore")
