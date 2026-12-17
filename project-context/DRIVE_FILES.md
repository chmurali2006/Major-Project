# Drive Files — Complete Inventory

**Status snapshot:** 2026-12-17 UTC

All Google Drive files relevant to the project, with links and descriptions. These
are the files to review alongside the in-repo artifacts.

---

## 1. Conference pipeline documents (uploaded by the agent)

| File | Link | Description |
|---|---|---|
| **PHASE_3_KAGGLE_RUNBOOK.md** | [Open in Drive](https://docs.google.com/document/d/17HgswmQoOgB8Zyh4fjKFHXurdR3LwcGgIVD7TN43gz4/edit) | The complete Kaggle execution guide for all three pillars. Documents C1, C2, and C3 notebooks, dataset requirements, run commands, and the C3 CI validation workflow. Public reader access. **Start here for the Kaggle runs.** |

---

## 2. Checkpoints and model weights (for Kaggle runs)

| File | Link | Description |
|---|---|---|
| **Reviewed adapted-classifier results ZIP** | [Open in Drive](https://drive.google.com/file/d/1wT9x3wyW5UfSEnIeTFjXVFxLx12DbDrB/view) | Adapted classifier checkpoint + results. Expected SHA-256: `38d52ca825472cb525c4c2745f9f7e2e047ddcbc34a6fe6cdcbfbdc0786ba57e`. Alternative to the `classifier-checkpoint` Kaggle dataset. |
| **Official EditGuard clean.pth checkpoint** | [Open in Drive](https://drive.google.com/file/d/1w4e1gpdInAv7Lj_NQ7EGgmMuInyfUYgi/view) | EditGuard watermark model checkpoint. Expected MD5: `fd8c6987d67071d3e629133499b44765`. Kaggle filename `clean (1).pth` is accepted. |
| **Compatible initialisation torch archive** | [Open in Drive](https://drive.google.com/file/d/1GPixsz58gO6eU5eKggYGPFLfYgVrTlfH/view) | Initialisation archive for classifier training. `.zip` suffix but torch-compatible. |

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
| C3 export (intervals + records) | `deliverables/siim-patient-bootstrap-export/` | Contains JSON data, tracked in Git |
| C3 cohort JSON | `deliverables/verification-evidence/adapted-isic2019-cohort-v1.json` | 2,500-image manifest, tracked in Git |
| All notebooks | `deliverables/kaggle_*.ipynb` | Self-contained, tracked in Git |
| Gate reports | `deliverables/GATE_REPORT.json`, `GATE_HOSTILE_REVIEWER.json` | Machine-readable, tracked in Git |
| Paper source | `paper/` | LaTeX source, tracked in Git |
| Verification evidence | `deliverables/verification-evidence/` | 30+ JSON/log artifacts, tracked in Git |

The Drive files are for **execution inputs** (checkpoints, notebooks sent to the owner)
and **historical returns** (results from Kaggle runs). The repository is the source of
truth for all current evidence, tables, and the manuscript.
