# DUS Gerçek Soru Kaynak Envanteri

**Sınav:** DUS — Diş Hekimliğinde Uzmanlık Eğitimi Giriş Sınavı (ÖSYM)
**Kaynak:** ÖSYM doküman sunucusu (dokuman.osym.gov.tr) — kamuya açık sınav kitapçıkları ve cevap anahtarları
**Kural:** Yapay soru üretimi SIFIR. Her kayıt gerçek bir ÖSYM sorusudur; kaynak PDF + SHA-256 + sayfa bilgisiyle doğrulanır.

## Kapsam

| Dönem | Kapsam | Soru | Anahtarlı |
|---|---|---|---|
| 2012 İlkbahar / Sonbahar | tam kitapçık | 117 / 120 | 117 / 120 |
| 2013 İlkbahar / Sonbahar | tam / taranmış | 113 / 13 | 113 / 12 |
| 2014 İlkbahar / Sonbahar | tam kitapçık | 117 / 115 | 117 / 115 |
| 2015, 2016, 2017 | tam kitapçık | 115 / 119 / 115 | 115 / 119 / 115 |
| 2016-tsk (%10), 2018-2026 (%10) | ÖSYM %10 örnek | 12+11-12/dönem | aynı |

**Toplam: 1.012 gerçek DUS sorusu — 1.009 resmî anahtarlı** (anahtarlar repoda DEĞİL; held-out).
İptal edilen sorular `IPTAL` işaretli, puanlanmaz.

## Dürüst boşluklar

- **2013 Sonbahar:** arşiv PDF'si taranmış, metin katmanı kısmi — 13/120 soru.
- **2026 2. Dönem:** PDF bozuk fontlu, OCR başarısız — 0 soru.
- **2016 %10 kitapçığı:** cevap anahtarı yayımlanmamış (12 soru anahtarsız, puanlanmaz).
- 2012 arşiv taramalarında bazı metinlerde kesiklik olabilir.

## Uzmanlık dağılımı (deterministik anahtar-kelime etiketi)

Kayıtların `specialty` alanı Anatomi…Pedodonti (15 alan) etiketi taşır; etiketleme
kod içindeki kurallı ifadelerle deterministiktir (LLM kullanılmaz, soru üretilmez).
Ayrıntı: `scripts/eval/run_dus_exam.py` içindeki `SPECIALTY_RULES`.

## Altın disiplini

- `evaluation/answer_keys/` — repo içinde BOŞ kalır; gerçek anahtar deposu koşu
  ortamında `work/exam_data/answer_keys/dus_keys_LOCAL.jsonl` yolundadır.
- Koşucu (`scripts/eval/run_dus_exam.py`) anahtarı YALNIZ `--score` adımında okur.
- Bütünlük testi: `tests/test_real_exam_integrity.py` (7/7 geçer).
