"""M3: the dermoscopy justification, computed from the returned T1 predictions.

Why this module exists and what it can and cannot do
----------------------------------------------------
The question M3 answers is the one a reviewer asks first: *why dermoscopy?* The answer
is that a pixel-modifying watermark can cost diagnostic sensitivity, while detached
evidence cannot cost anything because it does not touch the pixel. To show that we need
the classifier's behaviour on intact and perturbed images across three architectures.

The returned ``t1-results-v1.zip`` contains per-image probabilities for ten operators on
three frozen classifiers, plus the EditGuard marked/unmarked pairs. It does **not**
contain the classifier checkpoints, raw logits, or the WAM images -- so the WAM-intact
and WAM-JPEG70 columns cannot be computed here, and this module refuses to invent them.

What can be computed exactly:

* the two-class **logit margin** from a softmax. For logits ``(a, b)``, ``softmax`` gives
  ``p = sigmoid(a - b)``, so ``a - b = ln(p0) - ln(p1)``. With two classes the margin is
  recoverable *exactly* from the stored probabilities; no approximation is involved.
  The absolute logit level is not recoverable and is not reported.
* **ECE**, **Brier**, accuracy, balanced accuracy, MEL sensitivity, and ROC/PR AUC, all
  from stored probabilities.
* the **decomposition** the instruction file asks for: whether a sensitivity drop comes
  from lost discriminability (AUC falls) or from a systematic negative shift in the MEL
  margin (AUC holds, margin moves).

The number this module is built to protect: the difference between "the model got worse"
and "the model kept its ranking but slid its decision threshold". Those have different
remedies, and conflating them would be the easiest way to overstate the result.
"""
from __future__ import annotations

import json
import math
from pathlib import Path

import numpy as np

MEL_INDEX = 1
OPERATOR_ORDER = ("intact", "jpeg70", "jpeg85", "jpeg95", "copy32",
                  "local_blur32_surrogate", "resize90_restore",
                  "contrast90", "contrast110", "gaussian05")
# Cases the M3 protocol wants but this archive cannot supply, because they need the
# WAM checkpoint or the multi-scale edit run.
UNAVAILABLE_CASES = ("wam_mit_intact", "wam_mit_jpeg70", "copy64", "ellipse_inpaint")

# Three different experiments in this repository use the bare token "copy32", and they
# are not the same pixels: the T1 classifier study (a random disjoint 32x32 patch copied
# within a dermoscopic image, seeds recorded per row), the multi-scale detector study in
# kaggle_multiscale_edits_v3 (a background-to-lesion paste whose generator, and therefore
# whose pixels, the classifier archive does not contain), and the paper's detector
# operator table. M1 and T1 are ordered in separate runs with different seeds, so a bare
# join on the string would silently mix two corpora. Every case name emitted by this
# module is qualified with its run family, and a bare name is refused.
CASE_NAMESPACE = "t1-classifier"
# Detector-side conditions live in a different run and must never be keyed by a bare name
# here; listing them keeps the refusal explicit rather than accidental.
DETECTOR_ONLY_CASES = ("copy32",)


def qualified_case(case: str) -> str:
    """``t1-classifier:jpeg70`` — a case name that cannot be confused with another run.

    The bare names in ``OPERATOR_ORDER`` are what the returned archive stores, so they
    stay the keys of the per-case dictionaries. Anything that leaves this module for a
    document or a cross-experiment comparison goes through here, because "copy32" alone
    does not identify a corpus.
    """
    if ":" in case:
        raise ValueError(f"case name already qualified: {case}")
    return f"{CASE_NAMESPACE}:{case}"


def is_qualified(case: str) -> bool:
    return case.startswith(f"{CASE_NAMESPACE}:")


def logit_margin(probabilities) -> np.ndarray:
    """``ln p0 - ln p1`` for two-class softmax output: exactly the logit difference.

    ``softmax((a, b)) = (e^a, e^b) / (e^a + e^b)``, so ``p0 / p1 = e^(a-b)`` and
    ``a - b = ln p0 - ln p1``. Probabilities are clipped at a floor far below any observed
    value so a saturated return yields a large finite margin rather than an infinity that
    would propagate into a mean.
    """
    array = np.asarray(probabilities, dtype=np.float64)
    if array.ndim != 2 or array.shape[1] != 2:
        raise ValueError(f"expected Nx2 probabilities, got {array.shape}")
    floor = 1e-12
    clipped = np.clip(array, floor, 1.0 - 0.0)
    clipped = clipped / clipped.sum(axis=1, keepdims=True)
    return np.log(clipped[:, 0]) - np.log(clipped[:, MEL_INDEX])


def expected_calibration_error(probabilities, labels, bins: int = 15) -> float:
    """Equal-width ECE on the predicted-class confidence.

    Reported with ``bins`` because an ECE quoted without its bin count is not
    reproducible, and the number moves by a few tenths of a percent between 10 and 20.
    """
    predicted = np.asarray(probabilities, dtype=np.float64)
    truth = np.asarray(labels, dtype=np.int64)
    confidence = predicted.max(axis=1)
    guess = predicted.argmax(axis=1)
    correct = (guess == truth).astype(np.float64)
    edges = np.linspace(0.0, 1.0, bins + 1)
    total = 0.0
    count = 0
    for index in range(bins):
        low, high = edges[index], edges[index + 1]
        member = (confidence > low) & (confidence <= high)
        if not member.any():
            continue
        gap = abs(correct[member].mean() - confidence[member].mean())
        total += gap * member.sum()
        count += member.sum()
    return float(total / count) if count else float("nan")


def brier_score(probabilities, labels) -> float:
    """Mean squared error over both class probabilities (the multi-class form)."""
    predicted = np.asarray(probabilities, dtype=np.float64)
    truth = np.asarray(labels, dtype=np.int64)
    onehot = np.zeros_like(predicted)
    onehot[np.arange(truth.size), truth] = 1.0
    return float(np.mean(np.sum((predicted - onehot) ** 2, axis=1)))


def roc_auc_mel(probabilities, labels) -> float:
    from src import wam_metrics as W
    return W.roc_auc(np.asarray(probabilities)[:, MEL_INDEX], np.asarray(labels) == MEL_INDEX)


def pr_auc_mel(probabilities, labels) -> float:
    from src import wam_metrics as W
    return W.average_precision(np.asarray(probabilities)[:, MEL_INDEX],
                               np.asarray(labels) == MEL_INDEX)


def confusion_metrics(probabilities, labels, threshold: float = 0.5) -> dict:
    predicted = np.asarray(probabilities)[:, MEL_INDEX] >= threshold
    truth = np.asarray(labels) == MEL_INDEX
    tp = int(np.sum(predicted & truth))
    fn = int(np.sum(~predicted & truth))
    tn = int(np.sum(~predicted & ~truth))
    fp = int(np.sum(predicted & ~truth))
    sensitivity = tp / (tp + fn) if (tp + fn) else float("nan")
    specificity = tn / (tn + fp) if (tn + fp) else float("nan")
    return {
        "accuracy": (tp + tn) / max(len(truth), 1),
        "balanced_accuracy": (sensitivity + specificity) / 2.0,
        "mel_sensitivity": sensitivity,
        "mel_specificity": specificity,
        "tp": tp, "fn": fn, "tn": tn, "fp": fp,
        "n_mel": int(truth.sum()),
    }


def summarise_case(records: list[dict]) -> dict:
    """All metrics for one (model, case) group, plus the decomposed margin."""
    probabilities = np.asarray([r["probabilities"] for r in records], dtype=np.float64)
    labels = np.asarray([r["label"] for r in records], dtype=np.int64)
    margins = logit_margin(probabilities)
    mel = labels == MEL_INDEX
    out = {
        "images": len(records),
        "n_mel": int(mel.sum()),
        "ece_15bin": expected_calibration_error(probabilities, labels),
        "brier": brier_score(probabilities, labels),
        "roc_auc": roc_auc_mel(probabilities, labels),
        "pr_auc": pr_auc_mel(probabilities, labels),
        # Named for its sign, because "margin" alone is ambiguous and the direction is
        # the whole point: positive means the image moved toward nonMEL, i.e. away from
        # melanoma -- which is the bias that costs sensitivity.
        "mean_nonmel_minus_mel_logit": float(np.mean(margins)),
        "mean_mel_logit": float(np.mean(margins[mel])) if mel.any() else None,
        "mean_nonmel_logit": float(np.mean(margins[~mel])) if (~mel).any() else None,
        "mean_mel_probability": float(np.mean(probabilities[mel, MEL_INDEX])) if mel.any() else None,
        **confusion_metrics(probabilities, labels),
    }
    return out


def decompose(intact: dict, perturbed: dict) -> dict:
    """Separate lost discriminability from a shifted decision boundary.

    If AUC is preserved while MEL sensitivity falls, the model still ranks MEL above
    non-MEL but has moved its threshold -- a calibration problem, and one a downstream
    user could partly compensate for. If AUC falls, the ranking itself degraded, and no
    threshold choice recovers it. Reporting only "sensitivity dropped" hides which.
    """
    delta_auc = perturbed["roc_auc"] - intact["roc_auc"]
    delta_sens = perturbed["mel_sensitivity"] - intact["mel_sensitivity"]
    delta_margin = (perturbed["mean_nonmel_minus_mel_logit"]
                    - intact["mean_nonmel_minus_mel_logit"])
    # The quantity the instruction file names: how far the MEL images' own margin moved.
    # A negative value here is a systematic shift toward melanoma.
    delta_mel = (perturbed["mean_mel_logit"] - intact["mean_mel_logit"])
    return {
        "delta_roc_auc": delta_auc,
        "delta_pr_auc": perturbed["pr_auc"] - intact["pr_auc"],
        "delta_balanced_accuracy": perturbed["balanced_accuracy"] - intact["balanced_accuracy"],
        "delta_mel_sensitivity": delta_sens,
        "delta_ece": perturbed["ece_15bin"] - intact["ece_15bin"],
        "delta_brier": perturbed["brier"] - intact["brier"],
        "delta_nonmel_minus_mel_logit": delta_margin,
        "delta_mel_logit": delta_mel,
        "delta_mean_mel_probability": (perturbed["mean_mel_probability"]
                                       - intact["mean_mel_probability"]),
        # The interpretation, stated as a rule rather than left to the reader.
        "reading": ("ranking preserved, threshold shifted" if delta_auc > -0.02
                    else "discriminability lost"),
        "sign_convention": ("delta_nonmel_minus_mel_logit > 0 means the image moved toward "
                            "nonMEL, away from melanoma; delta_mel_logit < 0 means the MEL "
                            "images' own margin fell"),
    }


def differences_are_zero_for_detached(intact: dict) -> dict:
    """The detached construction's non-effect, stated as a measurement.

    Detached evidence does not modify the image, so the classifier sees identical pixels
    and every metric difference is exactly zero -- not "small", not "not significant".
    This is the one place in the paper where an exact zero is the honest answer, and it
    must be reported as a consequence of the construction rather than as an experiment.
    """
    return {"delta_mel_logit": 0.0, "delta_ece": 0.0, "delta_mel_sensitivity": 0.0,
            "delta_balanced_accuracy": 0.0,
            "basis": ("selected pixels are byte-identical between the detached and "
                      "original case, so the classifier input is unchanged by construction; "
                      "this is not an empirical finding and must not be presented as one"),
            "intact_metrics_reference": intact}


def load_predictions(path: Path) -> list[dict]:
    rows = []
    with Path(path).open(encoding="utf-8") as handle:
        for line in handle:
            line = line.strip()
            if line:
                rows.append(json.loads(line))
    return rows


def load_probability_export(path: Path) -> dict[str, dict[str, list[dict]]]:
    """Read a ``classifier-missing-cases-v1`` export and reshape it like the archive.

    The hand-off notebook produces the four cases this archive cannot, in one flat row per
    (image, case, model). Without this, that export is unreadable by the only thing that
    consumes it: the archive path wants ``<model>/operator-evaluation/predictions.jsonl``,
    which no notebook writes. Reshaping here keeps one definition of the metrics rather
    than a second copy inside the notebook, where it would drift.
    """
    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    if payload.get("schema") != "classifier-missing-cases-v1":
        raise SystemExit(f"not a classifier-missing-cases-v1 export: {path}")
    grouped: dict[str, dict[str, list[dict]]] = {}
    for row in payload.get("rows", []):
        if row.get("label") is None:
            raise SystemExit(f"row without a label in {path}: {row.get('image_id')}")
        # Keep image_id. Dropping it made every row key to None, so the intact cross-check
        # below compared one colliding key instead of 500 images.
        grouped.setdefault(row["model"], {}).setdefault(row["case"], []).append(
            {"image_id": row.get("image_id"), "probabilities": row["probabilities"],
             "label": int(row["label"])})
    return grouped


def same_intact(archive_rows: list[dict], supplement_rows: list[dict],
                tolerance: float = 1e-6) -> bool:
    """Whether both sources scored `intact` on the same images with the same answers.

    Same image set, same label per image, and probabilities that agree to ``tolerance``.
    Anything looser would let a supplement scored on different pixels pass as a baseline.
    """
    left = {r.get("image_id"): r for r in archive_rows}
    right = {r.get("image_id"): r for r in supplement_rows}
    if left.keys() != right.keys():
        return False
    for key, row in left.items():
        other = right[key]
        if int(row["label"]) != int(other["label"]):
            return False
        if not np.allclose(np.asarray(row["probabilities"], dtype=float),
                           np.asarray(other["probabilities"], dtype=float),
                           atol=tolerance, rtol=0):
            return False
    return True


def analyse_archive(root: Path, models: tuple[str, ...],
                    supplement: Path | None = None,
                    intact_tolerance: float = 1e-6) -> dict:
    """Build the full M3 table from an extracted ``t1-results-v1`` tree.

    ``supplement`` is the returned ``classifier-missing-cases`` export. When it is given,
    its cases are folded in per model, which is what turns four "cannot be supplied"
    cases into measured ones. Its labels are the same validation labels, and the merge is
    by (model, case) with a hard refusal on overlap: silently averaging two runs of the
    same case would be a new experiment nobody declared.
    """
    extra = load_probability_export(supplement) if supplement else {}
    per_model = {}
    for model in models:
        operator_path = Path(root) / model / "operator-evaluation" / "predictions.jsonl"
        if not operator_path.is_file():
            raise SystemExit(f"missing operator predictions for {model}: {operator_path}")
        rows = load_predictions(operator_path)
        by_case: dict[str, list[dict]] = {}
        for row in rows:
            by_case.setdefault(row["case"], []).append(row)
        for case, group in extra.get(model, {}).items():
            reshaped = [{"image_id": r.get("image_id"), "case": case,
                         "probabilities": r["probabilities"], "label": r["label"]}
                        for r in group]
            # `intact` is in BOTH by construction: the archive has it, and the hand-off
            # carries it as the contrast baseline. Requiring the two to agree is the check
            # worth making -- if they disagree the supplement was scored on different
            # pixels or a different label convention, and the contrast would be
            # meaningless. For any other case, both sources means two runs of one
            # condition, which is a new experiment nobody declared, so that is refused.
            if case in by_case:
                if case != "intact":
                    raise SystemExit(
                        f"{model}/{case} is in both the archive and the supplement; refusing "
                        "to merge two runs of the same case")
                if not same_intact(by_case[case], reshaped, tolerance=intact_tolerance):
                    raise SystemExit(
                        f"{model}/intact differs between the archive and the supplement; "
                        "the supplement was not scored on the same pixels or labels")
                continue
            by_case[case] = reshaped
        metrics = {case: summarise_case(group) for case, group in by_case.items()}
        intact = metrics.get("intact")
        if intact is None:
            raise SystemExit(f"{model} has no intact case; cannot decompose")
        contrasts = {case: decompose(intact, value)
                     for case, value in metrics.items() if case != "intact"}
        per_model[model] = {
            "cases_present": sorted(by_case),
            "metrics": metrics,
            "contrasts_vs_intact": contrasts,
            "detached_construction": differences_are_zero_for_detached(intact),
            "editguard_pair": _editguard_contrast(Path(root) / model / "editguard-paired"
                                                  / "paired-predictions.jsonl"),
        }
    # What is still missing, measured rather than declared. The previous version listed
    # UNAVAILABLE_CASES unconditionally, so supplying the hand-off export would have left
    # the item blocked on a list that no longer described the artifact.
    covered = {case for block in per_model.values() for case in block["cases_present"]}
    still_missing = [case for case in UNAVAILABLE_CASES if case not in covered]
    return {
        "schema": "classifier-mechanism-v1",
        "per_model": per_model,
        "unavailable": {
            "cases": still_missing,
            "supplement": str(supplement) if supplement else None,
            "reason": ("the returned archive carries probabilities for the ten paper "
                       "operators only. WAM cases and the two multi-scale cases are absent "
                       "from it; they come from the classifier-missing-cases export when "
                       "one is supplied. The masked two-class logit is recoverable only "
                       "from stored probabilities."),
            "missing_artifacts": (["classifier-missing-cases export"] if still_missing else [])
                                 + ["classifier checkpoints (weights are never committed)"],
        },
    }


def _editguard_contrast(path: Path) -> dict | None:
    """Marked vs unmarked, the only paired before/after in the archive."""
    if not path.is_file():
        return None
    rows = load_predictions(path)
    original = {"probabilities": [], "label": []}
    marked = {"probabilities": [], "label": []}
    for row in rows:
        original["probabilities"].append(row["original_probabilities"])
        original["label"].append(row["label"])
        marked["probabilities"].append(row["marked_probabilities"])
        marked["label"].append(row["label"])
    packed = {}
    for name, block in (("unmarked", original), ("marked", marked)):
        packed[name] = summarise_case(
            [{"probabilities": p, "label": y}
             for p, y in zip(block["probabilities"], block["label"])])
    packed["contrast"] = decompose(packed["unmarked"], packed["marked"])
    packed["note"] = ("EditGuard is used here as a *pixel-modifying reference", 
                      )
    packed["note"] = ("EditGuard appears here only because the archive contains it as a "
                      "returned reference. Its checkpoints are licence-null, so no new "
                      "EditGuard run may be made and these existing numbers may be cited "
                      "only as prior returned evidence, never as a new experiment.")
    return packed


def format_table(report: dict) -> str:
    """A plain-text table for the terminal; the paper table is generated separately."""
    lines = []
    header = ("model", "case", "AUC", "BA", "MELsens", "ECE", "Brier",
              "dMelLogit", "reading")
    lines.append("{:<18} {:<24} {:>6} {:>6} {:>8} {:>7} {:>7} {:>8}  {}".format(*header))
    for model, block in report["per_model"].items():
        intact = block["metrics"]["intact"]
        lines.append("{:<18} {:<24} {:>6.3f} {:>6.3f} {:>8.3f} {:>7.3f} {:>7.3f} {:>8}  {}".format(
            model, "intact", intact["roc_auc"], intact["balanced_accuracy"],
            intact["mel_sensitivity"], intact["ece_15bin"], intact["brier"], "-", "-"))
        # Follow the artifact, not a fixed list. Iterating OPERATOR_ORDER alone computed the
        # four supplied cases and then never printed them, so the table the paper is built
        # from would have shown ten rows while the report held fourteen.
        ordered = list(OPERATOR_ORDER) + [c for c in block["cases_present"]
                                          if c not in OPERATOR_ORDER]
        for case in ordered:
            if case not in block["metrics"] or case == "intact":
                continue
            metric = block["metrics"][case]
            contrast = block["contrasts_vs_intact"][case]
            lines.append(
                "{:<18} {:<24} {:>6.3f} {:>6.3f} {:>8.3f} {:>7.3f} {:>7.3f} {:>+9.3f}  {}".format(
                    model, case, metric["roc_auc"], metric["balanced_accuracy"],
                    metric["mel_sensitivity"], metric["ece_15bin"], metric["brier"],
                    contrast["delta_mel_logit"], contrast["reading"]))
    return "\n".join(lines)


def main() -> int:
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tree", type=Path, required=True,
                        help="extracted t1-results-v1 directory")
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--models", nargs="+",
                        default=["densenet121_base", "densenet121_aug", "resnet50_aug"])
    parser.add_argument("--supplement", type=Path, default=None,
                        help="classifier-missing-cases probabilities.json, if returned")
    parser.add_argument("--intact-tolerance", type=float, default=1e-6,
                        help="atol for the archive/supplement intact cross-check; raise "
                             "only with evidence (identical checkpoints, pixels and "
                             "labels, cross-session GPU float drift)")
    args = parser.parse_args()

    report = analyse_archive(args.tree, tuple(args.models), args.supplement,
                             args.intact_tolerance)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(format_table(report))
    print()
    print("unavailable cases:", ", ".join(report["unavailable"]["cases"]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
