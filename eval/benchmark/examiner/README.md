# Sınayıcı Seti — 104.379 Soru (Tüm Bilgi Tabanının Sınavı)

Tarih: 2026-12-27 · Üretici: `scripts/eval/build_examiner_100k.py` (seed=2026, deterministik)

## Amaç

Kullanıcı kuralı: *"yaklaşık 100000 tane soru üret cevaplarını önce sen bil sonra sistemden
geçir bakalım hepsine doğru yanıt geliyor mu günlük yazım hatalari günlük
dil kullanımı da içinde olsun 18 bin bilginin hepsini sınayıcı olsun"*

## Setin yapısı

| Özellik | Değer |
|---|---|
| Soru | **104.379** (ID: S000001–S104379) |
| Kapsanan bilgi birimi | **18.746/18.746** — paketteki her birim (10.467 ders notu + 8.279 kaynak) en az 4 soru alır |
| Uzmanlık | 19 (paket birimi olanların tümü) |
| Kaynak | Her soru tek bir birime bağlı; cevap anahtarı o birimin **verbatim** metni |
| Stiller | düz 33.3% · günlük konuşma 18.0% · **yazım hatası 18.0%** · doğrulama 14.3% · ayrıntı 15.9% · vaka 0.7% |
| Günlük dil | konuşma zarfları ("Hocam iyice anlat ya…", "Abi … la?"), hasta-dili eş anlamlıları |
| Yazım hataları | Türkçe karakter kaybı ("tedavi"→"tedvi", "ağız"→"agiz"), sohbet kısaltmaları ("nedir"→"ne", "nasıl"→"nsl", "değil"→"deil") |

## Held-out disiplini

1. `questions_100k.jsonl` cevap/evidence alanı TAŞIMAZ (unit_hash dahil — anahtarda kalır).
2. Cevap anahtarı repoya ASLA işlenmez — `--key-out` repo dışı yola yazılır;
   `tests/test_examiner_integrity.py` anahtar sızıntısını denetler.
3. Anahtar sistemin okuduğu hiçbir yolda durmaz.

## Soru dosyasının yeniden üretimi

`questions_100k.jsonl` (~20MB) deterministiktir; repoya PAT'li `git push` ile girer.
Dosya yoksa testler açık bir skip mesajı verir. Yeniden üretim (~45 sn):

```bash
python scripts/eval/build_examiner_100k.py --key-out /repo-dışı/answer_key_100k.jsonl
```

## Nasıl koşulur

```bash
# 1) Offline erişim denetimi (sağlayıcısız, binlerce soru):
python scripts/eval/run_examiner_100k.py --phase offline \
  --key /gizli/yol/answer_key_100k.jsonl --sample 4200

# 2) Canlı uçtan uca (GLM köprüsü, uzmanlık başına örnekleme):
python scripts/eval/run_examiner_100k.py --phase live \
  --key /gizli/yol/answer_key_100k.jsonl --live-n 24

# 3) Öğrenme döngüsü doğrulaması (yanlışlar → öğret → tekrar sınav):
python scripts/eval/run_examiner_100k.py --phase learn \
  --key /gizli/yol/answer_key_100k.jsonl
```

## Sonuçlar

### Offline erişim denetimi (n=4.201, 2026-12-27)

| Ölçüm | Değer |
|---|---|
| Altın birim top-12'de (altın uzmanlıkta) | **%86,1** |
| Düz soru | %86,4 |
| Doğrulama sorusu | %100,0 |
| Ayrıntı sorusu | %99,0 |
| Yazım hatalı soru | %79,8 |
| Günlük konuşma dili sorusu | **%69,3** |
| Deterministik yönlendirme altın uzmanlığı top-3'te buluyor | %12,5 |

Yorum: bilgi PAKETİNDE cevap var ve erişim katmanı onu büyük oranda buluyor;
zayıf halka (1) günlük dilde terim örtüşmesi kaybı, (2) deterministik yönlendirme.
LLM backbone'un zenginleştirilmiş arama sorguları tam (1)'i hedefler; canlı faz
bu etkisini ölçer. En zayıf paketler: surgical_disease (%75,1) ve
pharmacology (%80,6) — birim yoğunluğu en yüksek iki uzmanlık.

Bu klasördeki dosyalar:
| Dosya | İçerik |
|---|---|
| `questions_100k.jsonl` | 104.379 soru (cevap YOK) |
| `offline_metrics.json` | offline denetim metrikleri |
| `offline_results.json` | offline denetim satır bazlı sonuçlar (koşulduğunda) |
| `live_results.json` | canlı faz sonuçları (koşulduğunda) |
| `learn_results.json` | öğrenme döngüsü doğrulaması (koşulduğunda) |
