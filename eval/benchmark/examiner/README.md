# Sınayıcı Seti — 104.819 Soru (v4 aktif paket; kabul metriği)

Tarih: 2026-12-28 (v4 aktif paket üretimi) · Üretici: `scripts/eval/build_examiner_100k.py` (seed=2026, deterministik)

> **v4 (2026-12-28, koordinatör kapanışı):** aktif bilgi paketiyle (18.834 birim = 18.762 taban + 72 DOĞRULANMIŞ tedavi referansı) **yeniden üretildi**: **104.819 soru** / **18.834/18.834 birim kapsandı** (build çıktısıyla kanıtlı) / ID S000001–S104819. Bu, aşağıdaki bütünlük düzeltmesinde "beklenir" denilen üretimin ta kendisidir; artık **kabul metriği budur**. Cevap anahtarı repo DIŞINDA yeniden üretildi (held-out kuralı aynen geçerli).
>
> **Aktif paket offline (n=4200):** top-12 altın kaynak **0,8774** · routed top3 **0,5565** · stiller: verify 1,000 · detail 0,9894 · plain 0,8728 · case 0,8182 · typo 0,8368 · colloquial 0,7283.

> v3 (2026-12-28): kullanıcıdan gelen 11 yeni ekran görüntüsüyle **Periodontoloji (15),
> Endodonti-Rejenerasyon-Mikro-cerrahi (15), Ağız-Diş-Çene Cerrahisi & İmplantoloji (15)
> ve Restoratif (5) modülü referansları** doğrulandı ve pakete işlendi — tedavi referans
> katmanı 59 → **109 atıf** (72 DOĞRULANDI / 17 KISMEN / 20 DOĞRULANAMADI).
> v3'ün 105.004 soruluk tarihsel kopyası git geçmişindedir; v2/v3 canlı-öğrenme koşuları (2026-12-27/28) tarihsel kanıt olarak korunur.

## Amaç

Kullanıcı kuralı: *"yaklaşık 100000 tane soru üret cevaplarını önce sen bil sonra sistemden
geçir bakalım hepsine doğru yanıt geliyor mu günlük yazım hatalari günlük
dil kullanımı da içinde olsun 18 bin bilginin hepsini sınayıcı olsun"*

## Setin yapısı

| Özellik | Değer |
|---|---|
| Soru | **104.819** (ID: S000001–S104819; deterministik, seed=2026; v4 aktif paket üretimi) |
| Benchmark / aktif paket | **18.834 aktif birim** — 18.834/18.834 kapsandı (build kanıtı). v3 tarihsel: 18.871 birim/105.004 soru (109 referanslı, 72+17+20); yalnız 72 doğrulanmış referans aktif pakettedir. |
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


> **Önemli geçerlilik sınırı:** Bu v3 soru/sonuç seti 109 referansın tümüyle üretildi. Güncel bilgi paketine yalnız 72 bibliyografik künyesi doğrulanmış kayıt alındı; 17 kısmi ve 20 doğrulanamayan kayıt yalnız audit dosyasında kaldı. Bu nedenle aşağıdaki %86,1 sonucu güncel aktif paketin kabul metriği değildir. Aktif 72 referansla soru seti ve offline test yeniden üretilene kadar yalnız tarihsel/araştırma kanıtı olarak tutulur.

### Offline erişim denetimi (n=4.202, 2026-12-28 v3 — TARİHSEL; benchmark 18.871, aktif paket 18.834)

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
| `questions_100k.jsonl` | 105.004 soru (109 referanslı tarihsel v3; cevap YOK; aktif paketle yeniden üretilecek) |
| `offline_metrics.json` | offline denetim özet metrikleri (n=4.202; tarihsel v3, aktif paket kabul metriği değil) |
| `offline_results.json` | offline denetim satır bazlı sonuçlar (n=4.202, 2026-12-28 v3; tarihsel) |
| `live_results.json` | canlı faz sonuçları (koşulduğunda) |
| `learn_results.json` | öğrenme döngüsü doğrulaması (koşulduğunda) |

## Canlı faz (gerçek uzman hattı, 24 soru — 2026-12-28)

Örneklem ağırlığı: günlük konuşma dili + yazım hatası (kullanıcı vurgusu).
Köprü: `z-ai` CLI → `generate_text` monkeypatch (üretim hattı değişmedi).

| Ölçüm | Değer |
|---|---|
| Yanıt üretildi | 23/24 (1 çağrı 429 — yeniden denenebilir) |
| LLM modu | %95.7 |
| Yanıt kaynak gösteriyor | %91.3 |
| Altın kaynak taslaklarda | %26.1 |
| Altın metin terim erimi | %27.4 |
| Ortalama gecikme | 112.0 sn |

Yorum: cevabın kendisi çoğunlukla doğru üretilse de **arama→taslak halkası** zayıf:
altın birim yalnızca %26 taslağa giriyor (offline
top-12 erişimi %86 iken) ve LLM yanıtı verbatim terimleri %27 düzeyinde taşıyor.
Sonraki adım: sorgu zenginleştirme + daha derin taslak kesmesi.

## Öğrenme döngüsü fazı (yanlışlardan sürekli öğrenme — 2026-12-28)

Kullanıcı sorusu: *"ajanların davranışını kontrol et yanlış bişey yaptiklarinda
doğrusunu öğreniyorlar mi sürekli"*

Bulgu + düzeltme: `teach_gap` öğretim JSON'unda model `statement` anahtarını
atladığında birimler SESSİZCE atılıyor, öğretilen bilgi hafızaya yazılmıyordu
(ilk koşuda 0/3 kalıcı). Kök neden giderildi (geri dönüş + açık şema istemi) ve
2 regresyon testi eklendi (`tests/test_examiner_integrity.py`).

| Ölçüm | Değer |
|---|---|
| Yanlıştan öğrenme döngüsüne alınan | 17 (canlı faz başarısızları) |
| Döngü koşulan | 3 (derinlemesine) |
| Gap öğretildi (teaching durumu) | 2/3 |
| Retest sonrası kapanan/ilerleyen | 1/3 |
| Öğretilen birim runtime katmanından erişilebilir | 2/2 |

Kalıcılık: 10 `SpecialistKnowledgeUnit` (origin=runtime) sandbox belleğine yazıldı
ve sonraki erişimde runtime katmanından ÇIKTI — ajan bir sonraki seferde bu bilgiyi
kullanabilir. 1 teach çağrısı "model did not return JSON" (yeniden denenebilir).

## AI-MOTOR 20 — 28.12.2026 routing, grading and cost follow-up

### Routing v2 (retrieval/routing only; not clinical answer accuracy)

- Team report: 104.459-question v2 baseline full-set top3 routing **0,5426**, Hit@12 **0,8773**; `surgical_disease` top3 **0,2074** (prior baseline 0,039). 11 specialties had small regressions no greater than 1,1 percentage points.
- 4.201-case sample: top3 **0,5553**, Hit@12 **0,8773**, `surgical_disease` top3 **0,2242**.
- Separate 1.000-question closed set: routing top1 **0,731**, top3 **0,897**, e2e Hit@12 **0,614**.
- These are specialty-routing/retrieval metrics only; they do not measure final clinical answer correctness, treatment safety or external clinical validation.
- **Reproducibility gap:** the full 104.459-set raw metrics JSON was not found in the integrated branch at this check. The numbers above remain team-reported until the raw run artifact and exact command/HEAD are committed.

### Human review readiness

`cases_expert_review_form.jsonl` contains 100 blank expert-review forms derived from synthetic benchmark cases. It contains no gold answers and **0 cases have expert adjudication**. It is a review worksheet, not a validated clinical benchmark.

### Evidence grading and active knowledge pack

- 18.762 core clinical knowledge units are graded by evidence tier.
- 72 verified treatment references are bibliographic metadata only (no full text, `clinical_use=false`); active pack total is 18.834 items.
- Bibliographic-only references may be shown as related reading but are excluded from clinical citations, confidence calculations and contradiction detection.
- Confidence caps: official 0,95 · systematic 0,90 · level-1 0,85 · reference 0,75 · course notes 0,65.

### Provider cost and capacity

See `docs/specialist-agents/cost-report-20261228.md` and `live_results/cost_model.json`. The recorded 17-case sample made 333 calls (223 success, 110 HTTP 429); 19,6 calls/case observed. Provider USD prices were not supplied, so USD cost remains unknown (`null`), not zero. The nominal 5-call path is not a measured upper bound.
