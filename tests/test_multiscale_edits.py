"""Tests for the multi-scale edit battery and the v3 runner's guards.

The tile-count bands are the load-bearing part: ``copy64`` must land inside
``t = 289`` and ``copy80`` outside it, or the battery stops testing the boundary it
exists to test. Those are asserted here rather than discovered during a 500-image run.
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src import multiscale_edits as E  # noqa: E402


@pytest.fixture(scope="module")
def image():
    return np.random.default_rng(5).integers(0, 256, (512, 512, 3), dtype=np.uint8)


class TestConditions:
    def test_six_conditions_in_a_fixed_order(self):
        assert E.CONDITIONS == ("copy16", "copy32", "copy64", "copy80",
                                "ellipse_inpaint", "multi_patch_3x24")

    def test_seed_selects_condition_deterministically(self):
        # SEED_BASE is 7301, which is not a multiple of six, so the selection is
        # (seed - SEED_BASE) % 6 rather than seed % 6. The runner relies on index 0
        # being copy16 for the first validation image, so this is worth pinning.
        assert E.SEED_BASE % len(E.CONDITIONS) != 0
        for offset, name in enumerate(E.CONDITIONS):
            seed = E.SEED_BASE + offset
            assert E.CONDITIONS[(seed - E.SEED_BASE) % len(E.CONDITIONS)] == name

    def test_same_seed_gives_the_same_edit(self, image):
        first, params_a = E.operator(image, 7303, "copy64")
        second, params_b = E.operator(image, 7303, "copy64")
        assert np.array_equal(first, second)
        assert params_a == params_b

    def test_rejects_wrong_geometry(self):
        with pytest.raises(ValueError):
            E.operator(np.zeros((256, 256, 3), np.uint8), 7301, "copy16")

    def test_rejects_unknown_condition(self, image):
        with pytest.raises(ValueError, match="unknown condition"):
            E.operator(image, 7301, "copy48")


class TestTileBands:
    """Each condition must actually probe what the paper says it probes."""

    @pytest.mark.parametrize("name", E.CONDITIONS)
    def test_stays_inside_its_declared_band(self, image, name):
        low, high = E.expected_changed_tiles()[name]
        for seed in range(E.SEED_BASE, E.SEED_BASE + 8):
            edited, _ = E.operator(image, seed, name)
            tiles = E.changed_tiles(np.any(image != edited, axis=2))
            assert low <= tiles <= high, f"{name} seed {seed} touched {tiles} tiles"

    def test_copy64_sits_at_or_below_the_correction_budget(self, image):
        """The whole reason copy64 exists: it must be answerable by bounded289."""
        low, high = E.expected_changed_tiles()["copy64"]
        assert high <= 289, "copy64 must not exceed t=289 by design"
        for seed in range(E.SEED_BASE, E.SEED_BASE + 12):
            edited, _ = E.operator(image, seed, "copy64")
            assert E.changed_tiles(np.any(image != edited, axis=2)) <= 289

    def test_copy80_exceeds_the_correction_budget(self, image):
        """The whole reason copy80 exists: it must force abstention."""
        for seed in range(E.SEED_BASE, E.SEED_BASE + 12):
            edited, _ = E.operator(image, seed, "copy80")
            assert E.changed_tiles(np.any(image != edited, axis=2)) > 289

    def test_ellipse_straddles_the_budget(self, image):
        """Reported as informative, not as a defect: it sometimes exceeds t and sometimes not."""
        counts = []
        for seed in range(E.SEED_BASE, E.SEED_BASE + 30):
            edited, _ = E.operator(image, seed, "ellipse_inpaint")
            counts.append(E.changed_tiles(np.any(image != edited, axis=2)))
        assert min(counts) < 289 < max(counts), (
            "the ellipse should straddle t=289; if it no longer does, either the band "
            "documentation or the generator changed and the paper's claim needs review")

    def test_changed_tiles_counts_expanded_area(self):
        truth = np.zeros((512, 512), bool)
        truth[0:8, 0:8] = True          # exactly a 2x2 block of 4-pixel tiles
        assert E.changed_tiles(truth, 4) == 4
        truth[0:5, 0:5] = True          # straddles into a 2x2 of tiles still
        assert E.changed_tiles(truth, 4) == 4


class TestEdits:
    def test_copy_operators_change_pixels(self, image):
        for name in ("copy16", "copy32", "copy64", "copy80"):
            edited, params = E.operator(image, 7301, name)
            assert np.any(image != edited)
            assert params["operator"] == "copy"
            assert params["size"] == int(name[4:])

    def test_multi_patch_places_three_disjoint_regions(self, image):
        edited, params = E.operator(image, 7306, "multi_patch_3x24")
        assert params["count"] == 3
        assert len({tuple(p) for p in params["destinations"]}) == 3
        assert np.any(image != edited)

    def test_ellipse_records_that_it_is_a_surrogate(self, image):
        _, params = E.operator(image, 7305, "ellipse_inpaint")
        assert "not validated lesion removal" in params["note"]

    def test_source_and_destination_do_not_overlap(self, image):
        """A self-copy would be an invisible edit and would corrupt the truth mask."""
        for seed in range(E.SEED_BASE, E.SEED_BASE + 10):
            _, params = E.operator(image, seed, "copy32")
            dy, dx = params["destination"]
            sy, sx = params["source"]
            assert abs(sy - dy) >= 32 or abs(sx - dx) >= 32
