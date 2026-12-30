# eval-v6 — Track A kilitli-havuz değerlendirme sonuçları (2026-12-30)

**Kernel:** `cihanakak47/dentalai-vision48-specialists-eval-v6-tracka-v5` (version 1, COMPLETE)
**Checkpoint (iki koşuda birebir aynı):** `vision48_core31v5_best.pt` — sha256 `4e1893d1cc981506…28da17e`
**Karşılaştırma tabanı:** eval-v5 Track A (`kaggle_specialists_eval_v5_tracka_*`, commit'li kanıt)

## 1) Guard sonuçları — TÜMÜ PASS

| Guard | Kontrol | Sonuç |
|---|---|---|
| E1 | comparison doc indirildi; covered_targets dolu | PASS (4 hedef) |
| E2 | ENDO_POST TP/FN/TN/FP tam ve toplam 30 vaka | PASS (TP=5 FN=10 TN=14 FP=1, toplam 30) |
| E2b | bağımsız yeniden sayım (case_results_specialists) comparison doc ile birebir | PASS (indep TP=5, toplam 30) |
| E3 | ENDO_POST havuz birebir aynı | PASS (comparison_pool_identical=true) |
| E3b | tüm kapsanan hedeflerde havuz aynı | PASS (4/4) |
| E4 | leakage audit overlap = 0 | PASS (6108 eğitim hash ∩ 564 kilit = 0) |
| E5 | checkpoint sha256 = v5 pin | PASS (4e1893d1…) |
| E6 | değerlendirme hataları boş | PASS (errors yok, eval_skipped=[]) |

## 2) Eski ↔ yeni (AYNI checkpoint, AYNI 30'ar vaka)

Case setleri sha-bazlı doğrulandı: dört hedefin 30'ar vaka kümesi eval-v5 Track A ile
**birebir aynı** (karşılaştırma elma-elmayla; tahmin yok, dosyadan okundu).

| Hedef | v5 TP/15 | v6 TP/15 | Δ recall | v5 loc | v6 loc | v5 karar | v6 karar |
|---|---|---|---|---|---|---|---|
| ENDO_POST | 7 | 5 | −0.133 | 0.400 | 0.333 | TRAIN | TRAIN |
| RESIDUAL_ROOT | 13 | 12 | −0.067 | 0.867 | 0.800 | ACCEPT | TRAIN |
| ORTHODONTIC_APPLIANCE | 9 | 0 | −0.600 | 0.600 | 0.000 | TRAIN | TRAIN |
| TOOTH_FRACTURE | 0 | 0 | 0.000 | 0.000 | 0.000 | TRAIN | TRAIN |

Case-düzeyi flip analizi (`kaggle_specialists_eval_v6_old_vs_new_comparison.json`):

- **ENDO_POST:** 2 TP→FN (biri v6'da bulgusuz, biri bulgu var ama pozitif karar yok), 1 yeni TN→FP.
- **RESIDUAL_ROOT:** 2 TP→FN, 1 FN→TP, net −1.
- **ORTHODONTIC_APPLIANCE:** 9 TP→FN; v6'da 30 vakada yalnız 5 raw bulgu ve **0 pozitif karar**.
- **TOOTH_FRACTURE:** v6'da 11 raw bulgu var, 0 pozitif karar (v5'te de 0 TP idi).

## 3) Bulgu: gerileme modelden değil, değerlendirme makinesinden

Checkpoint sha'sı iki koşuda birebir aynı (E5) ve case setleri birebir aynı. Yine de
dört hedefin tamamında gerileme var. ORTHO ve FRACTURE'da raw bulgular mevcutken
case-düzeyi `predicted` kararı 0 kalıyor → v6'nın 80-control entegrasyonundaki
**karar katmanı** (bulgu→vaka kararı eşiği/sınıf eşlemesi) v5 Track A'dan farklı
ölçüyor. Bu bir makine davranışı farkıdır; model kalitesi hakkında yorum yapılamaz.

## 4) Sonuç

- Veri bütünlüğü guard'ları PASS: havuz kilidi, sızıntı 0, checkpoint pin, bağımsız sayım uyumu.
- **Başarı beyanı YOK.** ENDO_POST için kabul kararı VERİLMEDİ; decision TRAIN kaldı.
- eval-v7 (kilitli havuz + PAI-v3 specialist'leri) YALNIZCA v6 karar katmanı teşhisi
  (ORTHO/FRACTURE'da bulgu→pozitif karar kaybının kök nedeni) düzeltildikten sonra
  planlanır; push için kullanıcı onayı bekler.
- RESIDUAL_ROOT'un v5'teki ACCEPT kararı v6 makinesinde tekrarlanamadı (12/15, TRAIN) —
  bu hedef için de karar katmanı teşhisi aynı gündem maddesidir.

## 5) İlgili: PAI-v3 durumu

PAI-v3 (`dentalai-vision48-specialists-pai-v3`) version 1 **error** ile bitti:
apical3926 çıkarma aşaması tamamlandı (3.924 görsel, 21.833 kutu, kilit kesişimi 0/0,
LEAKAGE_FREE manifest) ancak eğitim aşaması hiçbir çıktı üretmedi. Kernel log'u API'den
okunamadığı için sahne-düzeyi tanı dosyaları eklenerek (diag/stage_*.json) **version 2
relaunch edildi** (HTTP 200). Metrik yayımlanmadı — eğitim gerçekleşmedi. Ayrıntı:
`kaggle_specialists_pai_v3_error_relaunch.json`.
