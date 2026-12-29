# specialists eval-v4 (T-FIX tufts-v2) — kilitli havuz v2 değerlendirmesi (2026-12-29)

**Kernel:** `cihanakak47/dentalai-vision48-specialists-eval-v4` v1 — API status `complete`
(çıktı kimlik doğrulamalı indirildi; SHA-256 envanteri: `kaggle_specialists_eval_v4_artifacts_sha256.json`).

**Değerlendirilen model:** `vision48_tufts_research_best.pt` (tufts-v2 T-FIX eğitimi; checkpoint
SHA-256 `4203da31…b4eb46`; eğitim kanıtı: `kaggle_specialists_tufts_v2_*`). **Havuz:** kilitli
v2 uzantısının 3 hedefi, 3×15+15=90 vaka (lock_v2_654; kaynak: `tufts_locked_test_extension_v2_cases.json`).

## Sonuçlar (kural: TP≥13 · TN≥13 · loc≥0,80 · conf 0,50 · IoU 0,30 — birebir korundu)

| Hedef | Eski karar | TP | FN | TN | FP | loc | Yeni karar |
|---|---|---|---|---|---|---|---|
| PANORAMIC:PERIAPICAL_RADIOPACITY | NO_SPECIALIST_MODEL | 0 | 15 | 15 | 0 | 0,00 | **TRAIN** |
| PANORAMIC:JAW_RADIOPAQUE_LESION | NO_SPECIALIST_MODEL | 0 | 15 | 15 | 0 | 0,00 | **TRAIN** |
| PANORAMIC:JAW_RADIOLUCENT_LESION | NO_SPECIALIST_MODEL | 0 | 15 | 15 | 0 | 0,00 | **TRAIN** |

- **Guard'lar temiz:** `errors=[]`, `hash_mismatches=[]` (3/3 hedef); TN=15 (yanlış pozitif yok —
  model aşırı ihtiyatlı). Karar kuralı ve eşikler lockedpool-eval-v1 ile birebir; düşürme yok.
- **OOD (ezber) ölçümü:** `PAI_OOD_apico715_class1` = **BLOCKED** — apico_715 veri seti bu
  kernelde mount edilmedi/erişilemedi (dürüst kayıt; OOD ölçümü ayrı kernelde alınmalı).
- **Dürüst yorum:** tufts-v2 araştırma-şeridi modeli (340 görüntü eğitim) zayıftı — eğitim val
  mAP50 0,0549, per-class AP50 [0,000 · 0,165 · 0,000]. Kilitli havuzda conf≥0,50 ile hiç TP
  üretmedi. **Doğruluk ARTIŞI iddiası YOK** — bu koşu 3 hedefi ilk kez MODEL-TESTABLE yaptı
  (NO_SPECIALIST_MODEL → TRAIN), hiçbirini ACCEPT yapmadı. Bu 3 hedef için tek dürüst yol
  daha büyük/çeşitli eğitim verisi (Tufts research-lane tek başına yetersiz; lisans NC).
- P (PAI) hattı: eval-v3 v1'de tamamlandı ve yayımlandı — bu kernelde tekrar koşulmadı.

Bu koşu DEĞERLENDİRMEDİR; yeni eğitim içermez. Sürüm etiketi: **lock_v2_654** (uzatma
vakaları v2 kilidinden; 564'lük temel havuz karışmadı).
