# AI-MOTOR 30 — Voice Exam / Clinical AI Adapter ve Shadow Değerlendirme Altyapısı

Branch: `ai-motor/30-voice-clinical-20261227` (origin/main `adcfe06` üzerinden)
Tarih: 2026-12-27
Durum: Taslak PR — `main`e merge YOK, dağıtım YOK, canlı akış değişikliği YOK.

## 1. Mevcut sesli muayene/klinik akışının gerçek çağrı sırası (bulgu)

`origin/main` üzerinden incelenen dosyalar: `voice_exam.py`, `voice_exam_core.py`,
`voice_exam_live.py`, `voice_exam_speech.py`, `voice_exam_anamnesis.py`,
`voice_exam_clinical.py`, `voice_exam_final.py`, `voice_exam_review_provider.py`,
`voice_exam_research.py`, `voice_exam_sources.py`, `voice_exam_taxonomy.py`,
`mobile_voice_workflow_api.py`, `mobile_clinical_api.py`, `clinical_rag_router.py`,
`work_jobs.py`, `clinical_privacy.py`.

Gerçek sıra (web; mobil aynı uçları Bearer oturumu ile kullanır):

1. **Giriş**: `GET /voice-exams` → hasta seçimi; `POST /voice-exams/anonymous`
   → `SES-XXXXXXXX` anonim hasta. Mobil: `POST /api/mobile/v1/voice-exam/anonymous`
   (`mobile_voice_workflow_api.py`, `request_key` ile kararlı anonim kimlik).
2. **Sesin alınması — iki yol**:
   a. Canlı: WebSocket `/patients/{id}/voice-exam/live` → sunucu tarafı Gemini
      Live proxy (`gemini-3.5-transcribe-live`, PCM 16k, ara + final hipotezler;
      ses kalıcı olarak YAZILMAZ).
   b. Blok: `POST /patients/{id}/voice-exam/audio` → `voice_exam_core.extract()`:
      doğrulama (8 MB, MIME imza) → **Gemini STT** (`gemini-3.5-flash-lite`) →
      **Claude extraction** (`claude-haiku-5-5`, `clinical_extract` aracı) →
      `normalize()` (birebir alıntı dayanağı, FDI, geçicilik, konuşmacı etiketi).
   c. Metin: `POST /patients/{id}/voice-exam/text` → STT atlanır, aynı extraction.
3. **Muayene sırası klinik değerlendirme (opsiyonel)**: `POST .../voice-exam/clinical`
   → `voice_exam_clinical.assess` → `retrieve()` → Gemini ile kaynaklı kontrol
   noktaları (kanıtı `grounded_items` filtresi doğrular).
4. **Kaynaklar**: `POST .../voice-exam/sources` → `voice_exam_sources.retrieve`
   (sabit profesyonel belgeler).
5. **Bitiş → final inceleme**: `POST .../voice-exam/finalize` →
   `voice_exam_final.finalize()`:
   - gizlilik kırpımı (`redact_direct_identifiers`, `_private_conversation`);
   - `retrieve()` → `voice_exam_research`: mod `claude_web` (varsayılan; Claude
     native web araçları) veya `legacy` (sabit kaynaklar);
   - **Claude final review** (tek çağrı, json_schema çıktı):
     `questions/contradictions/clinical_items`;
   - yerel doğrulama: `_anchored`, `_contradictions`, `grounded_items`,
     `materials.review_status`, `anamnesis.review`;
   - `source_fingerprint` ile idempotent yeniden çalıştırma.
6. **Onaylı geçmiş**: `GET .../voice-exam/history` → yalnız hekim onaylı alanlar
   (`ApprovedAnamnesis` defteri).
7. **YAZMA — yalnız hekim onayıyla**: `POST .../voice-exam/apply`
   (`confirmed: true`) → hasta alanları, `ToothStatus`, `Analysis`,
   `ApprovedAnamnesis`, `WorkJob` idempotency; mobil aynı işleyişi
   `mobile_voice_workflow_api.apply_native_review` ile çağırır.
8. **Görsel analiz**: `work_jobs.py` dayanıklı kuyruğu (VISION/PRELIMINARY/FINAL)
   + `clinical_rag_router.route_clinical_case` → görüntü/klinik sinyallerine
   göre akıl kararı (bu ekibin alanı değil; adaptörümüzün girdisi).

Korunan sözleşmeler: Claude final değerlendirmesi ve sağlayıcı sözleşmesi
(`voice_exam_review_provider.review`) DEĞİŞTİRİLMEDİ; Gemini STT, kaynak araştırması
ve klinik doğrulamanın görevleri KARIŞTIRILMADI. Bu PR `app/` altında tek satır
değiştirmez; yeni kod `ai_motor/` paketinde izoledir.

## 2. ClinicalEvidenceBundle sözleşmesi (v1.0-draft)

`ai_motor/contracts.py`. Başmimarın yayınladığı ortak sözleşme henüz mevcut değil
(`ai-motor/00-integration-coordinator-20261227` branch'i bulunamadı); tarafımızdan
önerilen sürüm koordinasyon issue'sunda onaya sunuldu. Her klinik bilginin:

- **kaynağı** (aşama + kaynak referansı), **birebir konuşma alıntısı**,
  **konuşmacı türü** + atıf yöntemi (MODEL_INFERRED — diarization doğrulaması
  YOK; bundle zorunlu disclaimer taşıyor), **zamanı**, **FDI bağlantısı**
  (canlı diş şeması regex'iyle aynı), **veri durumu** (CURRENT/HISTORICAL/PLANNED/
  NEGATED/UNKNOWN), **doğrulama durumu** (UNVERIFIED/QUOTE_ANCHORED/
  SOURCE_GROUNDED), **belirsizlik seviyesi** korunur.

Ek invaryanlar: hasta kimliği (first/last name) bundle'a giremez; SOURCE_GROUNDED
alıntı + referans ister; "hastanın sözü = hekim planı" kombinasyonu sözleşmede
yasak; olumsuzluk ve geçmiş zaman korunur.

## 3. Adaptörler

- `bundle_adapter.py`: mevcut extraction (`voice_exam_core`) ve final inceleme
  (`voice_exam_final`) çıktılarını bundle'a dönüştürür. Geçicilik, canlı
  `normalize()`'ın yazdığı Türkçe etiketlerden (`Güncel:/Geçmiş:/Planlanan:/
  Olumsuz beyan:/Belirsiz:`) birebir okunur; yeniden yorumlanmaz.
- `vision_adapter.py`: Kaggle/Vision (10) ekibinin model sürümü + bulgularını
  (FDI, durum, güven) bundle'a alır; görsel bulgu UNVERIFIED'dır, tanı üretilmez.
- `academic_adapter.py`: Academic V2 (20) motoru için kimliksiz istek zarfı +
  sonuç zarfı. HTTP uçtanca (AI_MOTOR_ACADEMIC_V2_URL) çalışır; uç yokken
  **offline deterministik yedek motor** (yalnız geliştirme stand-in'i) ile aynı
  arayüz çalışır. Sağlayıcı hatası `MotorUnavailable` olarak kalır, başarı
  sayılmaz.

## 4. Shadow Mode (varsayılan KAPALI)

`SHADOW_CLINICAL_ENABLED=1` olmadan hiçbir koşu çalışmaz. Girdi kaynağı varsayılan
`synthetic_registered_only`: yalnız `ai_motor/fixtures/shadow_cases.json`
kayıt defterinde parmak izi (sha256) doğrulanan sentetik vakalar. Production
kullanıcı verisi gölge yoluna giremez; canlı trafik izinsiz kopyalanamaz
(attestation escape hatch'i dev-özel ve rapor damgalıdır).

Aynı anonimleştirilmiş/sentetik girdi bağımsız iki yola gider:

- **Path A** — mevcut Claude final hattı, DEĞİŞTİRİLMEDEN çağrılır
  (`voice_exam_final.finalize`, `request_scope=('ai_motor_shadow', case_id)`
  ad alanı hasta kapsamlarıyla ÇAKIŞAMAZ).
- **Path B** — Academic V2 motor adaptörü.

Sonuçlar ayrı kaydedilir (`evaluation/ai_motor_shadow/runs/*.json`, opak run id,
kimlik redaksiyonu uygulanmış), karşılaştırılır ve raporlanır. Gölge sonucu
kullanıcıya gösterilmez; hasta kaydına ve diş şemasına yazılmaz (yazma yolu
koddan hiç import edilmez — `safety.assert_no_write_modules` bunu doğrular).

## 5. Karşılaştırma altyapısı (12 metrik)

`comparison.py`: (1) transkript klinik bilgi korunumu, (2) anamnez alan
kapsamı, (3) konuşmacı/beyan doğruluğu, (4) ilaç ad/doz/birim/zaman doğruluğu,
(5) olumsuzluk + tarihsel durum korunumu, (6) çelişki tespiti, (7) kaynak
bulma/uygulanabilirlik, (8) desteksiz iddia sayısı, (9) kaçırılan kritik risk,
(10) gereksiz yanlış uyarı, (11) netleştirme sorusu doğruluğu, (12) gecikme ve
maliyet (çağrı sayısı; token tablosu işletici tarafından verilirse).

Dürüst muhasebe: sağlayıcı hatası başarı SAYILMAZ; başarısız denemeler kategori
ve gecikme ile raporlanır (`reporting.py`). Path A token sayımı: mevcut Claude
sağlayıcı sözleşmesi token döndürmüyor (sunucuda loglanıyor; sözleşme
değiştirilmedi) — bu durum raporda açıkça belirtilir; ölçülen miktarlar: çağrı
sayısı, research_usage, gecikme.

## 6. Sentetik senaryolar

`ai_motor/fixtures/shadow_cases.json`: **116 vaka** (≥100 gereksinimi karşılar),
hepsi `label_status: 'draft'`, `human_approval: false`. Kapsam: tam anamnez,
doz/birim/zamanlı ilaçlar, olumsuzluklar, geçmiş işlemler, planlanan-vs-
uygulanmış ayrımı, hekim/hasta beyanları, FDI bulguları, görsel analiz girdisi,
randevu, aile öyküsü, çelişkiler, kritik riskler (MRONJ, antikoagülan, alerji,
gebelik, diyabet). Üretim deterministiktir (sürüm sabit hash). İnsan onayı
bulunmayan tüm etiketler draft olarak saklanır.

## 7. Gerçek test sonuçları

- `python -m pytest -q tests/test_ai_motor_*.py` → **69 passed** (8 dosya).
- Mevcut akış regresyonu (aynı ortamda): `tests/test_voice_exam_final.py`,
  `test_voice_exam.py`, `test_voice_clinical_fidelity.py`, `test_voice_anamnesis.py`
  → **173 passed** (mevcut akış değişmedi).
- Tam kütüphane shadow koşusu (dev harness): 116 vaka × 2 yol = **232 deneme,
  232 başarılı** (sentetik mock sağlayıcı ile — rapor "gerçek sağlayıcı ölçümü
  değil" notu taşır). Özet metrikler `evaluation/ai_motor_shadow/sample_run_report.json`:
  - Path A: bilgi korunumu 0.9353, ilaç detayı 1.0, olumsuzluk/geçicilik 0.8667,
    kaçırılan kritik risk 0.0776, yanlış uyarı 0.0.
  - Path B (offline motor): bilgi korunumu 0.9353, ilaç detayı 0.9825,
    kaçırılan risk 0.0172, yanlış uyarı 0.1121, gecikme ~0.07 ms/vaka (yerel).
  - Gecikme (Path A ~1.2 ms) mock sağlayıcıdan ölçüldü; gerçek sağlayıcı
    gecikme/maliyet ölçümü yapılandırılmış ortam gerektirir.

## 8. Güvenlik ve veri yazma sınırı

- Hekim onayı olmadan: anamnez değiştirme, diş şeması yazma, tedavi planı
  yazma, bulgu kesinleştirme, dosyaya AI çıkarımı yazma — kod bu yolları hiç
  import etmez; testler `test_ai_motor_safety.py` ile doğrular.
- `owner_user_id`/auth/revision/idempotency kuralları korunur (kullanılmayan
  yazma yollarına dokunulmadı); shadow request scope ayrı ad alanında.
- Ham ses, kimlik, hasta verisi GitHub issue/PR/log/benchmark'a konmaz; raporlar
  `redact_direct_identifiers`'dan geçer. Testlerde gerçek hasta verisi yoktur.

## 9. Diğer ekiplerle sınırlar

- Kaggle/Vision (10): `vision_adapter` model sürümü + bulguları kabul eder;
- Academic V2 (20): `academic_adapter` uzmanlık değerlendirmesi ve kaynak
  kanıtlarını tüketir; HTTP uç hazır bekliyor;
- Başmimar (00): `ClinicalEvidenceBundle v1.0-draft` onaya sunuldu; canlı
  akışta zorunlu bağımlılık EKLENMEDİ; her şey izole shadow altyapısında.

## 10. Açık engeller

1. Başmimarın ortak sözleşmesi ve `ai-motor/*` branch'leri repo'da henüz YOK:
   sözleşme v1.0-draft olarak önerildi; diğer ekiplerin raporları/incelenemedi.
2. Academic V2 motorunun gerçek ucu henüz yok → offline deterministik stand-in
   kullanıldı; motor çıkınca `AI_MOTOR_ACADEMIC_V2_URL` ile gerçek karşılaştırma
   yapılır.
3. Claude Path A token sayımı: sağlayıcı sözleşmesi token döndürmüyor (log
   seviyesinde); canlı token ölçümü için başmimarın kullanım yankısı eklemesi
   koordinasyon issue'sunda talep edildi.
4. Repo CI'ı (GitHub Actions) yönetici adımlarına ulaşamadan başarısız oluyor
   (bilinen issue; bu PR CI iddiası taşımaz) — `ai-motor-shadow.yml` iş akışı
   repo politikasına uygun şekilde manual-only eklendi.
5. Diarization yok: konuşmacı atfı her yerde MODEL_INFERRED olarak işaretli.

## Ek: CI iş akışı dosyası

`ai-motor-shadow.yml` (manual-only; PAT'te `workflow` kapsamı bulunmadığı için
bu PR'de `.github/workflows/` altına yazılamadı — bakım ekibi ekleyebilir):

```yaml
name: AI-motor shadow evaluation
on:
  workflow_dispatch:
permissions:
  contents: read
concurrency:
  group: ai-motor-shadow-${{ github.ref }}
  cancel-in-progress: true
jobs:
  shadow:
    runs-on: ubuntu-latest
    timeout-minutes: 10
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with:
          python-version: '3.12'
      - name: Install shadow evaluation dependencies
        run: python -m pip install pytest httpx fastapi==0.141.1 sqlmodel==0.0.44 sqlalchemy==2.0.54 pydantic==2.13.5 starlette==1.6.0 jinja2==3.1.6 urllib3==2.8.0 websockets==15.0.1
      - name: Verify contract, adapter, shadow gating, safety and synthetic cases
        run: python -m pytest -q tests/test_ai_motor_contracts.py tests/test_ai_motor_bundle_adapter.py tests/test_ai_motor_shadow_runner.py tests/test_ai_motor_comparison.py tests/test_ai_motor_safety.py tests/test_ai_motor_synthetic_cases.py tests/test_ai_motor_adapters.py tests/test_ai_motor_reporting.py
      - name: Regenerate and hash the synthetic case library deterministically
        run: python scripts/generate_shadow_cases.py
```
