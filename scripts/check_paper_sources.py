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
    """Drop LaTeX comments without treating an escaped percent sign as one.

    The naive version split on the first ``%`` in a line, which silently deleted any
    line containing ``\\%`` -- so a sentence reading 'a 96.45\\,\\% reduction' removed
    itself from every check, and the anti-contradiction rule could not see the file.
    A ``%`` is only a comment when it is not preceded by a backslash.
    """
    out = []
    for line in text.splitlines():
        if line.lstrip().startswith("%"):
            out.append("")
            continue
        cut = len(line)
        for index, char in enumerate(line):
            if char != "%":
                continue
            # Count the run of backslashes before this %; an even count means the
            # percent is unescaped (LaTeX: \\% is a literal, \\\% is a comment).
            backslashes = 0
            position = index - 1
            while position >= 0 and line[position] == "\\":
                backslashes += 1
                position -= 1
            if backslashes % 2 == 0:
                cut = index
                break
        out.append(line[:cut])
    return "\n".join(out)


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
    """The numbered modules must carry no author identity: they go out double-blind.

    A dataset's attribution is not author identity. Naming the institutions that
    contributed to ISIC is a licence obligation (CC BY-NC 4.0), so institution names
    inside the data-availability subsection are permitted and the rest of the module
    is still checked.
    """
    problems = []
    sources = sorted(PAPER.glob("[0-9][0-9]_*.tex")) + [PAPER / "supplement.tex"]
    for path in sources:
        if not path.exists():
            continue
        text = strip_comments(read(path))
        # Attribution is licensed content, not an identity leak: scrub the data
        # section before scanning, so our own affiliation still cannot hide there.
        text = re.sub(r"\\subsection\{Data availability and licensing\}.*?(?=\\subsection|\Z)",
                      " ", text, flags=re.S)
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


MEASURED_ROW = re.compile(r"\\cfg\{([a-z0-9]+)\}\s*&.*?&\s*(yes|no \(wire-format only\))\s*\\\\")
# Sentences that deny an outcome exist for a configuration, in the forms this
# manuscript has actually used. Deliberately narrow: a bare mention of "wire-format"
# in a paragraph that also lists measured names is normal prose, not a contradiction.
DENIAL = re.compile(
    r"(?:no|not|without|never)[^.;]{0,80}?"
    r"(?:validation outcome|runner executes|behavioural outcome|measured)",
    re.I)


def check_measured_claims_agree_with_tables() -> list[str]:
    r"""No prose may deny an outcome for a configuration its table row calls measured.

    This is the check earlier revisions of this paper needed and did not have:
    ``check_numbers`` verifies that a quoted number is *present* in the prose, so it
    passed happily while six sentences asserted that ``full16`` and ``full32`` had no
    validation outcomes. Here the table is the source of truth and the direction is
    reversed. Both rules are deliberately narrow, because the correct prose has to
    mention the unexecuted budgets in the same paragraph as the measured ones:

    * a denial counts only if its <em>subject</em> is a measured name, i.e. the name
      appears in the denial clause itself, not merely elsewhere in the paragraph;
    * the converse rule fires only when an unexecuted name appears in a clause that
      asserts it was executed, not when the clause says it was not.

    configs = set(re.findall(r"\\cfg\{([a-z0-9]+)\}", prose))
    """
    problems = []
    table = PAPER / "tables" / "bytes.tex"
    if not table.is_file():
        return ["missing paper/tables/bytes.tex; cannot check measured/denial agreement"]
    measured, unmeasured = set(), set()
    for name, status in MEASURED_ROW.findall(read(table)):
        (measured if status == "yes" else unmeasured).add(name)
    if not measured:
        return ["tables/bytes.tex declares no measured configuration; refusing to pass"]

    for path in sorted(PAPER.glob("[0-9][0-9]_*.tex")):
        text = strip_comments(read(path))
        for paragraph in re.split(r"\n\s*\n", text):
            for clause in re.split(r"(?<=[.;:])\s+", paragraph):
                if not DENIAL.search(clause):
                    continue
                for name in sorted(measured):
                    if re.search(rf"\\cfg\{{{re.escape(name)}\}}", clause):
                        problems.append(
                            f"{path.name}: clause denies an outcome for \\cfg{{{name}}}, "
                            "but tables/bytes.tex marks it measured: "
                            + clause.strip()[:110])
                for name in sorted(unmeasured):
                    if not re.search(rf"\\cfg\{{{re.escape(name)}\}}", clause):
                        continue
                    # "bounded64 ... and no runner executes them" is correct prose; it is
                    # only wrong if the clause claims they *were* executed.
                    if re.search(r"\b(?:has|have|carry|carries|are|were|is)\b[^.;]{0,30}"
                                 r"\b(?:outcomes?|executed|measured)\b", clause, re.I) and \
                            not re.search(r"\b(?:no|not|without|never|cannot)\b", clause, re.I):
                        problems.append(
                            f"{path.name}: clause gives an outcome to \\cfg{{{name}}}, "
                            "which tables/bytes.tex marks wire-format only: "
                            + clause.strip()[:110])
    return problems


# Units siunitx ships with. \byte is deliberately absent from this list: siunitx
# has no byte, so it must be declared in the preamble like we do.
SIUNITX_BUILTIN_UNITS = {
    "second", "metre", "meter", "gram", "ampere", "kelvin", "mole", "candela",
    "hertz", "newton", "pascal", "joule", "watt", "volt", "litre", "liter",
    "percent", "per", "of", "square", "cubic", "squared", "cubed",
}


def check_generated_tex_is_escapable() -> list[str]:
    r"""Reject characters that are fatal in LaTeX text mode.

    The generated tables interpolate machine strings (platform names, versions). A
    bare underscore in text mode is a math subscript, so `x86_64` produced
    "Missing $ inserted" and killed all three venue builds -- and nothing here noticed,
    because no TeX engine existed to try it. This is the cheap static version of that
    failure: an unescaped _ % & or # outside math mode is a build error somewhere.
    """
    problems = []
    for path in sorted(PAPER.glob("tables/*.tex")):
        for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            if line.lstrip().startswith("%"):
                continue
            # Strip inline and display math: those characters are legal inside it.
            stripped = re.sub(r"\$[^$]*\$", "", line)
            stripped = re.sub(r"\$\$.*?\$\$", "", stripped)
            for char, name in (("_", "underscore"), ("&", "ampersand"),
                               ("#", "hash"), ("%", "percent")):
                for match in re.finditer(re.escape(char), stripped):
                    position = match.start()
                    # TeX escapes look like \_ \& \# \% ; a column separator in a
                    # tabular is a legal bare &, so allow it inside tabular rows.
                    if position and stripped[position - 1] == "\\":
                        continue
                    if char == "&":
                        continue
                    snippet = stripped[max(0, position - 25):position + 25]
                    problems.append(
                        f"{path.name}:{number} unescaped {name} in text mode "
                        f"(\"...{snippet}...\"); the PDF will not compile")
    return problems


def check_unit_macros_defined() -> list[str]:
    """Every \\SI{..}{\\unit} must be either siunitx-builtin or \\DeclareSIUnit'd.

    This exists because the manuscript used \\SI{..}{\\byte} 30 times while no
    preamble declared \\byte, so the paper could not compile in any engine -- and
    nothing in this repository noticed, because nothing here has a TeX engine. The
    paper-compile CI job eventually failed on all three venues, which is a slow and
    indirect way to learn about a missing one-line declaration.
    """
    declared = set()
    for source in [PAPER / "main.tex", *PAPER.glob("tables/*.tex")]:
        if source.is_file():
            text = source.read_text(encoding="utf-8")
            declared.update(re.findall(r"\\DeclareSIUnit\s*\\([A-Za-z]+)", text))
    used = set()
    for source in [*PAPER.glob("*.tex"), *PAPER.glob("tables/*.tex")]:
        text = strip_comments(source.read_text(encoding="utf-8"))
        used.update(re.findall(r"\\SI\{[^}]*\}\{\\([A-Za-z]+)\}", text))
        used.update(re.findall(r"\\unit\{\\([A-Za-z]+)\}", text))
    problems = []
    for unit in sorted(used):
        if unit in SIUNITX_BUILTIN_UNITS or unit in declared:
            continue
        problems.append(
            f"\\{unit} is used as a siunitx unit but is neither builtin nor declared "
            f"with \\DeclareSIUnit; the PDF will not compile")
    return problems

# ---------------------------------------------------------------------------
# The M3 tables are generated from a committed artifact, so the check is that the
# file on disk is byte-identical to what the generator produces from that artifact
# right now. This exists because the first draft of the Section~\ref{sec:classifier}
# tables was typed by hand and carried a margin from the wrong architecture: the
# prose checker only proves a number appears *somewhere*, so it passed.
#
# Byte equality, rather than "every number is a value in the artifact", is deliberate.
# A membership test was tried first and accepted a substituted value, because a
# two-decimal rendering of one field collided with a percentage rendering of another.
# Regenerating cannot collide with itself.
# ---------------------------------------------------------------------------

CLASSIFIER_ARTIFACT = ROOT / "deliverables/verification-evidence/classifier-mechanism-v1.json"
CLASSIFIER_TABLES = ("classifier.tex",)


def check_classifier_tables_reproduce_from_the_artifact() -> list[str]:
    on_disk = [PAPER / "tables" / name for name in CLASSIFIER_TABLES]
    present = [path for path in on_disk if path.is_file()]
    if not present:
        return []
    if not CLASSIFIER_ARTIFACT.is_file():
        return [f"{[p.name for p in present]} exist but the M3 artifact is missing"]
    payload = json.loads(read(CLASSIFIER_ARTIFACT))
    if payload.get("schema") != "classifier-mechanism-v1":
        return [f"unexpected M3 artifact schema: {payload.get('schema')!r}"]
    sys.path.insert(0, str(ROOT / "scripts"))
    try:
        from build_classifier_table import classifier_table
    except Exception as error:  # pragma: no cover - import failure is a real defect
        return [f"cannot import the classifier table generator: {error}"]
    expected = {"classifier.tex": classifier_table(payload)}
    problems = []
    for path in present:
        if read(path) != expected[path.name]:
            problems.append(
                f"{path.name} differs from a fresh generation; run "
                "scripts/build_classifier_table.py instead of editing the table")
    return problems


def main() -> int:
    checks = {
        "modules": check_modules(),
        "language": check_language(),
        "numbers": check_numbers(),
        "measured_agreement": check_measured_claims_agree_with_tables(),
        "epistemics": check_epistemic_statements(),
        "unit_macros": check_unit_macros_defined(),
        "tex_escapes": check_generated_tex_is_escapable(),
        "classifier_tables": check_classifier_tables_reproduce_from_the_artifact(),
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
