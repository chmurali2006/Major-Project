# SIIM-ISIC 2020 patient-clustered bootstrap — returned 2026-12-09

Returned from `deliverables/kaggle_siim_patient_bootstrap.ipynb`. Every image-level and
patient-clustered interval in `intervals.json` is computed by the notebook; nothing here
is transcribed by hand. Both files are sha256-verified against `manifest.json` before any
read: `records.json` c43c64c…, `intervals.json` c18451a….

- 5,000 images, 1,574 patients, 2,000 bootstrap replicates, seed 20201127,
  subset rule: seeded SHA-256 rank of image_name, label-blind.
- Five configurations: full4 / full8 / full16 / full32 / bounded289, 25,000 rows,
  25,000 answered.
- tile_precision falls as tiles grow (0.835 / 0.673 / 0.463 / 0.258 for
  full4/full8/full16/full32); patient-clustered CI widths are ~0.002–0.004 across all
  configurations. `intervals.json` carries both `patient_clustered` and `image_level`
  bounds per configuration.

Limits, as recorded in the manifest: SIIM-ISIC 2020 only, never pooled with ISIC 2019;
a measure of detector behaviour under a synthetic self-copy edit, not of lesion change;
no clinical claim; every image was edited, so no row yields a false-positive rate.
