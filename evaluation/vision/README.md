# Vision / Kaggle Team Evaluation Index (`evaluation/vision/`)

Branch `ai-motor/10-kaggle-vision-20261227` · base `origin/main` @ `adcfe0601b` (V102) · 2026-12-27

| File | What it contains | How it was produced |
|---|---|---|
| `baseline_vs_current_report.md` | Verified historical baseline (80x80 V4 artifact, 17 targets, real confusion matrices) vs. current production state; old→new comparison table; honest "no new model trained" conclusion | Embedded Kaggle artifact decoded + repo analysis + live verification |
| `kaggle_run_history_report.json` | Machine-readable Kaggle account state: kernel inventory, embedded artifact SHA-256, run summary, 17 per-target results, locked-pool stats | Kaggle API (token-authenticated) pull + decode, 2026-12-27 |
| `production_model_checkpoint_manifest.json` | 3 pinned production checkpoints with sizes, roles, class maps, and **re-downloaded SHA-256 verification (3/3 match)**; optional-model license table | GitHub Releases download + `sha256sum` |
| `data_source_access_report.json` | Live access probes for the **original 35 catalog sources** (21 verified accessible at probe time; reasons for all others: Roboflow 403 bot-gate, HF 429, restricted Zenodo, DOI 404). The 8 continuation additions added later to the 43-source catalog are NOT covered by this probe file; their access/license evidence lives in `license_matrix.json` (2026-12-28) | Live HTTP/API probes 2026-12-27 (`scripts/verify_data_sources.py` pattern) |
| `independent_test_results.md` | Real captured test outputs: 34/34 pytest PASSED, 3/3 SHA-256 match, live Modal latency, Kaggle API verification, and explicit "what was NOT run" | pytest -v capture + curl measurements |
| `modal_latency_measurements.json` + `modal_smoke_response.json` | 5-call latency series (cold 18.35 s; warm median **3.41 s** = calls 2–5, overall median incl. cold 3.48 s) + response envelope of the live inference service | Live POSTs against the Modal endpoint |
| `vision_integration_contract_v1.md` | PROPOSAL v1 of the vision-side ClinicalEvidenceBundle (add-only adapter, `is_definitive_diagnosis=false`, verification statuses, unsupported/unresolved surfacing) + open items for Team 00 | Field list from the coordination brief; adapter in `vision_service/clinical_evidence_bundle.py` |
| `kaggle_v43_launch.json` | **Schema 3 — RUN DISCOVERY:** the V4.3 continuation kernel IS RUNNING on Kaggle (API-proven 2026-12-27T19:43:00Z; version 1, T4, private). Includes the full honesty chain: retracted schema-1 "queued" claim → schema-2 "not launched" correction (with one evidence item retracted: the pull-endpoint id is not kernel-unique) → live running discovery. | Authenticated Kaggle API probes + content-identity verification |
| `kaggle_v43_status_probe.json` | **Live API evidence pack:** status/list/pull probe outputs, endpoint-semantics notes (list vs pull lastRunTime discrepancy documented), running-notebook content identity (9/9 source cells byte-identical to the prepared content), embedded-artifact identity (sha256 `550a94f5…`), launch-actor timeline (pushed between 17:45Z and 19:39:26Z by an actor outside this session). | Authenticated Kaggle API, 2026-12-27T19:43:00Z |
| `locked_holdout_hashes_564.txt` + `.provenance.json` | **The 564 locked holdout SHA-256 hashes, filed** (570-case/564-hash locked pool; file sha256 `6eec3372…`). Extracted from the RUNNING V4.3 kernel's embedded artifact; consumed by `scripts/manifest_leakage_audit.py`. | `scripts/extract_locked_holdout_hashes.py`, 2026-12-28 |
| `kaggle_v43_failure_analysis_v1.md` + `kaggle_v43_failed_run_output_*.json` | **v1 failure analysis:** locked-pool guard fired (17/525 preserved) because only 5/19 datasets were attached; real run log + run_summary/leakage/source_status evidence (sha256 recorded); v2 relaunched by team 10 with all 19 datasets. | Authenticated `kernels/output` fetch, 2026-12-27T20:00Z |
| `scripts/../scripts/extract_locked_holdout_hashes.py` | Reproducible extractor: artifact zip → validated 564-hash file + provenance (count, hex, uniqueness, artifact sha256 match all enforced). | #287 "sen başlat" ilkesi, 2026-12-28 |
| `coderabbit_closure_20261228.md` | **CodeRabbit PR #286 bulgu kapanış tablosu** (5 mimari + 16 inline; her biri FIXED/DOCUMENTED kararı, dosya/satır ve test kanıtıyla; güncel HEAD'te yeniden doğrulandı) | #287 gece kontrolü emri (20:17Z), 2026-12-28 |
| `consolidated_report_20261228.md` | **Consolidated cross-team report:** V4.3 launch correction, Team 00 bridge mismatch found+fixed (findings alias + review_state), full briefing checklist status, remaining blockers | Cross-team audit of branches 00/20/30 + issue #287, 2026-12-28 |
| `license_matrix.json` | **Lisans matrisi** (#287 emri): 62 kaynak (43 + 19 yeni, 2026-12-28) edinilebilirlik katmanı + lisans şeridi + havuz kararı; NC/Unknown ticari eğitim havuzuna giremez | source_catalog.py live checks 2026-12-27 + scripts/license_matrix.py 2026-12-28 (regenerated) |
| `scripts/../scripts/manifest_leakage_audit.py` | **Sızıntı denetim aracı**: eğitim görüntü manifesti ↔ 564 kilitli holdout hash karşılaştırması; LEAKAGE_FREE olmadan UNKNOWN_NO_TRAIN_MANIFEST kapanamaz | #287 ZORUNLU İŞ TAKİBİ emri, 2026-12-28 |
| `status_response_20261228.md` | **ZORUNLU İŞ TAKİBİ yanıtı rev 2** (5 madde + çapraz kontrol raporu + Ekip 00/20/30 talimatları) — push tamamlandı, V4.3 RUNNING bulundu, 564 hash dosyalandı | #287 24-saat yanıt yükümlülüğü, 2026-12-28 |
| `missing_data_and_blockers.md` | DATA_INSUFFICIENT target groups, license/commercial blockers (L0), access blockers, process blockers, prioritized next steps | Aggregation of the verified evidence files |
| `data_source_access_report_v2.json` | **Owner-ordered missing-source research (2026-12-28):** 19 new live-probed sources for the DATA_INSUFFICIENT target groups (gingivitis pixel GT, dental plaque, pediatric OPG, jaw-lesion CBCT, periapical pixel sets, 1,667-pano YOLO export...), 2 datasets downloaded+content-verified (sha256 + class inventory), honest gap list (TMJ/dilaceration/endo-quality/PDL/peri-implant — no public source), restricted-source application paths | Live web/API research + real downloads, 2026-12-28 |
| `missing_sources_research_20261228.md` | New-source-to-missing-target mapping table, downloaded-dataset inventories, honest gaps, application paths, CI impact (19 passed; allowlist 8 unchanged), V4.3 queue status check | Aggregation of the v2 research session |

Key code deliverables on this branch (outside this folder):

- `vision_service/clinical_evidence_bundle.py` + `tests/test_clinical_evidence_bundle.py` (10 tests)
- `tests/test_baseline_test_harness.py` (10 tests, first real unit tests of the locked-pool guards)
- `training/DentalAI_Baseline_AutoTest.ipynb` — 3 verified ports (mounted-input discovery, COCO adapter, Figshare resolver)
- `training/source_catalog.py` — 8 new continuation sources, licenses verified live
- `vision_service/pipeline.py` — dead-code removal in `_detector_outputs` (out-of-scope `teeth` NameError was swallowed on every call)

Rules honored: heavy model files are **not** committed to Git (they live in GitHub
Releases with verified SHA-256); no production contract (Modal/web/mobile) was modified;
vision findings are always evidence with uncertainty, never diagnoses.
