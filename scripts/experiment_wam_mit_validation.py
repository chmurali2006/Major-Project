"""M2: the MIT-licensed WAM neural baseline, measured under a separate contract.

What this is not. It is not a competitor to the detached constructions and it must
never be pooled with them in one ranking. WAM embeds a message *into* the pixels: it has
zero sidecar bytes, nonzero pixel distortion, a statistical (not cryptographic) detector,
and a detector that can be fooled. The detached constructions touch no pixel, carry
bytes, and prove things. Those are different contracts, and the honest presentation is
side by side with the axes labelled, not a single score.

What it is. A modern neural baseline that the paper currently lacks, under a licence
that permits publishing numbers (MIT, verified 2026-12-05 — see LICENSE_COMPLIANCE.md).
Without it, "no neural baseline" is the first thing a reviewer writes.

Protocol, exactly as specified:

1. Embed a deterministic 32-bit message into each of the 500 validation images.
2. Recompute MSE, PSNR and SSIM from source vs watermarked RGB -- never quoted from the
   WAM paper, because a fidelity number from another corpus is not a measurement of
   this one.
3. Apply the same ten-operator battery as the detached run, plus the M1 localised edits.
4. Detector metrics: intact-image false-positive rate (per image, averaged), pixel
   PR-AUC and ROC-AUC, and F1/IoU at operating points matched to an intact FPR of 1% and
   5%. The thresholds are chosen on one half of the cohort and applied to the other.
5. Record embed and detect latency, and label which device produced it.

The checkpoint is never committed. It is fetched into the notebook's own directory and
its SHA-256 is recorded, so a rerun can prove it used the same weights.
"""
from __future__ import annotations

import hashlib
import json
import platform
import sys
import time
from pathlib import Path

# The notebook runs this file as a subprocess, `python <bundle>/scripts/<this>.py`, so
# Python puts <bundle>/scripts on sys.path and NOT <bundle>, and `from src import ...`
# below fails with ModuleNotFoundError before a single image is opened. The multiscale
# runner has always done this bootstrap; this one did not, and no test noticed because
# the tests import this module with the repository root already on sys.path.
ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import numpy as np

from src import multiscale_edits as E
from src import paper_aligned_operators as O
from src import wam_metrics as W

# Pinned, because a baseline whose weights drift is not a baseline.
WAM_COMMIT = "2c08af04d037d5667c02f6ddebbda9ff04581c3e"
WAM_CHECKPOINT_URL = "https://dl.fbaipublicfiles.com/watermark_anything/wam_mit.pth"
WAM_LICENSE = "MIT"
MESSAGE_BITS = 32
SCALING_W = 2.0
FIXED_IMAGES = 500
# Pooled operating-point metrics cannot rank 3.9 billion pixels in float64 on a Kaggle
# worker: the first full run was SIGKILLed after image 500 while summarise() was
# concatenating every full-resolution map. A fixed stride keeps the estimate honest,
# label-blind and recorded, instead of trading it for another run that dies at 95%.
POOLED_STRIDE = 8


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def deterministic_message(index: int, bits: int = MESSAGE_BITS) -> np.ndarray:
    """A fixed 32-bit message per image index, so a rerun embeds the same bits.

    ``index`` is the validation index, matching the detached run's seed rule. The bits
    are the index in binary, not a hash: a reader can check any image's message by hand,
    which a hash-derived message would not allow.
    """
    value = index % (1 << bits)
    return np.array([(value >> position) & 1 for position in range(bits)],
                    dtype=np.float32)


class WAMBackend:
    """Thin wrapper over the WAM checkpoint, importable only where torch exists.

    The API here is taken from upstream source rather than guessed, because the first
    version of this wrapper was wrong in three ways that would each have failed at
    runtime on a GPU box several hours into a run:

    * the model is built from ``checkpoints/params.json`` (shipped in the repo) and then
      ``load_state_dict``-ed, not constructed with ``Wam()`` and a hand-unpacked state
      dict. ``Wam()`` needs an embedder, extractor, augmenter and attenuation.
    * ``scaling_w`` is a constructor attribute, not a keyword to ``embed``.
    * ``detect`` returns ``{"preds": [B, 1+nbits, 256, 256]}``, with the mask in channel
      0 and the message bits in channels 1..32 -- it does not return a ``preds_w``.

    Verification is left to the notebook, which is the first place the real module is
    importable; the checks in ``_load_wam`` fail loudly rather than producing numbers
    from a model that was wired up wrongly.
    """

    def __init__(self, checkpoint: Path, *, device: str, repo: Path | None = None):
        import torch

        self.torch = torch
        self.device = device
        self.model, self.transforms = _load_wam(checkpoint, torch, repo)

    def embed(self, rgb: np.ndarray, message: np.ndarray) -> tuple[np.ndarray, dict]:
        """Embed ``message`` into one HxWx3 uint8 image.

        Returns the watermarked uint8 image and the upstream coverage mask. The mask is
        not decoration: upstream writes ``imgs_w * mask + img * (1 - mask)``, so pixels
        the model does not cover are copied through unchanged and carry no watermark. A
        detector asked to localise a change in an uncovered region cannot succeed, and
        that has to be separated from a detection failure rather than averaged into one.
        """
        torch = self.torch
        image = self.transforms["to_tensor"](rgb).unsqueeze(0).to(self.device)
        bits = torch.from_numpy(np.asarray(message, dtype=np.float32)).unsqueeze(0)
        bits = bits.to(self.device)
        with torch.no_grad():
            outputs = self.model.embed(image, bits)
        watermarked = outputs["imgs_w"]
        coverage = outputs.get("mask")
        info = {"coverage_pixels": None, "coverage_fraction": None}
        result = self.transforms["to_uint8"](watermarked)[0]
        if coverage is not None:
            coverage = np.squeeze(coverage.detach().cpu().numpy())
            # The model's mask is at 256x256; the returned image is 512x512. Resize the
            # mask up so the two are on the same grid, or every mask-pixel comparison
            # below would index the wrong pixels.
            if coverage.shape != result.shape[:2]:
                coverage = _resize_map(coverage, result.shape[:2])
            coverage = coverage >= 0.5
            info["coverage_pixels"] = int(coverage.sum())
            info["coverage_fraction"] = float(coverage.mean())
            # The mask itself, kept for the pixel comparisons below. It is not
            # serialisable and is deliberately never copied into the record.
            info["coverage_mask"] = coverage
        return result, info

    def detect(self, rgb: np.ndarray) -> tuple[list[np.ndarray], np.ndarray]:
        """Return probability maps (at the detector's 256x256 grid) and predicted bits."""
        import torch.nn.functional as functional

        torch = self.torch
        image = self.transforms["to_tensor"](rgb).unsqueeze(0).to(self.device)
        with torch.no_grad():
            preds = self.model.detect(image)["preds"]
        if preds.ndim != 4 or preds.shape[1] < 2:
            raise RuntimeError(
                f"unexpected detect() output shape {tuple(preds.shape)}; expected "
                "[B, 1+nbits, H, W]. The upstream API changed and this wrapper must be "
                "re-checked against it before any number here is reported.")
        mask = functional.sigmoid(preds[:, 0, :, :])
        bit_logits = preds[:, 1:, :, :]
        maps = [mask[0].detach().cpu().numpy()]
        bits = message_from_preds(bit_logits, mask)[0]
        return maps, bits


def message_from_preds(bit_logits, mask) -> np.ndarray:
    """Recover a 32-bit message by averaging bit logits over the predicted region.

    Upstream's ``msg_predict_inference`` lives in ``notebooks/inference_utils.py`` rather
    than in the installable package, so it cannot be imported from a clean pip install.
    This is the same idea -- weight each bit by the mask probability and take the sign --
    implemented here so the run does not depend on a helper that is only reachable from a
    developer checkout. It is documented rather than hidden because a bit-accuracy number
    is only interpretable if the decoding rule is stated.
    """
    weight = mask.unsqueeze(1)
    denom = weight.sum(dim=(-2, -1)).clamp_min(1e-6)
    averaged = (bit_logits * weight).sum(dim=(-2, -1)) / denom
    return (averaged > 0).float().cpu().numpy()


def _load_wam(checkpoint: Path, torch, repo: Path | None):
    """Build the model exactly the way upstream documents, then verify the contract."""
    if repo is None:
        raise RuntimeError("the watermark-anything checkout path is required")
    repo = Path(repo)
    params_path = repo / "checkpoints" / "params.json"
    if not params_path.is_file():
        raise RuntimeError(f"params.json not found at {params_path}; it ships with the repo")
    try:
        import sys
        if str(repo) not in sys.path:
            sys.path.insert(0, str(repo))
        from notebooks.inference_utils import load_model_from_checkpoint  # type: ignore
        from watermark_anything.data.transforms import default_transform, unnormalize_img  # type: ignore
    except ImportError as error:
        raise RuntimeError(
            "watermark-anything is not importable from the checkout. Upstream ships no "
            "setup.py or pyproject.toml at the pinned commit, so there is no editable "
            "install; the checkout directory must be on sys.path (as this function puts "
            "it) and its runtime dependencies - omegaconf, einops, matplotlib, "
            "scikit-learn, scikit-image - must be importable. The notebook installs "
            "those and asserts torch and torchvision rather than replacing them.") from error

    # params.json names its config files relative to the repo root.
    previous = Path.cwd()
    try:
        import os
        os.chdir(repo)
        model = load_model_from_checkpoint(str(params_path), str(checkpoint))
    finally:
        import os
        os.chdir(previous)

    model = model.to(torch.device("cuda" if torch.cuda.is_available() else "cpu")).eval()
    for parameter in model.parameters():
        parameter.requires_grad_(False)

    def to_tensor(rgb):
        from PIL import Image
        image = Image.fromarray(np.asarray(rgb, dtype=np.uint8)).convert("RGB")
        return default_transform(image)

    def to_uint8(tensor):
        """Back to uint8 in 0..255, through the model's own normalisation convention."""
        images = unnormalize_img(tensor).clamp(0, 1) * 255.0
        return images.round().to(torch.uint8).permute(0, 2, 3, 1).cpu().numpy()

    return model, {"to_tensor": to_tensor, "to_uint8": to_uint8}


def _at_embedding_grid(probability: np.ndarray, reference: np.ndarray | None) -> np.ndarray:
    """Upsample a detector map onto the pixel grid of ``reference``, if one exists."""
    if reference is None:
        return probability
    if probability.shape == reference.shape:
        return probability
    return _resize_map(probability, reference.shape)


def _pooled_pixels(case: dict) -> tuple[np.ndarray, np.ndarray]:
    if "_sample_scores" in case:
        return case["_sample_scores"], case["_sample_labels"]
    # Compatibility for fixtures/artifacts that still carry full maps.
    return (case["_probability"][::POOLED_STRIDE, ::POOLED_STRIDE].ravel(),
            case["_truth"][::POOLED_STRIDE, ::POOLED_STRIDE].ravel())


def localisation_truth(source: np.ndarray, received: np.ndarray) -> np.ndarray:
    """Pixels that differ between source and received, at any channel."""
    return np.any(np.asarray(source) != np.asarray(received), axis=2)


def _cases(watermarked: np.ndarray, index: int):
    """The ten paper operators, then the six M1 localised conditions.

    Reusing both generators rather than reimplementing them keeps the neural baseline on
    exactly the attacks the detached run faced. A baseline evaluated on easier edits is
    not a baseline.
    """
    seed = 2301 + index
    for packet in O.operators(watermarked, seed=seed):
        # O.operators yields `intact` first. It is not a tampered case: its truth mask is
        # empty by construction, so its AUC and IoU are undefined and a detector that
        # lights up the whole frame scores IoU 1.0 against it. Intact images are handled
        # once, as watermark-presence recall, and must not be pooled with edits.
        if packet["case"] == "intact":
            continue
        yield packet
    edit_seed = E.SEED_BASE + index
    for condition in E.CONDITIONS:
        received, parameters = E.operator(watermarked, edit_seed, condition)
        yield {"case": condition, "family": "multiscale_localised",
               "received": received,
               "pixel_truth": localisation_truth(watermarked, received),
               "parameters": parameters}


def evaluate_image(backend: WAMBackend, source: np.ndarray, index: int) -> dict:
    """One image, end to end, with every quantity the paper is allowed to report."""
    message = deterministic_message(index)
    started = time.perf_counter()
    watermarked, coverage_info = backend.embed(source, message)
    coverage = coverage_info.get("coverage_mask")
    embed_seconds = time.perf_counter() - started

    record = {
        "index": index,
        "coverage_fraction": coverage_info.get("coverage_fraction"),
        "coverage_pixels": coverage_info.get("coverage_pixels"),
        "mse": W.mse(source, watermarked),
        "psnr": W.psnr(source, watermarked),
        "ssim": W.ssim(source, watermarked),
        "embed_seconds": embed_seconds,
    }

    # Intact detection: no edit applied, so any flag is a false positive.
    started = time.perf_counter()
    intact_masks, intact_bits = backend.detect(watermarked)
    record["detect_seconds"] = time.perf_counter() - started
    record["intact_bit_accuracy"] = W.bit_accuracy(intact_bits, message)
    # The mask is WATERMARK PRESENCE, not tampering evidence. Upstream trains it to mark
    # the watermark region, so on an intact watermarked image it is *supposed* to be
    # high. Calling that a false positive made the first run report an intact FPR of
    # 1.000, which reads as "flags every clean image" and is the opposite of what the
    # number meant. The honest name is coverage recall: did the detector find the
    # watermark where the embedder said it put one.
    if intact_masks:
        stacked = np.max(np.stack(intact_masks, axis=0), axis=0)
        record["intact_max_probability"] = float(stacked.max())
        record["intact_mean_probability"] = float(stacked.mean())
        if coverage is not None and coverage.any():
            presence = _at_embedding_grid(stacked, coverage)
            record["presence_recall_pixels"] = float(presence[coverage].mean())
        else:
            record["presence_recall_pixels"] = None
        record["presence_recall_image"] = bool((stacked >= 0.5).any())
        # Kept for the AUC fit below; NOT a false-positive rate.
        record["intact_presence_max"] = float(stacked.max())
    else:
        record["intact_max_probability"] = float("nan")
        record["intact_mean_probability"] = float("nan")
        record["presence_recall_pixels"] = 0.0 if coverage is not None and coverage.any() else None
        record["presence_recall_image"] = False
        record["intact_presence_max"] = float("nan")

    # Tampered detection, one row per case: the ten paper operators plus the six M1
    # localised conditions, so the neural baseline meets the same attacks as the
    # detached constructions rather than a friendly subset.
    #
    # The truth mask is the exact set of changed pixels. That is stricter than a
    # bounding box, and it is the honest target: a detector that lights up the whole
    # image should not score well just because the edit is somewhere inside it.
    per_case = {}
    for case in _cases(watermarked, index):
        name, received = case["case"], case["received"]
        # `copy32` exists in BOTH batteries -- the paper's classic 32x32 square
        # (classic_tamper) and the M1 multi-scale 32x32 square (multiscale_localised).
        # They are different edits on the same image with different truth masks. Keying
        # by name alone let the second silently overwrite the first, so the first real
        # run measured 14 cases under 15 names and lost the paper's own tamper case
        # without a single warning. Same defect class as passing the wrong operator:
        # a name that carries less information than the thing it names.
        key = name if name not in per_case else f"{case['family']}::{name}"
        if key != name:
            # Make the collision loud the first time it happens on this image.
            assert key not in per_case, f"{key} collided twice on image {index}"
        truth = np.asarray(case["pixel_truth"], dtype=bool)
        started = time.perf_counter()
        masks, bits = backend.detect(received)
        seconds = time.perf_counter() - started
        if not masks:
            per_case[key] = {"case": name, "family": case["family"], "detected": False,
                              "detect_seconds": seconds, "bit_accuracy":
                              W.bit_accuracy(bits, message)}
            continue
        probability = np.max(np.stack(masks, axis=0), axis=0)
        if probability.shape != truth.shape:
            probability = _resize_map(probability, truth.shape)
        # Restrict to the region the embedder actually watermarked. A change outside it
        # cannot be detected, so including those pixels would charge the detector for a
        # failure it was never given a chance to avoid. The fraction is recorded so the
        # exclusion is visible rather than silent.
        truth_in_watermark = truth
        outside_fraction = 0.0
        if coverage is not None and truth.any():
            truth_in_watermark = truth & coverage
            outside_fraction = float((truth & ~coverage).sum() / truth.sum())
        erased_recall = None
        if coverage is not None and coverage.any():
            presence = probability[truth_in_watermark] if truth_in_watermark.any() else None
            if presence is not None and presence.size:
                erased_recall = float((presence >= 0.5).mean())
        per_case[key] = {
            "case": name,
            "family": case["family"],
            "detected": True,
            "detect_seconds": seconds,
            "bit_accuracy": W.bit_accuracy(bits, message),
            "changed_pixels": int(truth.sum()),
            "truth_outside_watermark_fraction": outside_fraction,
            "erased_recall": erased_recall,
            "auc": W.roc_auc(probability, truth),
            "average_precision": W.average_precision(probability, truth),
            # Full maps are ~1 MB each. Keeping them for 7,500 cases uses ~8 GB before
            # the summary even starts. Retain only a fixed strided sample for pooled
            # metrics; per-case AUC/AP above already used the full maps.
            "_sample_scores": probability[::POOLED_STRIDE, ::POOLED_STRIDE].ravel().astype(np.float32),
            "_sample_labels": truth[::POOLED_STRIDE, ::POOLED_STRIDE].ravel().astype(bool),
        }
    record["cases"] = per_case
    return record


def _resize_map(probability: np.ndarray, shape: tuple[int, int]) -> np.ndarray:
    """Nearest-neighbour resize, so no probability is invented between pixels."""
    rows = (np.arange(shape[0]) * probability.shape[0] / shape[0]).astype(int)
    cols = (np.arange(shape[1]) * probability.shape[1] / shape[1]).astype(int)
    return probability[np.ix_(rows, cols)]


def summarise(records: list[dict]) -> dict:
    """Aggregate across images with the threshold split kept honest.

    Two thresholds exist for each FPR target: chosen on the fit half, applied to the
    report half. Applying a threshold to the images that chose it would report an
    operating point the method did not earn.
    """
    # The case battery must survive to the summary intact. `copy32` lives in both the
    # paper battery (classic_tamper) and the M1 battery (multiscale_localised); keying the
    # per-image dict by case name alone deleted one of them, and the first real run
    # reported 14 cases under 15 names with invariant_violations still 0. Counting is
    # cheap, and it is the only check that would have caught it. It lives here rather
    # than in the caller because the caller assigns invariant_violations afterwards and
    # would overwrite it.
    # O.operators refuses anything but a 512x512 uint8 RGB image, so this probe uses the
    # real geometry rather than a cheap stand-in. Only the family/name pairs are read.
    battery = []
    for packet in O.operators(np.zeros((512, 512, 3), np.uint8), seed=0):
        if packet["case"] != "intact":
            battery.append((packet["case"], packet["family"]))
    battery += [(c, "multiscale_localised") for c in E.CONDITIONS]
    expected_cases = len(battery)
    families_expected = {family for _, family in battery}
    case_problems = []
    findings = []
    for record in records:
        seen = record.get("cases", {})
        if len(seen) != expected_cases:
            case_problems.append({"index": record.get("index"),
                                  "reason": f"case battery has {len(seen)} entries, "
                                            f"expected {expected_cases}"})
            break
    families_seen = {c.get("family") for r in records for c in r.get("cases", {}).values()}
    for missing_family in sorted(families_expected - families_seen):
        case_problems.append({"reason": f"no case survived with family {missing_family!r}; "
                                        "a case name collided and overwrote it"})


    fit_index, report_index = W.split_for_thresholds(len(records))
    fit = [records[i] for i in fit_index]
    report = [records[i] for i in report_index]

    def negatives(group):
        return np.array([r["intact_max_probability"] for r in group
                         if not np.isnan(r["intact_max_probability"])])

    def finite(values):
        """Drop NaN before averaging, and name the case where nothing is left.

        An AUC is undefined when a case changes no pixels (``intact`` is in the case
        list by construction) or when a mask is empty. Averaging an empty list gives a
        RuntimeWarning and a NaN that later serialises as ``NaN`` -- which is not JSON.
        None is the honest value here.
        """
        usable = [value for value in values if value is not None and not np.isnan(value)]
        return float(np.mean(usable)) if usable else None

    operating = {}
    for target in W.FPR_TARGETS:
        fit_negatives = negatives(fit)
        if fit_negatives.size == 0:
            continue
        threshold = W.threshold_at_fpr(fit_negatives, target)
        sampled = [_pooled_pixels(c) for r in report
                   for c in r["cases"].values() if c.get("detected")]
        scores = np.concatenate([pair[0].ravel() for pair in sampled]) if sampled else np.array([], np.float32)
        truth = np.concatenate([pair[1].ravel() for pair in sampled]) if sampled else np.array([], bool)
        # Pooled metrics use a deterministic stride-8 sample, not every pixel: ranking
        # every pixel in float64 is what made the first complete run die with SIGKILL.
        # The sample is chosen before any score is inspected, and its stride/size are
        # written into the summary.
        # The threshold is fitted on intact-image maxima (a WATERMARK-PRESENCE score) and
        # then applied to edited pixels (a TAMPER question). Those are different
        # questions, and on this checkpoint the answer to the second is the inverse of
        # the first: the mask is high where the watermark survives, so on an edit that
        # erased it the mask is LOW exactly where the truth mask is high. Measured
        # pooled pixel AUC on these runs is ~0.002-0.03 on the localised cases, i.e.
        # near-perfect anti-correlation. A pixel F1 computed at a presence threshold is
        # therefore structurally zero and means nothing. Report the pooled AUC beside it
        # and flag the run, so nobody reads 0.000 F1 as "the baseline was tested and
        # failed" when what actually happened is that it answers a different question.
        pooled_auc = W.roc_auc(scores, truth) if truth.any() and not truth.all() else None
        if pooled_auc is not None and pooled_auc < 0.5:
            # A finding, not an integrity failure. See the note on measured_flags.
            findings.append({
                "kind": "anti_correlated_response",
                "reason": "pooled pixel AUC below 0.5: the detector response is "
                          f"ANTI-correlated with the truth mask (AUC {pooled_auc:.4f}). "
                          "pixel_f1/pixel_iou at this threshold are not interpretable and "
                          "must not be reported as a localisation result.",
                "pooled_pixel_auc": pooled_auc})
        operating[f"fpr_{int(target * 100)}pct"] = {
            "target_fpr": target,
            "threshold_chosen_on_fit_half": threshold,
            "reported_on": "second half of the cohort",
            "pooled_pixel_auc": pooled_auc,
            "pooled_pixel_stride": POOLED_STRIDE,
            "pooled_pixels": int(truth.size),
            "interpretable_as_localisation": bool(pooled_auc is None or pooled_auc >= 0.5),
            "pixel_f1": W.pixel_f1_at_threshold(scores, truth, threshold),
            "pixel_iou": W.iou_at_threshold(scores, truth, threshold),
            "observed_report_half_fpr": float(
                (negatives(report) >= threshold).mean()) if negatives(report).size else None,
        }

    cases = {}
    # Aggregate over the per-image KEYS, not the bare case names. `copy32` exists in both
    # the paper battery and the M1 battery; evaluate_image already disambiguates them as
    # `copy32` and `multiscale_localised::copy32`, but collecting distinct `c["case"]`
    # values here threw that away again: 15 per-image entries became 14 aggregates, and
    # the M1 copy32 aggregate was unreachable entirely. The label is the key, so the
    # summary keeps the same identity the rows do.
    seen_labels = []
    for record in records:
        for key, case in record["cases"].items():
            if key not in seen_labels:
                seen_labels.append(key)
    for name in seen_labels:
        rows = [r["cases"][name] for r in records if r["cases"].get(name, {}).get("detected")]
        if not rows:
            continue
        cases[name] = {
            "images": len(rows),
            # Every aggregate carries the family it belongs to. It was missing, and the
            # notebook's summary printer asks for it, so the run died with KeyError:
            # 'family' *after* the whole GPU sweep had already completed.
            "family": rows[0]["family"],
            # nanmean of an empty list warns and returns nan; be explicit instead.
            "mean_auc": finite([r["auc"] for r in rows]),
            "mean_average_precision": finite([r["average_precision"] for r in rows]),
            "mean_bit_accuracy": finite([r["bit_accuracy"] for r in rows]),
            "mean_detect_seconds": float(np.mean([r["detect_seconds"] for r in rows])),
            "mean_changed_pixels": float(np.mean([r["changed_pixels"] for r in rows])),
            # The number the paper actually needs. Upstream's mask marks where the
            # watermark survives, so on a case that erased the watermark it should fall.
            # That is a measurement; calling the same high response a false positive on
            # an intact image was not.
            "mean_erased_recall": finite([r["erased_recall"] for r in rows
                                          if r.get("erased_recall") is not None]),
            "pixels_outside_watermark_fraction": finite(
                [r["truth_outside_watermark_fraction"] for r in rows]),
        }

    # The loop above checks the ROWS. Aggregating by bare case name collapsed the same 15
    # entries into 14 summary entries while every row still had 15, so check the aggregate
    # too: the summary is what the gate and the paper read.
    aggregate_problems = []
    if len(cases) != expected_cases:
        aggregate_problems.append({"reason": f"summary has {len(cases)} case aggregates, "
                                             f"expected {expected_cases}; a case name "
                                             "collided while aggregating"})
    return {
        "schema": "wam-mit-validation-v1",
        "images": len(records),
        "checkpoint": {"url": WAM_CHECKPOINT_URL, "commit": WAM_COMMIT,
                       "license": WAM_LICENSE, "sha256": None},
        "protocol": {
            "message_bits": MESSAGE_BITS,
            "message_rule": "validation index as a 32-bit big-endian integer",
            "scaling_w": SCALING_W,  # from checkpoints/params.json; set at load time
            "operator_seed_rule": "2301 + validation index",
            "paper_operators": ["intact", "copy32", "local_blur32_surrogate", "jpeg70",
                                "jpeg85", "jpeg95", "resize90_restore", "contrast90",
                                "contrast110", "gaussian05"],
            "multiscale_conditions": list(E.CONDITIONS),
            "intact_fpr_unit": "per image, then averaged (not pooled over pixels)",
            "threshold_split": "thresholds chosen on the first half, reported on the second",
        },
        "fidelity": {
            "mean_mse": float(np.mean([r["mse"] for r in records])),
            "mean_psnr_db": float(np.mean([r["psnr"] for r in records])),
            "mean_ssim": float(np.mean([r["ssim"] for r in records])),
            "min_psnr_db": float(np.min([r["psnr"] for r in records])),
            "min_ssim": float(np.min([r["ssim"] for r in records])),
        },
        "detection": {
            "intact_bit_accuracy_mean": float(np.mean([r["intact_bit_accuracy"] for r in records])),
            # Renamed from "intact_false_positive_rate". The mask predicts watermark
            # presence, so a high value on an intact watermarked image is the detector
            # working, not a false alarm.
            "watermark_presence_recall_median": float(np.nanmedian(
                [r["presence_recall_pixels"] for r in records
                 if r["presence_recall_pixels"] is not None])) if any(
                r["presence_recall_pixels"] is not None for r in records) else None,
            "embedding_coverage_fraction_median": float(np.median(
                [r["coverage_fraction"] for r in records
                 if r["coverage_fraction"] is not None])) if any(
                r["coverage_fraction"] is not None for r in records) else None,
            "intact_max_probability_median": float(
                np.median([r["intact_max_probability"] for r in records])),
            "embed_seconds_mean": float(np.mean([r["embed_seconds"] for r in records])),
            "detect_seconds_mean": float(np.mean([r["detect_seconds"] for r in records])),
        },
        "operating_points": operating,
        "cases": cases,
        "hardware": {"platform": platform.platform(), "python": platform.python_version(),
                     "numpy": np.__version__, "device": None},
        "limits": [
            "Statistical detection, not cryptographic proof: a detector can be fooled "
            "and its output is not adversarial evidence.",
            "Zero sidecar bytes, nonzero pixel distortion. The detached constructions "
            "are the opposite trade and the two must not be pooled into one ranking.",
            "Fidelity is measured on this cohort, not quoted from the WAM paper.",
            "The elliptical inpaint operator is an OpenCV Telea surrogate for lesion "
            "removal, not lesion removal.",
            "Wall-clock seconds are a record of system time, not attestation.",
            "Validation-split, image-level results only. No TEST-split, PH2 or "
            "external-cohort claim, and no patient-level interval.",
        ],
        # Two different things, kept apart on purpose.
        #
        # `invariant_violations` is STRUCTURAL: the run contradicts its own protocol -- a
        # case battery that lost entries, a summary that collapsed names. Nothing in the
        # protocol can cause it, so a non-zero count means the run is not evidence.
        #
        # `measured_flags` is a FINDING: the detector's response is anti-correlated with
        # the truth mask, which is a property of the checkpoint and happens on every
        # correct run. Folding this into invariant_violations made a perfect run
        # indistinguishable from a broken one, and any consumer that refuses a non-zero
        # count would reject correct evidence forever.
        "invariant_violations": len(case_problems) + len(aggregate_problems),
        "violation_details": case_problems + aggregate_problems,
        "measured_flags": findings,
        "flag_count": len(findings),
    }


def run(preparation: Path, out: Path, *, checkpoint: Path, device: str,
        cohort_sha256: str, repo: Path | None = None) -> dict:
    """Drive the whole protocol. Refuses to overwrite, and refuses to invent weights."""
    # Same contradiction as the M1 runner, and the same shipped notebooks: preparation
    # under OUT/preparation makes OUT exist before the run starts. Name the cause.
    if preparation == out or out in preparation.parents:
        raise SystemExit(
            f"output directory {out} is inside the preparation directory {preparation}; "
            "the runner creates its output directory, so it cannot live inside one that "
            "already exists. Point --out somewhere that does not exist yet.")
    if out.exists():
        raise SystemExit(f"refusing to overwrite existing output: {out}")
    if not checkpoint.is_file():
        raise SystemExit(f"checkpoint missing: {checkpoint}. Fetch it with the notebook; "
                         "it is never committed to this repository.")
    manifest = preparation / "preparation.json"
    if not manifest.is_file():
        raise SystemExit(f"preparation manifest missing: {manifest}")
    prepared = json.loads(manifest.read_bytes())
    if prepared.get("cohort_sha256") != cohort_sha256:
        raise SystemExit("preparation was built from a different cohort")

    selected = [row for row in prepared["selected"] if row.get("split") == "validation"]
    if len(selected) != FIXED_IMAGES:
        raise SystemExit(f"expected {FIXED_IMAGES} validation images, got {len(selected)}")

    backend = WAMBackend(checkpoint, device=device, repo=repo)
    from PIL import Image

    out.mkdir(parents=True)
    records, violations = [], []
    started = time.perf_counter()
    for index, entry in enumerate(selected):
        path = preparation / "prepared" / (entry["image_id"] + ".png")
        if not path.is_file():
            violations.append({"image_id": entry["image_id"], "reason": "prepared_image_missing"})
            continue
        with Image.open(path) as handle:
            rgb = np.array(handle.convert("RGB"))
        if rgb.shape != (512, 512, 3):
            violations.append({"image_id": entry["image_id"],
                               "reason": f"geometry {rgb.shape}"})
            continue
        if hashlib.sha256(rgb.tobytes()).hexdigest() != entry.get("prepared_rgb_sha256"):
            violations.append({"image_id": entry["image_id"], "reason": "prepared_rgb_mismatch"})
            continue
        records.append(evaluate_image(backend, rgb, index))
        if (index + 1) % 25 == 0:
            print(f"{index + 1}/{len(selected)} images", flush=True)

    summary = summarise(records)
    summary["checkpoint"]["sha256"] = _sha256_file(checkpoint)
    summary["hardware"]["device"] = device
    summary["elapsed_seconds"] = time.perf_counter() - started
    # Add to what summarise already found; assigning here would erase the case-battery
    # check, which is exactly the bug this guard exists to catch.
    summary["violation_details"] = summary["violation_details"] + violations
    summary["invariant_violations"] = len(summary["violation_details"])
    # measured_flags is deliberately untouched here: run() adds integrity failures only.

    rows = []
    for record in records:
        cases = {name: {k: v for k, v in case.items() if not k.startswith("_")}
                 for name, case in record["cases"].items()}
        rows.append({**{k: v for k, v in record.items() if k != "cases"}, "cases": cases})
    (out / "rows.json").write_text(json.dumps(rows, indent=2) + "\n", encoding="utf-8")
    (out / "summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    return summary


if __name__ == "__main__":  # pragma: no cover - driven by the notebook
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--preparation", type=Path, required=True)
    parser.add_argument("--checkpoint", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--device", default="cuda")
    parser.add_argument("--repo", type=Path, default=None,
                        help="path to the watermark-anything checkout (provides params.json)")
    parser.add_argument("--cohort-sha256", required=True)
    args = parser.parse_args()
    result = run(args.preparation, args.out, checkpoint=args.checkpoint,
                 device=args.device, cohort_sha256=args.cohort_sha256, repo=args.repo)
    print(json.dumps({k: v for k, v in result.items() if k != "violation_details"}, indent=2))
    sys.exit(2 if result["invariant_violations"] else 0)
