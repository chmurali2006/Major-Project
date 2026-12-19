"""Multi-scale and irregular localised edits for the v3 validation battery.

The v1/v2 battery has two localised conditions, both fixed ``32 x 32`` squares. That
is enough to rank grid resolutions but not enough to say anything about how a
tile-granular map behaves across realistic edit shapes and sizes. This module adds
six, chosen so that each one probes a specific claim in the manuscript:

===============  ===================  ==========================================
condition        changed 4x4 tiles    what it probes
===============  ===================  ==========================================
``copy16``       16-25                a small edit, well inside every budget
``copy32``       64-81                the v1/v2 baseline, for continuity
``copy64``       256-289              exactly the ``t = 289`` design boundary
``copy80``       400-441              above ``t``: must abstain, on real pixels
``ellipse_inpaint``  206-366          an irregular region that straddles ``t``
``multi_patch_3x24`` 108-200          three disconnected edits at once
===============  ===================  ==========================================

Ground truth is the exact decoded-RGB difference, as everywhere else in this
project: a condition here is a pixel change, never a semantic lesion edit. The
ellipse uses OpenCV Telea inpainting as a *surrogate* for an inpainting removal --
it is not validated lesion removal and no clinical claim may be made from it.

Every edit is seeded from ``7301 + index`` so a rerun reproduces the same patch
locations from the index list alone.
"""
from __future__ import annotations

import numpy as np

try:                                    # OpenCV is optional; only the ellipse needs it
    import cv2
except ImportError:                     # pragma: no cover - exercised by the caller
    cv2 = None

SEED_BASE = 7301
TILE = 4
GRID = 128


def _rng(seed: int) -> np.random.Generator:
    return np.random.default_rng(seed)


def _disjoint_source(rng, size: int, dy: int, dx: int) -> tuple[int, int]:
    """A source patch that does not overlap the destination, so a self-copy is visible."""
    for _ in range(10_000):
        sy, sx = (int(v) for v in rng.integers(0, 512 - size + 1, 2))
        if abs(sy - dy) >= size or abs(sx - dx) >= size:
            return sy, sx
    raise RuntimeError("could not find a disjoint source patch")


def _square(rgb: np.ndarray, rng, size: int) -> tuple[np.ndarray, dict]:
    dy, dx = (int(v) for v in rng.integers(0, 512 - size + 1, 2))
    sy, sx = _disjoint_source(rng, size, dy, dx)
    out = rgb.copy()
    out[dy:dy + size, dx:dx + size] = rgb[sy:sy + size, sx:sx + size]
    return out, {"operator": "copy", "size": size, "destination": [dy, dx], "source": [sy, sx]}


def _ellipse(rgb: np.ndarray, rng) -> tuple[np.ndarray, dict]:
    """An irregular elliptical region replaced by Telea inpainting from the border.

    A surrogate for a localised removal: the region is irregular in a way a square
    patch is not, and the fill is content-dependent, so this is the closest this
    battery comes to a realistic localised edit without a segmentation mask.
    """
    if cv2 is None:
        raise RuntimeError("ellipse_inpaint requires opencv-python-headless")
    semi_y = int(rng.integers(28, 44))
    semi_x = int(rng.integers(28, 44))
    cy = int(rng.integers(semi_y + 2, 512 - semi_y - 2))
    cx = int(rng.integers(semi_x + 2, 512 - semi_x - 2))
    mask = np.zeros((512, 512), np.uint8)
    cv2.ellipse(mask, (cx, cy), (semi_x, semi_y), int(rng.integers(0, 180)), 0, 360, 255, -1)
    out = cv2.inpaint(rgb, mask, 3, cv2.INPAINT_TELEA)
    return out, {"operator": "ellipse_inpaint", "semi_axes": [semi_y, semi_x],
                 "centre": [cy, cx], "inpaint_radius": 3,
                 "note": "surrogate for localised removal; not validated lesion removal"}


def _multi_patch(rgb: np.ndarray, rng) -> tuple[np.ndarray, dict]:
    """Three disconnected 24x24 copies, so the support is scattered rather than compact."""
    out = rgb.copy()
    placed = []
    for _ in range(3):
        for _attempt in range(10_000):
            dy, dx = (int(v) for v in rng.integers(0, 512 - 24 + 1, 2))
            if all(abs(dy - y) >= 24 or abs(dx - x) >= 24 for y, x in placed):
                break
        else:
            raise RuntimeError("could not place three disjoint patches")
        sy, sx = _disjoint_source(rng, 24, dy, dx)
        out[dy:dy + 24, dx:dx + 24] = rgb[sy:sy + 24, sx:sx + 24]
        placed.append((dy, dx))
    return out, {"operator": "multi_patch", "patch_size": 24, "count": 3,
                 "destinations": placed}


CONDITIONS = ("copy16", "copy32", "copy64", "copy80", "ellipse_inpaint", "multi_patch_3x24")


def operator(rgb: np.ndarray, seed: int, name: str | None = None) -> tuple[np.ndarray, dict]:
    """Apply one condition. Returns (edited_image, parameters).

    The condition is selected from ``SEED_BASE + index`` explicitly rather than from a
    hash of the seed, so the mapping from validation index to operator is fixed and
    auditable: index 0 is ``copy16``, index 1 is ``copy32``, and so on. Passing
    ``name`` overrides the selection, which the test suite uses to exercise every
    condition against known tile-count bands.
    """
    x = np.asarray(rgb)
    if x.dtype != np.uint8 or x.shape != (512, 512, 3):
        raise ValueError("512-square uint8 RGB required")
    choice = name if name is not None else CONDITIONS[(seed - SEED_BASE) % len(CONDITIONS)]
    if choice not in CONDITIONS:
        raise ValueError(f"unknown condition {choice!r}; expected one of {CONDITIONS}")
    rng = _rng(seed)
    if choice == "ellipse_inpaint":
        return _ellipse(x, rng)
    if choice == "multi_patch_3x24":
        return _multi_patch(x, rng)
    return _square(x, rng, int(choice[4:]))


def changed_tiles(truth: np.ndarray, block: int = TILE) -> int:
    """How many ``block``-sized tiles the exact pixel truth touches."""
    truth = np.asarray(truth, bool)
    rows, cols = 512 // block, 512 // block
    touched = 0
    for r in range(rows):
        for c in range(cols):
            if truth[r * block:(r + 1) * block, c * block:(c + 1) * block].any():
                touched += 1
    return touched


def expected_changed_tiles() -> dict[str, tuple[int, int]]:
    """The tile-count band each condition is designed to land in, for the test suite."""
    return {
        "copy16": (16, 25),          # 4x4 or 5x5 tiles
        "copy32": (64, 81),          # 8x8 or 9x9
        "copy64": (256, 289),        # the t = 289 boundary
        "copy80": (400, 441),        # above t, so bounded289 must abstain
        # The ellipse deliberately straddles t = 289: its tile count depends on the
        # seed, so on some images bounded289 must answer and on others it must
        # abstain. That is the most informative single condition in the battery and
        # the reason abstention is reported per image rather than pooled.
        "ellipse_inpaint": (200, 370),
        "multi_patch_3x24": (108, 200),
    }
