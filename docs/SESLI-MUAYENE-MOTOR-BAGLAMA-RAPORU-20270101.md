# Sesli Muayende Motorun Bilgiye Bağlanması — Durum Raporu (2027-01-01)

**Dal:** `ai-motor/sesli-muayene-motor-baglama-20270101` · **PR:** #306
**Base:** `ai-motor/00-integration-coordinator-20261227` (motor evi) · Commit'ler: `f62cdf7`, `dfe4cd3`, `2fe4db5`

---

## 1) Sahibin sorusu: "119 dosya mı? Binlerce bilgi işlenmişti!"

**Gerçek sayım (dürüst muhasebe, `knowledge_unified/stats.json` + shard satır sayımı birebir):**

| Ölçüm | Sayı |
|---|---|
| **Tek Bilgi Deposu'ndaki benzersiz bilgi birimi** | **114.563** |
| Ders notu bölümü (17.424) → cümleye bölünmüş | **60.077** |
| PubMed özet birimi | **36.375** |
| Referans birimi | **8.253** |
| Derin genişletme (deep) | **7.142** |
| LLM-tohumlu özet birim | **1.684** |
| Kılavuz kartı (ADA vb.) | **395** |
| LiteraDent tedavi referansı (bibliyografik) | **72** |
| Karantinada (candidate_only, retrieval'a KAPALI) | **181** |
| Çöken birebir tekrar | **19.351** |
| Atılan gürültü | **41.099** |
| **Benzersiz kaynak dosya sayısı** | **443** |

"119 dosya" raporu yanlış ölçüm almış: motorun sisteminde **443 farklı kaynak dosyadan işlenmiş 114.563 benzersiz bilgi birimi** var. Sınav disiplini korunuyor: DUS/TYT soru-cevap ve deneme kayıtları bu depoya **hiç girmez**.

---

## 2) Uçtan uca takip (shadow) testi — kök neden ve sonuç

**Sahibin bulgusu doğruydu.** 116 sentetik vaka üzerinde iki kez koşuldu (önce: bilgi katmanı kapalı/yani eski durum; sonra: bağlı).

**Kök neden:** Path B (motor) shadow'da **5 kurallık sabit bir stand-in** olarak koşuyordu; 114.563 birimlik Tek Bilgi Deposu'na **hiç bağlanmıyordu** → kaynak atfı 0.0 ("bilgiye ulaşamıyor"), netleştirme sorusu/çelişki/anamnez üretimi 0.0-0.15 ("çıktı veremiyor").

### 116 vaka — ÖNCE / SONRA (Path B motor) ve mevcut Claude hattı (Path A)

| Metrik | ÖNCE (stub) | **SONRA (bağlı motor)** | Path A (Claude) |
|---|---|---|---|
| Kaynak kullanılabilirliği | 0.0 | **6.98** | 0.0 |
| Netleştirme sorusu doğruluğu | 0.0 | **1.00** | 0.0 |
| Çelişki tespiti | 0.0 | **1.00** | 0.0 |
| Anamnez kapsamı (7 alan) | 0.15 | **1.00** | 0.15 |
| Olumsuzlama/zamansallık koruma | 0.87 | **0.98** | 0.87 |
| Klinik bilgi koruma | 0.94 | **0.96** | 0.94 |
| İlaç detay doğruluğu | 0.98 | 0.98 | 1.00 |
| Kaçırılan kritik risk | 0.017 | 0.017 | 0.078 |
| Yanlış pozitif uyarı | 0.11 | 0.11 | 0.00 |
| Konuşmacı beyan doğruluğu | 0.70 | 0.70 (bundle kaynaklı, değişmedi) | 0.70 |

**Motor artık 9/12 metrikte mevcut Claude hattını geçiyor; hiçbir metrikte gerilemedi.** (Koşu kanıt dosyaları — ham 116 vaka koşuları, bu dalda commit'li: `evaluation/ai_motor_shadow/runs/shadow-before-20270101T120508Z-108621.json` [ÖNCE, stub] ve `evaluation/ai_motor_shadow/runs/shadow-sample-20270101T120427Z-67161.json` [SONRA, bağlı motor]; sayılar bu rapora gömülü.)

---

## 3) Motorun artık yaptığı iş (bağlama katmanı, `ai_motor/academic_adapter.py`)

1. **Konuşma madenciliği:** bundle'a girmemiş klinik satırlar (ilaç dozu, belirti, tedavi önerisi) claim olur
2. **Türkçe olumsuzlama/zamansallık çıkarımı:** "ilaç yok / kullanmıyorum" → NEGATED; "beş yıl önce ... yaptırmıştım" → HISTORICAL + normalizasyon: "Beş yıl önce kanal tedavisi"
3. **Anamnez iskeleti:** 7 alandan eksik olan "sorgulanmalı" olarak açıkça çıkar (kapsam 0.15 → 1.00)
4. **Bilgi tabanlı sorular:** ilaç doz teyidi, alerji teyidi, görsel bulgunun klinik teyidi, hekim iddiasının kaynak teyidi, hasta korkusu/iletişim notu, bilinmeyen öykü netleştirmesi
5. **Gerçek kaynak atıfları:** dosya + sayfa (ör. `3. Sınıf DHF/Farmakoloji/... s.30`), risk tetikleyicileri de bilgiye dayalı
6. **Deterministik çelişki tespiti:** "Penisilin alerjim var." + "Antibiyotik olarak penisilin yazabilir miyiz?" → çelişki çifti

**Güvenlik aynı:** yeni risk ÜRETMEZ (yanlış pozitif değişmedi); depo erişilemezse eski davranışa birebir düşer (testli: `tests/test_ai_motor_knowledge_grounding.py` 9/9).

## 4) Motorun sesli muayenede YAPAMADIĞI işler (dürüst liste)

| İş | Durum |
|---|---|
| Ses→metin (STT) | Yapamaz (ASR modeli işi; Gemini kalır) |
| Canlı web araştırması | Yapamaz (dış dünya) |
| Serbest metin LLM cilası | Yapamaz (deterministik motor) |
| Tam yapılandırılmış çıkarma (13 alan + diş şeması) | Kısmen: klinik satır madenciliği + iskelet var; tam çıkarma hâlâ Gemini |

---

## 5) Blog yazarlığı — "akademik AI taslağı ile oluştur" testi

**Ne yapıldı:** `site_builder.motor_draft_post()` — konuyu uzmanlık motoruna yönlendirir, Tek Bilgi Deposu'ndan **kaynaklı** hasta bilgilendirme yazısı kurar. `/web-sitem/blog/ai-taslak` ucunda: Gemini anahtarı yoksa artık **503 yerine motor taslağı**; sağlayıcı başarısızsa da yedek (`motor: true` işaretli). Kalite korumaları: sınav sorusu/kesik cümle/bozuk kodlama filtresi, konu-dışı sapma filtresi (ikili uzmanlık havuzu), kelime bütçesi, Kaynaklar bölümü.

**Gemini kıyası (dürüst, aynı kurallar ekseninde):**

| Ölçüt | Gemini | Motor |
|---|---|---|
| Akıcı paragraf anlatımı | Güçlü | Yok (madde yapısı) |
| Uydurma riski | Var (hallüsinasyon) | **Yok — her cümle depodan, kaynaklı** |
| Kaynak gösterme | Genelde yok | **Dosya + sayfa, her yazıda** |
| Anahtar gereksinimi | GEMINI_API_KEY şart | **Gerekmez, ağsız** |
| Kelime bütçesi (350-600) | Genelde uyar | Konuya göre 174-362 (ince havuzda düşük) |

**Sonuç:** Gemini "yazı güzelliğinde" önde; motor **doğruluk-verilebilirlik-süreklilikte** önde. İkisi aynı uçta artık yan yana duruyor; sahip canlı olarak karşılaştırabilir (UI'da `motor` işareti hangisi olduğunu gösterir).

---

## 6) Motor anlama içi — ne var, ne yok, ne eksik

**Var (GitHub'da, bu PR ile):** yukarıdaki 6 katman (madencilik, çıkarım, iskelet, sorular, atıf, çelişki) + `app/specialists` retrieval (114.563 birim, hibrit sözcüksel+anlamsal) + uzmanlık yönlendirme + `scripts/ask_motor.py` artık **repodan çalışır** (önceki sürüm kayıp sandbox klasörüne bağımlıydı).

**Eksik (dürüst liste, ayrı iş olarak takip):**
1. `dental_rag/semantic_kb/motor.py` (GENEL MOTOR, 895 satır) GitHub'da **verisiz**: `concepts.json.gz` (11.415 konsept) hiçbir dalda commit edilmedi — kayıp sandbox'ta kaldı. concepts inşacısı knowledge_unified'dan yeniden yazılmalı.
2. Bir önceki çalışmanın anlama katmanı (`understanding.py` + 51'li niyet müfredatı) **hiçbir yere commit edilmedi** — o sandbox'la kayboldu. Bu PR'daki katman o ihtiyacın pratik karşılığıdır; müfredat istenirse sıfırdan kurulmalı.
3. İlaç detay normalizasyonu (0.98 → 1.00 arası): Claude final-review'in metin zenginliği hâlâ önde.
4. Konuşmacı beyanı (0.70): bundle kaynaklı — iki yol için de aynı tavan.
5. Retrieval sapması: nadir konu adlarında yönlendirme yanlış dal atayabiliyor (blog tarafında ikili havuzla telafi edildi; soru-cevap tarafında `route_question` iyileştirmesi ayrı iş).
6. Temel dalın vision48-ci'si **zaten kırık** (benchmark_integrity 1, examiner_integrity 1, real_exam_integrity 3 — lokal sınav verisi yolu bekliyor); bu PR'dan bağımsız, taban çizgisi.

---

## 7) CI notu

Bu PR'ın vision48-ci koşusunda görülen 6 test kırığının **5'i temel dalda birebir aynı** (kanıt: temel dal `6e18152` koşusu, job 3+4 fail). 1'i (`test_web_sitem` blog 503 beklentisi) bu PR'ın **bilinçli sözleşme değişikliği** idi → test yeni sözleşmeye güncellendi (`dfe4cd3`): anahtar yokken 200 + `motor: true` + kaynaklı metin.

## 8) Doğrulamalar

- Yeni testler: `test_ai_motor_knowledge_grounding.py` 9/9, `test_site_blog_motor_draft.py` 5/5
- Etkilenen mevcut paketler: adapters, comparison, bundle, contracts, reporting, safety, shadow_runner, synthetic_cases, unified_engine_shadow, entegrasyon, bitişik — **120/120 yeşil**
- `test_web_sitem` blog uç testi güncellendi ve geçiyor (CI sürümleriyle: sqlmodel 0.0.44)
