# Independent Test Results — Vision Branch `ai-motor/10-kaggle-vision-20261227`

All commands below were executed on 2026-12-27 in the build sandbox against this exact
branch (base: `origin/main` = `adcfe0601b`). Outputs are the real captured outputs, not
projections.

## 1. Python unit/integration suite — 34/34 PASSED

Command:

```bash
python3 -m pytest tests/test_vision_registry.py tests/test_baseline_notebook.py \
  tests/test_tooth_evidence.py tests/test_clinical_evidence_bundle.py \
  tests/test_baseline_test_harness.py -v
```

Real captured output (tail):

```
tests/test_vision_registry.py::VisionRegistryTests::test_catalog_is_exactly_48 PASSED [  2%]
tests/test_vision_registry.py::VisionRegistryTests::test_every_catalog_finding_has_an_implemented_motor_strategy PASSED [  5%]
tests/test_vision_registry.py::VisionRegistryTests::test_known_ready_model_labels_map_without_class0_guessing PASSED [  8%]
tests/test_vision_registry.py::VisionRegistryTests::test_noncommercial_or_unknown_optional_sources_are_license_blockers PASSED [ 11%]
tests/test_vision_registry.py::test_optional_sources_have_real_locations PASSED [ 14%]
tests/test_vision_registry.py::VisionRegistryTests::test_pinned_assets_have_sha256 PASSED [ 17%]
tests/test_vision_registry.py::test_pinned_baseline_is_nine_and_not_misreported_as_48 PASSED [ 20%]
tests/test_vision_registry.py::test_validation_matrix_covers_every_finding_exactly_once PASSED [ 23%]
tests/test_baseline_notebook.py::test_baseline_notebook_is_valid_python PASSED [ 26%]
tests/test_baseline_notebook.py::test_harness_has_leakage_guards PASSED [ 29%]
tests/test_tooth_evidence.py::test_multimodal_same_finding_fuses_without_score_math PASSED [ 32%]
tests/test_tooth_evidence.py::test_wrong_tooth_and_rejected_are_excluded PASSED [ 35%]
tests/test_tooth_evidence.py::test_unassigned_pai_is_not_guessed_onto_selected_tooth PASSED [ 38%]
tests/test_tooth_evidence.py::test_tooth_record_and_manual_context_are_preserved PASSED [ 41%]
tests/test_clinical_evidence_bundle.py::ClinicalEvidenceBundleTests::test_bundle_wraps_payload_without_losing_fields PASSED [ 44%]
tests/test_clinical_evidence_bundle.py::ClinicalEvidenceBundleTests::test_every_48_code_maps_to_a_known_verification_status PASSED [ 47%]
tests/test_clinical_evidence_bundle.py::ClinicalEvidenceBundleTests::test_license_gate_reports_non_commercial_blockers PASSED [ 50%]
tests/test_clinical_evidence_bundle.py::ClinicalEvidenceBundleTests::test_motor_alias_resolves_pinned_checkpoint PASSED [ 52%]
tests/test_clinical_evidence_bundle.py::ClinicalEvidenceBundleTests::test_never_presents_definitive_diagnosis PASSED [ 55%]
tests/test_clinical_evidence_bundle.py::ClinicalEvidenceBundleTests::test_single_image_dict_also_accepted PASSED [ 58%]
tests/test_clinical_evidence_bundle.py::ClinicalEvidenceBundleTests::test_teeth_carry_pinned_fdi_checkpoint_identity PASSED [ 61%]
tests/test_clinical_evidence_bundle.py::ClinicalEvidenceBundleTests::test_uncertainty_high_below_display_threshold PASSED [ 64%]
tests/test_clinical_evidence_bundle.py::ClinicalEvidenceBundleTests::test_unsupported_and_unresolved_classes_are_explicit PASSED [ 67%]
tests/test_clinical_evidence_bundle.py::ClinicalEvidenceBundleTests::test_verification_status_matches_validation_lanes PASSED [ 70%]
tests/test_baseline_test_harness.py::HarnessGuardTests::test_balanced_select_rejects_patient_overlap_across_polarity PASSED [ 73%]
tests/test_baseline_test_harness.py::HarnessGuardTests::test_balanced_select_requires_target_counts PASSED [ 76%]
tests/test_baseline_test_harness.py::HarnessGuardTests::test_bbox_iou_math PASSED [ 79%]
tests/test_baseline_test_harness.py::HarnessGuardTests::test_case_key_stable PASSED [ 82%]
tests/test_baseline_test_harness.py::HarnessGuardTests::test_evaluate_target_counts_confusion_and_localization PASSED [ 85%]
tests/test_baseline_test_harness.py::HarnessGuardTests::test_lock_cases_blocks_same_patient_opposite_polarity PASSED [ 88%]
tests/test_baseline_test_harness.py::HarnessGuardTests::test_lock_cases_hashes_and_copies PASSED [ 91%]
tests/test_baseline_test_harness.py::HarnessGuardTests::test_lock_cases_rejects_duplicate_content PASSED [ 94%]
tests/test_baseline_test_harness.py::HarnessGuardTests::test_training_pool_clean_guards_leakage PASSED [ 97%]
tests/test_baseline_test_harness.py::HarnessGuardTests::test_validate_locked_pool_detects_hash_mismatch PASSED [100%]
============================== 34 passed in 0.47s ==============================
```

Scope note: these are **code-level and pipeline-level** tests (catalog/registry consistency,
notebook validity, evidence bundle schema, harness guard behavior). They are **not** clinical
performance tests. Clinical/screening performance numbers come only from the locked-pool
runs recorded in `kaggle_run_history_report.json` (historical) and future runs.

## 2. Production checkpoint integrity — 3/3 SHA-256 MATCH

Command pattern (executed for each of the three release assets):

```bash
curl -sL -H "Authorization: Bearer $GH_PAT" -o <asset> \
  "https://github.com/dentalaidestek/dental-ai-v02/releases/download/<tag>/<asset>"
sha256sum <asset>
```

Real captured output:

```
c3303656e72ede3f3d3229e58b2da276448fa204046d3e7a11e13f4d77bc723a  OralGuard_Impacted.pt      == manifest c3303656…  MATCH
8070505857f354aae4f18bf621b9b79f0e3b48a2904e44f57a2bc598ed692849  YOLO26_Dental_Findings_9.pt == manifest 80705058…  MATCH
2d0c07b878e9f9730eb845a901e85abf3535d49cf4034d2246592f76201ac8af  YOLOv11x-seg.pt            == manifest 2d0c07b8…  MATCH
```

Full details: `evaluation/vision/production_model_checkpoint_manifest.json`.

## 3. Live Modal inference service — reachable, envelope verified

Command (real run):

```bash
curl -s -o /dev/null -w "HTTP %{http_code}" -X POST \
  "https://dentalaidestek--dental-ai-inference-api.modal.run/infer?modality=PANORAMIC" \
  -H "Content-Type: application/octet-stream" --data-binary "x"   # -> HTTP 422 (route exists; empty body validation)
```

Latency smoke (synthetic 800x400 grayscale PNG, 5 sequential POSTs — transport/latency
measurement only, NOT clinical validation):

```
attempt 1: HTTP 200 in 18.35s   (cold start)
attempt 2: HTTP 200 in  3.59s
attempt 3: HTTP 200 in  3.34s
attempt 4: HTTP 200 in  3.15s
attempt 5: HTTP 200 in  3.48s   -> warm median (calls 2-5) 3.41 s/call; overall median incl. cold 3.48 s
response keys: fdi, findings9, oralguard4, impacted, modality
```

Files: `evaluation/vision/modal_latency_measurements.json`,
`evaluation/vision/modal_smoke_response.json`.

## 4. Data source access verification — live probes, 2026-12-27

Command entry point:

```bash
python3 /home/z/my-project/scripts/verify_data_sources.py   # + follow-up re-probes
```

Result: **21 / 35 catalog sources verified accessible**; every non-accessible source carries
the exact reason (Roboflow bot-gate 403, HF rate-limit 429, Zenodo restricted files, DOI
404). Full machine-readable report:
`evaluation/vision/data_source_access_report.json`.

## 5. Kaggle account state verification (token-authenticated API)

Verified real, on the record (`evaluation/vision/kaggle_run_history_report.json`):

- Kaggle credential valid (account: `cihanakak47`).
- 6 kernels inventoried with roles; the 80x80 continuation kernel's source pulled and its
  embedded V4 artifact decoded (SHA-256 recorded).
- `kernels/status` + `kernels/output` returned 404 for all kernels on 2026-12-27: **no
  retained server-side run outputs** — the embedded artifact IS the retained state.
- V4 artifact: 570 locked cases / 564 unique hashes, decisions ACCEPT 1 / TRAIN 16 /
  TEST_DATA_INSUFFICIENT 62 / HISTORICAL 1, per-target confusion matrices extracted
  (see baseline_vs_current_report.md).

## 6. What was NOT run (and is not claimed)

- **No model training was performed or verified as completed.** No vision48 specialist
  checkpoint exists in any reachable location.
- **No clinical validation was performed.** The Modal smoke used a synthetic non-clinical
  image; the historical 15+15 numbers remain screening-level evidence.
- `tests/test_tooth_surface_status.py` and other app-level suites requiring `sqlalchemy`
  were not run in this sandbox (dependency not installed); they are unrelated to this
  branch's changes (no app/ inference-contract file was modified except add-only additions).
