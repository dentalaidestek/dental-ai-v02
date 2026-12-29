# Vision48 Specialists — v3 (Track T/I/P) COMPLETED + guards PASSED — 2026-12-29

**Kernel:** `cihanakak47/dentalai-vision48-specialists-v3` (script, GPU, internet) ·
authenticated probe: **KernelWorkerStatus.COMPLETE @ 2026-12-29 ~01:40Z** ·
run reference kf/389683118 · seed 42 · imgsz 960 ·
`kaggle_specialists_v3_launch.json` (QUEUED kaydı) bu çalıştırmanın fırlatma kaydıdır.

Bu çalıştırma `next_training_protocol_20261229.md` protokolüne göre üç paralel uzman
track'i eğitti: **T** (Tufts research, 3 hedef), **I** (implant marka prototipi),
**P** (apical3926 PAI ordinal 3<4<5). Ana line (`specialists-v1` v4, ENDO_POST + apico
takviyesi) ayrı kernel'de koştu; bkz. `kaggle_specialists_v1_v4_training_results.md`.

## Guard doğrulaması — üçü de PASS (kernel çıktısı üzerine repo tarafında yeniden hesaplandı)

1. **Checkpoint SHA-256 manifestle birebir — PASS (3/3).** Üç export best.pt indirildi,
   SHA-256 repo tarafında yeniden hesaplandı ve kernel manifestindeki `checkpoint_sha256`
   ile karşılaştırıldı:

   | Track | Checkpoint | Bytes | Manifest sha | Gözlenen sha | Eşleşme |
   |---|---|---|---|---|---|
   | T_tufts_research | vision48_tufts_research_best.pt | 19 194 458 | `c64f998f…495bf` | aynı | ✔ |
   | I_implant_brand | vision48_implant_brand_best.pt | 5 547 610 | `c550645a…0258f` | aynı | ✔ |
   | P_apical3926_pai | vision48_pai_apical3926_best.pt | 19 193 114 | `f4fe6476…0d9b38` | aynı | ✔ |

2. **Train manifest ∩ kilit v2 (654 hash) = 0 — PASS.** Kilit dosyası `assets/locked_holdout_hashes_654_v2.txt`
   birebir 654 hash içeriyor; dosyanın SHA-256'sı `9620b081…2b034` = manifest `locks.v2_sha256` =
   T-track `lock_sha256_used`. Kesişimler (repo tarafı `manifest_leakage_audit.py`, verdict
   JSON'ları bu dizinde): T 614 benzersiz → **0**, I 281 benzersiz → **0**, P 3 865 benzersiz → **0**
   (ek olarak P ayrıca 564 kilit ile de **0**: `kaggle_specialists_v3_leakage_audit_track_P_lock564.json`).
   Hepsi `LEAKAGE_FREE_MANIFEST_COMPLETE`.

3. **PAI in-kernel rehash kaydı = 0 — PASS.** Kernel manifestinde
   `tracks.P_apical3926_pai.in_kernel_rehash_lock_intersections = 0`; PAI manifestinin kendi
   `leakage_audit` alanı da `lock_v1_564_intersections: 0`, `lock_v2_654_intersections: 0`,
   `verdict: LEAKAGE_FREE_MANIFEST_COMPLETE`.

## Track T — Tufts research (research_only, CC BY-NC-SA 3.0 IGO) — eğitildi; val metrikleri KULLANILAMAZ

yolo11s @ 960, batch 8, 80/80 epoch (erken durma yok). Havuz: 533 train + 82 val;
v2 kilidine göre **45 görüntü eğitim havuzundan hash ile çıkarıldı** (`lock_excluded_images: 45`).
Sınıflar: periapical__radiopaque, inter_radicular__radiopaque, pericoronal__radiolucent
(7 sınıf kapsam-yetersizliği nedeniyle dışlandı).

**Dürüst bulgu (hata olarak kaydedildi, gizlenmedi):** `results.csv` tüm 80 epoch boyunca
val P/R/mAP50/mAP50-95 = **0.000** (train loss 3.2e-05'e kadar düzgün düştü; kernel manifestindeki
`val_metrics.map50 = 0.0`). Bu örüntü train-loss konverjansı + sıfır val eşleşmesiyle en tutarlı
olarak **val etiket/split uyumsuzluğunu** (etiket yolu veya sınıf indeksi) işaret ediyor; modelin
"Tufts'ta kötü" olduğu sonucu ÇIKARILAMAZ. Track T için **hiçbir doğruluk iddiası YOK**;
kök neden bağımsız eval kernelinde ve bir sonraki düzeltme turunda çözülecek (KNOWN_ISSUE_T_VAL_ZERO).

## Track I — implant marka prototipi (commercial_ok, CC BY 4.0) — gerçek metrikli

yolo11n @ 960, batch 8, 60/60 epoch. Havuz: 240 train + 60 val, 6 sınıf
(Astra, Bego, Bicon, ITI, mis, nobel). **Bu bir 80-hedef klinik kabiliyeti DEĞİL** — yeni kabiliyet
prototipi; PERI_IMPLANT_BONE_LOSS kapanmadı.

Kernel manifest val metrikleri: **mAP50 = 1.000, mAP50-95 = 0.8806**, per-class AP50 6/6 = 1.000.
results.csv son epoch: mAP50 0.8731 / mAP50-95 0.2853 (epoch-ortalaması) — manifest değerleri
best.pt üzerindeki final val'dandır. Marka tespiti kapalı havuzda AYRICA ölçülecek; "1.0" değeri
yalnızca kendi val split'inin iç metrikleridir (60 görüntü, prototip ölçeği).

## Track P — apical3926 PAI ordinal (commercial_ok, CC BY 4.0) — gerçek metrikli

yolo11s @ 960, batch 8, 70/70 epoch. Havuz: 3 532 train + 392 val = 3 924 görüntü,
21 833 ordinal PAI kutusu (PAI3 13 836 · PAI4 5 671 · PAI5 2 326), 2 198 bozuk kutu atlandı.
Kimlik eşlemesi bu daldaki önceki commit'te çözüldü ve pinned paketle (849 MB) kuruldu.

Kernel manifest val metrikleri (best.pt): **mAP50 = 0.2942, mAP50-95 = 0.1236**;
per-class AP50: PAI3 0.284 · PAI4 0.291 · PAI5 0.307 (ordinal sınıflar arasında dengeli).
`reports/pai_ordinal_calibration.json` bu dizine ayrıca kaydedildi.

## Artefaktlar (SHA-256: `kaggle_specialists_v3_artifacts_sha256.json`)

- `vision48_training_v3/export/vision48_tufts_research_best.pt`, `vision48_implant_brand_best.pt`,
  `vision48_pai_apical3926_best.pt` (Kaggle kernel çıktısı; slug + sha256 kanonik referans)
- `kaggle_specialists_v3_training_manifest.json` (T/I/P master manifest, birebir kopya)
- `kaggle_specialists_v3_train_manifest_pai.json` (P manifesti; kendi in-kernel leakage_audit'i dahil)
- 4 adet leakage audit verdict JSON'u (bu dizinde)

## Bu çalıştırma NE olup NE değildir (dürüst kapsam)

- **OLAN:** üç uzman checkpoint'inin gerçek eğitimi + tamamlanmış guard zinciri
  (checkpoint sha 3/3, kilit-v2 kesişimi 0/0/0, PAI rehash 0) + T-track val arızasının
  açık kaydı + eval kerneli için girdi (specialists-v3 çıktıları eval'e kernel-source olarak bağlı).
- **OLAYAN:** kapalı havuz değerlendirmesi (sıradaki adım: `dentalai-vision48-specialists-eval-v3`
  kerneli; TP>=13, TN>=13, loc>=0.80, conf 0.5, IoU 0.3 karar kuralı — guard düşürmek yasak),
  üretim (Modal/production değişmedi), T-track doğruluk iddiası (YOK — val arızalı).
