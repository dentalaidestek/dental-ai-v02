# Vision Motor — Baseline vs. Current State Report

**Branch:** `ai-motor/10-kaggle-vision-20261227` (from verified `origin/main` = `adcfe0601b`, V102)
**Report date:** 2026-12-27 · **Author:** Kaggle/Vision AI team (Team 10)

---

## 1. What "baseline" means here (and what it does NOT mean)

Two different lines exist in this project and they must never be conflated:

1. **Test-data / ground-truth preparation line** — `training/DentalAI_Baseline_AutoTest.ipynb` +
   `training/baseline_test_harness.py`. It **does not train anything**. It locks a balanced
   15-positive/15-negative holdout per target, hashes every image (SHA-256), enforces
   patient-level split hygiene, runs the **production inference path**
   (`structured_vision_payload`), and computes TP/FN/TN/FP, sensitivity, specificity,
   Wilson 95% lower bounds and localization (IoU 0.20/0.50) rates.
2. **Training line** — `training/vision48_specialists.py` (Track A: Kaggle 31-class → 10 helper
   classes; Track B: Zenodo 14-class → 6 classes; YOLO11s @960, resumable, CUDA-only) plus the
   Kaggle account's retained evaluation history (the "80x80" line).

**Verified status of each line on 2026-12-27:**

| Line | Where it actually ran | Retained state | Training performed? |
|---|---|---|---|
| Baseline test builder | Repo notebook (Vision48 targets) | No retained Kaggle output (API 404 on outputs for all 6 kernels) | N/A (never trains) |
| 80x80 GT control/eval | Kaggle kernels (`dentalai-80x80-v4-2-continue` + `notebookb310108292`) | **Embedded V4 artifact inside the kernel source** (150,020 bytes zip, decoded & analyzed) | N/A (evaluation) |
| Vision48 specialist training | `vision48_specialists.py` (Colab Drive workspace default) | **No checkpoint exists in any reachable location** (repo, releases, Kaggle outputs checked) | **Not verified as ever completed — no artifact exists** |

> The 80x80 line covers 80 canonical targets = 48 panoramic + 9 bitewing + 1 periapical (PAI)
> + 22 intraoral — exactly the same coverage lists the repo notebook enforces.

## 2. Verified historical baseline (real numbers, V4 embedded artifact, run 2026-09-22/23)

Locked pool: **570 cases / 564 unique SHA-256**, exclusions recorded in
`state/holdout_exclusion_sha256.txt`. Decisions over 80 targets:
**ACCEPT 1 · TRAIN 16 · TEST_DATA_INSUFFICIENT 62 · HISTORICAL_TESTED_ARTIFACT_REQUIRED 1**.
The 17 targets with real 30-case test results (machine-readable copy:
`evaluation/vision/kaggle_run_history_report.json`):

| Modality | Finding | TP | FN | TN | FP | Sensitivity | Specificity | Decision |
|---|---|---|---|---|---|---|---|---|
| INTRAORAL | VISIBLE_CARIES | 14 | 1 | 8 | 7 | 0.9333 | 0.5333 | TRAIN |
| INTRAORAL | GINGIVAL_INFLAMMATION | 12 | 3 | 15 | 0 | 0.8000 | 1.0000 | TRAIN |
| INTRAORAL | TOOTH_DISCOLORATION | 13 | 2 | 15 | 0 | 0.8667 | 1.0000 | **ACCEPT** |
| INTRAORAL | ORAL_ULCER_CANDIDATE | 13 | 2 | 15 | 0 | 0.8667 | 1.0000 | TRAIN |
| PANORAMIC | RESIDUAL_ROOT | 0 | 15 | 15 | 0 | 0.0000 | 1.0000 | TRAIN |
| PANORAMIC | ORTHODONTIC_APPLIANCE | 0 | 15 | 15 | 0 | 0.0000 | 1.0000 | TRAIN |
| PANORAMIC | MISSING_TOOTH | 2 | 13 | 15 | 0 | 0.1333 | 1.0000 | TRAIN |
| PANORAMIC | IMPACTED_TOOTH | 13 | 2 | 12 | 3 | 0.8667 | 0.8000 | TRAIN |
| PANORAMIC | FILLING | 10 | 5 | 15 | 0 | 0.6667 | 1.0000 | TRAIN |
| PANORAMIC | CROWN | 9 | 6 | 10 | 5 | 0.6000 | 0.6667 | TRAIN |
| PANORAMIC | IMPLANT | 14 | 1 | 15 | 0 | 0.9333 | 1.0000 | TRAIN |
| PANORAMIC | ROOT_CANAL_TREATED | 10 | 5 | 14 | 1 | 0.6667 | 0.9333 | TRAIN |
| PANORAMIC | ENDO_POST | 0 | 15 | 15 | 0 | 0.0000 | 1.0000 | TRAIN |
| PANORAMIC | CARIES | 8 | 7 | 11 | 4 | 0.5333 | 0.7333 | TRAIN |
| PANORAMIC | PERIAPICAL_RADIOLUCENCY | 2 | 13 | 15 | 0 | 0.1333 | 1.0000 | TRAIN |
| PANORAMIC | TOOTH_FRACTURE | 0 | 15 | 15 | 0 | 0.0000 | 1.0000 | TRAIN |
| PANORAMIC | SUPERNUMERARY_TOOTH | 0 | 15 | 15 | 0 | 0.0000 | 1.0000 | TRAIN |

Interpretation notes (facts, not excuses):

- Targets with TP=0 (RESIDUAL_ROOT, ENDO_POST, TOOTH_FRACTURE, ORTHODONTIC_APPLIANCE,
  SUPERNUMERARY_TOOTH) depend on helper/control motors (`yolo31`/`tvem`) that were **not
  present at runtime** in that pass (`not_downloaded` execution status). The zero scores
  reflect missing optional weights, **not** a trained-and-failed model.
- TRAIN decisions at ≥13/15 sensitivity were still TRAIN because localization GT, where
  present, had to be ≥0.80 and was 0.0 in that run (observed `localization_rate` fields).
- **15+15 is a screening sample.** Per project rules it is not clinical proof; per-target
  `ACCEPT` requires ≥13/15 on both sides **and** ≥0.80 localization when GT boxes exist.
- `training_leakage_audit = UNKNOWN_NO_TRAIN_MANIFEST`: at that time **no training manifest
  existed** to hash-compare against the holdout. This remains an open obligation for the
  training line (see blockers).

## 3. Current production state (verified on this branch, 2026-12-27)

- **Pinned production checkpoints — SHA-256 verified by re-download (all 3 match the
  manifest):** see `evaluation/vision/production_model_checkpoint_manifest.json`.
  - `motor1_fdi` = `YOLOv11x-seg.pt` (124,978,401 B, release `vision-model-v1`) — FDI motor
  - `findings9` = `YOLO26_Dental_Findings_9.pt` (44,110,553 B, release `vision-findings9-v1`)
  - `impacted_tooth` = `OralGuard_Impacted.pt` (52,062,546 B, release `vision-impacted-v1`)
- **Canonical catalog:** 48 panoramic findings, every one with an implemented motor strategy
  (`registry48`), a validation lane (`validation_matrix`) and a Turkish clinical label.
- **Runtime-validated baseline:** the pinned 9 direct findings + FDI numbering (the same set
  the V4 artifact exercised). Everything else is `UNVALIDATED_IMPLEMENTED_STRATEGY` and is
  exposed as such by the new evidence bundle adapter.
- **Production fusion policy (verified in `pipeline.py`):** weak candidates (0.02–0.50) are
  rescued only by a second independent motor (same code, IoU ≥0.20, conf ≥0.05; FILLING
  additionally requires conf ≥0.30); scores are never averaged; derived motors consume only
  released evidence.
- **Modal inference service is live** (cold 18.35 s, warm median 3.41 s/call (calls 2–5; overall median incl. cold 3.48 s) —
  `evaluation/vision/modal_latency_measurements.json`). Wire envelope confirmed:
  `fdi / findings9 / oralguard4 / impacted / modality`.

## 4. What changed on this branch (old → new comparison)

| Area | Before (main `adcfe060`) | After (this branch) | Evidence |
|---|---|---|---|
| Mounted Kaggle inputs in baseline notebook | Flat-name hints only (`ATTACHED_HINTS`); nested `/kaggle/input/datasets/<owner>/<slug>` layout unsupported | Mounted-input discovery runs **before** network resolvers; 3 mounted sources wired (incl. 2 new catalog entries) | `tests/test_baseline_notebook.py` green; ported from verified branch `fix/kaggle-baseline-mounted-gt` (4deda57) |
| COCO-only attached datasets | Ignored (no `data.yaml` → 0 cases) | COCO adapter merges exact-class positives/negatives before canonical mapping | new notebook cell; `parse_attached_coco` |
| Figshare DOI source (`brar_pan_periodontal`) | Catalog entry existed, resolver did not; live probe of the DOI worked, notebook could not acquire it | Non-blocking Figshare resolver (article API + safe extract) | ported from verified branch `fix/kaggle-source-resolver` (ec9da4e); live API 200 on 2026-12-27 |
| Catalog | 35 sources, 80x80 continuation sources absent | 43 sources incl. 8 continuation sources with **verified live access + licenses** (2 CC0, 3 Apache-2.0, 1 CC-BY-NC-SA flagged, 2 unknown flagged) | `training/source_catalog.py` + `evaluation/vision/data_source_access_report.json` |
| Harness correctness | No unit tests (only string greps) | 10 real unit tests on synthetic images prove dedup, patient-polarity separation, hash mismatch detection, leakage guard, balanced selection, confusion+IoU math | `tests/test_baseline_test_harness.py` — 10 passed |
| Evidence for other teams | Vision findings handed over with no bundle contract | `vision_service/clinical_evidence_bundle.py` adapter: per-finding modality/code/score/box/polygon/model+checkpoint SHA/image source/uncertainty/verification status/unsupported classes; `is_definitive_diagnosis=false` enforced | `tests/test_clinical_evidence_bundle.py` — 10 passed |
| Pipeline hygiene | Dead anatomy block inside `_detector_outputs` referenced out-of-scope `teeth` and swallowed a NameError on every primary motor call | Removed; real anatomy extraction stays in `analyze_panorama` | code inspection + full test suite green |

## 5. Model comparison conclusion (honest)

- **No new candidate model was trained in this iteration and none existed to compare.**
  The only reachable checkpoints are the three pinned production releases above; all three
  are SHA-256-verified byte-identical to their manifests.
- Therefore there is **no "old vs. new model" comparison to run on the same locked pool**:
  the pool for a future comparison is preserved by the 80x80 exclusion set (564 hashes) and
  the repo harness's `compare_reports(before, after, contract)` gate, which refuses to
  compare unless the locked hash set is identical.
- The path to a legitimate comparison is: run the vision48 specialist training
  (`vision48_specialists.py`) to completion on the existing Kaggle GPU quota, export
  `best.pt` + SHA-256 + `data.yaml` + mAP50/mAP50-95, then re-run the **same locked pool**
  with `compare_reports`. Until that artifact exists, any "improved model" claim is false.
