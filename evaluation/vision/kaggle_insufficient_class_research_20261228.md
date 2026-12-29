# Kaggle Odaklı Eksik Sınıf Veri Araştırması + kaggle31 Teşhisi — 2026-12-28

**Sipariş sahibi:** repo owner — "kagglede de yetersiz veri bulunan eğitim için gerekli
eksiklikleri olanlar için de veri arayacaksın" (aynı emir paketindeki 18.000+ bilgi
doğrulaması ayrıca #287'ye raporlandı; bu belge veri araştırması kısmıdır).

**Kapsam:** specialist eğitiminde zayıf kalan sınıflar (Track A: TOOTH_FRACTURE,
ROOT_RESORPTION_GENERIC, CYST_HELPER, BONE_DEFECT_HELPER) + 62 TEST_DATA_INSUFFICIENT
hedef grubu. **Yöntem:** canlı Kaggle taraması (5 sorgu dalgası; kaggle.com alan
kısıtı + genel web), her aday sayfa canlı doğrulandı; kaggle31 v6 zip anonim indirilip
13.932 etiket dosyasının TAMAMI sayıldı.

---

## 1. TEŞHİS — zayıf sınıflar KAYNAK sınırlı (yeni kanıt, bugün üretildi)

`kaggle31` (`lokisilvres/dental-disease-panoramic-detection-dataset`) **v6** — zip 2.547.176.628
bayt, anonim HTTP 206 ile indirildi (**SHA-256 `6ded7495cd47283b6b4b7a42dc437bb0d0c54cbcdb09ee4d83529e0c52786bfa`**),
41.802 zip girdisi, **13.932 YOLO etiket dosyasının tamamı** okundu, **136.891 kutu** sayıldı.
Kanıt: `evaluation/vision/kaggle31_v6_class_distribution.json` (tam dağılım, split bazlı).

| kaggle31 sınıfı (karşılık gelen sinyal) | TÜM v6 kutu | train/valid/test | eğitimde kullanılan | Teşhis |
|---|---|---|---|---|
| 14 Fracture teeth (TOOTH_FRACTURE) | **11** | 9/2/0 | 5 | Kaynakta yok — dış veri ZORUNLU |
| 29 Root resorption (ROOT_RESORPTION_GENERIC) | **3** | 3/0/0 | 3 | Kaynakta yok — dış veri ZORUNLU |
| 28 Cyst (CYST_HELPER) | **5** | 4/1/0 | 4 | Kaynakta yok — dış veri ZORUNLU |
| 20 Bone defect (BONE_DEFECT_HELPER) | **1** | 1/0/0 | 1 | Kaynakta yok — dış veri ZORUNLU |
| 8 Retained root + 10 Root Piece (RESIDUAL_ROOT) | 174 + 2.613 | — | 1.940 | Yeterli (mAP50 0,735 ile uyumlu) |
| 13 Bone Loss (BONE_LOSS_GENERIC) | 3.130 | 2.646/484/0 | 2.554 | Yeterli (0,492 ile uyumlu) |
| 23+27+22+17+26+24 ortodonti kümesi (ORTHODONTIC_APPLIANCE) | 452 | — | 372 | Kısmen yeterli (0,640) |

**Sonuç:** eğitim hattı mevcudun neredeyse tamamını kullanmış; hasta-disjoint havuz yeniden
kurulsa bile 1–11 kutuluk sınıf eğitilemez. Bu dört sınıf için yeni anotasyonlu kaynak şart.

**GİZLİLİK BULGUSU (yeni):** kaggle31 dosya adları HASTA ADI + tarih içeriyor
(ör. `NAJIB_MARDANLOO_MASUME_2020-07-12…`, `MOHAMADI_ATEFEH_2020-06-01…`,
`Karaptiyan_Robert_50yo_13032021…`; 13.932 etiket dosyasında bu desen). Apache 2.0 lisans
şeridi lisans yönünden commercial_ok kalsa da, üretim/ticari kullanım öncesi dosya adları
mutlaka hash'lenip değiştirilmelidir (PII). Kilitli havuzdaki kopyalar SHA-256 ile izleniyor;
ek çalışma alanı kopyalarında anonimleştirme eğitim hazırlık adımına eklenmelidir.

## 2. Kaggle taraması — yeni erişim/veri bulguları

### 2.1 Tufts TDD Kaggle aynası — ERİŞİM DEĞİŞİKLİĞİ (tek gerçek yeni bulgu)

- `tommyngx/the-tufts-dental-database-2022`: 1.000 pano, ~2.845 uzman bulgusu; 5 seviye
  (anatomik konum / çevre özellikleri / radyoopasite / çevre yapıya etki / anormallik
  kategorisi) + Expert/Radiographs/Segmentation/Student klasörleri; 9.005 dosya, 680,27 MB.
- Kaggle sayfası lisansı: **CC BY-NC-SA 3.0 IGO** (yükleyici beyanı; resmi tdd.ece.tufts.edu
  hâlâ lisans yayımlamıyor ve form-kapılı).
- Değer: PERIAPICAL_RADIOPACITY + JAW_RADIOLUCENT/RADIOPAQUE + CYST_HELPER yakınsaması —
  62 TEST_DATA_INSUFFICIENT hedefinin patoloji-bulgulu pano kısmı için en kapsamlı
  herkese-açık sınıflandırma GT'si.
- Katalog/lisans matrisi güncellendi: `tufts_tdd_pan` access `gated_manual_approval` →
  `public_kaggle_research` (ayna doğrudan indirilebilir; özgün kanal notta belgeli),
  license_lane `unknown` → `research_only` (NC). Üçüncü-parti yükleme olduğu ve etiketin
  yükleyici beyanı olduğu notta açık tutuldu; özgün sahiplerle teyit önerilir.
- Doğrulama: `tests/test_training_sources.py` 9/9 yeşil; `scripts/license_matrix.py`
  yeniden üretildi (62 kaynak; otomatik 8 değişmedi).

### 2.2 Tekrar/lower-value tespitler (kataloğa EKLENMEDİ — dürüst liste)

| Kaggle seti | Karar | Gerekçe |
|---|---|---|
| `muhammadsajad/periapical-xrays` (534) | değişiklik yok | katalogdaki `periapical_endo_perio_534` ile AYNI (endo/perio/combined sınıfları, Unknown etiketi) |
| `truthisneverlinear/childrens-…-dataset` | değişiklik yok | = `children_pano_80x80` (CC0) |
| `truthisneverlinear/dentex-challenge-2023` | değişiklik yok | = `dentex_zenodo_2023` |
| `ikyd26/m-tm-dataset` + `expert-annotated-mtm` | değişiklik yok | = `exan_mtm` (CC BY-NC) |
| `imtkaggleteam/dental-radiography` (CC BY-SA 4.0; 1.272 dosya) | eklenmedi | yalnız sınıflandırma klasörleri; kutu/poligon GT yok → tespit eğitimine uygun değil |
| `orvile/dental-opg-xray-dataset` v4 (836: 232 özgün + 604 artırılmış) | eklenmedi | artırılmış/yinelenen içerik + telefon-çekimi kalite riski |
| `thunderpede/panoramic-dental-dataset` | eklenmedi | çürük maskeleri; köken "open source" belirsiz; çürük zaten kapsanıyor |
| `daverattan/dental-xrary-tfrecords` (116 hasta) | eklenmedi | Mendeley hxt48yk462 aynası; "Other/Unspecified" lisans; küçük |
| `humansintheloop/teeth-segmentation-…` (598; 15.318 poligon) | eklenmedi | diş segmentasyonu; patoloji GT değil |
| `maazmakhdoom/dental-cavity-detection-dataset` (418) | eklenmedi | çürük; mevcut kaynaklarca kapsanıyor |
| `linchundan/a-cbct-mandibular-canal-segmentation-dataset-v1` (MCSTU) | eklenmedi | MANDIBULAR_CANAL_HELPER zaten yeterli (621 kutu) |
| MaxiDent-OBBox, Dental OPG Kennedy, `detectioncla/cbct-teeth-segmentation`, Dental_X-rayPanoramic_semanticsegmentation, Dental Radiography Segmentation | eklenmedi | diş yerelleştirme/segmentasyon; patoloji GT değil |

### 2.3 Kaggle'da hâlâ BOŞ gruplar (arama tükendi; uydurma veri üretilmez)

TMJ kondil (CONDYLAR_FLATTENING / EROSION / ASYMMETRY), ROOT_DILACERATION, endo-kalite
(UNDERFILLED / OVERFILLED_ROOT_CANAL, BROKEN_ENDO_INSTRUMENT), WIDENED_PDL /
LOSS_OF_LAMINA_DURA, PERI_IMPLANT_BONE_LOSS, PAI 5-derece — Kaggle'da anotasyonlu set YOK.
**Bu taramayla birlikte TOOTH_FRACTURE / ROOT_RESORPTION / CYST / BONE_DEFECT de
"Kaggle'da gerçek GT yok" listesine kesin şekilde eklendi** (§1 teşhis bunun kanıtı).
Bu gruplar için dosyalı kapılı yollar geçerli: PRAD-10K (PAI), RCT-PEARL (endo kalite),
BoneLoss-PAN769 (CEJ/kret geometri), MouthCare (intraoral), Pandent (TMJ/furkasyon) —
tümü owner başvuru eylemi (`missing_sources_research_20261228.md` §5 tablosu).

## 3. Zayıf sınıflar için somut yol haritası (öncelik sırasıyla)

1. **Tufts aynasını indir + 5-seviyeli bulgu haritasını çıkar** (research lane): anormallik
   kategorilerinin TOOTH_FRACTURE / CYST_HELPER / JAW_RADIOLUCENT / JAW_RADIOPAQUE
   sinyalleriyle eşlenmesi; görüntü SHA-256 manifesti + kilitli 564 hash kesişim denetimi
   (`scripts/manifest_leakage_audit.py`) eğitim-öncesi zorunlu.
2. **Kapılı kaynak onayları (owner eylemi):** PRAD-10K, RCT-PEARL, BoneLoss-PAN769,
   MouthCare, Pandent — beş onay 62 TEST_DATA_INSUFFICIENT hedefinin en büyük kısmını açar.
3. **Fracture/resorption/cyst/bone-defect:** Tufts indirildikten sonra gerçek kutu sayıları
   ölçülecek; yine yetersizse bu dört sınıf için tek dürüst yol anotasyon yatırımıdır
   (klinik veri + uzman etiketi) — sentetik/uydurma kutu üretilmez.
4. **kaggle31 PII anonimleştirme** eğitim hazırlık adımına eklenir (§1 gizlilik bulgusu).

## 4. Kanıt ve testler

- kaggle31 v6 zip SHA-256 `6ded7495cd47283b6b4b7a42dc437bb0d0c54cbcdb09ee4d83529e0c52786bfa`;
  dağıtım kanıtı: `evaluation/vision/kaggle31_v6_class_distribution.json` (meta + split bazlı 31 sınıf).
- `python3 -m pytest -q tests/test_training_sources.py` → **9 passed** (katalog değişikliği sonrası).
- `scripts/license_matrix.py` → 62 kaynak; tufts satırı "CC BY-NC-SA 3.0 IGO (…) / research_only".
- Kaggle sayfası doğrulamaları: Tufts aynası (lisans etiketi + 9.005 dosya + 680,27 MB),
  periapical-xrays (534 dosya, 5 sınıf) — 2026-12-28 canlı.

## 5. Değerlendirme kerneli durumu (aynı oturumda canlı probe)

`cihanakak47/dentalai-vision48-specialists-eval-v1` — kimlik doğrulamalı API probe
2026-12-28T08:38:29Z: **queued** (GPU kuyruğu). QUEUED ≠ COMPLETED; çıktı çekilip
guard'lar doğrulanana kadar hiçbir eski-yeni metriği yayımlanmayacak. 30 dakikalık izleyici
cron aktif (probe geçmişi `kaggle_v43_launch.json` `specialists_eval.probe_history`).
