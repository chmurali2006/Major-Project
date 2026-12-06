#!/usr/bin/env python3
"""Structural and claim-hygiene checks for ``paper/`` without a TeX engine.

This is the CI stand-in for compiling: it verifies that the module set is complete,
that every ``\\input``/``\\includegraphics``/``\\cite`` resolves, that labels and
references pair up, and that none of the banned manuscript phrases appear. It also
cross-checks the numbers quoted in the abstract and results against the committed
artifacts, so an edited table cannot silently contradict the prose.

Exit 0 = all checks pass.
"""
from __future__ import annotations

import csv
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PAPER = ROOT / "paper"
MODULES = ["00_abstract", "01_introduction", "02_related_work", "03_methods",
           "04_results", "05_limitations", "06_conclusion", "supplement"]

BANNED_PHRASES = [
    "receipt-audited", "receipt audited", "the user reports", "state of the art",
    "SOTA", "pixel-exact", "pixel exact", "clinical safety", "clinically safe",
    "imperceptible", "novel code", "ISBI", "guaranteed", "proves zero overlap",
    "100% exact", "superior to all",
]
# "novel" is legitimate only in the negated form used in the introduction.
ALLOWED_CONTEXT = {
    "novel": ("not offered as", "not a new", "is not claimed", "rather than an"),
    "pixel-exact": ("is not a", "not a ", "never a"),
    "pixel exact": ("is not a", "not a ", "never a"),
}

CITE = re.compile(r"\\cite\{([^}]*)\}")
INPUT = re.compile(r"\\input\{([^}]*)\}")
IMAGE = re.compile(r"\\includegraphics(?:\[[^\]]*\])?\{([^}]*)\}")
LABEL = re.compile(r"\\label\{([^}]*)\}")
REF = re.compile(r"\\ref\{([^}]*)\}")


def read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def strip_comments(text: str) -> str:
    return "\n".join(line.split("%", 1)[0] if not line.lstrip().startswith("%") else ""
                     for line in text.splitlines())


def check_modules() -> list[str]:
    problems = []
    for name in MODULES:
        if not (PAPER / f"{name}.tex").is_file():
            problems.append(f"missing module paper/{name}.tex")
    main = read(PAPER / "main.tex")
    for name in MODULES:
        if name not in main:
            problems.append(f"main.tex does not \\input {name}")
    return problems


def check_references() -> tuple[list[str], dict[str, set[str]]]:
    problems = []
    labels: set[str] = set()
    refs: set[str] = set()
    citations: set[str] = set()
    inputs: set[str] = set()
    images: set[str] = set()
    for path in sorted(PAPER.glob("*.tex")) + sorted(PAPER.glob("tables/*.tex")):
        text = strip_comments(read(path))
        labels |= set(LABEL.findall(text))
        refs |= set(REF.findall(text))
        for group in CITE.findall(text):
            citations |= {item.strip() for item in group.split(",") if item.strip()}
        for target in INPUT.findall(text):
            inputs.add(target)
        for target in IMAGE.findall(text):
            images.add(target)
    for target in inputs:
        if not (PAPER / (target if target.endswith(".tex") else target + ".tex")).is_file():
            problems.append(f"unresolved \\input: {target}")
    for target in images:
        if not (PAPER / target).is_file():
            problems.append(f"unresolved \\includegraphics: {target} (run scripts/build_paper_figures.py)")
    missing_labels = sorted(ref for ref in refs if ref not in labels)
    for ref in missing_labels:
        problems.append(f"\\ref without \\label: {ref}")
    bib = read(PAPER / "references.bib")
    keys = set(re.findall(r"@\w+\{([^,]+),", bib))
    for key in sorted(citations - keys):
        problems.append(f"\\cite without bib entry: {key}")
    for key in sorted(keys - citations):
        problems.append(f"bib entry never cited: {key}")
    return problems, {"labels": labels, "citations": citations}


def check_language() -> list[str]:
    problems = []
    for path in sorted(PAPER.glob("*.tex")):
        lowered = read(path).lower()
        for phrase in BANNED_PHRASES:
            start = 0
            while True:
                index = lowered.find(phrase.lower(), start)
                if index < 0:
                    break
                start = index + 1
                window = lowered[max(0, index - 120):index + 160]
                allowed = ALLOWED_CONTEXT.get(phrase.lower(), ())
                if allowed and any(token in window for token in allowed):
                    continue
                problems.append(f"{path.name}: banned phrase '{phrase}' near ...{window.strip()[:90]}...")
    # The title itself must not carry auditor phrasing or a venue name.
    title = " ".join(re.findall(r"\\title\{(.+?)\}", read(PAPER / "main.tex"), re.S)).lower()
    for phrase in ("receipt", "audited", "isbi", "user reports"):
        if phrase in title:
            problems.append(f"main.tex title contains '{phrase}'")
    return problems


def check_numbers() -> list[str]:
    """Prose numbers must agree with the artifacts that generated the tables."""
    problems = []
    with (ROOT / "deliverables/track_a_serialized_costs.csv").open(newline="", encoding="utf-8") as handle:
        costs = {row["method_or_configuration"]: row for row in csv.DictReader(handle)}
    with (ROOT / "deliverables/track_a_returned_validation_summary.csv").open(
            newline="", encoding="utf-8") as handle:
        returned = {(row["case"], row["method"]): row for row in csv.DictReader(handle)}
    benchmark = json.loads((ROOT / "deliverables/verification-evidence/"
                            "bounded-acceleration-benchmark-v2.json").read_text(encoding="utf-8"))
    summary = {(row["t"], row["count"]): row for row in benchmark["summary"]}
    abstract = read(PAPER / "00_abstract.tex")
    results = read(PAPER / "04_results.tex")
    prose = abstract + results

    expected_bytes = {
        "full4": int(costs["full4"]["sidecar_bytes_512_rgb"]),
        "full8": int(costs["full8"]["sidecar_bytes_512_rgb"]),
        "full16": int(costs["full16"]["sidecar_bytes_512_rgb"]),
        "full32": int(costs["full32"]["sidecar_bytes_512_rgb"]),
        "bounded289": int(costs["bounded289"]["sidecar_bytes_512_rgb"]),
    }
    for name, value in expected_bytes.items():
        if f"\\SI{{{value}}}{{\\byte}}" not in prose:
            problems.append(f"prose does not quote the {name} size \\SI{{{value}}}{{\\byte}}")
    saving = float(costs["bounded289"]["percent_saving_vs_full4"])
    if f"{saving:.2f}\\,\\%" not in prose:
        problems.append(f"prose does not quote the bounded289 saving {saving:.2f}\\,\\%")
    for (case, method), row in returned.items():
        if row["mean_pixel_iou_available_only"] in ("", None):
            continue
        value = float(row["mean_pixel_iou_available_only"])
        # Every configuration that has an aligned IoU must appear in the prose. This
        # started as an explicit three-configuration list, which silently let the
        # paper under-claim once full16/full32 were measured: the checker went on
        # passing while the results section still said they had no outcomes.
        if case in {"copy32", "local_blur32_surrogate"}:
            if f"{value:.4f}" not in prose:
                problems.append(f"prose omits IoU {value:.4f} for {case}/{method}")
    for t, count in ((289, 289), (289, 64), (289, 0)):
        row = summary[(t, count)]
        for field in ("reference_median_seconds", "accelerated_median_seconds"):
            value = row[field]
            if f"{value:.2f}" not in prose and f"{value:.3f}" not in prose:
                problems.append(f"prose omits {field} {value:.3f} at t={t}, k={count}")
    parity = benchmark["parity"]
    if parity["signing_mismatches"] or parity["verdict_mismatches"] or parity["map_mismatches"]:
        problems.append("benchmark parity is non-zero; the prose claims 0-bit parity")
    if f"0/{parity['signing_records']}" not in prose:
        problems.append("prose does not state the signing parity record")
    if f"0/{parity['verification_records']}" not in prose:
        problems.append("prose does not state the verification parity record")
    global_maps = sum(int(returned[(case, "bounded289")]["fine_maps"])
                      for case in ("jpeg70", "jpeg85", "jpeg95", "resize90_restore",
                                   "contrast90", "contrast110", "gaussian05"))
    if global_maps != 0:
        problems.append("bounded289 no longer abstains on every global condition")
    if "3{,}500" not in prose:
        problems.append("prose does not state the 3,500-record abstention count")
    return problems


ANONYMITY_PATTERNS = [
    (r"github\.com", "repository URL"),
    (r"https?://(?!dicom\.nema\.org|doi\.org)", "outbound URL"),
    (r"@[a-z0-9.-]+\.[a-z]{2,}", "e-mail or @handle"),
    (r"\\section\*?\{Acknowledge?ments?\}", "acknowledgement section"),
    (r"\\section\*?\{Funding\}", "funding section"),
    (r"\b(University|Institute|College|Laborator(?:y|ies)|Department of)\b", "institution name"),
]


def check_anonymity() -> list[str]:
    """The numbered modules must carry no identity: they go out double-blind."""
    problems = []
    sources = sorted(PAPER.glob("[0-9][0-9]_*.tex")) + [PAPER / "supplement.tex"]
    for path in sources:
        if not path.exists():
            continue
        text = strip_comments(read(path))
        for pattern, label in ANONYMITY_PATTERNS:
            for match in re.finditer(pattern, text):
                context = text[max(0, match.start() - 40):match.end() + 40].replace("\n", " ")
                problems.append(f"{path.name}: {label}: ...{context.strip()}...")
    return problems


def check_bibliography_verified() -> list[str]:
    """No submission may carry a placeholder reference. Each entry needs real fields."""
    problems = []
    bib = read(PAPER / "references.bib")
    entries = re.findall(r"@(\w+)\{([^,]+),(.*?)\n\}", bib, re.S)
    if len(entries) < 12:
        problems.append(f"only {len(entries)} bibliography entries; expected >= 12")
    for kind, key, body in entries:
        lowered = body.lower()
        for placeholder in ("require verification", "requires verification", "author list requires",
                            "authors}}" , "{{authors}}"):
            if placeholder in lowered:
                problems.append(f"{key}: placeholder text '{placeholder}' left in the bibliography")
        if kind in ("inproceedings", "article", "book"):
            for field in ("author", "title", "year"):
                if f"\n  {field}" not in body and f"\n    {field}" not in body:
                    problems.append(f"{key}: missing required field '{field}'")
            if "others" in body.lower().replace("the others", ""):
                problems.append(f"{key}: 'and others' is not an author list; verify the full list")
        if kind == "inproceedings" and "booktitle" not in lowered:
            problems.append(f"{key}: inproceedings without booktitle")
        if kind == "article" and "journal" not in lowered:
            problems.append(f"{key}: article without journal")
    return problems


def check_epistemic_statements() -> list[str]:
    problems = []
    limitations = read(PAPER / "05_limitations.tex").lower()
    required = {
        "wire-format calculation": "unmeasured cells must be labelled",
        "does not prove zero image or patient overlap": "perceptual-hash screening limit",
        "not cryptographic\nattestation": "wall-clock timestamp limit",
        "does not authenticate the issuer": "public-key fingerprint limit",
        "tile-granular": "map granularity limit",
        "patient": "no patient-level inference statement",
        "holdout": "excluded holdout statement",
    }
    for phrase, reason in required.items():
        if phrase not in limitations:
            problems.append(f"limitations missing ({reason}): '{phrase}'")
    return problems


def main() -> int:
    checks = {
        "modules": check_modules(),
        "language": check_language(),
        "numbers": check_numbers(),
        "epistemics": check_epistemic_statements(),
    }
    reference_problems, _ = check_references()
    checks["references"] = reference_problems
    checks["bibliography"] = check_bibliography_verified()
    checks["anonymity"] = check_anonymity()
    failures = {name: items for name, items in checks.items() if items}
    print(json.dumps({"schema": "paper-source-check-v1",
                      "modules_checked": len(MODULES),
                      "failures": failures,
                      "status": "fail" if failures else "pass"}, indent=2))
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
