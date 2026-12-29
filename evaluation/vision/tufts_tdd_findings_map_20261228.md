# Tufts TDD bulgu haritası — indirildi, sayıldı, denetlendi (2026-12-28)

**Kaynak:** `tommyngx/the-tufts-dental-database-2022` (Tufts TDD Kaggle aynası) ·
zip 309.033.491 bayt · **SHA-256 `7a2de68b…`** · 9.005 girdi · 1.000 pano radyograf.
**Lisans:** CC BY-NC-SA 3.0 IGO (yükleyici beyanı) → **research_only şeridi**; üçüncü-parti
yükleme olduğu, özgün kanalın form-kapılı olduğu katalogda açık tutuldu — özgün sahiplerle
teyit önerilir. Bu doküman bir VERİ ÖLÇÜMÜDÜR; bu koşuda eğitim yapılmadı, "eğitildi" iddiası yok.

## 1. Uçtan uca doğrulanan envanter (expert.json — 1.000 kayıt)

- **374 uzman bulgusu / 340 görüntü** (660 kayıt "none"); bulgu başına görüntü: 1 bulgu ×311,
  2 ×25, 3 ×3, 4 ×1.
- Üst kategori: **Periapical 217** · Non-Odontogenic 105 · Pericoronal 48 · Inter-Radicular 4.
- Kenar tanımı (L1): well-defined 231 / ill-defined 143. **Dansite (L2): radiolucent 128 ·
  radiopaque 125 · mixed-septae/calcification 109.** L4 abnormalite alanı çoğunlukla boş
  ('?' 371; inflammation 8, developmental 5, trauma 1, benign_cyst_neoplasia 1).
- **374 bulgunun TAMAMI poligon (detection GT) taşıyor** — bbox türetilebilir.

## 2. Hedef eşleme (anahtar kelime taraması; title + seviye cevapları + description)

| Hedef sinyal | Bulgu | Görüntü | Okuma |
|---|---|---|---|
| PERIAPICAL | 221 | 210 | PERIAPICAL_RADIOLUCENCY/…RADIOPACITY için en büyük blok |
| JAW_RADIOLUCENT | 146 | 136 | 62-listesindeki JAW_RADIOLUCENT_LESION için gerçek GT |
| JAW_RADIOPAQUE | 128 | 123 | JAW_RADIOPAQUE_LESION için gerçek GT |
| JAW_MIXED_DENSITY | 110 | 110 | JAW_MIXED_DENSITY_LESION için gerçek GT |
| CYST_HELPER | 62 | 49 | specialist Track A'daki 4 kutuluk CYST_HELPER için ilk gerçek kaynak |
| IMPACTED_TOOTH | 33 | 25 | mevcut havuzla örtüşmez, takviye niteliği |
| ENDO_POST | 16 | 14 | 235 kutuluk mevcut havuca ek niteliği |
| BONE_LOSS (generic) | 15 | 14 | geometri GT değil (CEJ/kret yok) — sınırlı değer |
| **TOOTH_FRACTURE** | **7** | **6** | **YETERSİZ** — teşhis değişmedi: dış veri/anotasyon şart |
| CARIES | 6 | 6 | mevcut kaynaklar zaten kapsıyor |
| IMPLANT | 6 | 6 | mevcut kaynaklar zaten kapsıyor |
| ROOT_RESORPTION | 5 | 4 | YETERSİZ |
| ORTHODONTIC_APPLIANCE | 0 | 0 | Tufts patoloji odaklı — beklenen |

## 3. Sızıntı denetimi — TEMİZ

- **Tufts 1.000 radyograf ∩ 564 kilitli holdout hash = 0** (`tufts_tdd_findings_map_20261228.json`
  → `holdout_kesisim`). Tufts havuzu tamamen yeni görüntü getirir: hem eğitim hem kilitli test
  havuzu genişletmesi için uygundur (yeniden kilitleme kararı owner eylemidir).
- Radyografi başına SHA-256 manifesti kanıt dosyasında (`radyograf_sha256_manifest`).

## 4. Karar ve yol haritası güncellemesi

1. **62 TEST_DATA_INSUFFICIENT — en büyük araştırma-şeridi kilidi açıldı:** JAW_RADIOLUCENT (136),
   JAW_RADIOPAQUE (123), JAW_MIXED_DENSITY (110), PERIAPICAL (210), CYST (49) görüntüsüyle
   önceki "Kaggle'da GT yok" grubu ilk kez gerçek anotasyonlu malzeme aldı. 15 pozitif + 15
   negatif hasta-disjoint kilitli test eşiği bu hedefler için artık ulaşılabilir.
2. **ORTHO/ENDO_POST/RESIDUAL_ROOT:** zaten yeterli/iyi durumda (ORTHO 0.640 mAP,
   RESIDUAL_ROOT ACCEPT); Tufts takviye niteliği taşır.
3. **TOOTH_FRACTURE (7) / ROOT_RESORPTION (5) / BONE_DEFECT:** Tufts da çözmedi —
   `kaggle_insufficient_class_research_20261228.md` §1 teşhisi geçerli: anotasyon yatırımı
   veya kapılı kaynaklar (PRAD-10K, RCT-PEARL, BoneLoss-PAN769, MouthCare, Pandent — owner
   başvuruları) tek dürüst yol.
4. **Bilinen sınırlar:** eşleme anahtar kelime tabanlıdır (kesin etiket üretimi poligon sınıf
   eşlemesi adımını gerektirir); Tufts yalnız PANORAMIC modality; L4 abnormalite alanı çoğunlukla
   boş olduğundan kesinlike sınıflandırması değil DANSITE + ÜST KATEGORI matrisi kullanılmalı.

## 5. Kanıt seti (bu dizin)

`tuffs_tdd_zip_meta_20261228.json` · `tufts_tdd_findings_map_20261228.json`
(kaynak zip SHA-256, tam sayımlar, hedef eşleme, radyografi SHA-256 manifesti, holdout kesişimi).

Not: `training/source_catalog.py` içindeki `tufts_tdd_pan` girdisi (access
`public_kaggle_research`, lane `research_only`) bu indirmeyle tutarlıdır; katalog değişikliği
gerekmedi.
