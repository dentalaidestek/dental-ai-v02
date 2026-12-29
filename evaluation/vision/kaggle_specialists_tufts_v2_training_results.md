# specialists-tufts-v2 Eğitim Sonucu (T-only yeniden eğitim) — 2026-12-29

**Kernel:** `cihanakak47/dentalai-vision48-specialists-tufts-v2` · **Durum: COMPLETE** (sonda 2026-12-29T05:56:52Z)
**Dal:** `ai-motor/10-kaggle-vision-20261227` · Kanıt: `kaggle_specialists_tufts_v2_training_verdict.json`

## Arka plan

v3 eğitim koşusunda Track T (Tufts) 80 epoch boyunca **val mAP = 0.000** üretmişti (KNOWN_ISSUE_T_VAL_ZERO). Kök neden kanıtlanmıştı: pozitif adaylar uzantısız **stem** ile anahtarlanıyor (`1`), gerçek dosyalar `1.JPG` idi → `is_file()` False → 172 pozitifin TAMAMI sessizce atılmıştı (615 background-only görüntü, 0 kutu, sahte konverjans). tufts-v2 bu arızayı düzeltmek için fırlatıldı (commit `bcdd8758`).

## Guard zinciri — TÜMÜ GEÇTİ (çıktıdan doğrulandı)

| Guard | Ölçüt | Sonuç |
|---|---|---|
| G1 | per_class_images_train > 0 | **PASS** — {0: 22, 1: 48, 2: 35} |
| G1b | per_class_images_val > 0 | **PASS** — {0: 6, 1: 14, 2: 8} |
| G2 | final val mAP50 > 0.0 | **PASS** — epoch 73, mAP50 = **0.05373** (v3 arıza imzası 0.000 DEĞİL) |
| G3/G3b | örneklem etiket dosyaları dolu | **PASS** — train 4/12, val 2/6 dolu (0 bayt olanlar background/negatif görüntüler) |
| G4 | kilitli-pozitif eğitim dışı | **PASS** — lock_excluded = **90** (kilitli v2 havuzun 90 test vakasının tamamı) |

## Eğitim gerçekleri

- **Havuz:** 635 train / 107 val görüntü (pozitifler: 105 train / 28 val; kalanı background/negatif)
- **Val metrikleri (manifest):** mAP50 **0.0549** / mAP50-95 **0.0272**; per-class AP50: [0.000, **0.165**, 0.000]
- **Checkpoint:** `vision48_tufts_research_best.pt` — SHA-256 `4203da317d64ea0c7809914d82324c3294c0cf01fbace0d7f53a9210e5b4eb46`
- **Sızıntı denetimi:** 90 kilitli v2 test vakası eğitim dışında (G4); Tufts 1.000 radyografi ∩ kilit v1 (564) = 0 (önceki QA)

## Dürüst değerlendirme

- Val mAP50 = 0.054 **düşüktür**: 3 hedef (JAW_RADIOPAQUE / JAW_RADIOLUCENT / PERIAPICAL_RADIOPACITY) için sadece ~105 pozitif train görüntüsü vardı ve sınıf 0/2 val AP'si 0.000'dır. Bu koşu **arızayı düzeltti** (gerçek pozitif eğitimi), ancak model gücü sınırlı kalabilir.
- **Hiçbir kabul metriği bu kayıtta yayımlanmaz.** Karar kuralı (TP≥13 · TN≥13 · loc≥0.80 · conf 0.5 · IoU 0.3) yalnız **eval-v4** kilitli havuz karşılaştırmasında uygulanır: kilitli v2 havuz 90 vaka (3×15+15), eski-yeni (v3 arızalı modelin 0/15'lerine karşı).
- Kaynak: Tufts TDD research lane (CC BY-NC-SA 3.0 IGO) — sahibin 2026-12-29 lisans izni kaydıyla kullanım açıktır.

## Sıradaki adım

`dentalai-vision48-specialists-eval-v4` fırlatıldı (aynı gün): tufts-v2 modelini kilitli v2 havuzda 3×(15+15) vakada değerlendirir; guard'lar geçmeden metrik yayımlanmaz (fail-closed).

## Bağımsız repo tarafı doğrulaması (Ekip 10 cron turu, 2026-12-29 ~06:00Z)

Aynı çıktı bu turda bağımsız olarak yeniden indirildi ve ÜÇ guard repo tarafında yeniden
hesaplandı (operatör "yeniden hesapla" disiplini, örüntü 4):

1. **Checkpoint SHA-256:** `vision48_tufts_research_best.pt` (19 193 562 B) lokalde
   yeniden hash'lendi → `4203da31…b4eb46` = manifest `checkpoint_sha256` (birebir).
2. **Kilit v2 bütünlüğü:** gömülü `locked_holdout_hashes_654_v2.txt` 654 hash içeriyor;
   dosya SHA `9620b081…2b034` = manifest `locks.v2_sha256`.
3. **Sızıntı:** `scripts/manifest_leakage_audit.py` yeniden koşuldu → 742 kayıt / 740
   benzersiz hash, kilit v2 kesişimi **0** → `LEAKAGE_FREE_MANIFEST_COMPLETE`
   (kayıt: `kaggle_specialists_tufts_v2_leakage_audit.json`).

Ek kanıt dosyaları (bu tur): `kaggle_specialists_tufts_v2_artifacts_sha256.json`
(6 artefaktın lokalde yeniden hesaplanmış SHA-256 envanteri) ve
`kaggle_specialists_tufts_v2_training_manifest.json` (birebir kopya).
Val mAP'nin düşüklüğünün kök nedeni veri yetersizliğidir (~127 pozitif/3 sınıf) — sınıf 0/2
için kaynak büyütme yolları `data_sources_license_agnostic_20261229.md` belgesindedir
(vzrad2-v6 CC BY 4.0 dahil).
