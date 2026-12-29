# Deterministik Yönlendirme ve Erişim Ölçümü — 2026-12-27

Tarih: 2026-12-27 · Branch: `ai-motor/20-specialist-academic-20261227`
Yöntem: kapalı sınav (held-out anahtar repo DIŞINDA), sağlayıcı çağrısı YOK.
Bu rapor, `feature/dental-specialist-agents-learning-system` dalındaki mevcut
ölçümleri BAĞIMSIZ olarak yeniden üretir, sonra bu dala taşınan yönlendirme
iyileştirmesinin ölçülmüş etkisini verir.

## 1. Bağımsız yeniden üretim (mevcut ölçümler dürüst mü?)

`scripts/eval/run_examiner_100k.py --phase offline --sample 4201 --seed 2027`
repo dışı anahtarla yeniden koşuldu. Sonuç, dalda kayıtlı
`eval/benchmark/examiner/offline_metrics.json` ile BİREBİR aynı çıktı:

| Metrik (n=4201) | Kayıtlı | Yeniden koşum |
|---|---|---|
| golden_in_top12_golden_spec | 0,8629 | 0,8629 |
| golden_specialty_in_routed_top3 | 0,1259 | 0,1259 |
| hit@12 typo / colloquial / plain / detail / verify / case | 0,7885 / 0,7125 / 0,8652 / 0,9894 / 1,0 / 0,76 | aynı |

1000 soruluk benchmark'ın deterministik yönlendirme tabanı da birebir
yeniden üretildi: top1 0,210 · top3 0,264 · e2e 0,150 (`run_benchmark.py --mode offline`).

**Sonuç:** rapor edilen sayılar uydurma değil, tekrarlanabilir. "104.459 soru"
sayısı ise şablon üretimidir (9.367 tekil konu × kalıplar) — tek başına zeka
başarısı SAYILMAZ; aşağıdaki ölçümler asıl göstergedir.

## 2. Bilgi tabanı gerçek sayıları (yeniden hesap)

Önceki raporlarda dolaşan farklı sayıların kesin muhasebesi
(kod: `specialists_knowledge/` üzerinde sayım, 2026-12-27):

| Kalem | Sayı | Not |
|---|---|---|
| Ham dosya (3 Yandex kökü) | 218 | manifest.json |
| Metni çıkarılan | 209 | pdf-metin + sınırlı OCR; .ppt/.doc LibreOffice |
| Çıkarma başarısız (OCR/tarama) | 9 | 5 Adli tıp JPG, 3 İlk yardım JPG/PDF, 1 şifreli sdocx |
| Kurumsal erişilemeyen kaynak | 1 | SharePoint "4. Sınıf" (403) — indirilmiş SAYILMAZ |
| Envanter satırı | 9.864 | 218 dosya satırı + 9.646 konu satırı |
| Tekilleştirilmiş konu | 9.367 | specialty+dosya+konum yolu anahtarıyla (279 yinelenen satır düştü) |
| LLM tohumlu birim (units.jsonl) | 774 | hepsi dosya+bölüm+sayfa referanslı |
| Deterministik tam kapsam birim (units_full) | 9.646 | her alt başlığın kaynak metni (note_section) |
| LiteratDENT referans birimi | 8.263 | sayfa referansı YOK (kaynak künyesi var) |
| Klinik yöntem/tedavi katmanı | 32 | units_tedavi + units_yontem |
| Resmi kaynak birimi (units_official) | 47 | 4 uzmanlıkta |
| TOPLAM birim satırı | 18.762 | tüm units*.jsonl (yöntem katmanı dahil) |
| Birleşik tekil birim | 18.123 | ifade+tür+uzmanlık anahtarıyla |
| Doğrulanmış (verified) birim | 0 | verified yalnız sınav döngüsüyle artar — dürüst sayaç |

"Ders notu paketi" 17 uzmanlıkta; `dental_materials` ve `implantology` yalnız
LiteratDENT referans birimi taşır; `general_dentistry` bilinçli olarak paketsizdir
(yönlendirici ajan). Kapsam matrisi: 9.646 structured / 0 inventoried-eksik /
0 verified. Eksikler raporlanmıştır; %100 kapsam iddiası YOKTUR.

## 3. Bu dala taşınan iyileştirme: typo toleransı + konu-terim sinyali

Ölçümle bulunan iki boşluk kapatıldı (`app/specialists/routing.py`):

1. **Diakritik katlama eksikti.** Retrieval katmanı `çğıöşü → cgiosu`
   katlaması yapıyordu ama yönlendirme YAPMIYORDU: "kuretaj" gibi klavye
   hatalı sorgularda anahtar kelimeler hiç eşleşmiyordu. Artık iki taraf da
   aynı katlamayla normalize ediliyor.
2. **Başlık tabanlı konu-terim sinyali eklendi.** `topic_inventory.json`
   başlıklarından (tembel, köke-göre-önbellekli) belirgin terim indeksi
   kurulur: bir terim en fazla 3 uzmanlıkta geçiyorsa sinyal taşır
   (ağırlık 1/uzmanlık_sayısı); ders/klasör yapı sözcükleri hariç tutulur.
   Provider çağrısı YOKTUR; sıfır maliyet.

Ölçülen etki — 1000 soruluk kapalı sınav (aynı anahtar, aynı harness):

| Metrik | Eski | Yeni | LLM backbone (canlı, n=51) |
|---|---|---|---|
| Yönlendirme top1 | 0,210 | **0,731** | 0,404 |
| Yönlendirme top3 | 0,264 | **0,897** | 0,574 |
| Uçtan uca erişim e2e_hit@12 | 0,150 | **0,614** | 0,277 |
| strict_hit@12 (retrieval) | 0,839 | 0,839 | — |

104k setinden 4201'lik örneklem (yeni yönlendirme): yönlendirme top3
**0,1259 → 0,5104**; hit@12 tüm stillerde değişmedi (retrieval'a
dokunulmadı). Uzmanlık bazında en büyük kazanımlar: orthodontics 0,12→0,86,
oral_diagnosis_radiology 0,15→0,78, restorative 0,32→0,81,
emergency_first_aid 0,25→0,86. **Geriye giden uzmanlık sayısı: 0.**

Kalan zayıf noktalar (dürüst): `surgical_disease` (0,05) — soruları genel
tıbbi terimlerden türediği için belirginlik filtresi sinyali eler;
`dental_materials`/`implantology` — envanter satırı yok (yalnız referans
birimi), konu-terim sinyali tanımı dışıdır.

## 4. Sınırlar ve uyarılar

- Klasör-kökenli altın etiket, yönlendirme doğruluğunun ALT SINIRIDIR:
  tıbben savunulabilir alternatif yönlendirmeler "yanlış" sayılır.
- `units_full` birimleri ham ders metnidir: metnin pakette geçmesi, bilginin
  DOĞRULANMIŞ olduğu anlamına gelmez. verified=0 dürüst sayaçtır.
- Canlı uçtan uca kalite (n=17, GLM-4-Plus): pass 0 · partial 0,353 · f1 0,070
  · latency 90 sn — canlı koşu bu ortamda anahtar sağlanmadığından
  YENİLENMEDİ; kayıtlı sonuçlar geçerliliğini korur, üretim kararının
  önkoşulu değildir. Yeni canlı ölçüm için sağlayıcı erişimi gerekir.
- Bu ölçümler sağlayıcı ÇAĞRISIZDIR: maliyet $0, gecikme ~0.

## 5. Ekip 00 sözleşme uyumu (ClinicalEvidenceBundle / SpecialistAgent)

00 dalındaki `SpecialistAgent` protokolüne (`assess(facts, vision, literature)
-> SpecialistAssessment`, `app/unified_clinical_engine.py`) uyum:
`app/specialists/clinical_evidence.py` içinde `SpecialistAgentAdapter`.

- Protokol şeması birebir izlenir: doğrulanmış/model-üretimi olgu ayrımı,
  `candidate_only` görsel uyarısı, `clinical_use=false` literatür engeli,
  ABSTAIN'da evidence taşınmaz, kaynak birimlerinde birebir alıntı
  (source_id = `pk-<sha1>`, ≤80 karakter).
- İleri uyum KANITLI: 00'ın gerçek `app/clinical_evidence_bundle.py`'si bu
  dalın üstünde geçici konularak test edildi — **15/15 adaptör testi hem shim
  hem kanonik modda geçer**; 00'ın dosyası bu dala commit edilmedi.
- **BULUNAN SÖZLEŞME AÇIĞI (00'a iletildi):** kanonik `SPECIALTY_KEYS`,
  `dental_rag.specialty_router`'dan gelir ve 13 anahtardır
  (`oral_medicine`, `orofacial_pain`, `dental_public_health` ...). Uzman ajan
  registry'si 20 anahtar taşır; 7'si kanonik listede YOK
  (`dental_materials`, `implantology`, `laser_dentistry`, `forensic_dentistry`,
  `emergency_first_aid`, `occlusion`, `surgical_disease`) ve
  `public_health` ≠ `dental_public_health`. Adaptör bu geçişte: birebir
  eşlenenleri map'ler, kalanlarda alan-uyumlu yedek tip + belirsizlik notuyla
  değerlendirmeyi KAYBETTİRMEZ. Kalıcı çözüm 00'ın anahtar birleştirme
  kararıdır.

## 6. Yeniden üretim komutları

```bash
# anahtar (repo dışına; sisteme asla verilmez)
python scripts/eval/build_examiner_100k.py --key-out /home/z/heldout/key_100k.json
python scripts/eval/build_benchmark.py --key-out /home/z/heldout/key_1000.jsonl
# 4201 örneklemli offline ölçüm
python scripts/eval/run_examiner_100k.py --phase offline --sample 4201 --seed 2027 \
    --key /home/z/heldout/key_100k.json --out /home/z/heldout/offline.json
# 1000 soruluk benchmark offline
python scripts/eval/run_benchmark.py --mode offline \
    --key /home/z/heldout/key_1000.jsonl --out /home/z/heldout/bench1000.json
```

Anahtarın repoya girmesi yasaktır (`tests/test_examiner_integrity.py` denetler).
