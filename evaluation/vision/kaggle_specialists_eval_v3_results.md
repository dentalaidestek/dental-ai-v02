# Specialists EVAL V3 (kilitli havuz eski-yeni, yeni checkpoint'ler) — COMPLETE — 2026-12-29

**Kernel:** `cihanakak47/dentalai-vision48-specialists-eval-v3` v1 (script, GPU) ·
kimlik doğrulamalı probe: **complete @ 2026-12-29T04:42:18Z** ·
çıktı indirme + SHA-256 envanteri: `kaggle_specialists_eval_v3_artifacts_sha256.json` ·
ham sonuç (birebir): `kaggle_specialists_eval_v3_results.json`.

**Karar kuralı (düşürülmedi, düşürülmesi yasak):** TP>=13 · TN>=13 · loc>=0.80 · conf 0.5 · IoU 0.3.

## Sonuçlar

| Hedef | Model | Kilit | Eski | Yeni | Karar |
| --- | --- | --- | --- | --- | --- |
| PANORAMIC:PERIAPICAL_RADIOLUCENCY | vision48_pai_apical3926_best.pt (PAI ordinal) | v1 (564) | 2/15 TP (TRAIN) | **4/15 TP** · FN 11 · TN 14 · FP 1 · loc 0.0 | TRAIN |
| PANORAMIC:PERIAPICAL_RADIOPACITY | vision48_tufts_research_best.pt (Tufts) | v2 (654) | model yoktu | **0/15 TP** · TN 15 | TRAIN (bkz. kök neden) |
| PANORAMIC:JAW_RADIOPAQUE_LESION | vision48_tufts_research_best.pt (Tufts) | v2 (654) | model yoktu | **0/15 TP** · TN 15 | TRAIN (bkz. kök neden) |
| PANORAMIC:JAW_RADIOLUCENT_LESION | vision48_tufts_research_best.pt (Tufts) | v2 (654) | model yoktu | **0/15 TP** · TN 15 | TRAIN (bkz. kök neden) |

**OOD matrisi (ezber denetimi):**
- PAI in-source val vaka-geri çağırma: 230/392 = **0.587**
- PAI OOD apico_715 sınıf1 (başka kurum): 38/68 = **0.559** (loc 0.0)
- Yorum: in-source ≈ OOD → çapraz-kurum ÇÖKÜŞÜ YOK (ezber imzası yok); genel performans
  ve yerelleştirme (loc 0.0) zayıf — pano modality uyumsuzluğu dürüst notu.

## Guard'lar

- `guards.track_problems: []` — iki track de manifest + checkpoint SHA zinciriyle bulundu.
- Kilit bütünlüğü: v1 (564) ve v2 (654) gömülü dosyaların SHA-256'leri beklenen değerlerle birebir.
- `case_records` içinde `errors: []` ve `hash_mismatches: []` — tüm hedeflerde.

## Dürüst değerlendirme

1. **PERIAPICAL_RADIOLUCENCY 2→4/15**: gerçek ama küçük iyileşme; 13 eşiğine uzak; loc 0.0
   (apical3926 close-up PAI eğitimi ↔ pano test etki alanı farkı). TRAIN kalır.
2. **Tufts 3 hedef 0/15**: model arızalıydı — kök neden KANITLENDİ ve düzeltildi
   (`kaggle_tufts_t_val_zero_root_cause_20261229.md`); yeniden eğitim fırlatıldı
   (`dentalai-vision48-specialists-tufts-v2`, 2026-12-29). Bu sayılar arızalı modelin dürüst
   ölçümü olarak korunur; yeni T modelinin kilitli havuz değerlendirmesi ayrı koşuda yapılır.
3. Bu koşuda hiçbir ACCEPT yayımı yok; 80-hedef tablosunda değişiklik yok.
