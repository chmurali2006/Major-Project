# ISBI 2027 venue fit and one-page abstract draft

**Decision status:** recommended near-term candidate, not a user/author-approved submission. No submission has been made. This memo uses the official ISBI 2027 CFP version available on the project date; confirm that the organizers have not issued an amendment before any submission.

## Venue decision

**Candidate:** IEEE International Symposium on Biomedical Imaging (ISBI) 2027, one-page abstract/poster route.

**Why it is the closest near-term fit:** the project evaluates image integrity and localization on dermoscopic RGB images, and the CFP includes computational/statistical image processing and analysis and trustworthy AI in imaging. However, this is a security/systems measurement study rather than a conventional imaging algorithm paper; fit is plausible but not assured.

**Do not target the archival four-page track on the current record.** The official CFP version available for this decision gives 26 October 2026 as the four-page paper deadline and says accepted papers are published in IEEE Xplore. On 19 October 2026 this is only one week away, while independent replay, provenance/permission review, complete primary-source related work, and author/venue approval are unresolved. Rushing an archival submission would not make the evidence stronger. The same CFP lists a one-page abstract deadline of 1 February 2027 and says those abstracts are not published; this is the more defensible path if the project owner and supervisor approve the venue and data-use disclosures.

This is a recommendation, not a claim that ISBI is the only suitable venue. A security conference could be a better topical home only after a threat model, trust architecture, and security-related prior-art review are made central. The current evidence does not support a security-proof claim.

## One-page abstract draft

### Detached integrity evidence under a localization budget: a returned validation study on dermoscopic images

**Background:** Image integrity and localization are separate requirements. Complete signed tile digests provide spatially explicit mismatch evidence, whereas bounded syndrome evidence can reduce sidecar size but may fail to return a fine map. The practical trade-off among storage, verification time, and localization coverage should be reported jointly.

**Objective:** To characterize this trade-off for three detached RGB evidence configurations under localized edits and common image transformations.

**Methods:** We receipt-audited a returned study of 500 adapted-ISIC validation images represented at 512 × 512 RGB resolution. Each image had 10 conditions, including intact images, 32 × 32 copy and local-blur-surrogate edits, JPEG recompression, resizing, contrast changes, and Gaussian filtering. The evaluated records comprised complete SHA-256 tile digests at 4 × 4 (Full4) and 8 × 8 (Full8) pixels and a signed GF(2^16) syndrome configuration bounded at 289 changed tiles (bounded289). Outcomes included serialized bytes, verification time, fine-map availability, and available-map pixel IoU. Bootstrap resampling used images, not patients. The review checked returned rows, packet signatures, maps, and arithmetic; it did not independently replay transformations from source pixels or authenticate the returned key issuer.

**Results:** bounded289 used 18,620 bytes/image, 96.45% fewer than Full4 and 85.81% fewer than Full8. On Copy32, all three methods returned maps for 500/500 images; Full4 and bounded289 mean available-map IoU was 0.8373, compared with 0.6797 for Full8. On the local-blur surrogate, respective IoUs were 0.7946, 0.7946, and 0.6436. bounded289 verification averaged 1.87 s/image on Copy32 versus 0.0567 s for Full4. It returned no fine maps on any of 3,500 records across seven global-operation conditions, although integrity failure was reported; Full4 and Full8 returned maps for all corresponding records.

**Conclusion:** In this returned validation record, compact evidence reduced storage but incurred higher verification time and operation-dependent localization abstention. The findings are validation/development evidence, not an independent replay, patient-level inference, clinical validation, or evidence that one format is universally preferable. A separate provenance-reviewed reproduction is required before stronger claims.

## Editorial notes—not part of the abstract submission

- The abstract is deliberately limited to the returned v1 three-method study. The local v2 notebook adds Full16/Full32 but has not been run on medical images; it is not the source of these results.
- The returned public key is not independently tied to an organizational signer. Do not call its signature check independent issuer authentication.
- Exact RGB difference is the target. The 32 × 32 local blur is a surrogate, not verified lesion removal; JPEG/resize/contrast/filtering still constitute integrity changes under this contract.
- The cohort is validation/development evidence. The image bootstrap does not establish patient independence. No holdout or PH2 result is included.
- Before even the one-page route: confirm source-image terms, approved data-use scope, abstract authorship, supervisor approval, and whether reporting a receipt-audited result is acceptable for the planned poster. No raw images, private key, or result archives should be submitted.
- If the paper needs an archival contribution, defer the deadline rather than imply that missing replay, provenance, or novelty work is complete.

## Official call checked

- IEEE ISBI 2027 official call for papers, version available on 19 October 2026: [CFP PDF](https://confcats-event-sessions.s3.us-east-1.amazonaws.com/isbi27/isbi27-cfp_web-03.pdf). It lists the four-page paper deadline as 26 October 2026, the one-page abstract deadline as 1 February 2027, and specifies the one-page abstracts are not published. It lists computational/statistical image processing and analysis and trustworthy AI in imaging among topics.
