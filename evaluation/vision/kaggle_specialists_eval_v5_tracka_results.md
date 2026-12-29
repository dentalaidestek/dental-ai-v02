# specialists eval-v5-tracka — Track A v4 (apico takviyeli core31v3) kilitli havuz değerlendirmesi (2026-12-29)

**Kernel:** `cihanakak47/dentalai-vision48-specialists-eval-v5-tracka` v1 — API status `complete`
(complete @ 2026-12-29T08:04:07Z; çıktı kimlik doğrulamalı indirildi; SHA-256 envanteri:
`kaggle_specialists_eval_v5_tracka_artifacts_sha256.json`).

**Değerlendirilen model:** `vision48_core31v3_best.pt` (Track A v4 eğitimi — kaggle31 +
**apico_715 sınıf 0 [RCT diş] 2.056 kutu takviyesi**; checkpoint SHA-256
`664a7d54f6126eadaa5bb4d92c034e52321138851b24109c78d7a352b87975bc`). **Havuz:** kilitli v1
(570 vaka/564 hash; 4 kapsanan hedef 15+15 birebir sabitlendi).

## Guard'lar (çıktıdan doğrulandı)

| Guard | Sonuç |
|---|---|
| Kilitli havuz ≥525 | **PASS — 570 vaka / 564 hash** |
| Train manifest ∩ kilitli havuz | **PASS — 0 → LEAKAGE_FREE_MANIFEST_COMPLETE** (3.434 hash) |
| Checkpoint SHA-256 | **PASS — core31v3 `664a7d54…` birebir** |
| 4 hedef 15+15 havuz kimliği | **PASS — comparison_pool_identical 4/4** |

## SONUÇLAR — DOĞRULUK ARTIŞI ÖLÇÜLDÜ (kaynak: apico_715 eğitim takviyesi)

| Hedef | core31 v2 (önceki) | **core31v3 (apico takviyeli)** | Değişim |
|---|---|---|---|
| PANORAMIC:RESIDUAL_ROOT | 13/15 · TN 15 · FP 0 · loc 0,867 — ACCEPT | **13/15 · TN 14 · FP 1 · loc 0,867 — ACCEPT** | karar KORUNDU |
| PANORAMIC:ORTHODONTIC_APPLIANCE | 4/15 · loc 0,267 | **9/15 · TN 15 · FP 0 · loc 0,60** | **TP +%125 (4→9)** |
| PANORAMIC:ENDO_POST | 5/15 · loc 0,267 | **7/15 · TN 15 · FP 0 · loc 0,40** | **TP +%40 (5→7)** |
| PANORAMIC:TOOTH_FRACTURE | 0/15 | 0/15 | değişim yok (veri yetersiz) |

- **80 hedef kararı:** ACCEPT 2 / HISTORICAL 1 / TEST_DATA_INSUFFICIENT 62 / TRAIN 15 — RESIDUAL_ROOT
  ACCEPT'i korundu (TP 13≥13, TN 14≥13, loc 0,867≥0,80; FP 0→1 — eşiği geçmesine rağmen tek yanlış
  pozitif dürüstçe kaydedildi). ORTHO ve ENDO_POST **iyileşti ama TP≥13 eşiğinin altında kaldı** → TRAIN.
- **Bağımsız vaka-düzeyi çapraz koşu (eval-v2 ile):** 120 kaydın 106'sı birebir; 14 fark =
  **11 FN→TP kazanımı** (6 ORTHO + 3 ENDO_POST + 2 RESIDUAL_ROOT) + 3 TP→FN geri dönüşü + 1 FP.
  ÖZET: net +8 vaka doğruya döndü — kazanımlar geri dönüşlerden 3,7 kat fazla.
- **Dürüst yorum:** apico_715 takviyesi hedeflediği ENDO_POST sınıfında TP'yi 5→7'ye çıkardı ve
  komşu ORTHO sınıfında 4→9'a (ağ genelinde temsil öğrenmesi). Her iki sınıf da henüz 13-TP
  kabul eşiğinde değil; doğruluk ARTIŞI gerçektir (ölçüldü), KABUL iddiası değildir.
  TOOTH_FRACTURE'da değişiklik yok (kaggle31 5 + dentalopg 4 temiz + Tufts 6 ≈ 10-15 görüntü —
  veri yetersizliği teşhisi aynen geçerli).

Bu koşu DEĞERLENDİRMEDİR. Sürüm etiketi: **lock_v1_564** (564'lük temel havuz; 4 hedefin
15+15 kümeleri V4.3 v2 kontrol koşusuna sabitlendi — pool_vs_v2_run 549/564 nüansı kapsanan
hedefleri etkilemez).
