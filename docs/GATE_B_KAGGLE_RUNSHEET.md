# Gate B — run sheet for Kaggle

Everything needed to execute the one blocked action: the 500-image validation run
that turns `full16`/`full32` from wire-format calculations into measurements.

**Time:** preparation ≈ 3 min, run ≈ 75 min, packaging ≈ 1 min.
**Cost:** free on Kaggle (30 h/week CPU quota). **No GPU required** — see the note in §4.

---

## 1. What to upload

| # | Upload this | Where it goes | Why |
|---|---|---|---|
| 1 | `deliverables/kaggle_adapted_validation_v2.ipynb` | Kaggle → **Create → Notebook → File → Import Notebook** | the whole pipeline: verified source bundle + runner + packager |
| 2 | the ZIP parts it produces (`adapted-validation-v2-500-results-partNNN.zip`) | back to me, or into Drive `0AEsvtj54mhb1Uk9PVA` | I ingest them with `--v2-run` |

**That is the only file to upload.** The notebook embeds every script and the frozen
cohort manifest, digest-pinned (`8861130391c8…` for the bundle, `c524a43f…` for the
cohort). Do **not** upload the repo, and do **not** upload images.

> I cannot push to your Kaggle account from here — there are no Kaggle credentials in
> this sandbox. Uploading the `.ipynb` is a two-click drag-and-drop in the Kaggle UI.

---

## 2. What to attach

| Field | Value |
|---|---|
| **Dataset** | `andrewmvd/isic-2019` — *Skin Lesion Images for Melanoma Classification* |
| **Kaggle URL** | `https://www.kaggle.com/datasets/andrewmvd/isic-2019` |
| **Version** | v1 (9.8 GB, 25,331 JPEGs + 2 CSVs) |
| **Licence** | CC BY-NC 4.0 — non-commercial, attribution required |
| **Attach via** | notebook sidebar → **Add Input** → search `isic-2019` → **+** |
| **Attach point** | `/kaggle/input/isic-2019/ISIC_2019_Training_Input/` |

The notebook searches recursively for `ISIC_*` files under `/kaggle/input`, so a
different nesting depth (`/kaggle/input/datasets/andrewmvd/isic-2019/...`) is fine.
**Read this:** Kaggle also distributes this dataset as a single `ISIC_2019_Training_Input.zip`
in some mirrors. If the notebook reports missing images, that is the cause — either
attach the version that arrives unpacked, or add this cell **above** the dataset cell:

```python
import zipfile, pathlib
for archive in pathlib.Path('/kaggle/input').rglob('*.zip'):
    target = pathlib.Path('/kaggle/working/unpacked') / archive.stem
    target.mkdir(parents=True, exist_ok=True)
    zipfile.ZipFile(archive).extractall(target)
    print('extracted', archive.name, '->', target)
```

…and set `INPUT = Path('/kaggle/working/unpacked')` in the config cell.

**You do not need the 8,238-image test partition.** Only the 500 fixed validation
IDs are ever opened. Attaching the test split would be harmless but pointless, and
the runner would still report `test_accessed: false`.

---

## 3. Notebook settings

| Setting | Value | Why |
|---|---|---|
| **Accelerator** | **None (CPU)** | the run is NumPy/Pillow work; a GPU sits idle |
| **Internet** | **On** | needed only if `numba` is missing and pip must fetch it |
| **Persistence** | *Files only* is fine | |
| **Language** | Python | |
| **Save & Run All** | do this, not interactive | keeps outputs in the version |

`numba` is usually preinstalled on Kaggle. If it is not, the notebook installs it.
Without numba the run still finishes with byte-identical packets, but the
attestation records `locator_backend: "python"` and takes roughly 3× longer. Either
value is publishable — it must simply be **reported**:

> "The run was served by the ⟨numba | pure-Python⟩ locator backend
> (`environment.json`)."

---

## 4. Why no GPU

The five configurations are: four complete-digest grids (4/8/16/32-pixel blocks) and
one bounded syndrome (`t=289`) verified with the accelerated locator. All are
NumPy/Pillow/Ed25519 operations. `bounded289` dominates the wall clock at ≈0.78 s per
image, which is why the run takes about 75 minutes rather than five.

If a GPU-only accelerator is selected anyway, nothing breaks — it is simply unused.
Do not describe the run as GPU-accelerated.

---

## 5. What "done" looks like

Cell 5 prints this and asserts each line:

```json
{ "cohort_sha256": "c524a43fce2951dbd68514a94d60610a8daa4f88fd40b8b93c53ee1f03f5aa42",
  "test_accessed": false,
  "expected_images": 500,
  "expected_rows": 25000,
  "observed_rows": 25000,
  "invariant_violations": 0,
  "locator_backend": "numba" }
```

and a line beginning `PUBLIC KEY FINGERPRINT (record out of band):`.

**Send me four things:**

1. every `*-results-part*.zip`,
2. the fingerprint string, **through a different channel** than the ZIPs (this is the
   whole point of an out-of-band digest — pasting it in the same Drive folder defeats it),
3. one line confirming the run finished with `invariant_violations: 0`,
4. whether `locator_backend` was `numba` or `python`.

Then I run:

```sh
python scripts/build_track_a_conference_tables.py --v2-run <run-dir>
python scripts/build_paper_tables.py
python scripts/check_paper_sources.py                 # prose numbers must be re-synced
python scripts/run_conference_gates.py --v2-run <run-dir> --strict
```

The `--v2-run` argument matters: once the committed table reports measured v2
outcomes, the `tables-fresh` gate can only verify it against the run directory that
produced it. Without the flag the gate fails with an explicit message rather than
silently comparing against v1.

---

## 6. If something fails

| Symptom | Cause | Fix |
|---|---|---|
| `preconditions_unmet` / `cohort hash does not match` | wrong cohort file | the notebook's embedded copy is pinned; do not substitute one |
| `Missing N of 500 fixed validation images` | archive still zipped, or wrong input | see the unzip cell in §2 |
| `new output directory required` | a previous attempt left `/kaggle/working/adapted-validation-v2-500` | restart the session, or change `OUT` |
| `ready_for_validation` error | a stale preparation directory was reused | delete `OUT` and rerun; the launcher builds it |
| `invariant_violations` > 0 | genuine protocol failure | **stop and send me the log.** Do not average over it |
| run hits the 12 h ceiling | impossible at ≈75 min; indicates numba fell back *and* repeated restarts | report it |

**Never** delete or edit `rows.jsonl` to make a check pass. An incomplete run is
evidence; a patched one is not.

---

## 7. What the results will and will not support

Once ingested: `full16` (32,858 B) and `full32` (8,282 B) gain measured coverage,
localisation and abstention behaviour, so every cell of Table 1 is an observation.

They will **not** support: a TEST-split, PH2 or external-cohort generalisation claim;
any patient-level interval (ISIC 2019 carries no usable patient grouping here);
clinical utility; or a pixel-exact map (maps are tile-granular). Those stay in the
limitations section.
