# AI-MOTOR — Unified Clinical Engine Entegrasyon Raporu

- **Tarih:** 2026-12-28
- **Branch:** `ai-motor/00-integration-coordinator-20261227` (taban: `origin/main` @ `adcfe06`, V102)
- **Koordinasyon issue'su:** #287 — "[AI-MOTOR] DentalAI Unified Clinical Engine"
- **Durum:** Shadow-only. Feature flag `DENTAL_UNIFIED_ENGINE_ENABLED` **varsayılan KAPALI**. Production API'sine trafiş yönlendirilmedi; main'e merge yok; canlı sağlayıcı değişimi yok; hasta dosyası/diş şeması/tedavi planına yazma yok.

Bu rapor dört ekibin (00 Koordinasyon, 10 Kaggle Vision, 20 Specialist/Academic, 30 Voice Clinical) ortak sözleşmesini, mevcut sistemlerle birleşme noktalarını, gerçek test kanıtlarını ve eksik kalan işleri dürüstçe listeler. Uydurma başarı oranı ve kanıtlanmamış kapasite iddiası içermez.

---

## 1. Mimari envanter özeti (gerçek kod okunarak)

Taban `adcfe06` (V102). Birleşme noktaları:

| Bileşen | Modül | Sözleşme |
| --- | --- | --- |
| Klinik LLM | `app/ai_provider.py` | Gemini text-only; piksel gönderilmez; `redact_direct_identifiers`; `reservation("gemini", model)` bütçe; token xray_trace |
| Görsel motor | `vision_service/*`, `app/vision_llm_context.py` | YOLO motor aileleri; Modal `/infer?modality=...`; `_slim_result` zarfı (`finding_code, tooth_fdi, confidence, candidate_only, bbox, polygon, review_state`); `MODEL_ASSETS` SHA-pinned |
| Uzmanlık yönlendirme | `app/clinical_rag_router.py` | `route_clinical_case`: 13 uzmanlık, canonical signals, [IMAGE]/[TEXT]/[BOTH] bulgu etiketleri, AI-önce/lexical-fallback, 30 dk cache |
| RAG kaynakları | `dental_rag/` | lokal knowledge_base + specialty_router (tek uzmanlık listesi) |
| Academic V2 | `app/study_ai_v2.py`, `study_retrieval_v2.py` | kaynak-grounded üretim, ProviderTarget bütçeleri |
| Sesli muayene | `app/voice_exam_core.py`, `voice_exam_clinical.py`, `voice_exam_final.py`, `voice_exam_review_provider.py` | fact alanları + birebir alıntı ankorlaması (`patient_quote in field.value`, `source_quote in excerpts`), çelişki tespiti, tek sınırlı Claude review |
| Durable işler | `app/work_jobs.py`, `work_worker.py` | `VISION/PRELIMINARY/FINAL/LEGACY_INDEX`; `owner_user_id` izolasyonu; dedupe; lease/heartbeat |
| Bütçe | `app/provider_budget.py` | gün/ay sayaç + in-flight slot; `DENTAL_PROVIDER_MAX_INFLIGHT=4` |
| Final analiz | `app/main.py::_run_final_analysis` | persisted vision → RAG context → `ask_ai(FINAL_RESPONSE_SCHEMA)` → `_publish_clinical_result` |

**Sonuç:** ikinci bir RAG/provider/OCR/worker/DB katmanı kurulmadı. `ClinicalEvidenceBundle` mevcut alan isimlerini birebir taşır; görsel model ile LLM tek model olarak gösterilmez — görsel kanıt `candidate_only` işaretli bağımsız kanıt, LLM yalnız orkestratörün sentez bileşenidir.

## 2. Ortak veri sözleşmesi — ClinicalEvidenceBundle

**Dosya:** `app/clinical_evidence_bundle.py` · şema sürümü `1.1.0` · `bundle_json_schema()` ile JSON Schema üretimi.

| Kavram | Model | Zorunlu ayrımlar |
| --- | --- | --- |
| Encounter | `EncounterContext` | opak anonim `case_ref` (boşluk/kimlik reddi), `schema_version`, `data_version` |
| Klinik olgu | `ClinicalFact` | `negated`, konuşmacı, kaynak, birebir `quote`, `confidence` 0–1, **`verification`** |
| Doğrulama ayrımı | `FactVerification` | `model_generated` ⊥ `patient_stated`/`clinician_verified` (kümeler kesişmez; doğrulanmış transcript olgusu boş alıntıyla kurulamaz) |
| Hasta bağlamı | `PatientContext` | anamnez/hastalık/alerji/ilaç+doz/geçmiş+planlı işlem; **kimlik alanı tanımsız** |
| Görsel kanıt | `VisionEvidence` | canonical `finding_code`, `model_version`, skor, bbox/segment, `candidate_only`, `review_state` |
| Uzman değerlendirme | `SpecialistAssessment` | 13 uzmanlıktan biri; kaynaklı `EvidenceUnit`(source_id+birebir alıntı); `abstain` dayanak taşımaz |
| Literatür | `LiteratureEvidence` | kaynak kimliği, yayın/erişim tarihi, belge türü, pasaj, kanıt seviyesi, `clinical_use` |
| Motor çıktısı | `EngineResult` | adaylar, eksik bilgi, sorular, uyarılar, kaynaklar, `abstain/uncertain/support`; **`physician_review_required` kapatılamaz** |
| İz | `ResourceTrace` | sağlayıcı çağrıları, token, latency, fallback, tahmini maliyet |

**PII guard:** `bundle_pii_violations` (pydantic öncesi) + model düzeyinde derin doğrulama. Ad/soyad etiketi, telefon, TC, e-posta reddedilir; hata mesajına PII değeri yazılmaz (yalnız kategori).

## 3. Adaptörler (`app/unified_engine_adapters.py`)

| Adaptör | Kaynak → Hedef | Korunan sözleşme |
| --- | --- | --- |
| `from_voice_exam` | voice fields + approved_anamnesis → `ClinicalFact[]` | `first_name/last_name` asla taşınmaz; `edited=True`→clinician_verified; alıntı→patient_stated; alıntısız→model_generated; onaylı anamnez `quote==""` (yapılandırılmış anamnez, transcript kopyası gitmez) |
| `medication_statements_from_value` | ilaç metni → `MedicationStatement` | uydurma ilaç/doz yok; eşleşmeyen metin fact olarak kalır |
| `from_vision_payload` | persisted vision payload → `VisionEvidence[]` | kodsuz/FDI-dışı bulgu taşınmaz (uydurma yok); `candidate_only`/`review_state` birebir |
| `specialties_from_route` | `route_clinical_case` → uzman listesi | tek uzmanlık listesi; ≤5 üst sınır; boşsa güvenli varsayılan |
| `literature_from_references` | `retrieve()` refs → `LiteratureEvidence` | `clinical_use=false` taşınır ama klinik kullanıma kapalı kalır |
| `from_claude_review` | `finalize()` → `EngineResult` katkısı | clinical_items→aday; questions→sorular; contradictions→uyarılar |
| `from_legacy_analysis` | FINAL_RESPONSE_SCHEMA → `EngineResult` | dürüst karşılaştırma: legacy **kaynaksız** (`source_ids=[]`) |

## 4. Orkestratör (`app/unified_clinical_engine.py`)

Girdi (bundle) → doğrulama → uzman seçimi (route, ≤`MAX_SPECIALIST_CEILING`=5; "20 uzman çalıştırma" kuralı) → **TEK retrieval** (tüm uzmanlar paylaşır) → çoklu uzman değerlendirmesi → deterministik kaynak uygunluğu (birebir alıntı pasaj içinde; kaynaksız `support` → `uncertain`) + çelişki tespiti (alan bazlı pozitif/olumsuz + uzman raporları) → final sentez (aday, soru, uyarı) → tam yeniden doğrulama (PII dahil).

- `LLMSpecialistAgent`: `ask_fn(prompt, schema)` enjekte edilir; sağlayıcı bütçesi/azaltma mevcut altyapıdadır (ikinci bütçe katmanı yok).
- Ajan hatası → o uzman `abstain` olur; retrieval hatası → izli fallback, mevcut kaynaklarla devam.
- **Yazma yok:** `assess_case` girdi bundle'ını değiştirmez (test edilir), DB'ye/kuyruğa/API'ye dokunmaz.
- `run_shadow(...)`: eski akış + Claude + yeni motoru aynı vaka üzerinde karşılaştırır; production akışının hiçbir çıktısı değişmez.

## 5. Shadow test harness

**CLI:** `scripts/unified_engine_shadow.py`
```
python scripts/unified_engine_shadow.py --case tests/fixtures/unified_engine_case.json
python scripts/unified_engine_shadow.py --case <case.json> --legacy <legacy.json> --out <rapor.json>
python scripts/unified_engine_shadow.py --case <case.json> --live    # GEMINI_API_KEY gerekir
```
- Varsayılan **offline**: ağ çağrısı yok, deterministik stub (klinik performans iddiası değil).
- `--live`: mevcut `ai_provider.ask_ai` + `voice_exam_research.retrieve` üzerinden (redaksiyon+bütçe mevcut katmandan).
- Rapor yalnız `--out`/`artifacts/unified_engine/` altına yazılır; `app.main` import edilmez; `uploads/`'a dokunmaz (test edilir).

**Örnek offline koşu (fixture: sentetik warfarin+mikonazol vakası, 36 numaralı dişte aday radyolüsensi):**
```
[shadow] mod=offline vaka=case-shadow01 data_version=2
[shadow] eski akış: status=uncertain aday=2 kaynak=0
[shadow] claude   : status=uncertain aday=1 kaynak=1
[shadow] birleşik : status=support aday=2 kaynak=1
[shadow] iz: sağlayıcı çağrısı=2 retrieval_ms=None toplam_ms=0.2
[shadow] hekim onayı zorunlu: True
```
Kanıt dosyası: `artifacts/unified_engine/case-shadow01.shadow-report.json`. Karşılaştırma notu: eski akış kaynak bağlamaz; Claude adayı `patient_field→fact` ile ankrelenir; birleşik motor adayları `source_id`+birebir alıntıya bağlar. **Bu sentetik koşu klinik doğruluk kanıtı değildir.**

## 6. Ekip durumları ve entegrasyon sonuçları (2026-12-28, güncel)

| Ekip | Branch | Durum | Entegrasyon kararı |
| --- | --- | --- | --- |
| 10 — Kaggle Vision | `ai-motor/10-kaggle-vision-20261227` @ `918234e` (2 commit) | **Push edildi; cherry-pick ile entegre edildi** (`0173351`, `918234e`) | `evaluation/vision/` kanıtları + `vision_service/clinical_evidence_bundle.py` (vision-side PROPOSAL v1) alındı; çakışan test yolu `tests/test_vision_clinical_evidence_bundle_v1.py` olarak yeniden adlandırıldı (içerik birebir; hiçbir test silinmedi) |
| 20 — Specialist/Academic | `ai-motor/20-specialist-academic-20261227` @ `ad84f8d` (2 commit, PR #291 TASLAK) | **Push edildi; KONTROLLÜ MERGE ile entegre edildi** (`155c9f6`, merge-base `adcfe06`, 0 dosya çakışması, 135 dosya +150.660 satır) | `app/specialists/` 11 modül + `specialists_api` + `specialists_knowledge` paketi + `eval/benchmark` alındı. Merge incelemesinde 2 gerçek entegrasyon hatası bulundu ve `f2309c4`'te düzeltildi: (1) `work_jobs.enqueue` kind whitelist'i `SPECIALIST_LEARNING_SLICE`/`SPECIALIST_PACK_IMPORT`'ı tanımıyordu → admin uçları kuyruğa iş atamıyordu; (2) `source_identity` `SPECIALIST` resource_type'ını bilmiyordu → `RESOURCE_DELETED`. SPECIALTY_KEYS birleşme kararı: kanonik küme 13→23 anahtar (9 Ekip-20 uzmanlığı + public_health alias çifti); adaptör kalıcı KANONİK modda |
| 30 — Voice Clinical | `ai-motor/30-voice-clinical-20261227` @ `2a019e3` (3 commit) | **Push edildi; cherry-pick ile entegre edildi** (`ab8d4f1`, `8ddf5de`, `2a019e3`) | `ai_motor/` paketi (contracts v1.0-draft, shadow runner, 116 sentetik senaryo, 69 test) + `.gitignore` runs/ girdisi alındı; çakışma yok |
| 00 — Koordinasyon | `ai-motor/00-integration-coordinator-20261227` @ `f2309c4` | Sözleşme+adaptör+orkestratör+harness+testler+köprüler+üç ekibin entegrasyonu tamam | — |

**Üç sözleşme katmanı (koordinatör kararı):** master = `app/clinical_evidence_bundle.py` (şema 1.1.0); ekip 10 vision-side = `vision_service/clinical_evidence_bundle.py`; ekip 30 voice-side draft = `ai_motor/contracts.py`. Ekip modülleri DEĞİŞTİRİLMEDİ; `app/unified_engine_bridges.py` köprüleri master'a bağlar:
- `vision_evidence_from_team10_bundle`: canonical_finding_code→finding_code, prediction_score→score (0–1 clamp), model.release_tag→model_version, checkpoint_sha256→source_motor, verification_status→review_state; kodsuz/FDI-dışı girişler `unmapped` raporunda atılmaz.
- `facts_from_team30_bundle`: master şema **1.1.0**'a `FACT/CONTRADICTION/CLARIFICATION_QUESTION/MISSING_INFORMATION/RISK_FLAG`, `CURRENT/HISTORICAL/PLANNED/NEGATED/UNKNOWN`, PATIENT/CLINICIAN/FAMILY/OTHER_PERSON/UNKNOWN speaker, `speaker_attribution`, FDI tooth ve session-relative timestamp taşır. QUOTE_ANCHORED+PATIENT→patient_stated, CLINICIAN→clinician_verified, UNVERIFIED→model_generated, SOURCE_GROUNDED→RAG+model_generated; NEGATED hem `data_state` hem legacy `negated` alanında korunur. 1.0.0 payload'ları varsayılan alanlarla okunmaya devam eder; bilinmeyen enum veya geçersiz FDI sessizce çevrilmez, `unmapped` raporlanır.

**Kaggle model gerçeği (ekip 10 kanıtı, kabul/red kritik):**
- Kilitli 570 vaka / 564 hash; 80 hedefin **62'si TEST_DATA_INSUFFICIENT**; 17 hedefte gerçek 30-vaka sonucu; yalnız **1 ACCEPT** (TOOTH_DISCOLORATION, intraoral), 16 hedef TRAIN aşamasında.
- 3/3 pinned production checkpoint SHA-256 doğrulaması; 43 katalog kaynağı canlı yoklandı (21 erişilebilir); ticari lisans engelleri L0 olarak işaretlendi.
- 80x80 V4.3 Kaggle koşusu **başlatıldı ama tamamlanmadı** (asenkron T4; `LAUNCHED != COMPLETED`). Sonuç Kaggle API'sinden alınıp yeniden doğrulanmadan model "eğitildi/hazır" DENEMEZ; motor main'e alınmaz.
- Modal canlı gecikme: soğuk 18.35 sn / ılık medyan 3.48 sn (ölçüm kanıtı `evaluation/vision/modal_latency_measurements.json`).

**Ekip 30 shadow altyapısı:** `ai_motor/shadow_runner.py` flag kapalı (`ShadowNotEnabled`), 116 sentetik draft senaryo, karşılaştırma/raporlama modülleri, örnek koşu raporu `evaluation/ai_motor_shadow/sample_run_report.json`. `.gitignore`'a `evaluation/ai_motor_shadow/runs/` (lokal koşu çıktıları) eklendi.

**Ekip 20 gerçeği (merge incelemesi, 2026-12-28):**
- Ölçülmüş yönlendirme iyileştirmesi (kapalı sınav, anahtar repo dışı): top1 0,210→0,731; top3 0,264→0,897; e2e_hit@12 0,150→0,614; strict_hit@12 0,839 (değişmedi); gerileyen uzmanlık 0. Eski değerler bağımsız yeniden üretildi (0,8629/0,1259 birebir).
- Bilgi tabanı dürüst muhasebesi: 218 ham dosya; 9.367 tekil konu; 18.762 birim satırı; verified=0 (dürüst sayaç); "104.459 soru" şablon üretimidir — başarı sayılmaz.
- Tüm uçlar auth-gated; learning/pack admin-gated; `SPECIALIST_AGENTS_ENABLED=0` → 503. `render.yaml` 5 env hepsi KAPALI/bütçeli; `migrate.py` 9 additive tablo (advisory lock 71048246) — production migration ÇALIŞTIRILMADI.
- Canlı uçtan uca kalite (n=17, GLM-4-Plus) kayıtlı: pass 0 / partial 0,353 — bu ortamda sağlayıcı anahtarı yok, yenilenmedi; üretime önkoşul DEĞİLDİR.
- Merge incelemesinde 2 entegrasyon hatası bulundu (bkz. §6 tablo) ve düzeltildi; Ekip 20'nin kendi 71 testi bunları yakalayamamıştı (smoke yalnız 401/503 kontrol ediyordu).

## 7. Doğruluk ve klinik risk matrisi (kanıta dayalı, uydurmasız)

| Risk | Sınır | Kanıt/test |
| --- | --- | --- |
| Model, kesin tanı sahiplenir | `EngineResult.physician_review_required` kapatılamaz; aday çerçevesi | `test_physician_review_cannot_be_disabled`, `test_legacy_analysis_mapping_is_source_honest` |
| Model üretimi doğrulanmış bilgi gibi sunulur | `verification` ayrımı; prompt'ta MODEL_ÜRETMİ etiketi | `test_verification_separation`, `test_verification_mapping` |
| Uydurma görsel bulgu | kodsuz/FDI-dışı bulgu taşınmaz; `candidate_only` korunur | `test_vision_motor_not_invented`, `test_vision_findings_mapped_verbatim` |
| Kaynaksız uzman iddiası | birebir alıntı pasaj içinde; kaynaksız `support` düşürülür | `test_fabricated_evidence_rejected_and_downgraded` |
| `clinical_use=false` kaynağı klinik dayanak olur | `usable_for_clinical_use=False` → dayanak reddi | `test_literature_references_mapped` + `_validated_assessment` |
| PII sızıntısı | çift katman PII guard (ön tarama + model doğrulama) | `test_pii_*` (4), `test_engine_output_rejects_pii` |
| Production akışı bozulur | flag varsayılan kapalı; harness `app.main` import etmez; yazma yok | `test_flag_off_by_default`, `test_harness_never_imports_production_app_or_writes_uploads` |
| Maliyet patlaması | ≤5 uzman; vaka başına 1 retrieval; iz/kayıt | `test_specialist_count_capped`, `test_single_retrieval_shared_across_specialists` |

**Doğruluk oranı iddiası:** Yok. Kaggle modeli henüz eğitilmedi (ekip 10 branch açmadı); kilitli test seti ve skor tablosu gelmeden herhangi bir doğruluk/klinik güvenilirlik oranı yazılmaz. 60–69 bin eşzamanlı kullanıcı gibi kapasite iddiaları da yalnız gerçek yük testiyle yazılacaktır.

## 8. Provider/token/maliyet izi modeli

`ResourceTrace`: sağlayıcı, model, amaç, prompt/çıktı tokenı, latency, fallback, `estimated_cost_usd`; `retrieval_ms`/`vision_ms`/`orchestration_ms`/`total_latency_ms`. Mevcut `provider_budget.reservation` (gün/ay + in-flight) ve `xray_trace` token olayları yeniden kullanılır — ikinci bütçe sistemi kurulmaz. Offline örnek: 2 sağlayıcı çağrısı (1 retrieval + 1 uzman), toplam 0.2 ms simülasyon (gerçek latency canlı koşuda ölçülür; canlı koşu bu raporda iddia edilmez).

## 9. Regresyon ve güvenlik testleri — gerçek komut ve gerçek çıktı

Mevcut dosyalarda değişiklik yalnız 2: `vision_service/pipeline.py` (ekip 10: anatomy üretimi taşındı + `anatomy_contour_source` provenance eklendi — tahribatlı silme YOK; işlev korunuyor) ve `.gitignore` (ekip 30: lokal shadow koşu dizini). Koşulan gerçek komutlar (entegre ağaç, 2026-12-28):

```
$ python3 -m pytest -q tests/test_clinical_evidence_bundle.py tests/test_vision_clinical_evidence_bundle_v1.py \
      tests/test_unified_engine_adapters.py tests/test_unified_engine_bridges.py \
      tests/test_unified_clinical_engine.py tests/test_unified_engine_shadow.py \
      tests/test_ai_motor_adapters.py tests/test_ai_motor_bundle_adapter.py \
      tests/test_ai_motor_comparison.py tests/test_ai_motor_contracts.py \
      tests/test_ai_motor_reporting.py tests/test_ai_motor_safety.py \
      tests/test_ai_motor_shadow_runner.py tests/test_ai_motor_synthetic_cases.py \
      tests/test_vision_registry.py tests/test_baseline_notebook.py \
      tests/test_tooth_evidence.py tests/test_baseline_test_harness.py
170 passed in 1.46s          # üç ekibin tümü tek ağaçta (00: 67 + köprü 10; 10: 34; 30: 69)

$ python3 -m pytest -q tests/test_voice*.py            # CI voice-regression koleksiyonu (entegre ağaç)
727 passed, 258 warnings in 16.76s

$ env DATABASE_URL=sqlite:///<tmp>.db python3 -m pytest -q tests/test_ai_image_policy.py \
      tests/test_approved_anamnesis_migration.py tests/test_mobile_voice_workflow.py
31 passed, 52 warnings in 6.23s   # (push öncesi taban ağaçta koşuldu)

# — Ekip 20 merge'inden SONRA (2026-12-28, bu bölümün kanıtları) —
$ python3 -m pytest -q tests/test_specialists_core.py tests/test_specialists_learning.py \
      tests/test_specialist_backbone.py tests/test_examiner_integrity.py \
      tests/test_benchmark_integrity.py tests/test_clinical_evidence.py
71 passed in 5.89s                # Ekip 20'nin iddiası merge ağacında doğrulandı

$ python3 -m pytest -q tests/test_clinical_evidence_bundle.py tests/test_unified_clinical_engine.py \
      tests/test_unified_engine_adapters.py tests/test_unified_engine_bridges.py \
      tests/test_unified_engine_shadow.py tests/test_vision_clinical_evidence_bundle_v1.py
79 passed in 0.56s                # 00 paketi SPECIALTY_KEYS genişletmesiyle (26 sözleşme, +2 yeni)

$ python3 -m pytest -q tests/test_ai_motor_adapters.py tests/test_ai_motor_bundle_adapter.py \
      tests/test_ai_motor_comparison.py tests/test_ai_motor_contracts.py \
      tests/test_ai_motor_reporting.py tests/test_ai_motor_safety.py \
      tests/test_ai_motor_shadow_runner.py tests/test_ai_motor_synthetic_cases.py
69 passed in 0.73s                # Ekip 30 köprüleri merge sonrası da yeşil

$ python3 -m pytest -q tests/test_approved_anamnesis_migration.py \
      tests/test_approved_anamnesis_postgres_concurrency.py
14 passed, 1 skipped in 2.36s     # migration sözleşmeleri bozulmadı

$ python3 -m pytest -q tests/test_ci_concurrency_contract.py \
      tests/test_mobile_clinical_workflow.py tests/test_mobile_academic_workflow.py
27 passed in 6.32s                # kuyruk izolasyonu + mobil klinik/akademik akışları bozulmadı

$ env SPECIALIST_AGENTS_ENABLED=0 python3 -m <app bootstrap smoke>
POST /specialists/ask (anonim, gövdeli): 503 "Uzmanlık ajanları bu dağıtımda kapalı."
GET  /specialists/status (anonim): 401 · POST /specialists/learning/run: 401 · POST /specialists/pack/import: 401
# GUARD: PASS — flag kapalı + auth-gated (testclient'in gövdesiz isteği önce 422 FastAPI doğrulaması verdi; gövdeyle 503 doğru)
```

## 10. Eksik kalan işler ve nedenleri

1. **Kaggle model sonucu (ekip 10):** V4.3 80x80 koşusu asenkron başlatıldı, tamamlanmadı (`kaggle_v43_launch.json`: LAUNCHED != COMPLETED). 62/80 hedef TEST_DATA_INSUFFICIENT. Sonuç alınıp kilitli sette yeniden doğrulanmadan model üretime/analize AÇILMAZ; yeni motor sürümü `MODEL_ASSETS`'e eklenmez.
2. **Specialist ajan canlı performansı (ekip 20):** offline yönlendirme/retrieval ölçümleri merge ağacında doğrulandı (71/71), ancak canlı sağlayıcılı uçtan uca kalite bu ortamda yenilenemedi (sağlayıcı anahtarı yok; kayıtlı n=17: pass 0 / partial 0,353). `surgical_disease` yönlendirme 0,05 zayıf; 9 dosya OCR başarısız + 1 SharePoint klasörü (403) eksik kaynak olarak duruyor. Production migration (`python -m app.migrate`) sahibin kararı — ÇALIŞTIRILMADI.
3. **Voice shadow saha koşusu (ekip 30):** altyapı ve 116 sentetik senaryo hazır; canlı koşular `evaluation/ai_motor_shadow/runs/` altında lokal çalıştırılır (gitignore). Canlı sağlayıcı çağrısı bu raporda bilinçli yapılmadı (production bütçesi + canlı sağlayıcı yasağı sınırı).
4. **Şema 1.1.0 — KODLANDI, test bekliyor:** `app/clinical_evidence_bundle.py` master sözleşmesine additive `ClinicalDataState`, `ClinicalEntryKind`, genişletilmiş `Speaker`, `SpeakerAttribution`, `fdi_tooth` ve `timestamp` eklendi. `app/unified_engine_bridges.py` tüm tanımlı voice değerlerini kayıpsız eşler; geçersiz enum/FDI için açık `unmapped` üretir. `tests/test_unified_engine_bridges.py` negation, HISTORICAL/PLANNED, FAMILY, FDI, RISK_FLAG, timestamp ve 1.0.0 geriye uyumluluk testlerini içerir. Bu yeni testlerin GitHub CI sonucu henüz alınmadı.
5. **Gerçek yük testi:** yapılmadı; 60–69 bin kullanıcı gibi kapasite iddiaları yazılmadı.

## 11. Teslimat listesi

- [x] Entegrasyon branch'i: `ai-motor/00-integration-coordinator-20261227` @ `f2309c4` (taban `adcfe06`; ekip 10 + 30 cherry-pick, ekip 20 kontrollü merge `155c9f6`)
- [x] `ClinicalEvidenceBundle` şeması (Pydantic v2 + JSON Schema): `app/clinical_evidence_bundle.py` — şema 1.1.0, SPECIALTY_KEYS genişletmesi ve geriye uyumlu voice alanları
- [x] Adaptörler: `app/unified_engine_adapters.py` + ekip köprüleri: `app/unified_engine_bridges.py` + Ekip 20 `SpecialistAgentAdapter` (kanonik mod)
- [x] Orkestratör (flag kapalı): `app/unified_clinical_engine.py`
- [x] Bağımsız shadow harness: `scripts/unified_engine_shadow.py` + `tests/fixtures/unified_engine_case.json` (+ ekip 30 `ai_motor/shadow_runner.py`, 116 senaryo)
- [x] Kaggle entegrasyon raporu: `evaluation/vision/*` (ekip 10; 62/80 veri yetersiz, 1 ACCEPT, V4.3 asenkron)
- [x] Specialist/Academic entegrasyon raporu: ekip 20 `docs/specialist-agents/*` + `eval/benchmark/*` (PR #291); merge inceleme notları bu dosyada §6
- [x] Voice entegrasyon raporu: `evaluation/ai_motor_shadow/*` + `docs/ai-motor-shadow-20261227.md` (ekip 30)
- [x] Karşılaştırma kanıtı (offline, sentetik): `artifacts/unified_engine/case-shadow01.shadow-report.json`
- [x] Doğruluk/klinik risk matrisi + maliyet izi modeli (§7, §8)
- [x] Önceki regresyon/güvenlik testleri: merge sonrası gerçek çıktılar 71+79+69+14+27 passed + guard smoke (§9)
- [ ] Yeni schema 1.1 voice round-trip testleri ve güncel HEAD full CI doğrulaması
- [x] Ekip durum raporu: bu doküman §6 + issue #287
- [x] Eksik işler ve nedenleri (§10)
- [x] Taslak entegrasyon PR'ı: PR #290 (`ai-motor/00-integration-coordinator-20261227` → `main`, DRAFT; merge yok)
