# Artifact evaluation: how a reviewer reproduces this paper in ten minutes

This is the short path an artifact-evaluation committee (ACM badges, NeurIPS/ICLR
reproducibility checklist, or a venue's own AE track) can follow. Nothing here needs
a GPU, a medical image, or network access beyond a package index.

## 0. What the artifact contains

| Path | Contents |
|---|---|
| `src/` | the two evidence families (complete tile digests, bounded syndrome) and the accelerated locator |
| `scripts/` | runners, table/figure generators and the gate checker |
| `paper/` | the manuscript modules and generated tables |
| `deliverables/` | committed numeric artifacts, tables, figures, gate report |
| `legacy/` | archived Phase-1 material — **not** part of any result |

No raw medical pixel, model checkpoint, private key or archive is tracked. That is
enforced, not promised: see step 1.

## 1. Verify the artifact is clean (≈10 s)

```sh
git clone <repository> && cd Major-Project
python -m pip install -r requirements.txt
python scripts/check_release_hygiene.py    # must exit 0
```

Exit 0 means: no `.jpg/.tif/.dcm/.pth/.pt/.pem/.key/.zip` tracked, no tracked
figure carries a photographic palette, no tracked archive hides a weight file, and
the licensing files exist.

## 2. Reproduce the capacity/latency result (≈5 min, CPU)

```sh
python scripts/benchmark_bounded_acceleration.py
```

This writes `deliverables/verification-evidence/bounded-acceleration-benchmark-v2.json`
and is **expected to reproduce the committed numbers within run-to-run noise**;
the parity record must be exactly:

```
signing mismatches 0/18   verdict mismatches 0/180   map mismatches 0/180
```

If any parity counter is non-zero the benchmark raises instead of reporting a
timing — the two backends are two implementations of one contract, and that claim
is falsifiable. Absolute seconds will differ on your machine; the ratio and the
parity will not.

## 3. Reproduce every table and figure (≈2 s)

```sh
python scripts/build_track_a_conference_tables.py
python scripts/build_track_a_conference_figure.py --source all
python scripts/build_paper_tables.py
python scripts/build_paper_figures.py
```

Then `git diff --stat`: the CSVs and `paper/tables/*.tex` regenerate byte for byte.
Every number in the manuscript is produced by these commands; none is typed by hand.

## 4. Run the manuscript checks (≈2 s)

```sh
python scripts/check_paper_sources.py
```

Checks that every `\input`, `\cite` and `\ref` resolves, that no banned claim
phrase appears, that the required epistemic statements are present, and that the
prose numbers agree with the committed artifacts.

## 5. Run the whole gate set (one command)

```sh
python scripts/run_conference_gates.py            # current state
python scripts/run_conference_gates.py --strict    # + requires Gate B to have run
```

`--strict` additionally requires that the five executed configurations carry
measured outcomes rather than `wire-format calculation only` labels. Both commands
pass on a fresh clone as committed.

The tables you are verifying are reproduced from
`deliverables/verification-evidence/v2-run-2026-12-06/derived-summary.json`, a 40 KB
committed aggregate of the executed run. The 450 MB of per-image packets that
produced it are in the release assets, not in the clone, because no table reads
them. If you *also* want to check the raw rows:

```sh
sha256sum rows.jsonl     # b918145a53e05b13…  (see row-file-digests.json)
python scripts/build_track_a_conference_tables.py --v2-run <unpacked-run-dir>
```

which overrides the committed aggregate.

## 6. Reproduce the medical-pixel results (needs the ISIC 2019 data)

Not runnable from the artifact alone, because the images are not redistributable.
Two supported paths, both validation-only:

```sh
# a) local, with the dataset on disk
python scripts/run_adapted_validation_v2.py \
  --manifest deliverables/verification-evidence/adapted-isic2019-cohort-v1.json \
  --images /path/to/ISIC_2019_Training_Input \
  --out /tmp/v2-run \
  --source-image-license-reviewed --authorize-validation-only-run

# b) on Kaggle (self-contained notebook, attached dataset)
#    upload deliverables/kaggle_adapted_validation_v2.ipynb and Run All

python scripts/build_track_a_conference_tables.py --v2-run /tmp/v2-run
```

The launcher refuses: a cohort digest other than `c524a43f…`, an existing output
directory, or a missing attestation. The run opens validation images only and
writes `test_accessed: false`, an `environment.json` naming the locator backend, and
a public-key SHA-256 for out-of-band recording.

Then:

```sh
python scripts/build_track_a_conference_tables.py --v2-run /tmp/v2-run
python scripts/build_paper_tables.py
python scripts/check_paper_sources.py
```

That regenerates the same tables from raw rows. Expect identical coverage, byte and
abstention values; the `s` column in the coverage table is the mean verification
time from the original machine and *will* differ on yours. No prose in the
manuscript quotes a medical-run timing — the only latency claim in the text is the
synthetic benchmark of Section 5, which carries its own parity contract.

Note for a first reproduction on different hardware: the `s` column makes the
coverage table byte-differ from the committed copy even when every other value
matches. Compare the IoU, Maps and Extra-px columns, not the timings.

## 7. What an evaluator should *not* expect

* **Byte-identical ISIC results.** Our protocol fixes the cohort digest and the
  operator seed rule (`2301 + index`), so a rerun should match; but JPEG encoders,
  Pillow versions and CPU rounding can shift edge tiles. Report any discrepancy
  rather than averaging it away — the runner records every row.
* **A trained neural baseline.** EditGuard and OmniGuard ship **no licence file**;
  running them is possible for a reviewer, but we do not redistribute checkpoints
  and we do not publish numbers computed from them.
* **Patient-level statistics.** The ISIC 2019 validation split supports
  image-level descriptive intervals only.
* **A GPU speed claim.** The compiled locator is a CPU microbenchmark on one
  machine. Your absolute times will differ; the parity will not.

## 8. Reporting a problem

Open an issue with the failing command, the gate name from
`deliverables/GATE_REPORT.json`, and the sha256 of the artifact you ran. Gate
failures are treated as bugs in the artifact, not as reviewer error.
