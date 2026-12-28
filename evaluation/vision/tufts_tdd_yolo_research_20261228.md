# Tufts TDD → research-lane YOLO kutu seti — üretildi (2026-12-28)

**Ne üretildi:** `tufts_yolo_labels_research.zip` (48.250 bayt) — 340 etiketli görüntü /
**374 kutu** / 12 sınıf; `classes.txt` dahil. Üretim scripti: `scripts/tufts_to_yolo_research.py`
(kaynak zip SHA-256 `7a2de68b…` ile çift doğrulanabilir). İstatistik:
`tufts_tdd_yolo_research_stats_20261228.json`. **Bu bir research-lane etiket setidir;
eğitim koşulmamıştır, "eğitildi" iddiası yoktur.**

## Sınıflar — KAYNAK etiketleri korur (üst kategori × dansite; kayıpsız)

| Sınıf | Kutu | Görüntü |
|---|---|---|
| periapical__mixed_septae_calcification | 105 | 105 |
| non_odontogenic__radiopaque | 77 | 74 |
| periapical__radiolucent | 68 | 67 |
| pericoronal__radiolucent | 46 | 44 |
| periapical__radiopaque | 43 | 43 |
| non_odontogenic__radiolucent | 14 | 14 |
| non_odontogenic__none | 11 | 11 |
| inter_radicular__radiopaque | 4 | 4 |
| non_odontogenic__mixed_septae_calcification | 3 | 3 |
| periapical__? / pericoronal__mixed / pericoronal__radiopaque | 1+1+1 | 3 |

Poligon→bbox dönüşümü: her bulgunun TÜM poligonlarının bileşik sınırlayıcı kutusu,
görüntü boyutuna normalize (YOLO formatı `cls cx cy w h`); 0 kutu atlandı.

## ÖNERİLEN hedef crosswalk (PROPOSED — Ekip 20/sahip onayı bekler)

| Tufts sınıf | Aday hedef sinyal (80-hedef listesinden) | Not |
|---|---|---|
| periapical__radiolucent (67 görüntü) | PANORAMIC:PERIAPICAL_RADIOLUCENCY | doğrudan |
| periapical__radiopaque (43) | PANORAMIC:PERIAPICAL_RADIOPACITY | doğrudan |
| periapical__mixed_septae_calcification (105) | PERIAPICAL_RADIOPACITY ailesi / JAW_MIXED_DENSITY_LESION | anatomik konum periapical — klinik hedef seçimi Ekip 20 kararı |
| non_odontogenic__radiolucent (14) | PANORAMIC:JAW_RADIOLUCENT_LESION | doğrudan |
| non_odontogenic__radiopaque (74) | PANORAMIC:JAW_RADIOPAQUE_LESION | doğrudan |
| non_odontogenic__mixed_septae_calcification (3) | PANORAMIC:JAW_MIXED_DENSITY_LESION | doğrudan |
| pericoronal__radiolucent (44) | CYST_HELPER (foliküler kist sinyali) veya JAW_RADIOLUCENT_LESION | kesin ayrım uzman incelemesi ister |
| non_odontogenic__none (11) | dansite bilinmiyor — crosswalk DIŞI bırakıldı | dürüstlük kaydı |
| inter_radicular__radiopaque (4) | JAW_RADIOPAQUE_LESION (inter-radiküler) | destek sınırlı |

Crosswalk UYGULANMADI — etiket seti kayıpsız kaynak sınıflarıyla teslim edilir; hedef
eşleme kararı Ekip 20/sahip onayıyla `tufts_to_yolo_research.py` çıktı sınıf adları üzerinden
yeniden üretilebilir.

## Kullanım önkoşulları (eğitim koşusu öncesi)

1. Lisans şeridi research_only (CC BY-NC-SA 3.0 IGO) — yalnız araştırma hattı; ticari
   allowlist'e ALINMAZ.
2. Eğitim hazırlığında `locked_holdout_hashes_564.txt` kesişim denetimi ZORUNLU (bugünkü
   ölçüm: Tufts 1.000 radyograf ∩ 564 holdout = **0** — temiz; eğitim-öncesi yeniden koşulur).
3. Görüntüler kaynak zip içinde kalır (`data/tufts_tdd/tufts_tdd_2022.zip`, SHA-256
   `7a2de68b…`); etiket dosyaları görüntü adıyla birebir eşleşir (`53.JPG` → `labels/53.txt`).
4. Kaggle31 PII bulgusu Tufts için geçerli değil (dosya adları numerik; hasta adı yok —
   doğrulandı).

## 62 TEST_DATA_INSUFFICIENT etkisi

Crosswalk kabul edilirse kilitli test havuzu için 15+15 eşiği şu hedeflerde ulaşılabilir olur:
JAW_RADIOLUCENT (14+…), JAW_RADIOPAQUE (74), PERIAPICAL_RADIOLUCENCY (67),
PERIAPICAL_RADIOPACITY (43), CYST_HELPER (44, pericoronal yoluyla — klinik teyit şart).
TOOTH_FRACTURE (6) ve ROOT_RESORPTION (4) Tufts'ta da yetersiz — teşhis değişmedi.
