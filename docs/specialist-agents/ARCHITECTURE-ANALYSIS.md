# Dental AI — Çok Ajanlı Uzmanlık ve Sürekli Öğrenme Sistemi: Mimari Analiz Raporu

Tarih: 2026-12-25
Repo: `dentalaidestek/dental-ai-v02`
Ana branch: `main` @ `51fe4ed` ("V80: yanıt hedefi TikTok paritesi + sosyal bildirimler + GLOBAL klavye çözümü + eğri paylaş oku")
Çalışma branch'i: `feature/dental-specialist-agents-learning-system` (yeni, bağımsız)

Bu rapor, yeni sistem dayatılmadan ÖNCE mevcut altyapının incelenmesi sonucunda hazırlanmıştır.
Amaç: mevcut bileşenleri koruyarak, aynı işi yapan ikinci bir sistem kurmadan, uzmanlık ajanları
katmanını en uygun entegrasyon noktalarından eklemektir.

---

## 1. Mevcut Mimari Envanter

| Katman | Dosya(lar) | Rol |
| --- | --- | --- |
| Web uygulaması | `app/main.py` (~16k satır, FastAPI monolith) | Tüm rotalar, `init_db()` (`SQLModel.metadata.create_all`), router montajı dosyanın sonunda `app.include_router(...)` deseniyle |
| Kimlik doğrulama | `app/auth.py`, `app/auth_rate.py` | Cookie-session `get_current_user`, IP rate limit, `owner_user_id` ile satır bazlı veri izolasyonu |
| Gerçek zamanlı | `app/realtime_io.py`, `main.py:10777` | `/ws/sync` (ping/visibility/resume+replay), `/ws/expert-support/cases/{id}` — DOKUNULMAZ |
| Klinik AI sağlayıcısı | `app/ai_provider.py` | `ask_ai()` (Gemini; gizlilik redaksiyonu, vision güvenlik politikası, yeniden deneme) |
| Akademik V2 sağlayıcı zinciri | `app/study_provider.py`, `app/academic_provider_config.py` | `get_generation_targets()`, `register_provider()`, sağlayıcı devre kesicileri |
| Paylaşılan bütçe | `app/provider_budget.py` | `reservation()` — ProviderCounter/ProviderSlot tablolarıyla süre dolan istek bütçeleri |
| Akademik V2 RAG | `app/study_ai_v2.py`, `app/study_retrieval_v2.py` | `stream_rag_v2`/`ask_rag_v2`: kaynak toplu işleme + sentez + akış |
| Ders notu indeksleme | `app/study_index_worker.py`, `app/study_index_worker_main.py`, `app/academic_pdf.py` | parse → chunk → embed; ayrı işçi süreci, kendi DB havuzu |
| Yerel OCR | `app/study_local_ocr.py` | PDFium sayfa render + Tesseract (tur+eng, `dental_ocr_words.txt`, `tessdata/` ile) — LLM'e sayfa yüklemeden yerel metin kurtarma |
| Kalıcı iş kuyruğu | `app/work_jobs.py` + `app/work_worker.py` | `WorkJob` tablosu; `enqueue/claim/heartbeat/finish/retry` (lease'li), `run_one()` içinde `job.kind` dispatch zinciri |
| Görev üretimi | `app/academic_generation_jobs.py` | `AcademicGenerationJob` claim/lease/checkpoint deseni |
| Kapsam planlama (kurs) | `app/academic_coverage.py` | (material, bölüm, bilgi-grafı düğümleri) bazlı deterministik soru bütçelendirmesi |
| Quiz sözleşmesi | `app/academic_quiz.py` | 5'li A-E JSON şeması + kalite denetimi (statements/option_combinations) |
| Öğrenme durumu (KULLANICI) | `app/academic_learning.py` | `StudyReview` aralıklı tekrar (1/3/7/14/30 gün), `StudyLearningState`, `StudyAttempt` — kullanıcıyı sınavdan geçirir |
| Uzmanlık kavram grafiği | `app/dental_knowledge_graph.py` | `DentalNode/DentalEdge`, ilişki türleri, bulanık eş ad eşleme, `matched_nodes`, `graph_expansion_terms` |
| Uzmanlık kavram paketleri | `app/dental_specialty_concepts.py`, `app/dental_specialty_concepts_extended.py` | 11 uzmanlık için statik retrieval kavramları (tanım değil) |
| Klinik RAG | `dental_rag/` (BAĞIMSIZ modül) | 18 uzmanlık klasörlü ADA kaynaklı evidence pack; `classify_specialties()` (yaş/dentisyon/anahtar kelime skorlaması), `rag.py` chunk arama + uzmanlık kaynak kuralları |
| Akademik kapsam kilidi | `app/dental_academic_scope.py`, `app/dental_semantics.py` | Sağlayıcı çağrısız DENTAL/STUDY_ACTION/NON_DENTAL yönlendirme |
| Dağıtım | `render.yaml` | Tek web servis + colocated worker; `dental-runtime-bounds` env grubu (havuz, batch, kuyruk üst sınırları); preDeploy: `python -m app.migrate` |
| Migration | `app/migrate.py` | Serileştirilmiş additive DDL; `require_schema` içinde `_ensure_*_table` deseni (MobilePushDevice örneği: revision bump olmadan yeni tablo) |
| CI | `.github/workflows/*` (10 workflow), `tests/` (173 test) | Özellik bazlı CI (academic-v2-ci, voice-regression, ...) |

## 2. Mevcut Sistemin Karşılamadığı İhtiyaçlar (Boşluk Analizi)

1. **Uzman ajan kişilikleri yok.** Akademik V2 genel amaçlıdır; "ortodonti uzmanı gibi düşün"
   talimatlı, uzmanlık sınırları olan, kendi hafızası olan ajan tanımı bulunmuyor.
2. **Sınav-öğretme döngüsü kullanıcıya dönük, ajana değil.** `StudyReview` insan kullanıcının
   tekrarlarını izler. Ajanların kendi bilgi eksiklerini ölçen, sınıflandıran, kapatan bağımsız
   bir Akademik Denetim Ajanı yok.
3. **Repo seviyesinde not kapsamı matrisi yok.** `academic_coverage.py` kullanıcıya ait kurs
   materyalleri için soru bütçesi dağıtır; "3. Sınıf DHF" paketinin her ana/alt başlığını
   uzmanlık bazlı izleyen Knowledge Coverage Matrix kavramı yok.
4. **Çok uzmanlı koordinasyon ve çelişki çözümü yok.** Soru tek seferde tek RAG akışına gider;
   bağımsız uzman değerlendirmelerini birleştiren, çelişenleri kaynak önceliğiyle çözen
   orkestratör yok.
5. **Sürümlemeli bilgi hafızası yok.** Bilgi chunk düzeyinde kalır; tanım/endikasyon/kontrendikasyon
   gibi yapılandırılmış, kaynak-sayfa referanslı, sürüm geçmişli bilgi birimleri tutulmaz.

## 3. Entegrasyon Kararları

### 3.1 Yeniden kullanılacak bileşenler (ikinci kopya KURULMAZ)

| İhtiyaç | Kullanılacak mevcut bileşen |
| --- | --- |
| Model çağrıları + bütçe | `study_provider.get_generation_targets()` + `provider_budget.reservation()` |
| Arka plan öğrenme döngüsü | `work_jobs.WorkJob` kuyruğu; `work_worker.run_one()`'a yeni `job.kind` dalı (additive) |
| OCR / sayfa metni | `study_local_ocr` (PDFium+Tesseract tur/eng) ve `academic_pdf` araçları |
| Uzmanlık sinyali | `dental_knowledge_graph.matched_nodes`, `dental_semantics`, `dental_rag.classify_specialties` |
| Kavram eş adları | `dental_specialty_concepts` + `_extended` paketleri |
| ADA benzeri harici kaynaklar | `dental_rag/knowledge_base/*` evidence pack'leri (Shared Knowledge katmanı) |
| Kullanıcıya dönük quiz sözleşmesi | `academic_quiz` (kullanıcı quiz'leri değişmeden kalır; ajan sınavları ayrı sözleşme) |
| Yeni tablolar | `migrate.py` `_ensure_*` additive deseni (revision bump YOK) |
| Router montajı | `main.py` sonundaki `app.include_router(...)` deseni (tek satır ekleme) |

### 3.2 Korunan sözleşmeler (KIRILMAZ)

- `main` branch'e hiçbir commit/push yapılmaz; yalnızca feature branch.
- `/ws/sync`, auth, veri izolasyonu (`owner_user_id` kapsamı), mevcut API sözleşmeleri, mevcut
  tablo şemaları değişmez. Yeni tablolar additive `CREATE ... IF NOT EXISTS` ile eklenir.
- Production'a deploy edilmez; migration'lar production'da ÇALIŞTIRILMAZ (kod branch'e eklenir,
  çalıştırma mülkiyeti repo sahibindedir).
- Sürekli öğrenme döngüsü varsayılan olarak KAPALIdır (`SPECIALIST_AGENTS_ENABLED=0`); yalnızca
  kuyruğa iş atıldığında, tanımlı soru/token üst sınırlarıyla çalışır. Kontrolsüz polling yok.

### 3.3 Eklenen yeni bileşenler

```
app/specialists/                    # yeni paket (mevcut modüllerle aynı stil)
  __init__.py
  registry.py        # 20 uzmanlık ajanı: talimatlar, sınırlar, klasör eşlemeleri
  routing.py         # deterministik uzmanlık yönlendirme (graf+dilbilim+rag sinyalleri)
  memory.py          # SQLModel tabloları: KnowledgeUnit(+versiyon), TopicInventory,
                     #   ExamQuestion, ExamAnswer, Gap, LearningState, CoverageCell, Consultation
  knowledge_pack.py  # specialists_knowledge/ paketlerini yükler + sınırlı retrieval
  orchestrator.py    # çoklu uzman koordinasyonu, çelişki çözümü, kaynaklı final cevap
  examiner.py        # Akademik Denetim Ajanı: 13 soru tipi, değerlendirme, hata sınıflama,
                     #   hedefli öğretim görevi, tekrar sınavı
  learning_loop.py   # bütçeli öğrenme dilimi (WorkJob kind: SPECIALIST_LEARNING_SLICE)
  ingest.py          # not paketini yapılandırılmış bilgi birimlerine dönüştürme (bütçeli)
app/specialists_api.py              # yeni APIRouter (auth+rate limit; admin uçları admin-gated)
specialists_knowledge/              # repo-seviyesi akademik veri (ham not DEĞİL):
  manifest.json                     # kaynak dosya manifesti (218 dosya; dosya, uzmanlık, sha1, durum)
  topic_inventory.json              # 218 dosya / 9.595 alt başlık envanteri
  coverage_matrix.json / .md        # Bilgi Kapsam Matrisi (makine + insan okunur)
  specialties/<key>/units.jsonl     # yapılandırılmış bilgi birimleri (kaynak dosya+bölüm+sayfa)
scripts/specialists/                # offline üretim hattı (envanter, metin çıkarımı, matris, seed)
tests/test_specialists_*.py         # CI'ya uygun birim testler (23 test)
.github/workflows/specialists-ci.yml
scripts/specialists/                # offline üretim hattı (metin çıkarımı, envanter, matris, birim üretimi)
docs/specialist-agents/             # bu rapor + tasarım notları
```

## 4. Ders Notu İşleme Stratejisi

Kaynaklar: 4 bağlantı (3 Yandex Disk + 1 SharePoint). İnceleme sonucu:

- `disk.yandex.com.tr/d/ABd9eyE-_-bbWw` → "5. Sınıf" (Adli tıp, Cerrahi Hastalık, Lazer, Toplum ağız ve diş sağlığı, Çene yüz cerrahisi, İlk yardım) — ERİŞİLEBİLİR
- `disk.yandex.com.tr/d/a2d3W5IsFEO7ow` → "3. Sınıf" (alt kaynak: "ezgininolusturduguonlinekaosları": Anestezi, Cerrahi, Endo, Farma, Oral, Orto, Pato, Pedo, Perio, Protez, Resto) — ERİŞİLEBİLİR (ayrı yayınlanmış alt klasör, kendi public key'i ile)
- `disk.yandex.com.tr/d/2iPAZVj63exMWw` → "3. Sınıf DHF" (Endodonti, Farmakoloji, Oral Diagnoz ve Radyoloji, Ortodonti, Patoloji, Pedodonti, Periodontoloji, Protetik Diş Tedavisi, Restoratif Diş Tedavisi, Çene Hareketleri ve Oklüzyon) — ERİŞİLEBİLİR
- `ogratauniedu-my.sharepoint.com/...` → "Notlar 4.sınıf ümo" — **403: kurumsal girişe yönlendiriyor, anonim erişime kapalı.** Kullanıcının ayrıca paylaşması gerekir (herkese açık bağlantı veya dosyaları doğrudan yükleme). Bu klasör kapsam matrisinde "ERİŞİLEMEDİ" olarak raporlanır.

İşleme hattı: indirme → metin çıkarımı (PDF metin katmanı; yoksa sınırlı yerel OCR; PPTX/PPT/DOCX
yerleşik metin) → başlık hiyerarşisi (içindekiler, slayt başlıkları, yazı tipi boyut analizi) →
uzmanlık eşlemesi (klasör → registry) → konu envanteri → kapsam matrisi → (bütçe içinde)
yapılandırılmış bilgi birimi üretimi. Her bilgi kaydı: uzmanlık, ana konu, alt konu, tür
(tanım/sınıflandırma/endikasyon/...), ifade, kaynak dosya, bölüm, sayfa, sürüm, doğrulama durumu.

Ham ders notları repo'ya COMMIT EDİLMEZ (boyut + telif); repo'ya giren, kaynak referanslı
yapılandırılmış veri ve envanterdir. Sistem, not sahibinin kendi dağıtımında notları mevcut
Academic AI yükleme hattından da içeri alabilir.

## 5. Bütçe ve Güvenlik Sınırları (runtime)

- `SPECIALIST_AGENTS_ENABLED` (varsayılan `0`) — tüm yeni uçlar ve işçi dalı kapalı başlar.
- Dilim başına üst sınırlar: `SPECIALIST_MAX_QUESTIONS_PER_RUN` (varsayılan 8),
  `SPECIALIST_MAX_PROVIDER_CALLS_PER_RUN` (varsayılan 24), dakika başına global provider
  bütçesi mevcut `provider_budget` sayaçlarını paylaşır.
- Kalıcılık: her adım `WorkJob` payload'ına ve öğrenme durumu tablolarına yazılır; süreç
  durdurulup devam edebilir; aynı soru tekrar üretilmez (soru hash zaptı).
- Uçlar: oturum zorunlu; öğrenme tetikleme yalnızca admin; cevaplar kaynak dosya/sayfa ister.

## 6. Teslimat Kalemleri

1. Mimari analiz raporu (bu dosya).
2. `app/specialists/*` — kayıt, yönlendirme, hafıza, orkestratör, denetim ajanı, öğrenme döngüsü.
3. `app/specialists_api.py` + `main.py` montajı (tek include) + `work_worker.py` (tek elif dalı) + `migrate.py` (tek `_ensure_` fonksiyonu).
4. `specialists_knowledge/` — manifest, konu envanteri, kapsam matrisi, ilk bilgi birimleri.
5. `scripts/specialists/` — offline üretim hattı.
6. `tests/test_specialists_*.py` + `specialists-ci.yml`.
7. Bilgi Kapsam Matrisi raporu (işlenen/doğrulanan/eksik; %100 kapsam iddiası yalnız gerçek durumla).
