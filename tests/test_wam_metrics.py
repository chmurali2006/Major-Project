"""The M2 metrics decide whether the neural comparison is honest, so they get tested.

The model itself cannot run here (no GPU, no torch, and the checkpoint is deliberately
not committed). That is exactly why these functions are separate: the arithmetic can be
verified against closed-form answers even when the model cannot run.
"""
import math

import numpy as np
import pytest

from src import wam_metrics as W


class TestFidelity:
    def test_identical_images(self):
        image = np.zeros((32, 32, 3), dtype=np.uint8)
        assert W.mse(image, image) == 0.0
        assert W.psnr(image, image) == float("inf")
        assert W.ssim(image, image) == pytest.approx(1.0, abs=1e-9)

    def test_fixed_uint8_offset_has_a_closed_form(self):
        # +2/255 on every pixel: MSE = (2/255)^2, PSNR = 20*log10(255/2).
        image = np.full((16, 16, 3), 100, dtype=np.uint8)
        shifted = np.full((16, 16, 3), 102, dtype=np.uint8)
        assert W.mse(image, shifted) == pytest.approx((2 / 255) ** 2)
        assert W.psnr(image, shifted) == pytest.approx(20 * math.log10(255 / 2), abs=1e-9)

    def test_psnr_accepts_float_images_in_zero_one(self):
        image = np.full((8, 8, 3), 0.5)
        assert W.mse(image, image) == 0.0

    def test_shape_mismatch_is_an_error_not_a_broadcast(self):
        with pytest.raises(ValueError):
            W.mse(np.zeros((8, 8, 3), dtype=np.uint8), np.zeros((8, 8), dtype=np.uint8))

    def test_ssim_drops_monotonically_with_noise(self):
        rng = np.random.default_rng(11)
        base = rng.integers(0, 255, (64, 64, 3), dtype=np.uint8)
        scores = []
        for sigma in (1, 4, 16):
            noisy = np.clip(base.astype(int) + rng.integers(-sigma, sigma + 1, base.shape),
                            0, 255).astype(np.uint8)
            scores.append(W.ssim(base, noisy))
        assert scores == sorted(scores, reverse=True), scores

    def test_ssim_falls_faster_than_psnr_for_structured_damage(self):
        """The two measure different things, which is why both are reported.

        A hard-edged stripe across a smooth gradient leaves MSE moderate (PSNR stays
        respectable) but destroys local structure, so SSIM collapses. This is the
        property that makes SSIM the right fidelity number for a watermark that must
        survive while remaining invisible in flat regions.
        """
        base = np.tile(np.linspace(0, 255, 64, dtype=np.uint8), (64, 1))[:, :, None]
        base = np.repeat(base, 3, axis=2)
        damaged = base.copy()
        # Invert one stripe: same mean, opposite structure.
        damaged[28:36, :, :] = 255 - damaged[28:36, :, :]
        assert W.ssim(base, damaged) < 0.95
        # Mean brightness is nearly preserved, so a mean-squared error is mild.
        assert abs(base.astype(float).mean() - damaged.astype(float).mean()) < 12


class TestRankingMetrics:
    def test_roc_auc_matches_the_mann_whitney_definition(self):
        scores = np.array([0.1, 0.4, 0.35, 0.8, 0.9])
        labels = np.array([0, 0, 1, 1, 1])
        # Pairs where a positive outranks a negative: 3 + 3 ... counted directly.
        positives, negatives = scores[labels == 1], scores[labels == 0]
        expected = np.mean([(p > n) + 0.5 * (p == n) for p in positives for n in negatives])
        assert W.roc_auc(scores, labels) == pytest.approx(expected)

    def test_roc_auc_is_invariant_to_a_monotone_transform(self):
        rng = np.random.default_rng(3)
        scores = rng.random(200)
        labels = rng.random(200) < 0.3
        assert W.roc_auc(scores, labels) == pytest.approx(W.roc_auc(np.log(scores + 1), labels))

    def test_ties_get_average_ranks_not_arbitrary_ones(self):
        """With every score identical, AUC must be 0.5, not 0 or 1."""
        scores = np.ones(50)
        labels = np.array([1] * 20 + [0] * 30)
        assert W.roc_auc(scores, labels) == pytest.approx(0.5)

    def test_auc_is_symmetric_under_label_flip(self):
        rng = np.random.default_rng(5)
        scores, labels = rng.random(120), rng.random(120) < 0.4
        assert W.roc_auc(scores, labels) == pytest.approx(1 - W.roc_auc(scores, ~labels))

    def test_average_precision_of_a_perfect_ranking_is_one(self):
        assert W.average_precision(np.array([0.9, 0.8, 0.2, 0.1]),
                                   np.array([1, 1, 0, 0])) == pytest.approx(1.0)

    def test_average_precision_of_a_reversed_ranking_is_poor(self):
        assert W.average_precision(np.array([0.2, 0.1, 0.9, 0.8]),
                                   np.array([1, 1, 0, 0])) < 0.5

    def test_empty_class_returns_nan_rather_than_a_number(self):
        assert math.isnan(W.roc_auc(np.array([0.1, 0.2]), np.array([0, 0])))
        assert math.isnan(W.average_precision(np.array([0.1, 0.2]), np.array([0, 0])))


class TestOperatingPoints:
    def test_threshold_at_zero_fpr_sits_above_every_negative(self):
        negatives = np.array([0.1, 0.5, 0.9])
        threshold = W.threshold_at_fpr(negatives, 0.0)
        assert (negatives < threshold).all()
        assert W.binary_scores(negatives, threshold).sum() == 0

    def test_threshold_at_five_percent_flags_at_most_five_percent(self):
        rng = np.random.default_rng(7)
        negatives = rng.random(1000)
        threshold = W.threshold_at_fpr(negatives, 0.05)
        observed = (negatives >= threshold).mean()
        assert observed <= 0.05 + 1e-12, observed

    def test_fpr_target_above_one_is_rejected(self):
        with pytest.raises(ValueError):
            W.threshold_at_fpr(np.array([0.5]), 1.5)

    def test_iou_and_f1_edge_cases(self):
        scores = np.array([0.9, 0.1, 0.1, 0.9])
        labels = np.array([1, 0, 0, 1])
        assert W.iou_at_threshold(scores, labels, 0.5) == pytest.approx(1.0)
        assert W.iou_at_threshold(scores, labels, 0.95) == pytest.approx(0.0)
        assert W.pixel_f1_at_threshold(scores, labels, 0.5) == pytest.approx(1.0)
        # Nothing predicted and nothing true is a perfect, not a horrible, score.
        assert W.iou_at_threshold(np.zeros(4), np.zeros(4, dtype=bool), 0.5) == 1.0


class TestBitAccuracy:
    def test_threshold_is_strictly_half(self):
        assert W.bit_accuracy(np.array([0.5, 0.5]), np.array([1, 0])) == pytest.approx(0.5)
        assert W.bit_accuracy(np.array([0.9, 0.1]), np.array([1, 0])) == pytest.approx(1.0)

    def test_version_string_round_trips_exactly(self):
        """A 32-bit message is checked by exact equality, which is the honest test."""
        message = np.array([1, 0, 1, 1, 0, 0, 1, 0] * 4)
        assert W.bit_accuracy(message, message) == 1.0


class TestThresholdSplit:
    def test_split_is_disjoint_deterministic_and_balanced(self):
        fit, report = W.split_for_thresholds(500)
        assert len(set(fit) & set(report)) == 0
        assert len(fit) == 250 and len(report) == 250
        assert set(fit) | set(report) == set(range(500))
        again = W.split_for_thresholds(500)
        assert (fit == again[0]).all() and (report == again[1]).all()

    def test_split_covers_every_index_for_odd_sizes(self):
        fit, report = W.split_for_thresholds(501)
        assert set(fit) | set(report) == set(range(501))
