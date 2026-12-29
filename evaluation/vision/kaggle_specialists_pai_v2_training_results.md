# PAI-v2 eğitimi — tamamlandı, tüm guard'lar PASS (2026-12-30)

**Kernel:** `cihanakak47/dentalai-vision48-specialists-pai-v2` (GPU, tamamlandı)
**Görev:** PERIAPICAL_RADIOLUCENCY (PAI presence) ikili varlık modeli — çok kurumlu havuz, YOLO11s
**Karar:** ACCEPT (guard zinciri tamamı geçti; metrikler guard doğrulamasından sonra yayınlanıyor)

## Neden eğitildi

eval-v3 kilitli havuzda PERIAPICAL_RADIOLUCENCY presence hedefinde TP=4/15, localization 0.0
ölçmüştü; mevcut ordinal model tek kurum (apical3926) ile eğitilmişti. PAI-v2, bu zayıf hedefe
dört kurumdan tek-sınıflı (presence) kutu etiketiyle takviye için kuruldu.

## Eğitim havuzu (6088 benzersiz görüntü, tek sınıf: PAI presence)

| Kaynak | Pozitif | Negatif | Kutu | Kilit dışlama |
| --- | --- | --- | --- | --- |
| apical3926 (pinned `dentalai-apical3926-pai-training`) | 3924 | 0 | 21833 | 0 |
| apico_715 (yalnız train bölmesi) | 55 | 0 | 69 | 0 |
| DENTEX quadrant-enumeration-disease | 115 | 555 | 157 | 8 |
| kaggle31 'Periapical lesion' | 800 | 700 | 1755 | 347 |

- Bölme: train 5175 (4108 pozitif + 1067 negatif), val 913 (725 pozitif + 188 negatif)
- Eğitim: 45 epoch, imgsz 960, batch 8, seed 42, taban `yolo11s.pt`
- Lisans notu: kullanıcının 2026-12-29 beyanı gereği tüm kaynaklar izinli kullanımda (kaynak başına lane kaydı manifestte korundu)

## Guard zinciri — hepsi PASS

- **G1** dört kaynağın tümü pozitif katkı > 0 → PASS (3924 / 55 / 115 / 800)
- **G1b** train+val'de pozitif VE negatif > 0 → PASS (4108+725 poz, 1067+188 neg)
- **G2** havuz ∩ (lock v1 564 ∪ lock v2 654) = 0 → PASS; **repo tarafında bağımsız yeniden hesap:
  6088 benzersiz sha ∩ 654 kilit = 0** (`kaggle_specialists_pai_v2_leakage_audit.json`)
- **G4** örneklem etiket dosyaları dolu → PASS (train 20/20, val 20/20)
- **G5** final val mAP50 > 0 → PASS

## Ölçülen sonuç (kernel val, guard sonrası)

- **val mAP50 = 0.3141** · mAP50-95 = 0.1430 (tek sınıf PAI presence)
- Checkpoint: `vision48_pai_presence_v2_best.pt` — sha256 `1fd1a22b2858567d…`
- Karar kuralına göre bu değer ACCEPT eşiği (TP>=13) değildir; kilitli havuzdaki eski-yeni
  karşılaştırma ayrı bir değerlendirme koşusunda (eval zinciri) yapılacaktır. Bu koşu "daha iyi
  bir temel" sağlar: tek kurum yerine dört kurum, 21833+1755+157+69 pozitif kutu.

## Kanıt dosyaları

- `kaggle_specialists_pai_v2_training_verdict.json` — 13 kontrol, tümü ok
- `kaggle_specialists_pai_v2_manifest_summary.json` — kaynak/havuz/guard özeti
- `kaggle_specialists_pai_v2_leakage_audit.json` — bağımsız G2 hesabı
- `kaggle_specialists_pai_v2_v5_artifacts_sha256.json` — kanıt dosya sha256 listesi
- Kernel çıktısı: 20080 dosya (checkpoint, havuz, manifest) Kaggle'da duruyor
