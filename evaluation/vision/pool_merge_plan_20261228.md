# FRACTURE / ENDO_POST / ORTHO havuz birleşim planı + kilitli havuz genişletme önerisi (2026-12-28)

**Kapsam:** lockedpool eval sonrası TRAIN kalan 3 model-kapsamlı hedef için birleşik veri
envanteri; 62 TEST_DATA_INSUFFICIENT hedefi için kilitli havuz genişletme önerisi.
**Disiplin:** hiçbir eğitim koşulmadı; tüm sayılar indirilip hash'lenmiş gerçek dosyalardan;
sızıntı denetimi fail-closed (kesişim>0 → eğitim reddi). Eğitim kararı yalnız veri yeterliliği
kanıtlandıktan sonra.

## 0. YENİ KRİTİK BULGU — dentalopg sızıntı denetimi tamamlandı (düzeltme kaydı)

`dentalopg_232_holdout_leakage_check.json` (bugün çalıştırıldı; önceki kanıt dosyasında
"eğitim-öncesi zorunlu" denetimi bekliyordu):

- **1.352 dentalopg radyografi ∩ 564 kilitli holdout = 40 birebir hash çakışması.**
- **9 çakışma ORİJİNAL TESPİT klasöründe** (etiketli eğitim malzemesi): 117, 21, 215, 223,
  51, 71, 73, 92, 94 — ve bunlar kilitli havuzun **PANORAMIC:TOOTH_FRACTURE pozitif
  vakalarının ta kendisi** (180 case kaydında doğrulandı).
- **DÜZELTME:** önceki #287 kaydı "TOOTH_FRACTURE'a +14 kutu" demişti; sızıntı denetimi
  sonrası gerçek temiz katkı **4 görüntüdür (105, 107, 28, 62)** — 13 kırık etiketli
  dosyadan 9'u kilitli test malzemesi olduğundan eğitime alınamaz.
- BDC/BDR: 51 etiketli dosyadan 6'sı çakışıyor → **45 temiz** (RESIDUAL_ROOT sinyal takviyesi).
- Sonuç: dentalopg herhangi bir eğitim havuzuna alınırsa 40 çakışan hash fail-closed dışlanır
  (Track A'nın 347 dışlamasıyla aynı disiplin).

## 1. TOOTH_FRACTURE — birleşik envanter (TRAIN → veri yetersiz kalıyor)

| Kaynak | Kırık eğitim malzemesi | Şerit | Durum |
|---|---|---|---|
| kaggle31 v6 | 11 kutu (9 train/2 valid); v2 eğitimde 5 kullanıldı | commercial_ok (PII dosya adı — hash'le) | zaten eğitimde |
| dentalopg_232 | 13 dosya/14 kutu → **sızıntı sonrası 4 temiz dosya** | research_only (lisans çakışması) | yeni |
| Tufts TDD | 6 görüntü / 7 bulgu (anahtar kelime eşleşmesi) | research_only | yeni, crosswalk bekler |
| **Birleşik yeni temiz** | **≈ 10 görüntü / ~10-15 kutu** | — | — |

**Karar:** RESIDUAL_ROOT'un 1.940 kutu → 0.735 mAP başarısına kıyasla ~15 kutu bir model
eğitmez. TOOTH_FRACTURE için tek dürüst yol (önceki teşhis + bugünkü kanıtla kesinleşti):
uzman anotasyon yatırımı veya kapılı kaynaklar. **Yeni eğitim BAŞLATILMAZ** — veri yeterliliği
kanıtı yok (sahip kuralı: "Yalnız veri yeterliliği kanıtlanan hedeflerde yeni eğitim çalıştırın").

## 2. ENDO_POST — birleşik envanter (TRAIN → marjinal)

- Mevcut: kaggle31 235 kutu (Track A eğitimde) + kilitli havuz 15 pozitif; eval TP 5/15, loc 0.20.
- Tufts: 14-16 bulgu (research_only, crosswalk bekler). dentalopg: 0 (sınıfı yok).
- **Karar:** +14 görüntü 235 kutunun üstünde ölçülebilir fark yaratmaz; 13-TP eşiği için yeni
  kaynak şart. Yeni eğitim başlatılmaz.

## 3. ORTHODONTIC_APPLIANCE — birleşik envanter (TRAIN → yeni kaynak YOK)

- Mevcut: kaggle31 452 kutu, valid mAP50 0.640; kilitli havuz TP 7/15, loc 0.47.
- Tufts: **0** (patoloji odaklı). dentalopg: **0**.
- **Karar:** iki yeni kaynak da ORTHO'ya katkı vermiyor; kilitli havuzdaki 7/15 pozitif
  isabetin 15'e çıkması için daha çok hasta-disjoint pozitif + lokasyon kalitesi GT gerekir.
  Kaynak yokluğu nedeniyle BLOCKED-notraining (veri gelirse yeniden değerlendirilir).

## 4. Kilitli havuz genişletme önerisi — 62 TEST_DATA_INSUFFICIENT (OWNER KARARI)

Tufts crosswalk'ü (PROPOSED, Ekip 20/sahip onayı bekler) kabul edilirse, Tufts'un 564-holdout'la
**0 kesişimi** sayesinde şu hedefler ilk kez 15+15 hasta-disjoint kilitli test eşiğine ulaşır:

| Hedef | Tufts görüntü | 15+15 eşiği |
|---|---|---|
| PANORAMIC:JAW_RADIOPAQUE_LESION | 74-123 | ✓ rahat |
| PANORAMIC:PERIAPICAL_RADIOLUCENCY | 67 | ✓ |
| PANORAMIC:PERIAPICAL_RADIOPACITY | 43 | ✓ |
| PANORAMIC:JAW_RADIOLUCENT_LESION | 14 (+ mixed/calc ailesiyle 136) | ✓ |
| PANORAMIC:JAW_MIXED_DENSITY_LESION | 110 | ✓ |
| CYST_HELPER | 44 (pericoronal; klinik teyit şart) | koşullu |

Önerilen prosedür (her adım kanıtlı): (1) crosswalk onayı → (2) hedef-başına 15 pozitif +
15 negatif vaka seçimi (negatifler Tufts "none" görüntülerinden; hasta-disjoint) →
(3) yeni kilit dosyası `locked_holdout_hashes_564_v2.txt` gerekçesiyle dosyalanır →
(4) eski kilit arşivlenir, eski-yeni karşılaştırmalarda sürüm etiketi zorunlu →
(5) eğitim hatları yeni kilide göre 564-dışılaması yeniden üretir. **Kilit değişikliği
yalnız sahibin açık onayıyla** (Sahip Talimatı kuralı).

## 5. Toplu karar tablosu (bugünkü kanıtla)

| Hedef | Veri yeterliliği | Eğitim kararı | Engel |
|---|---|---|---|
| RESIDUAL_ROOT | KANITLI (1.940 kutu) | zaten ACCEPT | — |
| TOOTH_FRACTURE | YETERSİZ (~15 yeni kutu) | EĞİTİM YOK | anotasyon yatırımı / kapılı kaynak |
| ENDO_POST | YETERSİZ (+14 marjinal) | EĞİTİM YOK | yeni kaynak |
| ORTHO | KISMEN (452) / yeni 0 | EĞİTİM YOK (blocked-notraining) | pozitif + loc GT |
| JAW_*/PERIAPICAL/CYST (6 hedef) | TEST havuzu için YETERLİ (crosswalk sonrası) | test-uzatma önerisi hazır | owner: crosswalk + re-lock |
| dentalopg lisansı | — | — | owner: CC BY 4.0 vs NC çakışması |

## 6. Kanıt seti (bu dizin)

`dentalopg_232_holdout_leakage_check.json` (1352 jpg, 40 çakışma, dosya listeli) ·
`scripts/dentalopg232_leakage_audit.py` (çift doğrulanabilir) ·
`tufts_tdd_findings_map_20261228.json` · `tufts_tdd_yolo_research_20261228.md` ·
`kaggle_insufficient_class_research_20261228.md` · `dentalopg_232_content_verification.json`
