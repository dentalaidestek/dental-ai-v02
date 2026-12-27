# Maliyet Ölçümü ve Bütçeli Yönlendirme Raporu — 2026-12-28

Prompt madde ⑧: bütçeli yönlendirme + **ölçülmüş** maliyet. Veri iki kaynaktan
gelir: (1) gerçek canlı koşunun sağlayıcı çağrı kaydı
(`eval/benchmark/live_results/calls.log`, 2026-12-26, GLM köprüsü); (2) bu
dalda yeni yazılan deterministik maliyet modeli
(`scripts/eval/estimate_costs.py` → `eval/benchmark/live_results/cost_model.json`).

## 1) Ölçülmüş sağlayıcı çağrı envanteri (gerçek kayıt)

| Ölçüm | Değer |
|---|---|
| Toplam çağrı | **333** (223 başarılı · 110 başarısız — hepsi `429 rate limited`) |
| Girdi token | **573.828** (çağrı başına ort. **2.573**, maks 11.430) |
| Çıktı token | **125.081** (çağrı başına ort. **561**, maks 4.095) |
| Toplam token | **698.909** |
| Çağrı gecikmesi | ort. **5,8 sn** · p90 11,0 sn · maks 38,3 sn |
| Canlı koşu sonucu (n=17, kayıtlı) | yanıt 17/17 · altın kaynak taslaklarda %64,7 · kaynak gösterme %70,6 · içerik-F1 0,07 · erim %38,1 · uçuş gecikmesi p50 43 sn |

Bu ortamda sağlayıcı anahtarı olmadığından **yeni canlı koşu yapılmadı**;
yukarıdaki 333 çağrılık token kaydı 26.12 koşusudur. n=17 sonuç özeti bu
kayıtla ilişkilidir; ayrı n=24 Z.ai CLI canlı raporu `eval/benchmark/examiner/live_results.json`
içindedir. İki canlı koşu birleştirilmemiştir.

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
| 104.459 soru (eski 18.762 birim baseline'ı; canlı olsaydı) | ≈1,344 milyar | ≈293 milyon | 522.295×(2.573·P_in + 561·P_out) |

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

- 110 başarısız çağrı kaydı `429 rate limited` — koşu günü günlük bütçe
  doldu; bu bir **kapasite bulgusu** değil, bilinçli bütçe davranışıdır.
- Fiyat tablosu parametriktir; `cost_model.json` içindeki 0 USD fiyat
  parametresi **ücretsiz kullanım anlamına gelmez**; yalnızca fiyat girdisi
  sağlanmadığı için gerçek USD maliyeti hesaplanmamıştır.
- 60-69 bin eşzamanlı kullanıcı gibi kapasite iddiaları bu raporun kapsamı
  dışındadır (yalnız gerçek yük testiyle yazılır — issue #287 kuralı).
