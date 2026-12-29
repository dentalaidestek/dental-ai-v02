# Kilitli havuz eski-yeni karşılaştırması — TAMAMLANDI (2026-12-28T08:49:20Z)

**Kernel:** `cihanakak47/dentalai-vision48-lockedpool-eval-v1` (kernelId 155686718, sürüm 1) ·
status **complete** (authenticated probe, iki kez: 08:47Z `running` → 08:49Z `complete`).
Koşu **DEĞERLENDİRMEDİR, eğitim değildir** — "eğitildi" iddiası bu koşu için yapılmaz.

## Slug dürüstlük kaydı

- İlk itme `dentalai-vision48-specialists-eval-v1` v1 (07:36Z) → Kaggle status **error** (probe doğrulandı).
- Aynı tasarım, yerel uçtan-uca doğrulama sonrası yeniden itme:
  `dentalai-vision48-lockedpool-eval-v1` v1 @ 07:43:25Z (launch kanıtı:
  `kaggle_lockedpool_eval_launch_2026-12-28.json`) → **complete**.
- Provenance değişmedi: 19 dataset + `cihanakak47/dentalai-vision48-specialists-v1` çıktısı;
  checkpoint SHA-256'ler planla birebir (`kaggle_specialists_eval_v1_provenance.json`).

## Guard doğrulamaları (çıktıdan, uydurmasız)

- **Checkpoint SHA-256:** `vision48_core31_best.pt` `32d56db6…`, `vision48_zenodo14_best.pt`
  `5e1cf003…` — PR #294'te bildirilen eğitim artifact'larıyla eşleşiyor; tüm per-model satırlarda
  `hash_mismatches: []`, `errors: []`.
- **Sızıntı:** kilitli havuz 570 vaka / 564 özgün hash; Track A manifest 2958 görsel ∩ 564 holdout = **0**,
  Track B manifest 1152 ∩ 564 = **0** (manifest `kaggle_lockedpool_eval_v1_vision48_training_manifest.json`
  içinde `leakage_verdict` alanları; `leaked_hashes: []`).
- **Ölçütler:** V4.3 ile birebir — conf≥0.50, IoU≥0.30, TP≥13, TN≥13, loc≥0.80.
- **Kapsam dışı dürüstlüğü:** 16 TRAIN hedefinden 12'si `NO_SPECIALIST_MODEL` (9 sabit bulgu bilinçli
  olarak eğitime alınmadı — specialist sınıfları bu hedefleri kapsamıyor).

## Sonuçlar (20 satır / 14 hedef; error_rows 0)

| Hedef | Model | Eski → Yeni | Yeni TP/FN/TN/FP | loc |
|---|---|---|---|---|
| PANORAMIC:RESIDUAL_ROOT | core31 | TRAIN → **ACCEPT** | 13/2/15/0 | 0.87 |
| PANORAMIC:RESIDUAL_ROOT | zenodo14 | TRAIN → TRAIN | 3/12/15/0 | 0.20 |
| PANORAMIC:RESIDUAL_ROOT | ANY_MODEL | TRAIN → **ACCEPT** | 13/2/15/0 | 0.87 |
| PANORAMIC:ORTHODONTIC_APPLIANCE | core31 | TRAIN → TRAIN | 4/11/15/0 | 0.27 |
| PANORAMIC:ORTHODONTIC_APPLIANCE | zenodo14 | TRAIN → TRAIN | 7/8/14/1 | 0.47 |
| PANORAMIC:ORTHODONTIC_APPLIANCE | ANY_MODEL | TRAIN → TRAIN | 7/8/14/1 | 0.47 |
| PANORAMIC:ENDO_POST | core31 | TRAIN → TRAIN | 5/10/15/0 | 0.20 |
| PANORAMIC:TOOTH_FRACTURE | core31 | TRAIN → TRAIN | 0/15/15/0 | 0.00 |
| (diğer 12 hedef) | - | TRAIN → NO_SPECIALIST_MODEL | — | — |

**Yeni karar dağılımı:** ACCEPT 2 satır (1 hedef) · TRAIN 6 satır · NO_SPECIALIST_MODEL 12 satır.

## Okuma

- **PANORAMIC:RESIDUAL_ROOT** tek ACCEPT kazananı: TP 13/15 (≥13 ✓), TN 15 (≥13 ✓), loc 0.867
  (≥0.80 ✓). Baseline'daki 0/15 recall'dan 13/15'e — specialist eğitimin kilitli havuzda
  doğrulanmış tek net kazancı.
- **ORTHOdontic_APPLIANCE** 0→7 TP iyileşti ama TP<13 ve loc 0.47<0.80 → TRAIN kalır.
- **ENDO_POST** 0→5 TP, loc 0.20 → TRAIN kalır. **TOOTH_FRACTURE** 0 TP — model bu sınıfta işe
  yaramadı (eğitim manifestinde 5 kutu ile DATA_INSUFFICIENT per class zaten kayıtlıydı).
- case_records: 180 kayıt (6 model×hedef kombinasyonu × 30 kilitli vaka); 33 tahmin isabeti,
  30 lokasyon isabeti.

## Kanıt seti (bu dizin)

`kaggle_lockedpool_eval_v1_run_summary.json` · `…_eval_results.json` · `…_old_vs_new_comparison.csv/.json/.md` ·
`…_vision48_training_manifest.json` · `…_case_records.jsonl` · `…_artifacts_sha256.json`
(zip `dentalai_lockedpool_eval_v1.zip` 10.571 bayt, SHA-256 `0b14dce0…`; zip içeriği birebir
doğrulandı; ayrıca sahip kanıtı `download/kaggle_lockedpool_eval_sonuc_2026-12-28.json`).

**Sınırlar:** main merge yok; üretim/Modal/migration/feature-flag/9 üretim checkpoint dokunulmadı.
Sonraki adım: kalan 3 model-kapsamlı TRAIN hedefi (ORTHO, ENDO_POST, FRACTURE) için veri eksiği
giderme + 62 TEST_DATA_INSUFFICIENT hedefi için kaynak toplama ayrı planla yürütülüyor.
