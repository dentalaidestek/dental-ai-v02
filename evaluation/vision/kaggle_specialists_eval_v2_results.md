# specialists-eval-v1 v2 — KİLİTLİ HAVUZ ESKİ-YENİ KARŞILAŞTIRMASI (GEÇERLİ KOŞU, 2026-12-28T20:53Z)

**Kernel:** `cihanakak47/dentalai-vision48-specialists-eval-v1` **v2** — API status `complete`
(iki bağımsız probe; çıktı 2026-12-29T00:15Z'de kimlik doğrulamalı indirildi, SHA-256 envanteri:
`kaggle_specialists_eval_v2_artifacts_sha256.json`).

v1'in aksine bu koşu GEÇERLİDİR: fail-closed guard'ların TAMAMI geçti.

## Guard değerlendirmesi (çıktıdan doğrulandı)

| Guard | Sonuç | Kanıt |
|---|---|---|
| Kilitli havuz ≥ 525 case | **PASS — 570 case / 564 benzersiz hash** (v1 hatası: 435/426) | run_summary + locked_manifest |
| Specialist train manifestleri ∩ kilitli havuz | **PASS — 0 kesişim → LEAKAGE_FREE_MANIFEST_COMPLETE** (3.977 train hash) | leakage_audit |
| Checkpoint SHA-256 | **PASS** — core31 `32d56db6…` / zenodo14 `5e1cf003…` birebir | run_summary |
| 4 kapsanan hedef 15+15 havuz kimliği | **PASS — comparison_pool_identical=true (4/4)** — V4.3 v2 kontrol koşusu manifestine sabitlendi | comparison |

**Havuz kimliği dürüst notu (pool_vs_v2_run):** bu kurulumun havuzu V4.3 v2 kontrol koşusuyla
549/564 hash paylaşır; 15 hash farklı (bilinen dataset-mount/dentex-varyant ailesi). Kapsanan
4 hedefin 15+15 vaka kümeleri bu farktan ETKİLENMEZ (sabitlenmiş birebir — guard geçti).

## Eski-yeni sonuçlar (kilitli havuz, V4.2 tarihsel baz çizgisi → specialist eğitim turu 2)

| Hedef | Baz | Track A (core31) | Track B (zenodo14) | Karar |
|---|---|---|---|---|
| PANORAMIC:RESIDUAL_ROOT | 0/15 TP | **13/15 TP · TN 15 · loc 0,867** | 3/15 TP | **ACCEPT** |
| PANORAMIC:ORTHODONTIC_APPLIANCE | 0/15 TP | 4/15 · loc 0,267 | 7/15 · TN 14 · loc 0,467 | TRAIN |
| PANORAMIC:ENDO_POST | 0/15 TP | 5/15 · loc 0,267 | — | TRAIN |
| PANORAMIC:TOOTH_FRACTURE | 0/15 TP | 0/15 | — | TRAIN |

- 80 hedef dağılımı: **ACCEPT 2 · HISTORICAL 1 · TEST_DATA_INSUFFICIENT 62 · TRAIN 15**
  (RESIDUAL_ROOT bazın 0/15recall'undan tek net kazanç; ORTHO/ENDO_POST/FRACTURE iyileşti
  ama TP≥13 eşiği altında kaldı; 12 hedef NO_SPECIALIST_MODEL dürüstlük kaydı).
- **Çapraz koşu üretilebilirliği (bağımsız):** lockedpool-eval-v1 (geçerli önceki koşu) ile
  vaka-düzeyi karşılaştırma — **179/180 birebir**; tek fark bir ENDO_POST olgusunda sınır-IoU
  yerelleştirme kayması (predicted aynı, loc False→True; IoU ≈ 0,30 eşiğinde). Kararlar değişmedi.

## v1 → v2 kök neden zinciri (özet)

v1 ERROR: Kaggle mount düzeni değişimi (`/kaggle/input/<slug>/` → `/kaggle/input/datasets/<owner>/<slug>/`)
nedeniyle kaggle31'in aynı görüntüleri YOLO+COCO biçimlerinde farklı fiziksel kopyalara
çözümlendi; merge daralması 12 hedefte negatif katkıyı sıfırladı → havuz 435<525 → guard
tasarlandığı gibi fail-closed davrandı. v2: merge bildirilen sınıf-birliği düzeltmesi +
4 hedef için baseline 15+15 birebir sabitleme. Kanıt: `kaggle_specialists_eval_v1_pool_rebuild_diagnosis.md`.

## Kanıt seti (bu dizin, SHA-256 envanteriyle)

`kaggle_specialists_eval_v2_run_summary.json` · `…_old_vs_new_comparison.json` ·
`…_target_results.json` · `…_skips.json` · `…_leakage_audit.json` ·
`…_case_records.jsonl` (180 kayıt) · `dentalai_specialists_eval_v2_artifact.zip` ·
`kaggle_specialists_eval_v2_artifacts_sha256.json`.

Bu koşu DEĞERLENDİRMEDİR; yeni eğitim İÇERMEZ. Karar ölçütleri V4.3 ile birebir
(conf≥0,50 · IoU≥0,30 · TP≥13 · TN≥13 · loc≥0,80). Sürüm etiketi: **lock_v1_564**
(kilitli havuz v2/654 uzatması bu koşudan SONRA yürürlüğe girdi; farklı sürüm etiketleri karıştırılmaz).
