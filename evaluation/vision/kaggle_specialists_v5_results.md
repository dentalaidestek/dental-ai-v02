# v5 Track A eğitimi — tamamlandı, sızıntı 0, mAP50 0.5299 (2026-12-30)

**Kernel:** `cihanakak47/dentalai-vision48-specialists-v1` (GPU, tamamlandı — v5 koşusu)
**Görev:** Track A core31 uzman modeli v5 — ENDO_POST takviyesi (apico_715 + vzrad2-v6)
**Yeni checkpoint:** `vision48_core31v5_best.pt` — sha256 `4e1893d1cc981506…` (19.25 MB)
**Sınıflar:** 10 sınıf değişmedi (ENDO_POST = sınıf 3; data.yaml birebir doğrulandı)

## Takviye kaynaklar (v5)

- **apico_715:** yalnız train bölmesi, yalnız ENDO_POST → 438 pozitif + 44 negatif görüntü,
  1663 kutu. Test bölmesi (138 görüntü, 97 pozitif, 393 GT kutu) OOD disiplini gereği
  eğitime alınmadı ve `kaggle_specialists_v5_apico_ood_pool.json` olarak kanıtlandı.
- **vzrad2-v6:** mevcut 934 dosyaya 4851 kutu birleştirildi + 2692 yeni görüntü / 9979 kutu
  (train 1513, valid 658, test 521). Sınıf haritası: Retained root / Root Piece → RESIDUAL_ROOT,
  Root Canal Treatment → ENDO_POST(3), Mandibular Canal → 6.
- Kilit dışlama: 540 görüntü (v2 kilit havuzundan).

## Eğitim bölme özeti (manifest)

- train: 2222 pozitif + 222 negatif · valid: 404 pozitif · test: 110 pozitif
- val mAP50 = **0.5299** · mAP50-95 = 0.2630 · mAP75 = 0.2259

## Sızıntı denetimi — bağımsız repo-tarafı yeniden hesap: TEMİZ

- `train_manifest_track_A.json` (6132 kayıt / 6108 benzersiz sha) ∩ (lock v1 564 ∪ v2 654) = **0**
- apico OOD havuzu (138 sha) ∩ kilitler = **0**
- Kernel içi `leakage_verdict`: intersection 0, leaked_hashes [] (birebir uyumlu)
- Kayıt: `kaggle_specialists_v5_leakage_audit.json`

## ENDO_POST eski → yeni

- **Eski (eval-v5-tracka, kilitli havuz, aynı 15+15 havuz):** TP=7/15, recall 0.467,
  localization 0.400, TN 15/15 (FP=0), karar TRAIN.
- **Yeni:** ölçüm için **eval-v6** (`dentalai-vision48-specialists-eval-v6-tracka-v5`) fırlatıldı
  (2026-12-30): AYNI kilitli BASELINE_COVERED_POOL üzerinde yeni `vision48_core31v5_best.pt`'yi
  değerlendirir; checkpoint + train-manifest sha256 pin'li, fail-closed. Sonuç bir sonraki
  turda raporlanacaktır. **Metrik guard doğrulanmadan yeni sayı yayınlanmaz.**

## Kanıt dosyaları

- `kaggle_specialists_v5_training_manifest.json` — kernel manifesti + repo-tarafı doğrulama kaydı
- `kaggle_specialists_v5_leakage_audit.json` — bağımsız sızıntı hesabı
- `kaggle_specialists_v5_apico_ood_pool.json` — OOD havuzu (138 görsel, GT kutulu)
- `kaggle_specialists_pai_v2_v5_artifacts_sha256.json` — sha256 listesi
