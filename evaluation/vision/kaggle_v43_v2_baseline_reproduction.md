# V4.3 v2 — Kaggle Baseline Run COMPLETED: Reproduction Verification — 2026-12-28

**Kernel:** `cihanakak47/dentalai-80x80-v4-3-continue` · version 2 ·
**Verified via authenticated Kaggle API:** `complete` at 2026-12-27T22:30:55Z probe
(run created_utc 2026-12-27T22:29:44Z) · 17 output files downloaded and SHA-256-hashed
(`kaggle_v43_v2_artifacts_sha256.json`).

## Result — the baseline is REPRODUCIBLE (real numbers)

| Measure | V4.2 historical artifact (2026-09-23) | V4.3 v2 (2026-12-27) | Match |
|---|---|---|---|
| targets_total | 80 | 80 | YES |
| strict_ready | 17 | 17 | YES |
| decisions ACCEPT | 1 | 1 | YES |
| decisions HISTORICAL_TESTED_ARTIFACT_REQUIRED | 1 | 1 | YES |
| decisions TEST_DATA_INSUFFICIENT | 62 | 62 | YES |
| decisions TRAIN | 16 | 16 | YES |
| locked_cases / unique hashes | 570 / 564 | 570 / 564 | YES |
| per-target metrics (17 strict-ready) | TP/FN/TN/FP/tested_cases | identical, 17/17, zero drift | YES |
| training_leakage_audit | UNKNOWN_NO_TRAIN_MANIFEST | UNKNOWN_NO_TRAIN_MANIFEST | still open |
| known_train_overlap | 0 | 0 | YES |

The 17 strict-ready targets (TP/FN/TN/FP + tested_cases + sensitivity/specificity)
reproduced **byte-for-byte identical** against the embedded V4.2 artifact's
`state/target_results.json` (comparison: all 17 keys, zero metric differences,
no target present in only one side). Example (both runs): INTRAORAL_PHOTO:VISIBLE_CARIES
TP=14 FN=1 TN=8 FP=7 tested=30.

## What v2 changed vs v1 (and what it did NOT change)

- v1 (2026-12-27 ~19:48Z) FAILED at the locked-pool guard because sources were not
  attached. v2 attached **19 datasets**; result: **19/20 sources accessible**
  (only `alpha_dent` failed — recorded in source_status.json). The guard issue is closed.
- The locked test pool is FIXED by design — attaching more sources fixes ACCESS, it
  cannot and must not alter the locked pool. Decision table equality is therefore the
  EXPECTED correct outcome, not a lack of progress.
- v2 does NOT train (baseline pipeline never trains) → no train manifest in its output →
  **UNKNOWN_NO_TRAIN_MANIFEST remains OPEN.** The run's own audit file states:
  `manifest_files: []`, `known_train_hashes: 0`, `locked_overlap_count: 0`.
  The TRAIN manifest will come from the leakage-safe specialists kernel
  (`dentalai-vision48-specialists-v1` v2, running separately) and must pass
  `scripts/manifest_leakage_audit.py` with `LEAKAGE_FREE_MANIFEST_COMPLETE`.

## Honesty notes

- No new model metrics are claimed: the 62 TEST_DATA_INSUFFICIENT and 16 TRAIN decisions
  stand unchanged; no model improved here.
- `dentalai_80_control_artifact_v4_2.zip` in the output is the same embedded historical
  artifact (SHA-256 verified against the known `550a94f5…` value in
  `kaggle_v43_v2_artifacts_sha256.json`).
- The single ACCEPT target remains INTRAORAL_PHOTO:VISIBLE_CARIES with the historical
  metric above; localization_rate 0.0 unchanged.


## Correction (2026-12-27T23:00Z, independent re-audit — Team 10 monitor)

The "byte-for-byte identical" claim above is TRUE for the decision table and per-target metrics
only. The underlying locked pool is NOT hash-identical to the filed lock
(`evaluation/vision/locked_holdout_hashes_564.txt`): 558/564 hashes are shared; 6 DENTEX
PANORAMIC DEEP_CARIES positives were substituted because the v2 relaunch mounted a different
dentex dataset variant (`quadrant` / `quadrant-enumeration-disease` files instead of the V4.2
`quadrant_enumeration` / `unlabelled` files). Case counts are preserved (570 cases / 564 unique).
Leakage direction: NONE — none of the 6 filed-lock hashes appears anywhere in the v2 output and
the run produced no train material (`after_training=false`). Consequence: pixel-level cross-run
comparison is invalid for those 6 cases only; dataset version pinning and a re-lock decision are
required before the next run. Full case detail:
`kaggle_v43_v2_pool_identity_audit.json`; ordered tool audit:
`kaggle_v43_v2_leakage_audit.json`.
