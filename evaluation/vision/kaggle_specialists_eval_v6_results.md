# eval-v6 — Track A kilitli-havuz değerlendirme sonuçları (2026-12-30, DÜZELTİLMİŞ)

**Kernel:** `cihanakak47/dentalai-vision48-specialists-eval-v6-tracka-v5` (version 1, COMPLETE)
**Yeni ölçümün checkpoint'i:** `vision48_core31v5_best.pt` — sha256 `4e1893d1cc981506…28da17e` (E5 pin)
**Eski ölçümün (eval-v5 TrackA) checkpoint'i:** `vision48_core31v3_best.pt` — sha256 `664a7d54f6126ead…7975bc`
(kanıt: `kaggle_specialists_v1_v4_artifacts_sha256.json` + eval-v5 TrackA `target_results` satırları)

> **Düzeltme notu:** İlk raporda "checkpoint iki koşuda birebir aynı" yazılıydı — YANLIŞ.
> İki koşu **farklı core modelleri** ölçtü. Aşağıdaki tablo bu düzeltmeyle yeniden
> yorumlanmıştır. Vaka setleri ise sha-bazlı birebir aynıdır.

## 1) Guard sonuçları — TÜMÜ PASS (veri bütünlüğü)

| Guard | Kontrol | Sonuç |
|---|---|---|
| E1 | comparison doc indirildi; covered_targets dolu | PASS (4 hedef) |
| E2 | ENDO_POST TP/FN/TN/FP tam ve toplam 30 vaka | PASS (TP=5 FN=10 TN=14 FP=1, toplam 30) |
| E2b | bağımsız yeniden sayım (case_results_specialists) comparison doc ile birebir | PASS (indep TP=5, toplam 30) |
| E3 | ENDO_POST havuz birebir aynı | PASS (comparison_pool_identical=true) |
| E3b | tüm kapsanan hedeflerde havuz aynı | PASS (4/4) |
| E4 | leakage audit overlap = 0 | PASS (6108 eğitim hash ∩ 564 kilit = 0) |
| E5 | checkpoint sha256 = v5 pin | PASS (kernel, pin'lenen core31v5'i kullandı) |
| E6 | değerlendirme hataları boş | PASS (errors yok, eval_skipped=[]) |

## 2) core31v3 (eski ölçüm) ↔ core31v5 (eval-v6) — AYNI 30'ar kilitli vaka

Case setleri sha-bazlı doğrulandı: dört hedefin 30'ar vaka kümesi iki koşuda birebir aynı
→ bu, iki core sürümü arasında **elma-elmayla bir karşılaştırmadır**.

| Hedef | v3-core TP/15 | v5-core TP/15 | Δ recall | v3 loc | v5 loc | karar (v3→v5) |
|---|---|---|---|---|---|---|
| ENDO_POST | 7 | **5** | −0.133 | 0.400 | 0.333 | TRAIN → TRAIN |
| RESIDUAL_ROOT | 13 | **12** | −0.067 | 0.867 | 0.800 | ACCEPT → TRAIN |
| ORTHODONTIC_APPLIANCE | 9 | **0** | −0.600 | 0.600 | 0.000 | TRAIN → TRAIN |
| TOOTH_FRACTURE | 0 | 0 | 0.000 | 0.000 | 0.000 | TRAIN → TRAIN |

`observed_codes` kanıtı: v3-core ORTHO havuzunda sınıf `ORTHODONTIC_APPLIANCE`'dan 9 bulgu
üretti; v5-core **0** bulgu üretti (ENDO_POST/RESIDUAL gibi diğer sınıfların bulguları
varken). Yani ORTHO kaybı karar katmanı eşikinden değil, **modelin o sınıfta bulgu
üretmemesinden** kaynaklanıyor.

Case-düzeyi flip analizi (`kaggle_specialists_eval_v6_old_vs_new_comparison.json`):

- **ENDO_POST:** 2 TP→FN (biri v5-core'da bulgusuz, biri bulgu var ama pozitif karar yok), 1 yeni TN→FP.
- **RESIDUAL_ROOT:** 2 TP→FN, 1 FN→TP (net −1).
- **ORTHODONTIC_APPLIANCE:** 9 TP→FN — v5-core bu vakalarda ORTHO sınıfı bulgusu üretmiyor.
- **TOOTH_FRACTURE:** her iki modelde de 0 TP (iki koşuda da TOOTH_FRACTURE sınıf bulgusu yok).

## 3) Bulgu — dürüst okuma

1. Veri bütünlüğü guard'ları PASS: kilitli havuz birebir, sızıntı 0, bağımsız yeniden sayım uyumlu.
2. **Asıl bulgu model karşılaştırmasıdır:** güncel core hattı (v5), önceki core'a (v3)
   kıyasla specialist kilitli havuzlarında üç hedefte daha zayıf: ORTHO 9→0,
   ENDO_POST 7→5, RESIDUAL 13→12. v5 core'un genel mAP50'si (0.5299, kendi val'i)
   yüksek olsa da, **specialist hedef davranışı gerilemiş**.
3. **Başarı beyanı YAPILMIYOR.** ENDO_POST kabul kararı VERİLMEDİ; decision TRAIN kaldı.
   v5-core'un ENDO_POST kilitli havuz ölçümü: 5/15 (recall 0.333, loc 0.333).

## 4) eval-v7 planı (push YOK — kullanıcı onayı gerekir)

- (a) v3-core (664a7d54) ile v5-core (4e1893d1)'u **tüm kilitli specialist havuzlarında**
  yan yana ölçen tek bir karşılaştırma kernel'i (aynı makine, iki checkpoint) — sürüm
  kararının veriye dayandırılması için.
- (b) Specialist hedefleri için v5 hattında sınıf-dengeli ince ayar/örnekleme denemesi
  (ORTHO ve ENDO_POST sınıf kağıtlarının zayıflamasına karşı).
- (c) Üretim hattında specialist hedefleri için core seçimi (v3 vs v5) — ürün kararı,
  ölçüm verisi (a) tamamlandıktan sonra.

## 5) İlgili: PAI-v3 durumu (v1+v2 error → v3 relaunch)

PAI-v3 (`dentalai-vision48-specialists-pai-v3`) iki kez **error** ile bitti:

- **v1** — apical3926 çıkarma tamamlandı (3.924 görsel, 21.833 kutu, kilit kesişimi 0/0,
  LEAKAGE_FREE manifest) ancak eğitim aşaması hiçbir çıktı üretmedi; kernel log'u API'den
  okunamadı. Sahne-düzeyi tanı dosyaları eklenerek (diag/stage_*.json) v2 relaunch edildi.
- **v2** — tanı sayesinde kök neden **kesin** olarak bulundu: stage 1 (apical3926:
  3.924 pozitif/21.833 kutu, kilit-dışı 0) ve stage 2 (apico715: 55 pozitif/69 kutu) OK;
  **stage 3 (dentex) FAIL-CLOSED: "DENTEX içinde data.yaml/dataset.yaml yok"**.
  Bağlı `truthisneverlinear/dentex-challenge-2023` veri seti RAW DENTEX **COCO**
  formatındadır (YOLO ihracatı değil). Fail-closed doğru çalıştı — metrik yayımlanmadı.
- **v3 (relaunch, 2026-12-30)** — `build_dentex` iki-format destekli yeniden yazıldı:
  (A) YOLO yolu korundu; (B) YOLO yoksa RAW COCO diagnosis JSON yolu ('periapical
  lesion' kategorisi; bbox piksel → normalize merkez-xywh; COCO images listesinde
  kayıtlı ama PAI kutusu olmayan görüntüler negatif; dosya çözümü önce doğrudan, sonra
  rglob). Ağaç envanteri `diag/stage_3_dentex_tree.json`'a yazılır. Fail-closed
  kuralları değişmedi (COCO doc yoksa/0 pozitifse SystemExit; G1-G6 aynen). Push
  HTTP 200 — **version 3, queued**. Eğitim gerçekleşmeden hiçbir metrik yayımlanmaz.
  Ayrıntı: `kaggle_specialists_pai_v3_error_relaunch.json`.
