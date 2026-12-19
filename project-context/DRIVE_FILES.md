# Drive Files — Complete Inventory

**Status snapshot:** 2026-12-17 UTC

All Google Drive files relevant to the project, with links and descriptions. These
are the files to review alongside the in-repo artifacts.

---

## 1. Conference pipeline documents (uploaded by the agent)

| File | Link | Description |
|---|---|---|
| **PHASE_3_KAGGLE_RUNBOOK.md** | [Open in Drive](https://docs.google.com/document/d/17HgswmQoOgB8Zyh4fjKFHXurdR3LwcGgIVD7TN43gz4/edit) | The complete Kaggle execution guide for all three pillars. Documents C1, C2, and C3 notebooks, dataset requirements, run commands, and the C3 CI validation workflow. Public reader access. **Start here for the Kaggle runs.** |

## 1a. Key execution artifacts (uploaded by user)

These three files are the primary execution artifacts for Pillar 3 (Diagnosis Safety).
They are the actual outputs from the Kaggle runs and are the files the conference
agent needs to review to verify the C3 pipeline end-to-end.

| File | Description |
|---|---|
| **siim-patient-bootstrap-export (2)** | The C3 patient-clustered bootstrap export: `intervals.json` (5 configurations, B=10,000) and `records.json` (25,000 rows, 1574 patients). SHA-256 verified, 0 duplicates. This is the inference output of the C3 notebook. |
| **adapted-isic2019-cohort-v1.XSCORE** | The ISIC 2019 cohort manifest: 2,500 image IDs with lesion_id, diagnosis, split, and melanoma_label. Seed 1301, split 1500/500/500. SHA-256 `c524a43f…`. This is the reference cohort used for C3 screening. |
| **external_isic2020_manifest.XSCORE** | The C3 external-cohort manifest: 5,000 selected SIIM-ISIC 2020 images, 1,334 patients, prevalence 0.0186. Records screening status (ID exclusion, hash screening), patient counts, and the seeded subset. This is the screening output that gates the C3 inference notebook. |

---

## 2. Checkpoints and model weights (for Kaggle runs)

| File | Link | Description |
|---|---|---|
| **Reviewed adapted-classifier results ZIP** | [Open in Drive](https://drive.google.com/file/d/1wT9x3wyW5UfSEnIeTFjXVFxLx12DbDrB/view) | Adapted classifier checkpoint + results. Expected SHA-256: `38d52ca825472cb525c4c2745f9f7e2e047ddcbc34a6fe6cdcbfbdc0786ba57e`. Alternative to the `classifier-checkpoint` Kaggle dataset. |
| **Compatible initialisation torch archive** | [Open in Drive](https://drive.google.com/file/d/1GPixsz58gO6eU5eKggYGPFLfYgVrTlfH/view) | Initialisation archive for classifier training. `.zip` suffix but torch-compatible. |

**EditGuard checkpoint note:** The EditGuard `clean.pth` checkpoint is referenced in the paper's Lane 3 (embedded WAM) discussion but has **no clear open-source licence**, so no Drive download link is provided here. The Kaggle `clean (1).pth` file is available in the Kaggle environment for users who have verified licensing. The paper describes the WAM approach conceptually without redistributing the checkpoint.

---

## 3. Kaggle notebooks (historical, sent to owner)

| File | Link | Description |
|---|---|---|
| **Corrected matched EditGuard + frozen DenseNet notebook v3** | [Open in Drive](https://drive.google.com/file/d/1HzpwoRnmZbCH5EPIs8dMcoiMispTGGM-/view) | Latest matched EditGuard + DenseNet notebook. Detects the classifier folder and either `clean.pth` or `clean (1).pth`. Use this for any new run. |
| **Original sent classifier training notebook** | [Open in Drive](https://drive.google.com/file/d/1ypHrkl3Roq86NP6FhuF7j7ws3PYeLygt/view) | Historical classifier training notebook sent to the owner. |
| **Sent classifier-impact notebook** | [Open in Drive](https://drive.google.com/file/d/1dXD9_9NHZVkl0h3UHxLDYPxfl3OESxW5/view) | Historical classifier-impact notebook sent to the owner. |
| **Prepared next TRAIN-pilot notebook** | [Open in Drive](https://drive.google.com/file/d/1eH-WE_H3Lx6Xt15-B1F2Tl_HLm-X8IJq/view) | Prepared TRAIN-pilot notebook; no reviewed run yet. |

---

## 4. Returned artifacts (from Kaggle runs)

| File | Link | Description |
|---|---|---|
| **Original return** | [Open in Drive](https://drive.google.com/file/d/1_kcVRTcVcjjOC7QXZS9_naPTs0IW3F2I/view) | Original returned artifact from the Kaggle run. |
| **Classifier training return (includes best.pt)** | [Open in Drive](https://drive.google.com/file/d/1wT9x3wyW5UfSEnIeTFjXVFxLx12DbDrB/view) | Classifier training results including the best checkpoint. |
| **Classifier-impact original return** | [Open in Drive](https://drive.google.com/file/d/1YF8N-hbbx_oQURalTj4_BYHge_ezwdja/view) | Original classifier-impact results. |
| **Classifier-impact analysis** | [Open in Drive](https://drive.google.com/file/d/1pdmltQ36zLuEthQ9T9ecUbt53U0ITmX8/view) | Classifier-impact analysis package: CSV, predictions, hashes, code, and report. |
| **Classical validation analysis package** | [Open in Drive](https://drive.google.com/file/d/1btCj6H3fuZqwhlMv7TUHaXbXGHLHOFyg/view) | Classical validation analysis results. |
| **Classical validation raw part001** | [Open in Drive](https://drive.google.com/file/d/1LtizVKPXxW9mBPOrxncebCkwcECWaUMw/view) | Classical validation raw data part 1. |
| **Classical validation raw part002** | [Open in Drive](https://drive.google.com/file/d/1gfjXUUmgUi3eps6_4jakiWtcN5geHNTi/view) | Classical validation raw data part 2. |
| **Classical validation raw part003** | [Open in Drive](https://drive.google.com/file/d/17r1jzJaliG1eQi52MU0CIlW0RpSEoFvA/view) | Classical validation raw data part 3. |
| **Classical validation raw part004** | [Open in Drive](https://drive.google.com/file/d/1upNaVrnr3nW5xgeuGGWlR8OVZ2vkA8Gt/view) | Classical validation raw data part 4. |
| **Classical validation raw part005** | [Open in Drive](https://drive.google.com/file/d/1DDhtKZhX6rvtivoJ3S-te5NC1jv7iILT/view) | Classical validation raw data part 5. |

---

## 5. Historical presentation (archived, not current results)

| File | Link | Description |
|---|---|---|
| **Mid-review PPT** | [Open original mid-review PDF](https://drive.google.com/file/d/1sC0mhoLs7VRvLcfPmuhtvVkZUJeHymAq/view?usp=drivesdk) | `Major_Project_MidReview_PPT - Murali Cherapaka.pdf`, 432,031 bytes. Historical ISIC 2018 fragile-watermarking study. **Not current T1 results.** |
| **Final Poster** | [Open original poster PDF](https://drive.google.com/file/d/1GB5OCnoylz-htXmQJsNwEL6lg6zwmM6x/view?usp=drivesdk) | `Team06-Final-Poster - Murali Cherapaka.pdf`, 1,510,060 bytes. Historical ISIC 2018 fragile-watermarking study. **Not current T1 results.** |

> ⚠️ These two PDFs describe a **different** ISIC 2018 fragile-watermarking study.
> Their headline figures are historical reports, not current results. See
> [`deliverables/MIDREVIEW_POSTER_TRANSITION_RECORD.md`](../deliverables/MIDREVIEW_POSTER_TRANSITION_RECORD.md)
> for the transition record, limitations, and date caveats.

---

## 6. What is NOT on Drive (in-repo only)

These items live in the repository and should be reviewed directly in Git:

| Item | Path | Why not on Drive |
|---|---|---|
| Master 7-axis comparison table | `deliverables/tables/master_7axis_comparison.csv` | Machine-readable CSV, tracked in Git |
| All notebooks | `deliverables/kaggle_*.ipynb` | Self-contained, tracked in Git |
| Gate reports | `deliverables/GATE_REPORT.json`, `GATE_HOSTILE_REVIEWER.json` | Machine-readable, tracked in Git |
| Paper source | `paper/` | LaTeX source, tracked in Git |
| Verification evidence | `deliverables/verification-evidence/` | 30+ JSON/log artifacts, tracked in Git |

The Drive files are for **execution inputs** (checkpoints, notebooks sent to the owner)
and **historical returns** (results from Kaggle runs). The repository is the source of
truth for all current evidence, tables, and the manuscript.

**Note:** The C3 export, cohort JSON, and manifest (section 1a) are available on both
Drive (user-uploaded for review) and in the repository. The in-repo copies are the
source of truth for CI and reproducibility; the Drive copies are for convenient
review by the conference agent.
