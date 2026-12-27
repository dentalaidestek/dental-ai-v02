# Vision / Kaggle Team Evaluation Index (`evaluation/vision/`)

Branch `ai-motor/10-kaggle-vision-20261227` · base `origin/main` @ `adcfe0601b` (V102) · 2026-12-27

| File | What it contains | How it was produced |
|---|---|---|
| `baseline_vs_current_report.md` | Verified historical baseline (80x80 V4 artifact, 17 targets, real confusion matrices) vs. current production state; old→new comparison table; honest "no new model trained" conclusion | Embedded Kaggle artifact decoded + repo analysis + live verification |
| `kaggle_run_history_report.json` | Machine-readable Kaggle account state: kernel inventory, embedded artifact SHA-256, run summary, 17 per-target results, locked-pool stats | Kaggle API (token-authenticated) pull + decode, 2026-12-27 |
| `production_model_checkpoint_manifest.json` | 3 pinned production checkpoints with sizes, roles, class maps, and **re-downloaded SHA-256 verification (3/3 match)**; optional-model license table | GitHub Releases download + `sha256sum` |
| `data_source_access_report.json` | All 43 catalog sources: live access probes, observed licenses, non-accessible reasons (Roboflow 403 bot-gate, HF 429, restricted Zenodo, DOI 404) | Live HTTP/API probes 2026-12-27 (`scripts/verify_data_sources.py` pattern) |
| `independent_test_results.md` | Real captured test outputs: 34/34 pytest PASSED, 3/3 SHA-256 match, live Modal latency, Kaggle API verification, and explicit "what was NOT run" | pytest -v capture + curl measurements |
| `modal_latency_measurements.json` + `modal_smoke_response.json` | 5-call latency series (cold 18.35 s, warm median 3.48 s) + response envelope of the live inference service | Live POSTs against the Modal endpoint |
| `vision_integration_contract_v1.md` | PROPOSAL v1 of the vision-side ClinicalEvidenceBundle (add-only adapter, `is_definitive_diagnosis=false`, verification statuses, unsupported/unresolved surfacing) + open items for Team 00 | Field list from the coordination brief; adapter in `vision_service/clinical_evidence_bundle.py` |
| `kaggle_v43_launch.json` | **CORRECTED (schema 2):** the V4.3 continuation kernel was prepared but **NOT actually pushed/launched** — the original schema-1 "queued" claim was premature (kernel_id was a copy of the V4.2 id, timestamp was a placeholder). Includes exact re-launch steps and evidence for/against. | Team re-verification pass, 2026-12-27 |
| `consolidated_report_20261228.md` | **Consolidated cross-team report:** V4.3 launch correction, Team 00 bridge mismatch found+fixed (findings alias + review_state), full briefing checklist status, remaining blockers | Cross-team audit of branches 00/20/30 + issue #287, 2026-12-28 |
| `license_matrix.json` | **Lisans matrisi** (#287 emri): 43 kaynak edinilebilirlik katmanı + lisans şeridi + havuz kararı; NC/Unknown ticari eğitim havuzuna giremez | source_catalog.py live checks 2026-12-27 + scripts/license_matrix.py 2026-12-28 |
| `scripts/../scripts/manifest_leakage_audit.py` | **Sızıntı denetim aracı**: eğitim görüntü manifesti ↔ 564 kilitli holdout hash karşılaştırması; LEAKAGE_FREE olmadan UNKNOWN_NO_TRAIN_MANIFEST kapanamaz | #287 ZORUNLU İŞ TAKİBİ emri, 2026-12-28 |
| `status_response_20261228.md` | **ZORUNLU İŞ TAKİBİ yanıtı** (5 madde formatı) + Ekip 00/20/30 talimatları | #287 24-saat yanıt yükümlülüğü, 2026-12-28 |
| `missing_data_and_blockers.md` | DATA_INSUFFICIENT target groups, license/commercial blockers (L0), access blockers, process blockers, prioritized next steps | Aggregation of the verified evidence files |

Key code deliverables on this branch (outside this folder):

- `vision_service/clinical_evidence_bundle.py` + `tests/test_clinical_evidence_bundle.py` (10 tests)
- `tests/test_baseline_test_harness.py` (10 tests, first real unit tests of the locked-pool guards)
- `training/DentalAI_Baseline_AutoTest.ipynb` — 3 verified ports (mounted-input discovery, COCO adapter, Figshare resolver)
- `training/source_catalog.py` — 8 new continuation sources, licenses verified live
- `vision_service/pipeline.py` — dead-code removal in `_detector_outputs` (out-of-scope `teeth` NameError was swallowed on every call)

Rules honored: heavy model files are **not** committed to Git (they live in GitHub
Releases with verified SHA-256); no production contract (Modal/web/mobile) was modified;
vision findings are always evidence with uncertainty, never diagnoses.
