# Vision48 Specialist Training — v2 COMPLETED (real metrics, leakage-audited) — 2026-12-28

**Kernel:** `cihanakak47/dentalai-vision48-specialists-v1` · **version 2** ·
complete @ ~2026-12-28T01:40Z (authenticated probe), wall-clock ≈ 165 min.
Hardware: Tesla T4 (T4x2 machine, CUDA device 15360 MiB total / 14912 MiB visible),
4 CPU cores, torch 2.11.0+cu130, ultralytics 8.4.263, Python 3.13.
Both tracks ran the full 80 epochs (no early stop; patience 15 never triggered).

## Leakage discipline — enforced and PASSED (the core of this run)

- Embedded holdout `locked_holdout_hashes_564.txt` SHA-256 `6eec3372…` (== repo provenance).
- **Track A: 347 locked-pool images EXCLUDED** (243 train / 70 valid / 34 test) before training;
  final train manifest = 2958 images, **intersection with the 564 locked hashes = 0**.
- Track B: 0 exclusions (Zenodo source does not overlap the locked pool), manifest 1152 images,
  **intersection = 0**.
- In-kernel fail-closed audit refused any intersection>0 (`HOLDOUT_LEAK` path); none fired.
- Repo-side audit: `scripts/manifest_leakage_audit.py --train-manifest … --holdout …`
  (verdict JSONs filed beside this file; required verdict `LEAKAGE_FREE_MANIFEST_COMPLETE`).

## Track A — kaggle31 → 10 specialist classes (yolo11s @ 960, batch 4, 80 epochs)

Prepared pool (after exclusion): train 2222 pos + 222 neg · valid 404 · test 110.
Annotations (train): BONE_LOSS_GENERIC 2554 · RESIDUAL_ROOT 1940 · MANDIBULAR_CANAL_HELPER 488 ·
ORTHO union 372 · ENDO_POST 235 · PRIMARY_TOOTH_HELPER 115 · CYST_HELPER 4 · TOOTH_FRACTURE 5 ·
ROOT_RESORPTION_GENERIC 3 · BONE_DEFECT_HELPER 1.

**best.pt metrics (valid split, 404 img / 1118 boxes):**

| Class | img | boxes | P | R | mAP50 | mAP50-95 |
|---|---|---|---|---|---|---|
| all | 404 | 1118 | 0.63 | 0.541 | **0.509** | **0.253** |
| RESIDUAL_ROOT | 172 | 405 | 0.685 | 0.756 | **0.735** | 0.337 |
| ORTHODONTIC_APPLIANCE | 22 | 38 | 0.481 | 0.895 | **0.640** | 0.323 |
| BONE_LOSS_GENERIC | 201 | 459 | 0.627 | 0.366 | **0.492** | 0.229 |

**Per-class honesty:** only 3 of 10 classes have meaningful validation support. The other seven
(TOOTH_FRACTURE 5, ROOT_RESORPTION_GENERIC 3, CYST_HELPER 4, BONE_DEFECT_HELPER 1,
PRIMARY_TOOTH_HELPER 36-img, MANDIBULAR_CANAL_HELPER, ENDO_POST) are
**DATA_INSUFFICIENT per class** — their absence from the final table is a data fact, not a
model failure; more sources are required before any per-class claim.

## Track B — Zenodo14 → 6 classes (yolo11s @ 960, batch 4, 80 epochs)

Prepared pool: train 916 pos + 92 neg · valid 94 · test 50.

**best.pt metrics (valid split, 94 img / 546 boxes):**

| Class | img | boxes | P | R | mAP50 | mAP50-95 |
|---|---|---|---|---|---|---|
| all | 94 | 546 | 0.502 | 0.380 | **0.376** | **0.161** |
| RESIDUAL_ROOT | 43 | 171 | 0.680 | 0.633 | **0.626** | 0.248 |
| ORTHODONTIC_APPLIANCE | 18 | 51 | 0.513 | 0.490 | **0.453** | 0.209 |
| FURCATION_BONE_LOSS | 15 | 23 | 0.409 | 0.348 | **0.338** | 0.113 |
| APICAL_SURGERY | 1 | 4 | 0.614 | 0.250 | 0.352 | 0.204 (support = 1 image — not a claim) |
| BONE_LOSS_GENERIC | 49 | 297 | 0.314 | 0.185 | **0.142** | 0.042 |
| ROOT_RESORPTION_GENERIC | — | 0 valid boxes | not listed | | | (DATA_INSUFFICIENT) |

## Artifacts (SHA-256 in `kaggle_specialists_v2_artifacts_sha256.json`)

- `vision48_training/export/vision48_core31_best.pt` (Track A best)
- `vision48_training/export/vision48_zenodo14_best.pt` (Track B best)
- per-track train manifests + holdout exclusions + `vision48_training_manifest.json`

## What this run IS and IS NOT (honest scope)

- IS: the first real, leakage-audited specialist training run of this program; produces two
  trained checkpoints with measured mAP on their own held-out validation splits; closes the
  "no vision48 specialist checkpoint exists anywhere" gap with artifacts + hashes.
- IS NOT: a clinical-quality claim; NOT a locked-pool evaluation of the new models (that is the
  next step: run the SAME 564-hash locked pool through the new best.pt files and
  `compare_reports` old-vs-new); NOT production (nothing deployed, Modal untouched,
  3 pinned production checkpoints unchanged).
- UNKNOWN_NO_TRAIN_MANIFEST: for the specialist training line it CLOSES with the audited
  manifests (intersection=0). Any future model comparison must still re-run
  `manifest_leakage_audit.py` on new training material.
