> **SUPERSEDED (2026-12-05).** The live manuscript is the venue-agnostic LaTeX set in
> [`paper/`](../paper/README.md); compile from `paper/main.tex`. This Markdown draft is
> retained only as the narrative history of the v1 returned-record analysis. It is
> **not** submission-ready and **not** the file to edit: it targets a venue whose
> deadline has passed, it keeps the retired "receipt-audited" framing in its title,
> and its numbers are a subset of the tables now generated automatically into
> `paper/tables/`. Everything quoted here that still holds is sourced from
> `deliverables/track_a_serialized_costs.csv` and
> `deliverables/track_a_returned_validation_summary.csv`; the capacity and latency
> results in the LaTeX manuscript are newer and are not in this file.

# Detached integrity evidence under a localization budget
## A receipt-audited validation-stage comparison on 512 × 512 dermoscopic RGB images

**Manuscript status:** research working draft, **not submission-ready**. ISBI 2027 is the current venue candidate: the one-page abstract/poster route is more realistic than its archival four-page deadline on the current evidence, but this recommendation is not author-approved. Source-image authorization, independent replay, complete prior-art comparison, and confirmatory evaluation gates remain open. Numbers below come from a returned validation record and its receipt audit—not a new experiment in this workspace.

## Abstract

Detached digital evidence can authenticate an image without altering its pixels, but the evidence representation controls storage, verification cost, and the spatial detail available after a change. We compare three signed RGB tile-evidence configurations on a returned 500-image validation study: complete SHA-256 tile digests at 4 × 4 and 8 × 8 pixels, and a bounded GF(2^16) syndrome configuration with a 289-tile decoding limit at 4 × 4 pixels. The study reports 10 conditions per image, including intact images, two localized edits, JPEG recompression, resizing, contrast changes, and Gaussian filtering. Receipt review checked 15,000 returned rows, 1,500 Ed25519 signatures, returned masks and derived map arithmetic; it did not independently replay the operators from source pixels or authenticate the returned key’s issuer. The bounded representation occupied 18,620 bytes per image, 96.45% less than Full4 and 85.81% less than Full8. On the two localized conditions, all configurations returned maps for all 500 images; bounded289 and Full4 had the same 4-pixel grid and identical mean available-map IoU (0.8373 for copy and 0.7946 for local-blur surrogate), while Full8 was coarser. Bounded289 returned no fine map on any of 3,500 global-operation records and took about 1.8 seconds longer per localized verification than Full4. These validation-stage records describe a storage–latency–coverage trade-off, not a universally superior method, clinical utility, or confirmatory generalization.

**Keywords:** image integrity; localization; detached evidence; signed hashes; bounded decoding; validation study

## 1. Introduction

Integrity verification and localization are related but distinct tasks. A signed digest can establish whether a received image matches a signed reference under a trusted key; it does not by itself say where changed pixels are. A localized mismatch map can help inspect an altered image, but its storage, granularity, and behavior when decoding fails must be reported alongside the integrity verdict.

This study asks a narrow systems question: **under a fixed 512 × 512 RGB representation, how do serialized evidence size, verification time, and fine-map coverage/resolution trade off between complete signed tile digests and a bounded signed syndrome representation?** The comparison is deliberately not framed as clinical lesion localization. Ground truth is exact decoded-RGB difference, not semantic tissue or lesion change. A localized Gaussian-blur patch is a surrogate operation, not a validated lesion-removal transformation.

The manuscript makes three bounded contributions, subject to the provenance and novelty gates in Section 7:

1. It gives exact serialized-byte accounting for three returned detached-evidence configurations, with the packet overhead made explicit.
2. It reports coverage and map quality conditional on map availability separately from verification latency, including abstentions for the bounded decoder.
3. It documents the evidence status: the numerical results were returned and receipt-audited, not independently regenerated from original image pixels in this environment.

The implementation uses standard cryptographic and coding ingredients; this draft does **not** claim a new hash, signature, error-correcting code, cryptographic guarantee, or state-of-the-art result.

## 2. Related work and positioning

The systems combine SHA-256, Ed25519, and established finite-field decoding ingredients. Those primitives are not claimed as novel. The closest project-identified medical-image comparison is **Proactive Forensic Fragile Watermarking (PFF-WM)** by Khaldi et al. [3]. Its published framework embeds a fragile watermark in wavelet detail coefficients and a semi-robust DCT-domain watermark guided by multi-scale attention; a learned detector and localization module produce manipulation evidence, with an explainability layer aimed at clinical impact. PFF-WM explicitly addresses transformations that its protocol treats as benign, whereas the present detached-hash contract treats every exact RGB change as an integrity failure. These are different operating contracts, not directly interchangeable baselines.

| Dimension | This returned Track A study | PFF-WM [3] | Consequence for comparison |
|---|---|---|---|
| Evidence placement | Detached signed sidecar; input pixels are not modified by the evidence method | Proactive dual watermark embedded into the image | Different storage, image-distortion, and deployment costs |
| Core integrity signal | SHA-256 tile digests or signed root/syndrome with Ed25519 | Fragile/semi-robust embedded watermark extraction plus learned detector | Different trust assumptions and false-alarm contracts |
| Localization | Changed-tile map; bounded289 may abstain | Learned pixel-level localization module | A map-rate/IoU number alone is not a fair comparison |
| Operation semantics | Exact decoded-RGB change is a failure, including recompression and filtering | Separates tested benign transformations from manipulation in its protocol | No robustness ranking is supported across these papers |
| Clinical interpretation | None; no semantic lesion-change ground truth | Includes an explainability/clinical-impact layer | This study makes no diagnostic-preservation claim |
| Evaluation | Receipt-audited returned validation records; no independent source-pixel replay here | Published evaluation across CheXpert, LiTS, and ISIC 2019 as reported in [3] | Cross-paper metric or SOTA comparison is inappropriate without matched data and protocols |

A second project-identified overlap is **MedSign: Pathology-Aware Adaptive Watermarking for Text-Driven Medical Image Synthesis** [4]. The retained project evidence ledger records review of its abstract/introduction: pathology-localization maps adapt watermark strength and preserve critical regions during diffusion-decoder fine-tuning. That generation-centered, embedded-watermark setting differs from detached exact-RGB integrity evidence, but it further rules out broad claims that diagnostic-region-aware watermarking is new. A primary-source review beyond the abstract/introduction remains necessary before submission.

The project also flags EditGuard, signed image manifests, sparse reconciliation, and medical ROI/RONI protection. A prior project review describes a faculty-coauthored DWT-SVD ROI/RONI protection paper, including localization and recovery bits; its full bibliographic record and algorithm comparison are not in the evidence used for this draft. These works should be treated as prior-art leads, not dismissed as non-comparable. This manuscript does not use their reported performance to make numerical comparisons.

The comparison clarifies a narrower systems question; it does not establish novelty or superiority over PFF-WM, MedSign, or ROI/RONI methods. Before submission, complete a primary-source comparison for signed image manifests, block-level localization, sparse/syndrome methods, EditGuard, and ROI/RONI; verify details and licenses; and state why each comparator answers the paper’s question. RFC 8032 and NIST FIPS 180-4 are appropriate citations for Ed25519 and SHA-256, respectively; they do not establish novelty of this system.

## 3. Methods

### 3.1 Study record and evidence status

The analyzed return reports 500 fixed validation images, each represented as 512 × 512 RGB, and 10 conditions per image, yielding 15,000 method–condition records across three configurations. The cohort is adapted validation/development evidence. It is not a final test set, external confirmation, or a patient-level sample. Patient independence is not established.

The receipt audit checked the returned archive parts, 1,500 packet signatures against the public key included in the return, record cardinality and pairing, packet context and size, row-level identity/seed fields, returned map arrays, and recomputed map metrics. It did not replay source-image transformations, independently verify the image-to-packet binding from original pixels, or authenticate the organizational identity of the key issuer. Consequently, every experimental result below is labeled **returned validation evidence**.

The v2 runner and notebook now present in this repository are a separately versioned protocol that adds Full16/Full32 resolution controls and explicit permission gates. They were not used to generate the v1 numbers reported here and have not been run on medical images. The v2 protocol must not be described as a replay or as the source of the results in this draft.

### 3.2 Evidence configurations

All configurations leave image pixels unchanged and use detached evidence. For a 512 × 512 image:

| Configuration | Evidence representation | Serialized-byte accounting | Bytes/image | Returned mean sign/setup time (s/image) |
|---|---|---:|---:|---:|
| Full4 | One 32-byte SHA-256 digest per 4 × 4 tile, 16,384 tiles; signed fixed header and payload | 26-byte header + 16,384 × 32-byte digests + 64-byte Ed25519 signature | 524,378 | 0.05057 |
| Full8 | One 32-byte SHA-256 digest per 8 × 8 tile, 4,096 tiles; signed fixed header and payload | 26 + 4,096 × 32 + 64 | 131,162 | 0.01970 |
| bounded289 | Signed ordered SHA-256 root plus 2t power-sum moments over 16 16-bit digest lanes, t = 289; bounded decoder returns no fine map when the changed-tile support exceeds its limit or decoding fails | 28-byte header + 32-byte root + (64 bytes × 289) = 18,496-byte moment payload + 64-byte signature | 18,620 | 1.09588 |

The bounded packet’s moment payload is 64 bytes per correction unit because it stores 2t moments across 16 lanes, each 16 bits. For original tile digests `h_i` and received digests `h'_i`, each 256-bit digest is viewed as 16 elements of GF(2^16); the verifier forms lane differences `Δ[i,ℓ] = h[i,ℓ] XOR h'[i,ℓ]`. The signed moments are `S[j,ℓ] = Σ_i i^j h[i,ℓ]` over GF(2^16), for `j = 0,…,2t−1`, `ℓ = 1,…,16`, and tile positions `i = 1,…,n`. The implementation uses the polynomial `x^16 + x^12 + x^3 + x + 1` (hex `0x1100b`). The verifier computes moment differences, locates candidate changed positions with a Berlekamp–Massey-style locator, solves the lane differences, reconstructs candidate original digests, and checks the signed ordered root before exposing a fine map. Failure to decode or verify the root yields no fine map. The format uses established finite-field decoding ingredients; this draft does not present the coding construction as new.

Full4 and Full8 are complete-digest controls at different spatial resolutions. bounded289 shares Full4’s 4-pixel tile grid but uses a bounded decoding budget. It is a storage/coverage/latency comparison, not a matched-byte comparison. Full16 and Full32 are not in the v1 returned experiment; their sizes are calculations or v2 planned controls, not observations in this paper.

### 3.3 Conditions and ground truth

The 10 fixed conditions were: intact; 32 × 32 patch copy; 32 × 32 local Gaussian-blur surrogate; JPEG at qualities 70, 85, and 95 with 4:4:4 sampling; 90% resize and bicubic restoration; contrast factors 0.9 and 1.1; and Gaussian filtering with σ = 0.5. The exact operator parameters are recorded in the returned protocol. The local blur is explicitly not verified semantic lesion removal.

For each received RGB image, pixel truth is the exact per-pixel inequality against its prepared RGB source. Each method’s map marks changed tiles at its configured grid. Pixel-level IoU is calculated after expanding the tile map to pixels and is reported only when a fine map is available. A method that cannot decode a fine map is reported as an abstention/unavailable map; it is not scored as zero IoU. Global image changes remain integrity failures even where the transformation is colloquially called benign.

### 3.4 Outcomes and analysis

We report serialized bytes per image, exact verification verdict, fine-map availability, available-only mean pixel IoU, aggregate missed/extra pixels for available maps, and verification/setup time. Paired latency differences use 10,000 bootstrap resamples with seed 5101 and resample source images as the unit. These intervals are descriptive image-level intervals, **not patient-level inference**. Coverage Wilson intervals are also descriptive and do not resolve clustering, selection, or lack of patient grouping.

### 3.5 Threat model and interpretation

The integrity contract is exact decoded RGB equality under detached signed evidence. A transform that changes RGB fails this contract even if it appears visually benign. Successful signature verification is meaningful only relative to a public key trusted by the relying party. The public key returned with this experiment establishes internal consistency, not trusted issuer identity. The system is not a DICOM signature workflow, freshness service, patient identity mechanism, clinical safety test, or authentication of acquisition provenance.

## 4. Results

![Returned validation trade-off between evidence size, verification time, and fine-map availability](track_a_tradeoff_figure.svg)

**Figure 1.** Panel A plots returned mean verification time against serialized evidence size for the two localized conditions. Panel B shows fine-map availability for the localized conditions and the pooled seven global conditions. The pool contains 3,500 returned records per method. Source values are receipt-audited validation summaries; the plot is not an independent replay.

### 4.1 Evidence size and localized conditions

| Condition | Method | Maps available | Mean IoU when available | Missed pixels (aggregate) | Extra pixels (aggregate) | Mean verification time (s/image) |
|---|---|---:|---:|---:|---:|---:|
| Copy32 | Full4 | 500/500 | 0.8373 | 0 | 102,285 | 0.05674 |
| Copy32 | Full8 | 500/500 | 0.6797 | 0 | 249,405 | 0.02135 |
| Copy32 | bounded289 | 500/500 | 0.8373 | 0 | 102,285 | 1.86948 |
| Local-blur surrogate | Full4 | 500/500 | 0.7946 | 0 | 123,461 | 0.05640 |
| Local-blur surrogate | Full8 | 500/500 | 0.6436 | 0 | 271,909 | 0.02143 |
| Local-blur surrogate | bounded289 | 500/500 | 0.7946 | 0 | 123,461 | 1.87301 |

IoU values are available-map means; aggregate pixel counts sum across the 500 returned cases. Full4 and bounded289 share a 4 × 4 tile grid and have identical returned map metrics on these two localized conditions. Full8’s larger tiles reduce spatial precision. bounded289 used 18,620 bytes/image: 96.45% fewer bytes than Full4 and 85.81% fewer than Full8. Its mean verification time on Copy32 was 1.8127 seconds/image slower than Full4 (paired image-bootstrap 95% percentile interval 1.8028 to 1.8225) and 1.8481 seconds slower than Full8 (1.8382 to 1.8580). For the local-blur surrogate, the respective paired differences were +1.8166 seconds (1.8026 to 1.8295) and +1.8516 seconds (1.8376 to 1.8646). The returned mean sign/setup time was 1.09588 seconds/image for bounded289, versus 0.05057 for Full4 and 0.01970 for Full8 (about 21.7× and 55.6× longer, respectively). All map-coverage counts are image-level descriptive results; the returned analysis gives Wilson intervals, which do not account for patient clustering or validation selection. These timings have no documented technical-repeat series and do not guarantee hardware-independent performance.

### 4.2 Intact and global-operation conditions

| Condition family | Methods | Returned verdicts | Fine maps |
|---|---|---|---:|
| Intact | Each of the three configurations | 500/500 VERIFIED | 500/500 per method |
| Seven global conditions (JPEG70/85/95, resize90_restore, contrast90/110, gaussian05) | Full4 and Full8 | 500/500 FAILED_INTEGRITY per condition and method | 500/500 per condition and method |
| Same seven global conditions | bounded289 | 500/500 FAILED_INTEGRITY per condition | 0/500 per condition; abstained from fine localization |

Thus bounded289 supplied no fine maps in 3,500 global-operation records, while Full4 and Full8 supplied maps on all corresponding returned records. Full-grid global maps are coarse expansions of changed tiles, not semantic interpretations. Their high or low IoU must be read together with grid resolution and exact-pixel truth. No tolerance to benign recompression is claimed.

| Seven-operation macro-summary | Maps available | Mean verify time (s/image) | Macro-mean IoU when available |
|---|---:|---:|---:|
| Full4 | 3,500/3,500 | 0.05600 | 0.86200 |
| Full8 | 3,500/3,500 | 0.02133 | 0.85805 |
| bounded289 | 0/3,500 | 1.34983 | Not defined (no fine maps) |

These are equal-weight averages of the seven returned operation-level means, not a pooled-pixel statistic. The unavailable bounded289 IoU is deliberately left undefined; it is not zero.

### 4.3 Descriptive finding

Within the returned validation study, bounded289 occupied substantially less space than Full4/Full8 and retained their 4-pixel localization behavior on the two localized conditions, but with much longer verification and no fine localization for the seven global operations. Full4 retained the same 4-pixel map granularity with much lower measured verification time, at a larger sidecar size. Full8 reduced storage and latency relative to Full4 while sacrificing spatial resolution. These results form a multi-objective trade-off; they do not identify a single overall winner.

## 5. Discussion

The strongest observation is not that bounded289 is “better,” but that the storage reduction was purchased with two measurable costs: increased verification time and coverage-dependent localization. For the two localized conditions, matching Full4’s 4-pixel maps is consistent with the shared spatial grid. Under broad changes, the bounded decoder reported integrity failure but abstained from a fine map. Keeping verdict and localization availability separate prevents an abstention from being misrepresented as either successful localization or zero localization error.

The Full8 results illustrate why a single “accuracy” number is inadequate for integrity evidence: coarser tiles still flag changed regions but expand them spatially, reducing pixel IoU. Conversely, available-only IoU alone would conceal the bounded method’s zero map coverage on global operations. Evidence size, verification time, spatial granularity, map coverage, and localization error must therefore be reported together.

These findings support a systems-measurement contribution only if the study’s provenance can be independently established, the exact prior-art space is reviewed, and the result is regenerated from authorized inputs. The report does not justify clinical deployment, diagnostic preservation, patient-level inference, or a claim that compact evidence should replace a complete signed manifest.

## 6. Limitations

1. **Receipt audit, not independent replay.** The reviewer checked returned signatures, maps, rows, and arithmetic but did not regenerate transformations from original pixels. The returned key’s issuer is not authenticated.
2. **Validation/development evidence.** The 500-image sample is not a confirmatory test set. Patient-level independence is unverified; bootstrap units are images.
3. **Limited conditions.** The local-blur case is a synthetic surrogate; the operation set is not a clinical or adversarial threat model. “Benign” image operations still violate exact RGB integrity.
4. **Latency environment.** Returned Python timings are implementation- and environment-specific; hardware and technical-repeat evidence are insufficient for deployment claims.
5. **No total-system comparison.** Trust establishment, key distribution, update/query costs, storage replication, network transmission, and end-to-end operational workflows are outside the comparison.
6. **No confirmatory external cohort.** PH2 is not treated as clean confirmation; the closed historical holdout is not analyzed. A future confirmatory study requires a new provenance-audited cohort and frozen protocol.
7. **Novelty unresolved.** The cryptographic and finite-field components are established ingredients; related medical-image integrity and watermarking systems require a primary-source comparison before any novelty statement.
8. **Submission context incomplete.** ISBI 2027 is a venue candidate, not an author-approved choice. The CFP version checked on 19 October 2026 lists an archival four-page deadline of 26 October 2026 and a one-page, non-published abstract deadline of 1 February 2027. Author/supervisor approval, final format rules, data-use permission, and artifact requirements still need confirmation.

## 7. Conclusion

In the returned validation records, bounded289 reduced detached evidence size relative to complete 4- and 8-pixel digest grids, but required substantially more setup and verification time and abstained from fine localization on all seven global-operation conditions. On the two localized conditions it matched Full4’s 4-pixel map metrics; Full8 traded spatial precision for lower byte and time costs. The evidence therefore supports a multi-objective engineering trade-off—not a single winner, a clinical claim, or a new cryptographic construction. Because the result is receipt-audited rather than independently replayed, the next paper-level decision is whether authorized provenance and independent reproduction can be established. If not, the manuscript must remain explicitly a return-audit report, and venue fit must be judged on that narrower contribution.

## 8. Required gates before submission

- Independently replay the v1 validation protocol from authorized source inputs, or downgrade the work to a return-audit study and justify that evidence standard for the chosen venue. Keep the closed holdout inaccessible.
- Reconcile provenance and source-image permissions; report exact preparation and execution environment, code hashes, and trusted-key source.
- Complete a primary-source literature matrix for signed manifests, block localization, syndrome-based reconciliation, medical-image watermarking, and relevant learned methods.
- Decide whether the paper is a systems/measurement evaluation or a methods contribution. The current evidence supports only the former candidate.
- Freeze a new confirmatory protocol/cohort if generalization is required; do not reuse the closed holdout or describe validation intervals as test performance.
- Prepare a release inventory that excludes medical pixels, credentials, private keys, restricted weights, and unscreened result archives.

## 9. Reproducibility record

Primary local evidence references:

- `deliverables/ISBI2027_ABSTRACT_DRAFT_AND_VENUE_FIT.md` — provisional venue assessment and a one-page abstract draft; not submitted or author-approved.
- `deliverables/verification-evidence/adapted-validation500-v1/analysis.json` — receipt-audit summary and paired image-bootstrap results.
- `deliverables/verification-evidence/adapted-validation500-v1/metrics.csv` — per-condition/method summary.
- `deliverables/track_a_returned_validation_summary.csv` — compact returned-results table used for the displayed means.
- `deliverables/track_a_serialized_costs.csv` — exact packet-size comparisons, including configurations that were calculations only.
- `deliverables/track_a_tradeoff_figure.svg` — vector visualization built from the returned audit summary; regenerate with `.venv/bin/python scripts/build_track_a_conference_figure.py`.
- `scripts/build_track_a_conference_figure.py` — deterministic, standard-library-only figure source; it reads no image pixels and performs no inference.
- `src/binary_signed_grid.py`, `src/bounded_syndrome.py`, `src/index_syndrome.py`, and `src/sparse_refinement.py` — implementation details; code inspection is not an independent security audit.
- `scripts/review_adapted_validation.py` — return-review implementation. The new v2 validation notebook and runner are a separate protocol and do not reproduce these v1 results.

No medical pixels are included in this manuscript draft. No new results were generated while preparing it.

## References

1. Josefsson S, Liusvaara I. *Edwards-Curve Digital Signature Algorithm (EdDSA).* RFC 8032, 2017.
2. National Institute of Standards and Technology. *Secure Hash Standard (SHS).* FIPS PUB 180-4, 2015.
3. Khaldi A, Zermi N, Moad MS, Boukhamla A, Kafi MR, Sahu AK. *Explainable and proactive fragile watermarking for medical deepfake detection.* Intelligent Systems with Applications. 2026;31:200684. doi:10.1016/j.iswa.2026.200684. Own-words reference notes: `project-context/papers/PFF-WM_REFERENCE_NOTES.md` (copyrighted full-text removed from the repository on 2026-12-16).
4. *Pathology-Aware Adaptive Watermarking for Text-Driven Medical Image Synthesis (MedSign).* arXiv:2503.08346v1. `https://arxiv.org/abs/2503.08346` (project evidence ledger records abstract/introduction review; full review remains pending).
5. **To complete:** primary-source references for signed image manifests, sparse/syndrome localization, EditGuard, and ROI/RONI systems. Verify exact bibliographic details and compare methods rather than importing novelty statements from secondary summaries.
