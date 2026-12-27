# Bilgi Seviyelendirmesi (Evidence Grading) — 2026-12-28

Prompt madde ⑦: **resmi kılavuz > sistematik derleme > düzey-1 kanıt > eski ders
notu** hiyerarşisi mekanik olarak uygulanır. Modül: `app/specialists/grading.py`
(18.762 çekirdek klinik bilgi birimi tek tek seviyelendi; aktif pakette ayrıca 72 bibliyografik-only referans bulunur (toplam 18.834): `eval/benchmark/grading_stats.json`).

## Seviyeler ve kural tablosu

| Rank | Seviye | Etiket | Güven tavanı | Kural |
|---|---|---|---|---|
| 1 | `official` | resmi kılavuz / kurumsal bildiri | 0,95 | `unit_kind=official_statement` (CDC/TİTCK bildirileri, 47 birim) VEYA LiteraDENT yayın tipi `kılavuz`/`uzlaşı raporu` |
| 2 | `systematic` | sistematik derleme | 0,90 | LiteraDENT yayın tipi `sistematik derleme` (meta-analiz·sistematik derleme dahil) |
| 3 | `level_1` | düzey-1 kanıt (meta-analiz) | 0,85 | LiteraDENT yayın tipi `meta-analiz` (yalnız başına) |
| 4 | `reference` | literatür referansı | 0,75 | diğer LiteraDENT kayıtları (anlatımsal derleme, olgu sunumu, türü yazılmamış) + paylaşılan dental_rag ADA katmanı |
| 5 | `course_notes` | ders notu / öğrenme hafızası | 0,65 | tüm ders notu birimleri + runtime öğrenme |

Sınıflandırma **deterministiktir**: LiteraDENT referans birimlerinin
`details` alanındaki `Yayın tipi: …` metninden kural tabanlı okunur; sağlayıcı
çağrısı yoktur. Kural listesi `grading.grading_rules()` ile raporlanabilir.

## Paket dağılımı (18.762 birim, yeniden üretilebilir)

| Seviye | Birim | Oran |
|---|---|---|
| official | 978 | %5,2 |
| systematic | 709 | %3,8 |
| level_1 | 18 | %0,1 |
| reference | 6.610 | %35,2 |
| course_notes | 10.447 | %55,7 |

## İki eksen kasıtlı olarak ayrıdır

1. **Eğitim/sınav ekseni (değişmedi):** sınavlar müfredatı sınar; retrieval'in
   köken bonusu (ders notu 1,0 > runtime 0,75 > paylaşılan 0,5) aynen korundu.
   4201'lik örneklemde gerileme sıfır (bkz. `routing-retrieval-eval-20261227.md`).
2. **Klinik güven ekseni (yeni):** gerçek hasta kararlarında resmi kılavuz ve
   sistematik derleme ders notunun üstündedir. Bu eksen yalnızca şu kararlarda
   kullanılır:

## Karar bağlantıları

- **ClinicalEvidenceBundle kaynak kalitesi:** her kaynak birimi `evidence_tier`
  + Türkçe etiket taşır; `evidence_grading` bloğu en güçlü seviyeyi, güven
  tavanını ve kural tablosunu verir (`to_clinical_evidence_bundle`).
- **Güven tavanı (⑦):** `overall_confidence = min(taslak güveni,
  seviye tavanı)`. Yalnız ders notu kaynaklı klinik değerlendirme en fazla
  **0,65**; resmi kılavuz destekli **0,95**'e kadar. Kaynaksız kritik iddia
  (doz/kontrendikasyon) güveni sıfırlar (mevcut kural, değişmedi).
- **Çelişki çözüm önceliği:** uzman taslakları çeliştiğinde çözüm notu önce
  klinik seviyeye (grading), eşitlikte eğitim kökenine bakar
  (`orchestrator._resolve_with_source_precedence`). Çözüm OTOMATİK karar
  üretmez — hangi görüşün esas alındığını yazar, karar hekimindir.
- **Bilgi düzeyi çelişkiler:** retrieval çıktısındaki zıt yönlü/sayısal
  birim çiftleri aday olarak bundle'a `level=knowledge` ile taşınır;
  otomatik çözüm uygulanmaz (madde ③, `app/specialists/contradictions.py`).

## Testler

- `tests/test_specialists_hybrid.py` — seviye atama (official/systematic/
  level_1/reference/course_notes), tavan değerleri, resmi-kaynak-önceliği,
  bundle `evidence_grading` alanı.
- `tests/test_specialists_reuse.py` — ikinci altyapı yok (provider/OCR/RAG/kuyruk).

## Dürüst sınırlar

- Yayın **tarihleri** pakette sistematik olarak mevcut değil
  (`publication_date_known=false`); güncellik kontrolü kılavuz takibiyle
  yapılmalıdır. Yayın yılı LiteraDENT künyesinde varsa da seviye kuralı
  tarihe bakmaz — bu bilinçli bir eksikliktir, sahibin kararıyla
  genişletilebilir.
- `level_1` az (18 birim): meta-analizlerin çoğu `sistematik derleme` ile
  birleşik geldiğinden `systematic` seviyesine düşer (kanıt hiyerarşisinde
  doğru davranış).
- Seviye, **kaynağın türünden** gelir; tek tek pasajların metodolojik
  kalitesi ölçülmemiştir (kaynak-bazlı kaba sınıflandırma).
- **verified=0**: pakette hiçbir birim sınav döngüsüyle "verified" durumuna
  geçmemiştir; ders notu birimleri EĞİTİM içeriğidir, doğrulanmış klinik
  gerçek değildir.
