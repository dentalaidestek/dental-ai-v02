# Vision48 Specialists v1 hattı — v4 (Track A ENDO_POST + apico takviyesi) COMPLETED + guards PASSED — 2026-12-29

**Kernel:** `cihanakak47/dentalai-vision48-specialists-v1` ·
authenticated probe: **KernelWorkerStatus.COMPLETE @ 2026-12-29 ~01:40Z** ·
seed 42 · imgsz 960 · batch 4 · epochs 80/patience 15 (results.csv 71 epoch'ta erken durma).
Önceki turun COMPLETE'i (v2: `kaggle_specialists_v2_training_results.md`, mAP50 0.509 /
mAP50-95 0.253) bu hattın baseline'ıdır; v4 çalıştırması ENDO_POST hattını **apico takviyesi**
ile güçlendirir (cihanakak47/dentalai-apico715 kaynaklı veri + OOD holdout ayrımı).

## Guard doğrulaması — PASS (kernel çıktısı üzerine repo tarafında yeniden hesaplandı)

1. **Kilit v2 (654) bütünlüğü — PASS.** Kernel çıktısındaki `locked_holdout_hashes_654_v2.txt`
   654 hash içeriyor; dosya SHA-256 `9620b081…2b034` = kernel manifesti `holdout_file_sha256` =
   repo provenance.
2. **Sızıntı = 0 (iki bağımsız kaynak) — PASS.**
   - Kernel içi `leakage_verdict`: manifest_images 3 440, holdout_hashes 654,
     **intersection 0**, leaked_hashes [].
   - Repo tarafı `manifest_leakage_audit.py` (bu turda yeniden koşuldu): 3 434 benzersiz hash,
     kilit v2 ile **kesişim 0**, `LEAKAGE_FREE_MANIFEST_COMPLETE`
     (`kaggle_specialists_v1_v4_leakage_audit_track_A.json`).
3. **Holdout dışlamaları uygulandı — 347 görüntü** (243 train / 70 valid / 34 test; v2 ile aynı
   dosya — SHA-256 `4c8d0a7b…3131`, `kaggle_specialists_v2_holdout_exclusions_track_A.json` ile
   birebir aynı, bu yüzden ayrıca kopyalanmadı).

**Checkpoint SHA notu (dürüst kayıt):** bu hattın kernel manifesti
(`vision48_training_manifest.json`) `checkpoint_sha256` alanı taşımıyor (v3 hattının şemasından
farklı). Bu yüzden "manifestle birebir" karşılaştırması bu hat için kernel içinde tanımlı değil;
gözlenen SHA-256 kanonik referans olarak kaydedildi (v2 turundaki konvansiyonun aynısı):
`vision48_core31v3_best.pt` 19 253 594 bayt, **`664a7d54…7975bc`**
(`kaggle_specialists_v1_v4_artifacts_sha256.json`).

## Track A — core31 v4: apico takviyeli havuz (yolo11s @ 960, batch 4)

Havuz (exclusion sonrası): train 2 222 pozitif + 222 negatif · valid 404 · test 110;
train manifesti 3 434 benzersiz hash (v2'de 2 958 → apico takviyesi ~476 görüntü ekledi).
Valid annotasyonları: RESIDUAL_ROOT(0) 405 · BONE_LOSS_GENERIC(7) 459 · MANDIBULAR_CANAL_HELPER(6) 72 ·
ORTHO(4) 38 · **ENDO_POST(3) 33** · PRIMARY_TOOTH_HELPER(5) 110 · CYST_HELPER(8) 1.
v2'de ENDO_POST'un valid desteği 0'dı (DATA_INSUFFICIENT) — v4'te **33 valid kutusu** var.

**best.pt genel metrikler (kernel manifesti `result` alanı):**
**mAP50 = 0.5106 · mAP50-95 = 0.2580 · mAP75 = 0.2289**.
results.csv son epoch (71): mAP50 0.4862 / mAP50-95 0.2398 (epoch-ortalaması; best.pt final val
değeri manifest değeridir).

**v2 baseline karşılaştırması:** mAP50 0.509 → **0.5106** (+0.002), mAP50-95 0.253 → **0.2580**
(+0.005). Küçük ama gerçek artış; sınıf-bazlı iddia ancak per-class tablo kernel log'undan
çıkarılınca yapılır (bu tur log indirme kota limitine takıldı; per-class P/R/mAP iddiası YOK).

**Apico OOD holdout ayrımı:** `kaggle_specialists_v1_v4_apico_ood_holdout.json` — 138 OOD
görüntü eğitim dışında tutuldu (in-kernel OOD audit kaynaklı); bu dosya apico takviyesinin
görüntülerinin valid/test'e sızmadığının ayrı kanıtıdır.

## Artefaktlar (SHA-256: `kaggle_specialists_v1_v4_artifacts_sha256.json`)

- `vision48_training/export/vision48_core31v3_best.pt` (Track A best; Kaggle kernel çıktısı)
- `kaggle_specialists_v1_v4_train_manifest_track_A.json` (birebir kopya)
- `kaggle_specialists_v1_v4_apico_ood_holdout.json` (birebir kopya)
- `kaggle_specialists_v1_v4_leakage_audit_track_A.json` (repo tarafı verdict)

## Bu çalıştırma NE olup NE değildir (dürüst kapsam)

- **OLAN:** apico takviyeli Track A v4 eğitimi + tam guard zinciri (kilit bütünlüğü, çift kaynaklı
  kesişim=0, exclusions, OOD ayrımı) + v2 baseline'a karşı ölçümlü genel mAP artışı + checkpoint
  kanonik sha kaydı.
- **OLAYAN:** kapalı havuz değerlendirmesi (specialists-eval-v3 kernelinde aynı 654-hash havuz
  eski-yeni karşılaştırmasıyla koşacak), üretim dağıtımı (pinned production checkpoint'ler
  değişmedi), per-class doğruluk tablosu (kernel log'u bu turda indirilemedi).
