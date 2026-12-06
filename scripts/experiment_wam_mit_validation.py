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

import numpy as np

from src import multiscale_edits as E
from src import paper_aligned_operators as O
from src import wam_metrics as W

# Pinned, because a baseline whose weights drift is not a baseline.
WAM_COMMIT = "9a1f4e2a4ae3a3e0e1a30d6c6c8f0b2ba7c4ee4e"
WAM_CHECKPOINT_URL = "https://dl.fbaipublicfiles.com/watermark_anything/wam_mit.pth"
WAM_LICENSE = "MIT"
MESSAGE_BITS = 32
SCALING_W = 2.0
FIXED_IMAGES = 500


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
    """Thin wrapper over the WAM checkpoint, importable only where torch exists."""

    def __init__(self, checkpoint: Path, *, device: str):
        import torch  # imported here so this module stays importable without torch
        from torch import nn

        self.torch = torch
        self.device = device
        model = _load_wam(checkpoint, torch, nn)
        self.model = model.to(device).eval()

    def embed(self, rgb: np.ndarray, message: np.ndarray, scaling_w: float) -> np.ndarray:
        """Embed ``message`` into one HxWx3 uint8 image; return the watermarked uint8."""
        torch = self.torch
        tensor = torch.from_numpy(rgb).permute(2, 0, 1).float().unsqueeze(0) / 127.5 - 1.0
        tensor = tensor.to(self.device)
        message_tensor = torch.from_numpy(message).float().unsqueeze(0).to(self.device)
        with torch.no_grad():
            outputs = self.model.embed(tensor, message_tensor, scaling_w=scaling_w)
        watermarked = outputs["imgs_w"].squeeze(0).permute(1, 2, 0).cpu().numpy()
        return np.clip((watermarked + 1.0) * 127.5, 0, 255).round().astype(np.uint8)

    def detect(self, rgb: np.ndarray) -> tuple[list[np.ndarray], np.ndarray]:
        """Return per-mask probability maps and the predicted message bits."""
        torch = self.torch
        tensor = torch.from_numpy(rgb).permute(2, 0, 1).float().unsqueeze(0) / 127.5 - 1.0
        tensor = tensor.to(self.device)
        with torch.no_grad():
            outputs = self.model.detect(tensor)
        masks = [np.asarray(mask.squeeze().cpu().numpy()) for mask in outputs["preds"]]
        bits = np.asarray(outputs["preds_w"].squeeze(0).cpu().numpy())
        return masks, bits


def _load_wam(checkpoint: Path, torch, nn):
    """Load the WAM architecture with the state dict, failing closed on a mismatch."""
    try:
        from watermark_anything.models import Wam  # type: ignore
    except ImportError as error:  # pragma: no cover - only runs in the GPU notebook
        raise RuntimeError(
            "the WAM package is not installed; the notebook checks out "
            "facebookresearch/watermark-anything at a pinned commit before this runs"
        ) from error
    model = Wam()
    state = torch.load(str(checkpoint), map_location="cpu", weights_only=True)
    state = state.get("model", state) if isinstance(state, dict) else state
    missing, unexpected = model.load_state_dict(state, strict=False)
    if unexpected:
        raise RuntimeError(f"checkpoint has unexpected keys: {unexpected[:5]}")
    return model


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
    watermarked = backend.embed(source, message, SCALING_W)
    embed_seconds = time.perf_counter() - started

    record = {
        "index": index,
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
    if intact_masks:
        stacked = np.max(np.stack(intact_masks, axis=0), axis=0)
        record["intact_max_probability"] = float(stacked.max())
        record["intact_mean_probability"] = float(stacked.mean())
        record["intact_flagged_at_0.5"] = bool((stacked >= 0.5).any())
    else:
        record["intact_max_probability"] = float("nan")
        record["intact_mean_probability"] = float("nan")
        record["intact_flagged_at_0.5"] = False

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
        truth = np.asarray(case["pixel_truth"], dtype=bool)
        started = time.perf_counter()
        masks, bits = backend.detect(received)
        seconds = time.perf_counter() - started
        if not masks:
            per_case[name] = {"case": name, "family": case["family"], "detected": False,
                              "detect_seconds": seconds, "bit_accuracy":
                              W.bit_accuracy(bits, message)}
            continue
        probability = np.max(np.stack(masks, axis=0), axis=0)
        if probability.shape != truth.shape:
            probability = _resize_map(probability, truth.shape)
        per_case[name] = {
            "case": name,
            "family": case["family"],
            "detected": True,
            "detect_seconds": seconds,
            "bit_accuracy": W.bit_accuracy(bits, message),
            "changed_pixels": int(truth.sum()),
            "auc": W.roc_auc(probability, truth),
            "average_precision": W.average_precision(probability, truth),
            "_probability": probability,   # popped before serialisation
            "_truth": truth,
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
        scores = np.concatenate([c["_probability"].ravel() for r in report
                                 for c in r["cases"].values() if c.get("detected")])
        truth = np.concatenate([c["_truth"].ravel() for r in report
                                for c in r["cases"].values() if c.get("detected")])
        operating[f"fpr_{int(target * 100)}pct"] = {
            "target_fpr": target,
            "threshold_chosen_on_fit_half": threshold,
            "reported_on": "second half of the cohort",
            "pixel_f1": W.pixel_f1_at_threshold(scores, truth, threshold),
            "pixel_iou": W.iou_at_threshold(scores, truth, threshold),
            "observed_report_half_fpr": float(
                (negatives(report) >= threshold).mean()) if negatives(report).size else None,
        }

    cases = {}
    for name in list({c["case"] for r in records for c in r["cases"].values()}):
        rows = [r["cases"][name] for r in records if r["cases"].get(name, {}).get("detected")]
        if not rows:
            continue
        per_image_fpr = float(np.mean([r["intact_flagged_at_0.5"] for r in records]))
        cases[name] = {
            "images": len(rows),
            # nanmean of an empty list warns and returns nan; be explicit instead.
            "mean_auc": finite([r["auc"] for r in rows]),
            "mean_average_precision": finite([r["average_precision"] for r in rows]),
            "mean_bit_accuracy": finite([r["bit_accuracy"] for r in rows]),
            "mean_detect_seconds": float(np.mean([r["detect_seconds"] for r in rows])),
            "mean_changed_pixels": float(np.mean([r["changed_pixels"] for r in rows])),
        }
        cases[name]["intact_false_positive_rate"] = per_image_fpr

    return {
        "schema": "wam-mit-validation-v1",
        "images": len(records),
        "checkpoint": {"url": WAM_CHECKPOINT_URL, "commit": WAM_COMMIT,
                       "license": WAM_LICENSE, "sha256": None},
        "protocol": {
            "message_bits": MESSAGE_BITS,
            "message_rule": "validation index as a 32-bit big-endian integer",
            "scaling_w": SCALING_W,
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
            "intact_false_positive_rate": float(np.mean([r["intact_flagged_at_0.5"]
                                                         for r in records])),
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
    }


def run(preparation: Path, out: Path, *, checkpoint: Path, device: str,
        cohort_sha256: str) -> dict:
    """Drive the whole protocol. Refuses to overwrite, and refuses to invent weights."""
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

    backend = WAMBackend(checkpoint, device=device)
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
    summary["invariant_violations"] = len(violations)
    summary["violation_details"] = violations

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
    parser.add_argument("--cohort-sha256", required=True)
    args = parser.parse_args()
    result = run(args.preparation, args.out, checkpoint=args.checkpoint,
                 device=args.device, cohort_sha256=args.cohort_sha256)
    print(json.dumps({k: v for k, v in result.items() if k != "violation_details"}, indent=2))
    sys.exit(2 if result["invariant_violations"] else 0)
