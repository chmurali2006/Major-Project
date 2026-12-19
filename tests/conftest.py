import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.fixtures import phantom  # noqa: E402


@pytest.fixture(scope="session")
def rgb_and_mask():
    return phantom(seed=7)


@pytest.fixture(scope="session")
def system(rgb_and_mask):
    from src.pipeline import System
    return System(b"unit-test-key")

# Optional heavy dependencies. `torch` is absent from the environment the paper's
# static checks run in (it is installed in the Kaggle notebooks, which pin it). Some
# test modules import torch at module scope, which aborts collection for the entire
# suite instead of skipping those modules, hiding every other result.
#
# A source-text search for "import torch" is not sufficient: five modules reach torch
# transitively through ``scripts/run_isic_study.py`` -> ``src/authentic_training.py``
# and mention torch nowhere themselves. So the modules are named explicitly, and the
# list is asserted against reality by ``test_conftest_skip_list`` - a module added to
# the suite that imports torch without being listed fails that test rather than
# silently breaking collection again.
#
# A skip is reported as a skip. Nothing here converts a real failure into a skip.
REQUIRES_TORCH = (
    "test_adapted_classifier_evaluation.py",
    "test_adversarial_operators.py",
    "test_audited_pipeline.py",
    "test_bounded_capacity_sweep.py",
    "test_classifier_impact_notebook.py",
    "test_classifier_impact_return_review.py",
    "test_classifier_return_review.py",
    "test_diagnostic_constrained_embedding.py",
    "test_diagnostic_correction_controls.py",
    "test_diagnostic_embedding_notebook.py",
    "test_diagnostic_embedding_pilot.py",
    "test_diagnostic_embedding_return_review.py",
    "test_isic_classifier_training.py",
    "test_models.py",
    "test_objective_diagnostics.py",
    "test_persistence.py",
    "test_rgb_auth_v2.py",
    "test_study.py",
)


def _missing(module: str) -> bool:
    from importlib.util import find_spec
    try:
        return find_spec(module) is None
    except (ImportError, ValueError):
        return True


collect_ignore = [f"tests/{name}" for name in REQUIRES_TORCH] if _missing("torch") else []


def pytest_ignore_collect(collection_path, config):
    path = Path(str(collection_path))
    if path.name in REQUIRES_TORCH and _missing("torch"):
        return True
    if path.suffix == ".py" and path.name != "conftest.py" and _missing("skimage"):
        try:
            source = path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            return None
        if "import skimage" in source or "from skimage" in source:
            return True
    return None
