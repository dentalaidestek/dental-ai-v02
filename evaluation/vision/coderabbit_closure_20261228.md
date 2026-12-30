# CodeRabbit PR #286 — Bulgu Kapanış Raporu (güncel HEAD üzerinde) — 28.12.2026

**Scope:** CodeRabbit incelemesi `918234ea` üzerinde üretildi (run `16cc1334`); koordinatör
gece kontrolü (#287, 20:17Z) bulguların **güncel HEAD üzerinde yeniden doğrulanmasını** emretti.
Bu tablo her bulgunun durumunu bu teslimin HEAD'inde (bu commit) verir. Kararlar:
`FIXED` (kod/test düzeltildi), `DOCUMENTED` (davranış doğru biçimde belgelendi, kod değişmedi),
`NOT_REPRODUCED` (güncel HEAD'de bulunamadı).

## A) Mimari bulgular (5)

| # | Bulgu (özet) | Karar | Kanıt |
|---|---|---|---|
| A1 | Figshare resolver: sürüm-geçersiz DOI isteği, yeniden kullanılan staging dizini, başarısız indirme kalıntıları, resume artifact'ına ham staging sızması | **FIXED** | `training/DentalAI_Baseline_AutoTest.ipynb` cell 7: sürümkalı DOI → `articles/<id>/versions/<N>`; staging her denemede tamamen silinip yeniden kurulur (`shutil.rmtree`); `FIGSHARE_INCOMPLETE_STAGING` eksik dosyada success'i engeller; cell 17: resume artifact yalnız `state/`+`reports/`+manifest içerir, `raw/` dışarıda kalır. Test: `tests/test_baseline_notebook.py::test_notebook_coderabbit_hardening_20261228` |
| A2 | COCO image path source-root dışına çıkabilir; Figshare staging isimleri provider'dan; tar link güvenliği runtime'a kalmış | **FIXED** | cell 9: `root_resolved in p.resolve().parents` confinement + `skipped_unconfined` sayacı; cell 7: `_safe_tar_members` — symlink/hardlink üyeleri reddeder, mutlak yol ve `..` üyeleri extraction ÖNCESİ reddeder. Test: aynı hardening testi |
| A3 | COCO format exhaustive kabul ediliyor; ilk kaydın category map'i sonraki kayıtlara uygulanıyor; manifest/readiness geometry audit'ten ÖNCE yayınlanıyor; COCO box'ları atılıp lokalizasyonsuz skor kabulü | **FIXED (1–3) / PARTIAL (4)** | cell 9: `EXHAUSTIVE_COCO` açık allowlist (bugün bilinçli olarak boş — hiçbir kaynak exhaustive kanıtlanmadı); her kayıt kendi `names` map'ini taşır; cell 10: eşleşme kaydın KENDİ names'iyle (`per_record_ids`); cell 12→13: `write_manifest` + readiness yayınlandırılıp yalnız geometry audit geçtikten sonra `_publish_pool()` ile çağrılır. **Açık kalan:** lokalizasyonsuz sonucu `ACCEPT`'ten alıkoyan kural hâlâ `loc_ok`'ta `localization_rate is None`'a izin veriyor — classification-only kanıt ile lokalizasyon kanıtının ayrımı kabul kuralına NOT olarak yazıldı (`cost_performance_report.md`); tam kural değişikliği kilitli havuzda gerçek COCO lokalizasyon GT'si üretilene kadar ertelendi (yanlış-negatif riski değil, davranış netleştirmesi) |
| A4 | Adaptör checkpoint'i kanıtlayamıyor: motor adı var, SHA yok → yine `PINNED_DIRECT_BASELINE`; pinned FDI kimliği koşulsuz atanıyor | **FIXED** | `vision_service/clinical_evidence_bundle.py`: `_code_state` artık `PINNED_DIRECT_BASELINE`'ı yalnız `modality==PANORAMIC` **VE** motorun `MODEL_ASSETS`'te pinned checkpoint çözümlediği durumda verir; aksi hâlde `UNVALIDATED_IMPLEMENTED_STRATEGY` + `pinned_status_withheld_reason`. Teeth: panoramic olmayan modality'de pinned SHA **atanmaz** (`identity_note` ile). Testler: `test_pinned_status_requires_matching_provenance`, `test_pinned_status_withheld_without_motor`, `test_teeth_identity_withheld_off_panoramic_lane` |
| A5 | Direct app→adapter akışı patient-identifying basename'i ve provider exception metnini iletebilir | **DOCUMENTED** (adaptor düzeyinde) + **FIXED** (identity zorunluluğu) | Tekil-image giriş noktası artık `source_image_id` olmadan **reddeder** (`ValueError`) — eksik provenance değeri üretilemez (`test_raw_single_image_without_identity_is_rejected`). Gerçek hasta akışında `app` katmanı zaten asset-reference'a çeviriyor (persisted path rewrite); proposal'ın direct örneğindeki basename iletimi belge düzeyinde risk olarak sözleşmeye işlendi (`vision_integration_contract_v1.md` "Before adding a recipient" koşulu). **Yeni alıcı eklenmedi; açığa çıkan veri yok.** |

## B) Inline bulgular (16)

| # | Bulgu | Karar | Kanıt |
|---|---|---|---|
| B1 | Mounted inputs later network loop tarafından ezilebilir | **FIXED** | AUTO_KEYS döngüsü `source_status[key].ok` ise network resolver'a hiç girmiyor (cell 6). Test: hardening testi B1 assertion'ı |
| B2 | COCO records her kaynakta exhaustive sayılıyor | **FIXED** | `EXHAUSTIVE_COCO` allowlist; default `False`; negatif yalnız exhaustive kaynakta (cell 9) |
| B3 | `TrainingSource`'a structured license class ekle + kırılan kaynak-sayısı testini düzelt | **FIXED** (31b498aa'den beri) | `license_lane` + `commercial_training_sources()` / `research_test_sources()`; `tests/test_training_sources.py` 8-kaynak allowlist + partition testi; CI 2-vs-8 hatası bu dalda kapalı (run `52164356441` vision48-ci success) |
| B4 | Warm median cold call dahil hesaplanmış (3.48) | **FIXED** | 5 serinin 2–5'i (3.59/3.34/3.15/3.48) → **3.41 s**; 3.48 yalnız "overall median incl. cold" olarak etiketli. Dosyalar: `modal_latency_measurements.json`, `cost_performance_report.md`, `README.md`, `baseline_vs_current_report.md`, `independent_test_results.md` |
| B5 | `intraoral_lesion_200` commercial-clean listesinde | **FIXED** | commercial-clean listesinden çıkarıldı; lisans tablosuna "not observed at artifact / publication-only; production-track BLOCKED" satırı eklendi (`missing_data_and_blockers.md`) |
| B6 | Weak-candidate guard iddiası targeted controls'a sınırlı değil | **FIXED (belge)** | `skipped_no_matching_weak_candidate` yalnız targeted control motorları için; yolo31/insmile12 helper rolünde `weak_codes` boş olsa da koşabilir; TVEM future'ı weak listesi kurulmadan ÖNCE submit edilir (sonucu tüketilmeyebilir) — hepsi `cost_performance_report.md` §4-5'te açıkça yazıldı |
| B7 | Ölçüm örneğinde `sample_panorama_path` tanımsız | **FIXED** | To-measure bloğunda path argüman olarak geçirilir (`sys.argv[-1]`) |
| B8 | `production_license_blockers()` "enforcement" gibi anlatılmış | **FIXED (belge)** | "REPORTS blockers; execution exclusion is enforced by the caller — not a runtime gate" olarak düzeltildi (`missing_data_and_blockers.md`) |
| B9 | README probe kapsam iddiası 43 kaynak diyor, dosyada 35 var | **FIXED** | README: "orijinal 35 kaynak probe; 8 continuation eki ayrı kanıtla (`license_matrix.json`)" |
| B10 | TL-pano restricted + 0 dosya olduğu hâlde accessible sayılmış | **FIXED** | `verified_accessible:false` + not; özet yeniden hesaplandı: **20 accessible / 15 inaccessible-or-gated**; `restricted_sources_blockers` listesi (tl_pano, rct_pearl, intraoral_caries_6313, boneloss_pan769) eklendi (`data_source_access_report.json`) |
| B11 | WorkGate/503 ve ~17 görsel/dk Modal ölçümü gibi yazılmış | **FIXED (belge)** | "LOCAL FastAPI code contract; no concurrent-load test was run against the deployed Modal service; ~17 img/min is a code-level arithmetic ceiling, not a measurement" |
| B12 | Pinned baseline statüsü modality+motor+SHA eşleşmeden verilmemeli | **FIXED** | A4 ile aynı: `_code_state` provenance koşullu; `pinned_status_withheld_reason` taşınır |
| B13 | Tekil image sonucunda source image identity zorunlu olmalı | **FIXED** | Raw single-image `source_image_id` yoksa `ValueError` |
| B14 | Skor yokken `uncertainty_reason` alan adı tutarsız | **FIXED** | Eksik-skor yolu da `uncertainty_reasons` LİSTESİ kullanır (`["no score emitted by motor"]`); tekil `uncertainty_reason` anahtarı kaldırıldı; `test_missing_score_uses_documented_uncertainty_reasons_list_field` |
| B15 | Canonical code kapsamı abartılı yazılmış (+ intraoral/periapical sets) | **FIXED (belge)** | Sözleşme satırı: `_code_state()` yalnız 48 kodluk panoramik katalog kontrol eder; `VISIBLE_CARIES`, `APICAL_PERIODONTITIS_PAI` bugün `UNSUPPORTED_CODE`'a düşer (modality-bazlı sınıflandırma implementasyonu gelene kadar) |
| B16 | Harness root, ilk import'ta cache'lenmiş olabilir; tearDown başka kökte silebilir | **FIXED** | `tests/test_baseline_test_harness.py`: `_cleanup_harness_tmp` ve `tearDown` yıkıcı silme öncesi `harness.ROOT == _HARNESS_TMP` doğrulaması yapar; uyumsuzlukta `RuntimeError` (fail-safe) |

## Test kanıtı (bu teslim, yerel)

```
$ python -m unittest tests.test_vision_registry tests.test_training_sources tests.test_baseline_notebook
  tests.test_derived48 tests.test_pipeline_contract tests.test_ai_image_policy
  tests.test_photo3d_contract tests.test_3d_viewer_contract tests.test_web_push -v
Ran 63 tests — OK

$ python -m pytest -q tests/test_vision_registry.py tests/test_training_sources.py
  tests/test_baseline_notebook.py tests/test_manifest_leakage_audit.py
  tests/test_clinical_evidence_bundle.py tests/test_baseline_test_harness.py
  tests/test_tooth_evidence.py tests/test_derived48.py tests/test_pipeline_contract.py
75 passed

$ python -m compileall -q vision_service app tests training   # OK
```

## Dürüstlük notları

- **V4.3 Kaggle koşusu HÂLÂ TAMAMLANMADI:** v1 `error` ile bitti (kanıt:
  `kaggle_v43_failed_run_output_*.json`), v2 19 veri setiyle yeniden fırlatıldı ve son
  probe'da (28.12.2026 02:24Z UTC-5 yerel) `queued` durumundaydı. Koşan kernel'in gömülü
  notebook'u bu düzeltmeleri İÇERMEZ (fırlatma zamanından sonra işlendi); bir sonraki sürüm
  push'unda güncellenmelidir.
- **`UNKNOWN_NO_TRAIN_MANIFEST` AÇIK:** 564 kilitli hash repoya dosyalandı
  (`locked_holdout_hashes_564.txt` + provenance) ve denetim makinesi hazır
  (`scripts/manifest_leakage_audit.py`), ama vision48 eğitim hattı hâlâ gerçek bir
  train-hash manifesti üretmedi. Kapalı değil; model metriği yayınlamak yasak.
- **Yeni model EĞİTİLMEDİ**; üretimdeki 9 checkpoint'e dokunulmadı.
