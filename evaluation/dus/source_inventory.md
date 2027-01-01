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

**Toplam: 1.012 gerçek DUS sorusu — 1.007'si anahtarlı** (anahtarlar repoda DEĞİL; held-out,
ÖSYM PDF'lerinden deterministik türetilir: `scripts/derive_answer_keys.py`).
İptal edilen sorular `IPTAL` işaretli, puanlanmaz.
Aktif sınav havuzu: kalite kapısı 1.012'nin 548'ini alır (filigran/çöp-kök damgalıları hariç).

## Dürüst boşluklar

- **2013 Sonbahar:** arşiv PDF'si taranmış, metin katmanı kısmi — 13/120 soru.
- **2026 2. Dönem:** PDF bozuk fontlu + sunucudaki dosya değişmiş (SHA farkı) — 0 soru.
- **2016 %10 kitapçığı:** cevap anahtarı yayımlanmamış (12 soru anahtarsız, puanlanmaz).
- 2012 arşiv taramalarında bazı metinlerde kesiklik olabilir.

## Uzmanlık dağılımı (deterministik anahtar-kelime etiketi)

Kayıtların `specialty` alanı Anatomi…Pedodonti (15 alan) etiketi taşır; etiketleme
kurallı ifadelerle deterministiktir (LLM kullanılmaz, soru üretilmez).
Ayrıntı: `scripts/eval/classify_exam_questions.py`.

## Altın disiplini

- `evaluation/answer_keys/` — repo içinde BOŞ kalır; gerçek anahtar deposu koşu
  ortamında `work/exam_data/answer_keys/dus_keys_LOCAL.jsonl` yolundadır.
- Koşucu (`scripts/eval/run_dus_exam.py`) anahtarı YALNIZ FAZ 2 (puanlama) bölümünde okur.
- Bütünlük testi: `tests/test_real_exam_integrity.py` (8/8 geçer, 2026-12-31).

## Deneme havuzu (özel kaynak — sahibi talimatı, 2026-12-31)

ÖSYM kitapçıklarına ek olarak diş-hekimliği özel kaynak denemeleri tarandı ve
**kaynak kriterlerine göre** değerlendirildi:

- **KABUL (249 soru, anahtarlı):** DUS hazırlık not sitesinin 6 branş denemesi —
  cerrahi 50, radyoloji 50, fizyoloji 49, anatomi 47, mikrobiyoloji 43, ortodonti 10.
  Anahtarlar PDF içi açıklamalı cevap tablolarından deterministik ayıklandı; harf
  dağılımı yoz desen içermiyor; açıklamalar klinik olarak tutarlı. Provenans bayrağı:
  "web deneme kaynağı — insan üretimi belgelenemiyor". Kayıtlar telif nedeniyle repoda
  DEĞİL, LOCAL `work/exam_data/dus_deneme_records_LOCAL.jsonl` dosyasındadır.
- **RED (belgelendi):** evvelcevap denemeleri (480 soru — AI-oturum kaynak notu +
  cevap anahtarında 6-40 arası 'A D B E C' mekanik tekrar = ölü kalıbı; sorular havuza
  ALINMADI, anahtarlar KULLANILMADI); benzersor 2026 (anahtar uygulama-kilitli);
  dusdata (erişim engeli); DUSDEMY telegram (anahtarsız paylaşımlar).

Kabul/RED kararlarının tam kaydı: `work/exam_data/manifests/deneme_download_manifest.json`
(URL + SHA-256 + gerekçeler) ve `verification_manifest.json` `deneme_sources` bölümü.
