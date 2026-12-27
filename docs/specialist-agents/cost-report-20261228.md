# Maliyet Ölçümü ve Bütçeli Yönlendirme Raporu — 2026-12-28

Prompt madde ⑧: bütçeli yönlendirme + **ölçülmüş** maliyet. Veri iki kaynaktan
gelir: (1) gerçek canlı koşunun sağlayıcı çağrı kaydı
(`eval/benchmark/live_results/calls.log`, 2026-12-26, GLM köprüsü); (2) bu
dalda yeni yazılan deterministik maliyet modeli
(`scripts/eval/estimate_costs.py` → `eval/benchmark/live_results/cost_model.json`).

## 1) Ölçülmüş sağlayıcı çağrı envanteri (gerçek kayıt)

| Ölçüm | Değer |
|---|---|
| Toplam çağrı | **333** (223 başarılı · 110 başarısız \`429 rate limited\`; hata oranı %33,0) |
| Girdi token | **573.828** (başarılı çağrı başına ort. **2.573**, maks 11.430) |
| Çıktı token | **125.081** (başarılı çağrı başına ort. **561**, maks 4.095) |
| Toplam token | **698.909** |
| Çağrı gecikmesi | ort. **5,8 sn** · p90 11,0 sn · maks 38,3 sn |
| Çağrı-vaka bağlantısı | `calls.log` içinde `case_id/run_id` yok; 333 çağrının hangi vaka koşusuna ait olduğu doğrulanamıyor. Vaka başına çağrı/token ortalaması hesaplanmaz. |
| Ayrı canlı sonuç dosyası | `eval/benchmark/examiner/live_results.json`: n=24, 23 yanıt · altın kaynak %26,1 · kaynak gösterme %91,3 · recall %27,4 · ort. gecikme 112 sn. `calls.log` ile aynı koşu olduğu kanıtlanmadı. |

Bu kayıt 2026-12-26 çağrı günlüğüdür; yeni canlı koşu yapılmadı. Önceki ekip raporundaki n=17 kalite özeti ile izlenen n=24 `live_results.json` dosyası arasında run ID bağlantısı bulunmadığından metrikler birleştirilmez.
110 adet 429 hatasının RPM/TPM/plan kotası ayrımı log'da yoktur; yalnızca
"günlük bütçe doldu" diye yorumlanamaz.

## 2) Çağrı zarfı ve örnek projeksiyonlar (USD fiyatı verilmedi)

**5 çağrı/soru** (3 uzman taslağı + 2 backbone) yalnızca nominal tasarım
yoludur; hard cap değildir. Gerçek bütçe muhafızı **24 çağrı/run** ve
**en fazla 8 soru/run**: tam batch'te ortalama 3 çağrı/soru tavanı; tek
soruluk run'da 24 çağrıya kadar çıkabilir. Ölçülmüş örneklemde 19,6 çağrı/vaka
görülmesi, 5 çağrı varsayımının gerçek kullanım için üst sınır olmadığını
gösterir. \`calls.log\` case_id taşımadığından retry/çoklu-agent ayrımı henüz
kanıtlanamıyor.

| Senaryo | Girdi token / soru | Çıktı token / soru | 1.000 soru token zarfı |
|---|---:|---:|---:|
| Nominal tasarım (5 çağrı) | 12.866 | 2.805 | 12,87M girdi · 2,80M çıktı |
| 8 soruluk batch bütçesi (3 çağrı/soru) | 7.720 | 1.683 | 7,72M girdi · 1,68M çıktı |
| Tek soruluk run hard cap (24 çağrı) | 61.757 | 13.462 | 61,76M girdi · 13,46M çıktı |


**USD maliyeti bilinmiyor.** Sağlayıcı fiyatı verilmediği için
\`cost_model.json\` içindeki USD alanları \`null\`; 0 USD olarak raporlanmaz.
Fiyat girilirse \`python scripts/eval/estimate_costs.py --price-in <USD>
--price-out <USD>\` parametrik hesap yapar. 104.459 soruluk offline sınav
provider çağırmadığı için yalnız offline fazın provider maliyeti 0 token'dır;
aynı hacmin canlı provider maliyeti bu küçük örneklemden güvenilir biçimde
tahmin edilemez.

## 2) Offline katmanların maliyeti: SIFIR sağlayıcı çağrısı

Yönlendirme (routing), hibrit retrieval (sözcüksel + embedding), seviyeleme
(grading) ve çelişki tespiti **sağlayıcı çağırmaz** — testle kanıtlı:
`tests/test_specialists_hybrid.py::test_retrieval_and_routing_make_no_provider_calls`
(rezervasyon fonksiyonu çağrılırsa AssertionError üretir; route+retrieve+
grading+çelişki temiz geçer). 104.459 soruluk offline sınav koşusunun
sağlayıcı maliyeti bu nedenle **0 token / 0 $**'dır; tek maliyet işlemci
zamanıdır (tam koşu ~36 dk, tek düzlem).

## 3) Parametrik maliyet tablosu (uydurma fiyat YOK)

Sağlayıcı fiyatları sahibin kararına aittir; model fiyatı **parametre** alır.
Ortalama ölçülmüş çağrı (2.573 girdi + 561 çıktı token) ve en kötü durum
zarfı (soru başına ≤5 çağrı: 3 uzman taslağı + 2 backbone) ile:

| Senaryo | Girdi token | Çıktı token | Maliyet |
|---|---|---|---|
| 1 çağrı (ölçülmüş ortalama) | 2.573 | 561 | `2.573·P_in + 561·P_out` (1M token başına fiyatlarla) |
| 1 soru (en kötü zarf, 5 çağrı) | 12.866 | 2.805 | 5×(2.573·P_in + 561·P_out) |
| 1.000 soru (en kötü zarf) | 12,87M | 2,81M | 5.000×(2.573·P_in + 561·P_out) |
| 104.459 soru (tam sınav, canlı olsaydı) | ≈1,34M | ≈0,29M | 522.295×(2.573·P_in + 561·P_out) |

`P_in`/`P_out` = 1M token başına USD. Betik: `python scripts/eval/estimate_costs.py
--price-in <USD> --price-out <USD>` (verilirse JSON'a çarpımı yazar).

## 4) Bütçe muhafızları (render.yaml + kod sabitleri)

| Muhafız | Değer |
|---|---|
| `SPECIALIST_AGENTS_ENABLED` | `0` — uçlar varsayılan KAPALI (önyükleme smoke: /ask 503) |
| `SPECIALIST_MAX_PROVIDER_CALLS_PER_RUN` | 24 (3–200 aralığına kilitli) |
| `SPECIALIST_MAX_QUESTIONS_PER_RUN` | 8 (1–50) |
| `SPECIALIST_ASK_DAILY_LIMIT` | render.yaml sabiti (günlük kullanıcı kotası) |
| Sağlayıcı rezervasyonu | `provider_budget.reservation` — gün/ay sayaçları + in-flight sınırı (`DENTAL_PROVIDER_MAX_INFLIGHT=4`) |
| Boş bağlam guard'ı | kaynağı olmayan hedef için taslak çağrısı atlanır (çağrı israfı + halüsinasyon riski engeli) |
| Öğrenme dilimi | WorkJob kuyruğunda, yönetici kapısı arkasında, dilim bütçesiyle |

## 5) Dürüst sınırlar

- 110 başarısız çağrı kaydı `429 rate limited`; log'da yanıt başlığı yoktur,
  dolayısıyla RPM/TPM/plan kotası ayrımı yapılamaz. Bu oran (%33) kapasite ve
  retry davranışı için inceleme gerektirir.
- Fiyat tablosu parametriktir; sahibin sağlayıcı fiyat listesi olmadan
  dolar rakamı yazmak **uydurma** olur, yazılmadı.
- 60-69 bin eşzamanlı kullanıcı gibi kapasite iddiaları bu raporun kapsamı
  dışındadır (yalnız gerçek yük testiyle yazılır — issue #287 kuralı).


### Bilgi paketi sayım notu
18.762 çekirdek klinik bilgi birimine ek olarak 72 doğrulanmış tedavi referansı yalnız bibliyografik künye olarak aktiftir. Bunlar tam metin değildir, `clinical_use=false` olarak işaretlenir ve klinik kanıt/güven hesabına dahil edilmez.
