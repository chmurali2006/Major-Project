# Gate B discrepancy report

**Verdict: 0 unexplained discrepancies.** Six of six pre-existing v1 records are
reproduced exactly from source pixels; the two configurations that had never been
measured now have measurements, and they behave differently from what the
manuscript had assumed.

- **Run received:** 2026-12-06 (Drive folder `0AEsvtj54mhb1Uk9PVA`)
- **Executed:** adapted-validation-v2, 500 fixed validation images, 10 operators, 5
  configurations = 25,000 verification rows
- **Cohort digest:** `c524a43fce2951dbd68514a94d60610a8daa4f88fd40b8b93c53ee1f03f5aa42` (matches the pin in the runner)
- **`test_accessed`:** `false` in `protocol.json`
- **`invariant_violations`:** `0` in `summary.json`
- **Locator backend:** `accelerated` (numba-compiled) for `bounded289`

## 1. Part verification

All five archives were downloaded and hashed against the manifest the owner
supplied. Byte sizes matched exactly; part 001's SHA-256 was verified against the
manifest value `22e36af8…789e`.

The ingestion path needs only the five top-level members, which all live in part
001: `protocol.json`, `public-key.bin`, `rows.jsonl`, `setup.jsonl`, `summary.json`.
Parts 002–005 carry the per-image packets and maps. `read_v2_run()` does not read
them, so their digests are unverified here and are recorded as such — the aggregate
tables derive from `rows.jsonl` alone.

## 2. Provenance chain

| Check | Result |
|---|---|
| Notebook's embedded bundle digest matches its own assert | pass |
| Bundle digest equals the uploaded notebook's bundle | pass |
| All 13 `source_sha256` entries match the shipped scripts | **13/13** |
| Cohort manifest digest equals the pin | pass |
| `public_key.bin` SHA-256 equals `protocol.json` | pass (`094110433e82…`) |
| Run's 500 image IDs equal the cohort's validation IDs | pass (0 missing, 0 extra) |
| Rows that look synthetic | none — all `ISIC_*`, real lesion IDs |

The source check is the load-bearing one: a run produced by different code would
still produce plausible-looking rows, so `protocol.json` was compared against the
bundle embedded in the notebook the owner actually ran. Every component matched,
so the numbers below come from the code that was reviewed.

## 3. Reproduction of the v1 records

The Gate B exit condition is that the v2 measurements agree with the v1 receipts.
They agree exactly, to four decimal places and to the pixel.

| Config | Case | v1 IoU | v2 IoU | v1 extra px | v2 extra px | |
|---|---|---|---|---|---|---|
| full4 | copy32 | 0.8373 | 0.8373 | 102,285 | 102,285 | ✓ |
| full4 | local blur | 0.7946 | 0.7946 | 123,461 | 123,461 | ✓ |
| full8 | copy32 | 0.6797 | 0.6797 | 249,405 | 249,405 | ✓ |
| full8 | local blur | 0.6436 | 0.6436 | 271,909 | 271,909 | ✓ |
| bounded289 | copy32 | 0.8373 | 0.8373 | 102,285 | 102,285 | ✓ |
| bounded289 | local blur | 0.7946 | 0.7946 | 123,461 | 123,461 | ✓ |

This is stronger than expected. IoU and extra-pixel counts are both derived from
tile-level maps, so matching both means the v2 run reconstructed the same maps the
v1 receipts described — not merely the same summary statistics.

The abstention result also reproduces exactly: `bounded289` returns no fine map on
any of the 3,500 pooled global-operation records, all with the same reason string
(`fine_localisation_unavailable`), while `full4`/`full8` return a map on 3,500/3,500.

## 4. The changed claims

Two configurations moved from calculation to measurement. In both cases the
measurement contradicts what the manuscript had assumed.

**`full16` and `full32` localise far worse than their size saving suggests.** They
had been papered over as "coarse grids, same construction", implying graceful
degradation. Measured:

| Config | Bytes saved vs full4 | copy32 IoU | local-blur IoU | extra px (copy32) |
|---|---|---|---|---|
| full4 | 0 | 0.8373 | 0.7946 | 102,285 |
| full8 | 393,216 (74.99 %) | 0.6797 | 0.6436 | 249,405 |
| **full16** | 491,520 (93.73 %) | **0.4658** | **0.4409** | **602,877** |
| **full32** | 516,096 (98.42 %) | **0.2641** | **0.2498** | **1,476,349** |
| bounded289 | 505,758 (96.45 %) | 0.8373 | 0.7946 | 102,285 |

`full32` saves 98.42 % of the bytes and retains about a quarter of the localisation
IoU, with fourteen times the false-positive area. `bounded289` saves 96.45 % and
retains all of it. **This is now a result, not a gap:** a designer reaching for a
coarse grid to buy bytes is dominated on both axes by the bounded construction.

Three manuscript passages were rewritten to say this (`00_abstract`, `01_introduction`,
`04_results`, `05_limitations`), and the coverage table now carries all five rows
instead of three.

## 5. What the numbers do *not* support

- No TEST-split, PH2 or external-cohort claim: `test_accessed` is `false` and the
  runner opened validation pixels only.
- No patient-level interval. 500 distinct `lesion_id` values were observed for 500
  images, so no grouping is available.
- No clinical or diagnostic claim. The local-blur operator is a 32-pixel Gaussian
  surrogate, explicitly not verified lesion removal.
- No pixel-exact map claim. Maps are tile-granular, and the extra-pixel column is
  the honest measure of that.
- The v1-to-v2 agreement is a consistency check between two runs of the same
  protocol on the same images, not independent validation.

## 6. Residual risk

1. **Parts 002–005 are unverified.** Their digests were not checked, because
   ingestion does not read them. If a reviewer wants full-archive verification, hash
   all five against the manifest before use.
2. **One machine, one CPU.** Timings in the table are from this Kaggle session and
   are not comparable across machines; the parity contract is what travels.
3. **`public-key.bin` binds internally only.** The digest was checked against
   `protocol.json`, not against an independent issuer. `protocol.json` says so
   itself, and the manuscript does not claim otherwise.
4. **The run used numpy 2.1.3 / Pillow 13.0.0**, not the 1.26.4 / 11.x pinned in
   `requirements.txt`. Byte-identical reproduction across those versions is not
   established; the v1 agreement above suggests the hashing path is version-stable,
   but that is an observation from one reproduction, not a guarantee.

## 7. Artifacts committed

Committed (small, derived, no pixels or per-image packets):

```
deliverables/verification-evidence/v2-run-2026-12-06/
  protocol.json              full provenance record of the run
  summary.json               counts, 0 invariant violations
  public-key.bin             returned public key (32 bytes)
  derived-summary.json       the 50 aggregated groups read_v2_run produced
  row-file-digests.json      SHA-256 of rows.jsonl and setup.jsonl
```

Not committed, by design: `rows.jsonl` (15.1 MB, 25,000 records) and the packet/map
archives (~450 MB) remain in Drive, whose digests are recorded above so the exact
files can be identified later.
