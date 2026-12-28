# RESIDUAL_ROOT ACCEPT — Ekip 00/20 Çapraz İnceleme Kaydı (2026-12-28)

**Format:** #287 zorunlu çapraz kontrol biçimi (incelenen dal/SHA, kontrol edilen dosyalar,
gerçek koşu, bulgu kararı).

1. **İncelenen hat:** Ekip 10 teslimi (PR #294 ağacı) @ `d51fcd7e` (lockedpool-eval kanıt seti);
   inceleme ortamı: 00 entegrasyon dalı `09e5666a` üzerinde bağımsız yeniden hesaplama.
2. **Kontrol edilen dosyalar:** `kaggle_lockedpool_eval_v1_run_summary.json` ·
   `kaggle_lockedpool_eval_v1_case_records.jsonl` (180 kayıt) ·
   `kaggle_lockedpool_eval_v1_old_vs_new_comparison.json` ·
   `kaggle_specialists_v2_train_manifest_track_A.json`.
3. **Gerçek koşu (bağımsız yeniden hesaplama, ham kayıtlardan):**
   `vision48_core31_best.pt` @ PANORAMIC:RESIDUAL_ROOT: **TP=13 FN=2 TN=15 FP=0,
   loc=13/15=0,8667** — 15 pozitif + 15 negatif; 30/30 benzersiz hash;
   **RESIDUAL_ROOT kilitli vakaları ∩ Track A eğitim manifesti = 0**.
   Karşılaştırma dosyasındaki resmi satır (new_TP=13, new_TN=15, new_loc=0,8667,
   decision=ACCEPT) ham kayıtlarla BİREBİR.
4. **Bulgu: PASS** — ACCEPT kararı bağımsız olarak doğrulandı. V4.3 ölçütleri
   (conf≥0,50 · IoU≥0,30 · TP≥13 · TN≥13 · loc≥0,80) karşılanıyor; guard kanıtı
   (hash_mismatches=[], kesişim=0, checkpoint SHA birebir) run summary'da mevcut.
5. **Sorumluluk ve dürüstlük notları:**
   - TP=13, eşiğin tam sınırında (minimum geçiş); iyileştirme marjı yok — yeniden
     eğitim hedefi olarak açık kalır.
   - Track B (zenodo14) 3/15 ile geçemedi; ACCEPT yalnız Track A içindir.
   - Bu karar **lock_v1_564** sürüm etiketiyledir; v2 kilidiyle yapılacak gelecek
     koşular kendi sürüm etiketiyle ayrı değerlendirilir (sürüm kuralı:
     locked_holdout_version_manifest.json).
   - Hedef NO_SPECIALIST_MODEL kapsamı dışında tutulamaz (Track A sınıfı mevcut);
     üretim motoruna alınma yine ayrı release kapısıdır (bu kayıt yalnız kabul
     ölçütlerinin doğrulanmasıdır).
