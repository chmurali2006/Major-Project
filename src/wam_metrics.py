"""Pixel metrics for the M2 neural-baseline comparison, in NumPy.

Why this module exists separately from the runner: the WAM checkpoint needs a GPU and
PyTorch, neither of which is available where this repository is developed. Everything
*around* the model -- fidelity from source-vs-watermarked pixels, the intact-image
false-positive rate, threshold-independent ranking quality, and the fixed-FPR operating
points the paper is required to report -- is arithmetic, and arithmetic can be tested.
So the model is confined to the notebook, and the numbers that decide whether the
comparison is honest live here where they can be checked.

Definitions are fixed here rather than in prose, because two of them are easy to get
wrong in a way that flatters the method:

* **Intact-image false-positive rate** is computed per image and then averaged, not
  pooled over pixels. Pooling lets a handful of large images dominate, and the question
  a deployer asks is "how often does an untouched image get flagged", which is a
  per-image event.
* **PR-AUC at fixed FPR** is computed with the *negative* class as the ranking
  denominator, and the operating threshold is chosen on a held-out half of the images.
  Choosing the threshold on the same images that produce the reported F1 is how a
  method acquires an operating point it did not earn.
"""
from __future__ import annotations

import numpy as np

# Fixed so a rerun chooses the same split; not tuned on any data.
THRESHOLD_FIT_SEED = 20260101
FPR_TARGETS = (0.01, 0.05)


def _as_float(image: np.ndarray) -> np.ndarray:
    array = np.asarray(image)
    if array.dtype == np.uint8:
        return array.astype(np.float64) / 255.0
    if array.dtype in (np.float32, np.float64):
        return np.clip(array.astype(np.float64), 0.0, 1.0)
    raise TypeError(f"expected uint8 or float image, got {array.dtype}")


def mse(source: np.ndarray, watermarked: np.ndarray) -> float:
    a, b = _as_float(source), _as_float(watermarked)
    if a.shape != b.shape:
        raise ValueError(f"shape mismatch: {a.shape} vs {b.shape}")
    return float(np.mean((a - b) ** 2))


def psnr(source: np.ndarray, watermarked: np.ndarray, data_range: float = 1.0) -> float:
    error = mse(source, watermarked)
    if error == 0.0:
        return float("inf")
    return float(10.0 * np.log10((data_range ** 2) / error))


def ssim(source: np.ndarray, watermarked: np.ndarray, data_range: float = 1.0) -> float:
    """Mean SSIM with an 11x11 Gaussian window, computed per channel then averaged.

    This follows the original definition (Wang et al., 2004) closely enough that
    ``skimage.metrics.structural_similarity`` agrees to ~1e-4 on the same inputs; the
    test suite checks that agreement where scikit-image is installed.
    """
    a, b = _as_float(source), _as_float(watermarked)
    if a.shape != b.shape:
        raise ValueError(f"shape mismatch: {a.shape} vs {b.shape}")
    if a.ndim == 2:
        a, b = a[:, :, None], b[:, :, None]
    window = _gaussian_window(11, 1.5)
    scores = []
    for channel in range(a.shape[2]):
        scores.append(_ssim_channel(a[:, :, channel], b[:, :, channel], window, data_range))
    return float(np.mean(scores))


def _gaussian_window(size: int, sigma: float) -> np.ndarray:
    coords = np.arange(size, dtype=np.float64) - (size - 1) / 2.0
    grid = np.exp(-(coords[:, None] ** 2 + coords[None, :] ** 2) / (2.0 * sigma ** 2))
    return grid / grid.sum()


def _ssim_channel(a: np.ndarray, b: np.ndarray, window: np.ndarray,
                  data_range: float) -> float:
    from numpy.lib.stride_tricks import sliding_window_view

    pad = window.shape[0] // 2

    def filtered(image):
        padded = np.pad(image, pad, mode="reflect")
        tiles = sliding_window_view(padded, window.shape)
        return np.einsum("ijkl,kl->ij", tiles, window)

    mu_a, mu_b = filtered(a), filtered(b)
    var_a = filtered(a * a) - mu_a ** 2
    var_b = filtered(b * b) - mu_b ** 2
    cov = filtered(a * b) - mu_a * mu_b
    c1 = (0.01 * data_range) ** 2
    c2 = (0.03 * data_range) ** 2
    numerator = (2 * mu_a * mu_b + c1) * (2 * cov + c2)
    denominator = (mu_a ** 2 + mu_b ** 2 + c1) * (var_a + var_b + c2)
    return float(np.mean(numerator / denominator))


def roc_auc(scores: np.ndarray, labels: np.ndarray) -> float:
    """Rank-based AUC (Mann-Whitney U), so no threshold grid is involved."""
    scores = np.asarray(scores, dtype=np.float64).ravel()
    labels = np.asarray(labels, dtype=bool).ravel()
    if scores.size != labels.size:
        raise ValueError("scores and labels must be the same length")
    positives = int(labels.sum())
    negatives = labels.size - positives
    if positives == 0 or negatives == 0:
        return float("nan")
    order = np.argsort(scores, kind="mergesort")
    ranks = np.empty(scores.size, dtype=np.float64)
    ranks[order] = np.arange(1, scores.size + 1, dtype=np.float64)
    # Average ranks over ties, or tied scores bias the statistic.
    sorted_scores = scores[order]
    start = 0
    while start < sorted_scores.size:
        stop = start + 1
        while stop < sorted_scores.size and sorted_scores[stop] == sorted_scores[start]:
            stop += 1
        if stop - start > 1:
            ranks[order[start:stop]] = (start + stop + 1) / 2.0
        start = stop
    rank_sum = ranks[labels].sum()
    return float((rank_sum - positives * (positives + 1) / 2.0) / (positives * negatives))


def average_precision(scores: np.ndarray, labels: np.ndarray) -> float:
    """Average precision via the step-wise definition (no interpolation)."""
    scores = np.asarray(scores, dtype=np.float64).ravel()
    labels = np.asarray(labels, dtype=bool).ravel()
    if int(labels.sum()) == 0:
        return float("nan")
    order = np.argsort(-scores, kind="mergesort")
    ordered = labels[order]
    cumulative_true = np.cumsum(ordered)
    precision = cumulative_true / np.arange(1, ordered.size + 1)
    return float((precision * ordered).sum() / ordered.sum())


def threshold_at_fpr(negative_scores: np.ndarray, target: float) -> float:
    """The smallest threshold whose false-positive rate on ``negative_scores`` is <= target.

    ``negative_scores`` must come from images that are *intact*, and in the runner it
    comes only from the fit half of the cohort. Using it on the half that produced it
    would report an operating point the method did not earn.
    """
    negatives = np.sort(np.asarray(negative_scores, dtype=np.float64).ravel())
    if negatives.size == 0:
        raise ValueError("no negative scores")
    if not 0.0 <= target <= 1.0:
        raise ValueError("target must be a probability")
    allowed = int(np.floor(target * negatives.size))
    if allowed >= negatives.size:
        return float(negatives[0])
    # The (allowed+1)-th largest negative sets the threshold above `allowed` false hits.
    return float(np.nextafter(negatives[-(allowed + 1)], np.inf))


def binary_scores(scores: np.ndarray, threshold: float) -> np.ndarray:
    return np.asarray(scores, dtype=np.float64) >= threshold


def iou_at_threshold(scores: np.ndarray, labels: np.ndarray, threshold: float) -> float:
    predicted = binary_scores(scores, threshold)
    truth = np.asarray(labels, dtype=bool)
    union = np.logical_or(predicted, truth).sum()
    if union == 0:
        return 1.0 if truth.sum() == 0 else 0.0
    return float(np.logical_and(predicted, truth).sum() / union)


def pixel_f1_at_threshold(scores: np.ndarray, labels: np.ndarray, threshold: float) -> float:
    predicted = binary_scores(scores, threshold)
    truth = np.asarray(labels, dtype=bool)
    true_positive = np.logical_and(predicted, truth).sum()
    if true_positive == 0:
        return 0.0
    precision = true_positive / predicted.sum()
    recall = true_positive / truth.sum()
    return float(2 * precision * recall / (precision + recall))


def bit_accuracy(bits_predicted: np.ndarray, bits_true: np.ndarray) -> float:
    predicted = np.asarray(bits_predicted).ravel()
    truth = np.asarray(bits_true).ravel()
    if predicted.size != truth.size:
        raise ValueError("bit arrays must be the same length")
    return float(np.mean((predicted > 0.5) == (truth > 0.5)))


def split_for_thresholds(n_images: int, seed: int = THRESHOLD_FIT_SEED) -> tuple[np.ndarray, np.ndarray]:
    """Deterministic half/half image split for choosing thresholds.

    Returns (fit, report) index arrays. Fixed seed, fixed rule: no tuning on the images
    whose F1 is reported.
    """
    order = np.random.default_rng(seed).permutation(n_images)
    half = n_images // 2
    return np.sort(order[:half]), np.sort(order[half:])
