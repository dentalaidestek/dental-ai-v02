# Sınayıcı Seti — 105.004 Soru (Tüm Bilgi Tabanının Sınavı)

Tarih: 2026-12-28 (v3) · Üretici: `scripts/eval/build_examiner_100k.py` (seed=2026, deterministik)

> v3 (2026-12-28): kullanıcıdan gelen 11 yeni ekran görüntüsüyle **Periodontoloji (15),
> Endodonti-Rejenerasyon-Mikro-cerrahi (15), Ağız-Diş-Çene Cerrahisi & İmplantoloji (15)
> ve Restoratif (5) modülü referansları** doğrulandı ve pakete işlendi — tedavi referans
> katmanı 59 → **109 atıf** (72 DOĞRULANDI / 17 KISMEN / 20 DOĞRULANAMADI);
> soru seti 104.754 → **105.004**, birim 18.821 → **18.871** olacak biçimde yeniden üretildi.
> v3 canlı koşusu 2026-12-27/28 gecesi tamamlandı (aşağıda); v2 koşu sonuçları git geçmişinde
> (`57e6a4c`) tarihsel kanıt olarak korunur.

## Amaç

Kullanıcı kuralı: *"yaklaşık 100000 tane soru üret cevaplarını önce sen bil sonra sistemden
geçir bakalım hepsine doğru yanıt geliyor mu günlük yazım hatalari günlük
dil kullanımı da içinde olsun 18 bin bilginin hepsini sınayıcı olsun"*

## Setin yapısı

| Özellik | Değer |
|---|---|
| Soru | **105.004** (ID: S000001–S105004; deterministik, seed=2026) |
| Kapsanan bilgi birimi | **18.871/18.871** — paketteki her birim (10.467 ders notu + 8.263 LiteraDent kaynak + 16 tedavi bağı + 16 yöntem + **109 Tedavi Yöntemleri modülü referansı**) en az 4 soru alır |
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

# 2) Canlı uçtan uca (GLM köprüsü, uzmanlık başına örnekleme):
python scripts/eval/run_examiner_100k.py --phase live \
  --key /gizli/yol/answer_key_100k.jsonl --live-n 24

# 3) Öğrenme döngüsü doğrulaması (yanlışlar → öğret → tekrar sınav):
python scripts/eval/run_examiner_100k.py --phase learn \
  --key /gizli/yol/answer_key_100k.jsonl
```

## Sonuçlar

### Offline erişim denetimi (n=4.202, 2026-12-28 v3, 18.871 birimlik yapı)

| Ölçüm | Değer |
|---|---|
| Altın birim top-12'de (altın uzmanlıkta) | **%86,1** (18.871 birim; yeni tedavi-referans modüllerinde implantoloji %100, periodontoloji %88,7, endodonti %94,6, oral cerrahi %89,6) |
| Düz soru | %86,4 |
| Doğrulama sorusu | %100,0 |
| Ayrıntı sorusu | %99,0 |
| Yazım hatalı soru | %78,9 |
| Günlük konuşma dili sorusu | **%69,6** |
| Deterministik yönlendirme altın uzmanlığı top-3'te buluyor | %13,0 |

Yorum: bilgi PAKETİNDE cevap var ve erişim katmanı onu büyük oranda buluyor;
v2 (18.821 birim) ile v3 (18.871 birim) erişim oranları aynı düzeyde (%86,2 → %86,1);
yeni işlenen 50 modül referansı da geri getirilebilir durumda.
Zayıf halka (1) günlük dilde terim örtüşmesi kaybı, (2) deterministik yönlendirme
(ai-motor/20 dalında ölçülen yönlendirme iyileştirmesi bu dalda DEĞİL — bkz. PR #291).
LLM backbone'un zenginleştirilmiş arama sorguları tam (1)'i hedefler; canlı faz
bu etkisini ölçer. En zayıf paketler: surgical_disease ve
pharmacology — birim yoğunluğu en yüksek iki uzmanlık.

Bu klasördeki dosyalar:
| Dosya | İçerik |
|---|---|
| `questions_100k.jsonl` | 105.004 soru (cevap YOK; PAT'li push ile girer) |
| `offline_metrics.json` | offline denetim metrikleri (n=4.200 örneklem, v3 yapı) |
| `offline_results.json` | offline denetim satır bazlı sonuçlar (n=4.202, 2026-12-28 v3) |
| `live_results.json` | canlı faz sonuçları — v3 koşusu (2026-12-28) |
| `learn_results.json` | öğrenme döngüsü doğrulaması — v3 denemesi (sağlayıcı 429; v2 kanıtı git geçmişinde) |

## Canlı faz (gerçek uzman hattı, 24 soru — v3 koşusu 2026-12-28)

Örneklem ağırlığı: günlük konuşma dili + yazım hatası (kullanıcı vurgusu).
Köprü: `z-ai` CLI → `generate_text` monkeypatch (üretim hattı değişmedi).

| Ölçüm | v3 (2026-12-28) | v2 (tarihsel) |
|---|---|---|
| Yanıt üretildi | 19/24 (5 çağrı 429 — yeniden denenebilir) | 23/24 |
| LLM modu | %94.7 | %95.7 |
| Yanıt kaynak gösteriyor | **%94.7** | %91.3 |
| Altın kaynak taslaklarda | **%57.9** | %26.1 |
| Altın metin terim erimi | **%41.2** | %27.4 |
| Ortalama gecikme | 107.8 sn | 112.0 sn |

Yorum: v3 örnekleminde arama→taslak halkası v2 koşusuna göre belirgin iyi
(altın kaynak %26 → %58; örneklem farklı olduğundan doğrudan karşılaştırma değildir).
Kalıcı yönlendirme düzeltmesi PR #291 dalındadır (routed top3 %13 → %51); bu dal
o iyileştirmeyi içermez. Kalan hedef: sorgu zenginleştirme + daha derin taslak kesmesi.

## Öğrenme döngüsü fazı (yanlışlardan sürekli öğrenme — 2026-12-28)

Kullanıcı sorusu: *"ajanların davranışını kontrol et yanlış bişey yaptiklarinda
doğrusunu öğreniyorlar mi sürekli"*

Bulgu + düzeltme: `teach_gap` öğretim JSON'unda model `statement` anahtarını
atladığında birimler SESSİZCE atılıyor, öğretilen bilgi hafızaya yazılmıyordu
(ilk koşuda 0/3 kalıcı). Kök neden giderildi (geri dönüş + açık şema istemi) ve
2 regresyon testi eklendi (`tests/test_examiner_integrity.py`).

| Ölçüm | Değer (v2 kanıt koşusu) |
|---|---|
| Yanlıştan öğrenme döngüsüne alınan | 17 (canlı faz başarısızları) |
| Döngü koşulan | 3 (derinlemesine) |
| Gap öğretildi (teaching durumu) | 2/3 |
| Retest sonrası kapanan/ilerleyen | 1/3 |
| Öğretilen birim runtime katmanından erişilebilir | 2/2 |

Kalıcılık: 10 `SpecialistKnowledgeUnit` (origin=runtime) sandbox belleğine yazıldı
ve sonraki erişimde runtime katmanından ÇIKTI — ajan bir sonraki seferde bu bilgiyi
kullanabilir. 1 teach çağrısı "model did not return JSON" (yeniden denenebilir).

**v3 denemesi (2026-12-28, dürüst kayıt):** canlı fazın 11 yanlışı döngüye alındı;
3 döngü denemesinin tamamı sağlayıcı 429 (rate limit) penceresine takıldı — öğretilen 0.
Döngünün ÇALIŞTIĞI kanıt yukarıdaki v2 koşusudur; v3 öğrenme turu sağlayıcı penceresi
temizken yeniden koşulacaktır (auto runner `scripts/auto_examiner_live.sh` bunu otomatik yapar).
