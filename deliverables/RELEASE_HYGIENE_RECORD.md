# Release hygiene record — Phase A

**Date performed:** 2026-12-05
**Base commit:** `4ffe8fd` (PR #13 merged into `main`)
**Enforced by:** `python scripts/check_release_hygiene.py` (exit 0 required)

This record documents what was removed from public Git tracking and why. Removals
are audit trail, not deletion: every file below still exists in Git history at
`4ffe8fd`, so nothing is lost, and nothing is silently re-authored.

## 1. Tracked archives removed

| Path | Size | Contents screen | Disposition |
|---|---:|---|---|
| `deliverables/PROJECT_CONTEXT_BUNDLE_2026-10-19.zip` | 5.0 MB | 458 files; **no** image/weight/key members; text/source/JSON only | Removed from tracking. Regenerable via `scripts/build_context_package.py`; distribute as a GitHub Release asset. |
| `deliverables/keyswm-project.zip` | 284 KB | 106 files; source-only bundle | Removed from tracking. Regenerable via `scripts/package_project.py`. |
| `deliverables/keyswm-ready.zip` | 572 KB | 107 files; source-only bundle | Removed from tracking. Regenerable via `scripts/build_release.py`. |
| `notebooks/wiring-check-v2-results.zip` | 14.7 MB | 33 files, **including `C8_*.pt` / `C12_*.pt` checkpoint weights and `.npz` map dumps** | Removed from tracking. This was the most serious finding: trained weights were being served from a public repository. |

`*.zip`, `*.7z`, `*.tar*` are now ignored, so no archive can re-enter tracking by
accident. Archives are distributed through GitHub Releases only.

## 2. Photo-bearing figures removed

| Path | Why |
|---|---|
| `docs/figures/demo.png` | 1860×990 contact sheet; 143,367 unique RGB colours. Rendered the same de-identified ISIC photograph four times under four conditions. |
| `docs/figures/localisation.png` | 1632×1105 panel; 184,612 unique RGB colours. Rendered two source dermoscopic photographs with overlay maps and ground-truth masks. |

Both breached the repository's own stated rule that medical pixels are returned
for private defence use and are not tracked. They are recoverable from
`4ffe8fd` but must not be redistributed: the ISIC license is CC BY-NC 4.0, and
publishing source pixels is a redistribution act separate from publishing results.

The remaining tracked rasters (`docs/figures/battery.png`,
`docs/poster/{architecture,ceiling}.png`, `docs/results/{c0_vs_c8,matrix}.png`)
were screened: 335–1,258 unique colours each, all code-rendered charts, no
photographic content. The matching PDFs contain **zero** embedded raster images
(pypdf image inventory), so the PDFs cannot smuggle pixels. The `.docx`/`.pptx`
contain only their own `docProps/thumbnail.jpeg` UI icon.

## 3. Retired venue draft archived

`deliverables/ISBI2027_ABSTRACT_DRAFT_AND_VENUE_FIT.md` →
`docs/ARCHIVE/ISBI2027_ABSTRACT_DRAFT_AND_VENUE_FIT.md`. The ISBI 2027 abstract
deadline (2026-11-02) passed before any authorized five-configuration Track A
validation run existed. `docs/ARCHIVE/README.md` states the reason.

## 4. Legacy sprawl quarantined without breaking imports

| Before | After |
|---|---|
| `runs/` (31 receipts) | `legacy/runs/` |
| `results/isic-study-v2/` | `legacy/results/isic-study-v2/` |
| `scripts/prepare_ph2*.py` | `legacy/prepare_ph2*.py` |

`legacy/README.md` states the two governing rules: no number from `legacy/`
appears in a manuscript table or figure, and legacy wall-clock timestamps are not
cryptographic attestation. Only two scripts imported `prepare_ph2*` and both were
archived with it; nothing in `src/` or `tests/` imports from `runs/` or `results/`.
`pytest -q` is re-run after the move (result recorded in the PR description).

## 5. Licensing added

* Root `LICENSE` — MIT, with an explicit scope section that excludes ISIC data,
  PH2 data, and EditGuard/OmniGuard upstream code and weights.
* `deliverables/LICENSE_COMPLIANCE.md` — full ISIC 2019 and SIIM-ISIC 2020
  CC BY-NC 4.0 attribution (Hospital Clínic de Barcelona, Medical University of
  Vienna, MSK, MIA, UQ, University of Athens), and the **audited** upstream facts
  for EditGuard and OmniGuard: `github.com/xuanyuzhang21/{EditGuard,OmniGuard}`
  ship **no license file** (GitHub `license: null`, re-checked 2026-12-05), so no
  license text is reproduced and no upstream artifact may be redistributed.

## 6. Repository branch and PR state

GitHub-side actions (closing stale PRs, deleting merged branches) are performed
by the agent where authorized and are recorded in the pull request description
rather than in this file, so the record cannot drift from GitHub.

## 7. Limits of this record

Extension screening, colour-palette screening and archive-member screening are
heuristics. They cannot prove that a low-palette figure is not derived from a
medical photograph, and they say nothing about the provenance, authorship or
correctness of any tracked number. The screens catch the failure modes this
repository actually had; they are not a general content-authentication system.
