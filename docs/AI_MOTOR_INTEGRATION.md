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

**Dosya:** `app/clinical_evidence_bundle.py` · şema sürümü `1.0.0` · `bundle_json_schema()` ile JSON Schema üretimi.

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

## 6. Ekip durumları ve entegrasyon noktaları

| Ekip | Branch | Durum (2026-12-28) | 00 tarafındaki hazır arabirim |
| --- | --- | --- | --- |
| 10 — Kaggle Vision | `ai-motor/10-kaggle-vision-20261227` | **Branch mevcut değil** — repo branch listesinde yok; çalışma başlamamış/push edilmemiş | `from_vision_payload` mevcut Modal zarfını birebir okur; `MODEL_ASSETS` + `finding_code` listesine uyum yeterli; kilitli test seti + skor tablosu beklemede |
| 20 — Specialist/Academic | `ai-motor/20-specialist-academic-20261227` | **Branch mevcut değil** | `SpecialistAgent` protokolü + `_validated_assessment` (birebir alıntı zorunlu); retrieval `voice_exam_research`/`study_retrieval_v2` üstünden tek getiri |
| 30 — Voice Clinical | `ai-motor/30-voice-clinical-20261227` | **Branch mevcut değil** | `from_voice_exam` + `from_claude_review`; `approved_anamnesis` (`quote==""`) sözleşmesi korunur |
| 00 — Koordinasyon | `ai-motor/00-integration-coordinator-20261227` | Sözleşme+adaptör+orkestratör+harness+testler tamam | — |

Üç ekip de push yapmadığı için merge edilecek commit yoktur; hiçbir ekibin tamamlanmamış işi "tamamlanmış" olarak devralınmadı. Ekipler ilk commit'lerinde #287'ye SHA + değişen dosyalar + gerçek test çıktısı yazar.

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

Mevcut dosyalarda **tek satır değişiklik yok** (yalnız 9 yeni dosya). Koşulan gerçek komutlar:

```
$ python3 -m pytest tests/test_clinical_evidence_bundle.py tests/test_unified_engine_adapters.py \
                   tests/test_unified_clinical_engine.py tests/test_unified_engine_shadow.py -q
57 passed in 0.56s

$ python3 -m pytest -q tests/test_voice*.py            # CI voice-regression koleksiyonu
727 passed, 258 warnings in 15.18s

$ env DATABASE_URL=sqlite:///<tmp>.db python3 -m pytest -q tests/test_ai_image_policy.py \
      tests/test_approved_anamnesis_migration.py tests/test_mobile_voice_workflow.py
31 passed, 52 warnings in 6.23s
```

Not: `test_mobile_voice_workflow` CI'da Postgres ile koşar; lokal doğrulamada geçici SQLite kullanıldı (koleksiyon için DATABASE_URL gerektirdiğinden). Korunan güvenlik yüzeyleri (`/ws/sync`, auth/owner_user_id, mobil/web API, WorkJob/event, idempotency, PII redaksiyon, hekim onayı, migration sözleşmeleri) bu teslimatta **hiç değiştirilmedi** — yeni kod tamamı eklemeci ve izole modüllerdir.

## 10. Eksik kalan işler ve nedenleri

1. **Kaggle model entegrasyonu (ekip 10):** branch yok; `MODEL_ASSETS`'te yeni motor sürümü + kilitli test skorları gelince `from_vision_payload` ve model manifest güncellemesi yapılacak.
2. **Specialist ajan canlı performansı (ekip 20):** branch yok; `LLMSpecialistAgent` stub ile test edildi; gerçek retrieval/LLM kalibrasyonu ekibin branch'i gelince.
3. **Voice shadow adaptör saha doğrulaması (ekip 30):** branch yok; `from_voice_exam` mevcut `clinical_context` sözleşmesine göre yazıldı; ekip 30 kendi shadow adaptörünü eklerken bu arayüzü kullanacak.
4. **Canlı (live) shadow koşusu:** `--live` hazır; ancak canlı sağlayıcı çağrısı bu raporda bilinçli olarak yapılmadı (production bütçesi + "canlı sağlayıcı değişimi yasak" sınırı).
5. **Gerçek yük testi:** yapılmadı; kapasite iddiası yazılmadı.

## 11. Teslimat listesi

- [x] Entegrasyon branch'i: `ai-motor/00-integration-coordinator-20261227` (taban `adcfe06`)
- [x] `ClinicalEvidenceBundle` şeması (Pydantic v2 + JSON Schema): `app/clinical_evidence_bundle.py`
- [x] Adaptörler: `app/unified_engine_adapters.py`
- [x] Orkestratör (flag kapalı): `app/unified_clinical_engine.py`
- [x] Bağımsız shadow harness: `scripts/unified_engine_shadow.py` + `tests/fixtures/unified_engine_case.json`
- [x] Karşılaştırma kanıtı (offline, sentetik): `artifacts/unified_engine/case-shadow01.shadow-report.json`
- [x] Doğruluk/klinik risk matrisi + maliyet izi modeli (§7, §8)
- [x] Regresyon/güvenlik testleri: 4 yeni test dosyası + mevcut CI koleksiyonları yeşil
- [x] Ekip durum raporu: bu doküman §6 + issue #287
- [x] Eksik işler ve nedenleri (§10)
- [x] Taslak entegrasyon PR'ı: `ai-motor/00-integration-coordinator-20261227` → `main` (DRAFT; merge yok)
