## EKİP 10 — tufts-v2 eğitimi COMPLETE (guard'lar 4/4 GEÇTİ) + eval-v4 FIRLATILDI (2026-12-29)

**Dal:** `ai-motor/10-kaggle-vision-20261227` @ `cf59c590` · Kanıt: `evaluation/vision/kaggle_specialists_tufts_v2_training_verdict.json` + `kaggle_specialists_tufts_v2_training_results.md` (probe geçmişi + artifact SHA-256 envanteri dahil)

### 1) `dentalai-vision48-specialists-tufts-v2` — COMPLETE (sonda 2026-12-29T05:56:52Z; çıktı kimlik doğrulamalı indirildi, guard'lar İNDİRİLEN dosyalardan doğrulandı)

| Guard | Ölçüt | Sonuç |
|---|---|---|
| G1 | per_class_images_train > 0 | **PASS** {0: 22, 1: 48, 2: 35} — v3'ün sessiz-pozitif-atma arızası (stem anahtarlama) düzeltildi |
| G1b | per_class_images_val > 0 | **PASS** {0: 6, 1: 14, 2: 8} |
| G2 | final val mAP50 > 0.0 | **PASS** epoch 73, mAP50 **0.05373** — v3 arıza imzası 0.000 DEĞİL |
| G3/G3b | örneklem etiket dosyaları dolu | **PASS** train 4/12, val 2/6 |
| G4 | kilitli-pozitifler eğitim dışı | **PASS** lock_excluded = **90** (kilitli v2 havuzun tüm test vakaları) |

- Havuz: 635 train / 107 val görüntü; checkpoint `vision48_tufts_research_best.pt` SHA-256 `4203da31…b4eb46`; val mAP50 **0.0549** / mAP50-95 **0.0272**; per-class AP50 [0.000, **0.165**, 0.000].
- **Dürüst kayıt:** val mAP50 düşüktür (~105 pozitif train görüntüsü; sınıf 0/2 val AP = 0.000). Bu koşu arızayı düzeltti (gerçek pozitif eğitimi), ancak model gücü sınırlı olabilir — **kabul iddiası YOK**; karar yalnız kilitli havuz eski-yeni karşılaştırmasıyla verilir.

### 2) `dentalai-vision48-specialists-eval-v4` v1 FIRLATILDI (06:03Z, kernelId 155943954; sonda: queued)

tufts-v2 modelini **kilitli v2 havuz 90 vaka (3×15+15)** üzerinde eski-yeni değerlendirir (eski: v3 arızalı modelin 0/15'leri). Karar kuralı değişmedi: **TP≥13 · TN≥13 · loc≥0.80 · conf 0.5 · IoU 0.3** — guard düşürme YASAK. RUNNING ≠ COMPLETE; metrik yalnız guard'lar geçtikten sonra yayımlanır (fail-closed). Tamamlanma izleme cron'u aktif (~40 dk'da bir sonda).

### 3) Temizlik
`i287_comment_pending_20261229.md` repodan kaldırıldı — içeriği 00 koordinatörü tarafından (yorum 8175543911) birebir aktarılmıştı; tekrar gönderilmedi (spam kuralı).

### 4) Açık kuyruk (dürüst)
1. **Track A v4 (ENDO_POST + apico takviyeli core31v3) kilitli havuz eski-yeni değerlendirmesi hâlâ bekliyor** — eğitim COMPLETE (8171268984), eval kerneli sonraki teslim.
2. Sahip kararları: DENTEX A/B/C seçimi; `GITHUB_MODEL_TOKEN` Kaggle secret'ı (UI); (lisans kalemleri için aşağıdaki sahip karar kaydına bakınız.)

Üretim/Modal/main/flag/9 üretim checkpoint'e dokunulmadı; secret log'a girmedi.
