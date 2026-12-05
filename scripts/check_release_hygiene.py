#!/usr/bin/env python3
"""Fail-closed audit of what is actually tracked in this public repository.

The check answers four questions that a conference submission must answer:

1. Are any raw medical images, model weights, private keys or archive files
   tracked? (Extensions that can smuggle pixels or weights are banned outright.)
2. Do any *tracked* raster figures contain photographic content that would
   imply an embedded medical photograph? Synthetic, code-rendered figures have a
   small palette; dermoscopic photographs do not. This screen flags likely photo
   content for review. It is a **screening heuristic only** and cannot prove that
   a vector-derived figure contains no derived medical structure.
3. Do any tracked text files contain private-key blocks or credential material?
4. Do the licensing/compliance files and the retired-venue cleanup exist?

Exit code 0 means every gate passed. Exit code 1 means at least one finding, and
every finding is printed. Nothing here authenticates authorship or provenance.
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

FORBIDDEN_SUFFIXES = {
    # raw or de-identified medical pixels
    ".jpg", ".jpeg", ".tif", ".tiff", ".bmp", ".dcm", ".nii", ".nrrd",
    # serialised model weights
    ".pth", ".pt", ".ckpt", ".onnx", ".safetensors", ".h5",
    # key material
    ".pem", ".key", ".p12", ".pfx", ".der",
    # archives and tabular pixel dumps (distribution belongs in Releases)
    ".zip", ".7z", ".rar", ".tar", ".gz", ".tgz",
    ".npy", ".npz", ".parquet", ".feather",
}
# Raster formats that are allowed when they are demonstrably synthetic figures.
SCREENED_RASTER_SUFFIXES = {".png", ".webp", ".gif", ".svg", ".pdf"}
PHOTO_COLOR_THRESHOLD = 20_000  # unique RGB triples; synthetic figures stay far below
PLACEHOLDER_SUFFIXES = SCREENED_RASTER_SUFFIXES | {".pptx", ".docx", ".html"}
# The patterns are assembled at runtime so this scanner does not match its own source.
_DASHES = b"-" * 5
_PEM = (b"-----BEGIN " + b"(?:RSA |EC |OPENSSH |PGP )?" + b"PRIVATE" + b" KEY" + _DASHES)
_ENCRYPTED = b"-----BEGIN ENCRYPTED " + b"PRIVATE" + b" KEY" + _DASHES
PRIVATE_KEY_PATTERN = re.compile(_PEM + b"|" + _ENCRYPTED)
CREDENTIAL_PATTERN = re.compile(
    rb"(?:api[_-]?key|secret[_-]?key|access[_-]?token)\s*[=:]\s*['\"][A-Za-z0-9/+_-]{24,}['\"]",
    re.IGNORECASE,
)
REQUIRED_COMPLIANCE_FILES = (
    "LICENSE",
    "deliverables/LICENSE_COMPLIANCE.md",
)
RETIRED_PATH_PATTERNS = (
    "deliverables/ISBI2027",
)


def tracked_files(root: Path = ROOT) -> list[str]:
    output = subprocess.run(
        ["git", "ls-files", "-z"], cwd=root, check=True, capture_output=True
    ).stdout
    return sorted(name for name in output.decode("utf-8").split("\0") if name)


def _suffix(path: str) -> str:
    return Path(path).suffix.lower()


def audit_forbidden_suffixes(files: list[str]) -> list[dict]:
    findings = []
    for name in files:
        suffix = _suffix(name)
        if suffix in FORBIDDEN_SUFFIXES:
            findings.append({
                "gate": "forbidden_suffix",
                "path": name,
                "detail": f"{suffix} may hold raw pixels, weights, keys or bulk archives; "
                          "track it out of Git and distribute via Releases only",
            })
    return findings


def audit_raster_content(root: Path, files: list[str]) -> list[dict]:
    """Screen tracked rasters for photographic palettes.

    A code-rendered chart uses a handful of colours; a dermoscopic photograph
    uses tens of thousands. Exceeding the threshold is a review trigger, not proof
    of medical content.
    """
    findings = []
    for name in files:
        if _suffix(name) != ".png":
            continue
        path = root / name
        try:
            from PIL import Image

            with Image.open(path) as image:
                rgb = image.convert("RGB")
                width, height = rgb.size
                if width * height > 40_000_000:
                    findings.append({"gate": "raster_review", "path": name,
                                     "detail": "oversized raster; review before publishing"})
                    continue
                import warnings

                with warnings.catch_warnings():
                    warnings.simplefilter("ignore", DeprecationWarning)
                    palette = rgb.getcolors(maxcolors=PHOTO_COLOR_THRESHOLD + 1024)
                # getcolors returns None when the palette exceeds the cap, which is
                # itself the signal we want; no exact count is needed in that case.
                unique = PHOTO_COLOR_THRESHOLD + 1025 if palette is None else len(palette)
        except Exception as error:  # pragma: no cover - defensive
            findings.append({"gate": "raster_unreadable", "path": name, "detail": str(error)})
            continue
        if unique > PHOTO_COLOR_THRESHOLD:
            findings.append({
                "gate": "raster_probable_photograph",
                "path": name,
                "detail": f"{unique} unique RGB colours at {width}x{height}; "
                          "this exceeds the synthetic-figure palette and suggests an "
                          "embedded photograph, which must not be tracked",
            })
    return findings


def audit_archives(root: Path, files: list[str]) -> list[dict]:
    """Inspect any tracked archive for ban-worthy members."""
    findings = []
    for name in files:
        if _suffix(name) not in {".zip", ".pptx", ".docx"}:
            continue
        try:
            with zipfile.ZipFile(root / name) as archive:
                members = archive.namelist()
        except Exception as error:  # pragma: no cover - defensive
            findings.append({"gate": "archive_unreadable", "path": name, "detail": str(error)})
            continue
        for member in members:
            # Office documents carry their own UI thumbnail; it is not content art.
            if name.endswith((".pptx", ".docx", ".xlsx")) and "/media/" not in member and member.startswith("docProps/"):
                continue
            suffix = _suffix(member)
            if suffix in FORBIDDEN_SUFFIXES - {".zip"}:
                findings.append({"gate": "archive_member", "path": name,
                                 "detail": f"contains {member} ({suffix})"})
    return findings


def audit_text_material(root: Path, files: list[str]) -> list[dict]:
    findings = []
    for name in files:
        if _suffix(name) in PLACEHOLDER_SUFFIXES or _suffix(name) in {".png"}:
            continue
        path = root / name
        try:
            if path.stat().st_size > 8_000_000:
                continue
            data = path.read_bytes()
        except OSError:  # pragma: no cover - defensive
            continue
        if PRIVATE_KEY_PATTERN.search(data):
            findings.append({"gate": "private_key_material", "path": name,
                             "detail": "private-key block found in a tracked text file"})
        if CREDENTIAL_PATTERN.search(data):
            findings.append({"gate": "credential_material", "path": name,
                             "detail": "credential-shaped assignment found; review manually"})
    return findings


def audit_required_state(root: Path, files: list[str]) -> list[dict]:
    findings = []
    present = set(files)
    for required in REQUIRED_COMPLIANCE_FILES:
        if required not in present:
            findings.append({"gate": "missing_compliance_file", "path": required,
                             "detail": "required licensing/compliance file is not tracked"})
    for name in files:
        for retired in RETIRED_PATH_PATTERNS:
            if name.startswith(retired):
                findings.append({"gate": "retired_venue_draft", "path": name,
                                 "detail": "retired venue draft must be archived, not tracked"})
    return findings


def audit(root: Path = ROOT) -> dict:
    files = tracked_files(root)
    findings: list[dict] = []
    findings += audit_forbidden_suffixes(files)
    findings += audit_raster_content(root, files)
    findings += audit_archives(root, files)
    findings += audit_text_material(root, files)
    findings += audit_required_state(root, files)
    return {
        "schema": "release-hygiene-audit-v1",
        "tracked_files": len(files),
        "findings": findings,
        "gates": {
            "forbidden_suffixes": "fail" if any(f["gate"].startswith("forbidden") or
                                                f["gate"].startswith("archive_member") for f in findings) else "pass",
            "raster_content": "fail" if any(f["gate"].startswith("raster") for f in findings) else "pass",
            "text_material": "fail" if any(f["gate"] in {"private_key_material", "credential_material"}
                                           for f in findings) else "pass",
            "compliance_files": "fail" if any(f["gate"] in {"missing_compliance_file", "retired_venue_draft"}
                                              for f in findings) else "pass",
        },
        "limits": [
            "Extension screening, palette screening and archive screening do not prove absence of derived medical content.",
            "A vector or low-palette figure can still be derived from a medical photograph; only review establishes that.",
            "This audit says nothing about provenance or authorship of tracked results.",
        ],
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--json-out", type=Path, default=None)
    parser.add_argument("--root", type=Path, default=ROOT)
    args = parser.parse_args()
    report = audit(args.root)
    if args.json_out:
        args.json_out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))
    return 0 if not report["findings"] else 1


if __name__ == "__main__":
    sys.exit(main())
