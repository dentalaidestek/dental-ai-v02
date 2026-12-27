# Sınayıcı Seti — 104.459 Soru (Tüm Bilgi Tabanının Sınavı)

Tarih: 2026-12-27 · Üretici: `scripts/eval/build_examiner_100k.py` (seed=2026, deterministik)

## Amaç

Kullanıcı kuralı: *"yaklaşık 100000 tane soru üret cevaplarını önce sen bil sonra sistemden
geçir bakalım hepsine doğru yanıt geliyor mu günlük yazım hatalari günlük
dil kullanımı da içinde olsun 18 bin bilginin hepsini sınayıcı olsun"

## Setin yapısı

| Özellik | Değer |
|---|---|
| Soru | **104.459** (ID: S000001–S104459; deterministik, seed=2026) |
| Kapsanan bilgi birimi | **18.762/18.762** — paketteki her birim (10.467 ders notu + 8.263 LiteraDent kaynak + 16 tedavi bağı + 16 yöntem) en az 4 soru alır |
| Uzmanlık | 19 (paket birimi olanların tümü) |
| Kaynak | Her soru tek bir birime bağlı; cevap anahtarı o birimin **verbatim** metni |
| Stiller | düz %33 · günlük konuşma %18 · **yazım hatası %18** · doğrulama %14 · ayrıntı %16 · vaka %1 |
| Günlük dil | konuşma zarfları ("Hocam iyice anlat ya…", "Abi … la?"), hasta-dili eş anlamlıları |
| Yazım hataları | Türkçe karakter kaybı ("tedavi"→"tedvi", "ağız"→"agiz"), sohbet kısaltmaları ("nedir"→"ne", "nasıl"→"nsl", "değil"→"deil") |

## Held-out disiplini

1. `questions_100k.jsonl` cevap/evidence alanı TAŞIMAZ (unit_hash dahil — anahtarda kalır).
2. Cevap anahtarı repoya ASLA işlenmez — `--key-out` repo dışı yola yazılır;
   `tests/test_examiner_integrity.py` anahtar sızıntısını denetler.
3. Anahtar sistemin okuduğu hiçbir yolda durmaz.

## Soru dosyasının yeniden üretimi

`questions_100k.jsonl` (~20MB) deterministiktir; repoya PAT'li `git push` ile girer.
Dosya yokken dosya-bağımlı testler açık bir skip mesajı verir. Yeniden üretim (~45 sn):

```bash
python scripts/eval/build_examiner_100k.py --key-out /repo-dışı/answer_key_100k.jsonl
```

## Nasıl koşulur

```bash
# 1) Offline erişim denetimi (sağlayıcısız, binlerce soru):
python scripts/eval/run_examiner_100k.py --phase offline \
  --key /gizli/yol/answer_key_100k.jsonl --sample 4200

# 1b) TAM 104.459 soru koşusu (satır sonuçları repo DIŞINDA kalır):
python scripts/eval/run_examiner_100k.py --phase offline \
  --key /gizli/yol/answer_key_100k.jsonl --sample 104459 --metrics-only \
  --out offline_full_104k_metrics.json --results-out /repo-dışı/satir_sonuclari.json

# 2) Canlı uçtan uca (GLM köprüsü, uzmanlık başına örnekleme):
python scripts/eval/run_examiner_100k.py --phase live \
  --key /gizli/yol/answer_key_100k.jsonl --live-n 24

# 3) Öğrenme döngüsü doğrulaması (yanlışlar → öğret → tekrar sınav):
python scripts/eval/run_examiner_100k.py --phase learn \
  --key /gizli/yol/answer_key_100k.jsonl
```

## Sonuçlar

### TAM offline koşu — 104.459/104.459 soru (2026-12-28, hibrit retrieval w=1.6)

**İlk kez TAM set koşuldu** (önceki turda yalnız 4.201'lik örneklem vardı).
Tek düzlem ~36 dk; sağlayıcı çağrısı 0 (testle kanıtlı). Ayrıntı:
`offline_full_104k_metrics.json`. Satır bazlı sonuçlar (4.201 örneklem ve
104k tam koşu) repo DIŞINDA `--results-out` ile üretilir (boyut koruması;
üretici deterministik, seed=2027).

| Ölçüm | Değer |
|---|---|
| Altın birim top-12'de (altın uzmanlıkta) | **%87,73** |
| Düz soru | %86,34 |
| Doğrulama sorusu | %99,81 |
| Ayrıntı sorusu | %98,82 |
| Yazım hatalı soru | **%84,71** (salt sözcüksel 4201 örnekleminde %78,85 idi) |
| Günlük konuşma dili sorusu | **%73,88** (4201'de %71,25 idi) |
| Vaka çerçeveli | %88,94 |
| Deterministik yönlendirme altın uzmanlığı top-3'te buluyor | %49,98 |
| En zayıf uzmanlık | surgical_disease %78,11 (n=27.188) · pharmacology %83,08 (n=18.220) |

### Offline örneklem — n=4.201 (2026-12-28, hibrit retrieval w=1,6; aynı seed=2027)

| Ölçüm | Salt sözcüksel (eski) | Hibrit (yeni) |
|---|---|---|
| Altın birim top-12'de (altın uzmanlıkta) | %86,29 | **%88,10** |
| Yazım hatalı | %78,85 | **%84,07** (+5,22pp) |
| Günlük konuşma dili | %71,25 | **%74,66** (+3,41pp) |
| Doğrulama / ayrıntı | %100,0 / %98,9 | aynen (gerileme yok) |
| Yönlendirme top-3 | %12,59* | **%51,04** |

(*yönlendirme kazanımı 0,1259→0,5104 önceki turun konu-terim sinyali
iyileştirmesinden gelir — 2026-12-27 routing-retrieval dokümanında ölçüldü;
hibrit retrieval yönlendirmeyi değiştirmez.)

Yorum: 104.459 soruluk TAM kapalı sınavda erişim katmanı altın birimi %87,7
oranda top-12 içinde buluyor; yazım hatalı/günlük dil stilleri hibrit
embedding ile en büyük kazancı aldı. Kalan zayıf halka: surgical_disease
(soruları genel tıbbi başlıklardan türeyen 27 bin soruluk en büyük havuz) ve
pharmacology (birim yoğunluğu en yüksek ikinci paket). Canlı (sağlayıcılı)
uçtan uca kalite ölçümü bu ortamda yapılamıyor (anahtar yok); kayıtlı canlı
sonuç `live_results/` içinde geçerlidir.

Bu klasördeki dosyalar:
| Dosya | İçerik |
|---|---|
| `questions_100k.jsonl` | 104.459 soru (cevap YOK; PAT'li push ile girer) |
| `offline_full_104k_metrics.json` | **TAM 104.459 soru koşusunun metrikleri** (2026-12-28) |
| `offline_metrics.json` | 4.201'lik örneklem metrikleri (hibrit sonrası) |
| `live_results.json` | canlı faz sonuçları (koşulduğunda) |
| `learn_results.json` | öğrenme döngüsü doğrulaması (koşulduğunda) |
