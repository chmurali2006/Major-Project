# PFF-WM reference notes (own-words summary)

**Bibliographic citation:** Khaldi, Amine; Zermi, Narima; Moad, Med Sayah; Boukhamla,
Akram; Kafi, Med Redouane; Sahu, Aditya Kumar. "Explainable and proactive fragile
watermarking for medical deepfake detection." *Intelligent Systems with Applications*,
vol. 31, art. 200684, 2026. DOI: [10.1016/j.iswa.2026.200684](https://doi.org/10.1016/j.iswa.2026.200684).
Also indexed as ScienceDirect PII S2667305326000591.

**Status of these notes:** an original summary written for this repository's reference,
not a verbatim extraction. The third-party full-text PDF and extracted text
(`PFF-WM_Khaldi_2026.pdf`, `pff-wm.txt`) were removed from the public repository on
2026-12-16 because they are copyrighted full-text material. Do not re-upload them;
consult the publisher for the full text.

## Key method notes (in our own words)

PFF-WM ("Proactive Forensic Fragile Watermarking") is a medical-image watermarking
scheme aimed at deepfake and tamper detection in clinical imaging. As described in
the published abstract and indexing records, its construction combines:

- a **fragile wavelet-domain watermark**, designed so that any modification of the
  marked image disturbs the embedded signal;
- an **attention-guided semi-robust DCT watermark**, which is intended to survive
  common benign transformations (e.g. compression) while still flagging tampering;
- an **autoencoder-based detector** that reconstructs the watermark signal from the
  image under test;
- a **clinical-impact explainability layer**, which relates watermark detection to
  classifier behaviour and is presented as a way to explain how the marking affects
  diagnostic models.

## Reported results (as quoted from the published record)

The paper reports, on ISIC 2019 among other corpora, a watermark **detection accuracy
of 97.6%** and a **tamper-localisation IoU of 83.2%**. These are the published
headline figures; this repository does not reproduce or independently verify them.

## Why this reference matters to this project

- PFF-WM is the closest published rival to this project's *embedded* watermarking
  direction (fragile marking + tamper localisation + clinical-impact explanation),
  and it is cited in `paper/02_related_work.tex` accordingly.
- The repository's own **detached** integrity line (Ed25519 tile-manifest / RGB-HMAC
  protocol v2) is explicitly **not** a reproduction of PFF-WM. Comparisons must be
  limited to matched protocols, mask definitions, sampling, model-selection rules,
  and metric granularity (see `docs/LITERATURE.md`).
- Generic diagnostic-aware watermarking is already covered by this prior art; any
  novelty claim for the embedded direction must be established feature-by-feature
  against PFF-WM and the other cited watermarking lines (WAM, EditGuard, OmniGuard,
  MedSign).
