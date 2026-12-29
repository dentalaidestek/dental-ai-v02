# EKİP 10 — v5 TURU ERROR KÖK NEDENLERİ + FIX (2026-12-29, ikinci push)

**Durum:** 29.12.2026 08:16Z/08:22Z'de fırlatılan iki eğitim (specialists-pai-v2 v1, specialists-v1 v5)
**ERROR** ile sonuçlandı. Her iki kök neden de Kaggle log'undan GERÇEK olarak alındı
(uydurma yok); iki fix üretilip lokal simülasyon testiyle doğrulandı ve yeniden push edildi.
Guard zincirine (kilit v2 654, SHA manifest, G1-G4) DOKUNULMADI.

## 1) specialists-v1 v5 — ModuleNotFoundError (9. saniye)

**Log kanıtı:**
```
File "/kaggle/src/script.py", line 28, in <module>
    from vision48_specialists import find_standard_root
ModuleNotFoundError: No module named 'vision48_specialists'
```

**Gerçek kök neden:** v4'te (COMPLETE olan koşu) import'tan ÖNCE
`sys.path.insert(0, "/kaggle/working")` satırı vardı; v5 kutusu bu satırı
İÇERİYORDU değil — v5'te bu satır REGLE olmuş (dropped). script-kernel çalışma
dizini `/kaggle/working` sys.path'te olmadığından, satır 25-26'daki `_write()`
gömülü modül yazımı BAŞARILI olmasına rağmen satır 28 import'u modülü bulamadı.

**Diff kanıtı:** v4 vs v5 wrapper yapısal diff — tek mantıksal fark dropped
`sys.path.insert` (satır 31-33 v4'te var, v5'te yok); geri kalan farklar bilinçli
v5 değişiklikleri (vzrad2 bağlama bloğu + mesaj metinleri).

**Fix (v6):** pulled v5 kaynağına `sys.path.insert(0, "/kaggle/working")` import
öncesinde geri eklendi; gömülü modül SHA-256 birebir doğrulandı
(`da23980de209d35d2f5afd9097c1cc81d9cced24b290c1d09a2066c85a8899f0` — vzrad2-v6
modülü, içerik DEĞİŞMEDİ), kilit dosyası SHA doğrulandı
(`9620b081…2b034`, 654 hash). AST doğrulandı. **Push: v6** (aynı 3 dataset source).

## 2) specialists-pai-v2 v1 — DENTEX veri yapısı uyumsuzluğu (576. saniye)

**Log kanıtı:**
```
[09:28:39] == Kaynak 3/4: DENTEX ('periapical lesion') ==
[stderr] FAIL-CLOSED: DENTEX içinde data.yaml/dataset.yaml yok
```

**Gerçek kök neden:** `build_dentex()` DENTEX mount'unda YOLO ihracatı
(data.yaml/dataset.yaml + images/labels kardeş dizinleri) bekliyordu. Bağlanan
veri seti `truthisneverlinear/dentex-challenge-2023` ORİJİNAL challenge verisi —
YOLO değil **COCO JSON** formatı:
- `training_data/training_data/quadrant-enumeration-disease/train_quadrant_enumeration_disease.json`
  (705 image, 3529 annotation, `categories_1/2/3` üçlü grup yapısı, `category_id_3`
  hastalık alanı; **id 2 = 'Periapical Lesion'**, 158 kutu / 116 pozitif görüntü,
  589 negatif aday — gerçek ölçüm)
- Görseller `.../quadrant-enumeration-disease/xrays/train_*.png`

Fail-closed guard DÜZGÜN çalıştı (yanlış/yok veriyle sessiz devam EDİLMEDİ);
hata keşif mantığında idi, guard'da değil.

**Fix (v2-fix):** `build_dentex()` COCO-dostu yeniden yazıldı — AYNI semantik:
- COCO `categories_*` gruplarında 'Periapical Lesion' aranır (case-insensitive),
  karşılık gelen `category_id_<n>` alanı dinamik çözülür; yoksa FAIL-CLOSED
- PL kutulu görüntü pozitif (kutular COCO [x,y,w,h] → normalize edilmiş YOLO,
  json width/height ile; json dims eksikse FAIL-CLOSED)
- Annotasyonlu ama PL'siz görüntü negatif; annotasyonsuz görüntü YOK SAYILIR
  (etiketsiz = negatif değildir — dürüst kayıt)
- Kilit ∩ havuz = 0 dışlaması görüntü-başına aynen; G1-G4 dokunulmadı
- Mount'ta dosyası bulunamayan json görüntüsü `images_missing_on_mount` sayacıyla
  ayrı raporlanır (sessiz veri zehri yok)

**Lokal simülasyon testi (gerçek DENTEX json ile):** SIM TEST PASS —
kategori çözümü ✓, disease-klasör tercihi (distractor klasör aynısı) ✓,
pozitif+negatif kayıt ✓, kutular [0,1] normalize ✓, annotasyonsuz atlama ✓.

**Push: pai-v2 v2** (aynı 4 dataset source).

## 3) Aynı hata PAI-V3'te de vardı — proaktif fix

`kaggle_specialists_pai_v3_kernel.py` (5-kaynak; henüz fırlatılmadı) AYNI
yaml-bekleyen `build_dentex()`'i içeriyordu — fırlatılsaydı birebir aynı
FAIL-CLOSED ile ERROR verecekti. Bu dosya da aynı COCO fix'iyle güncellendi
(bu commit).

## Zincir durumu

| Kernel | Önceki | Kök neden | Fix push |
|---|---|---|---|
| specialists-v1 | v5 ERROR | dropped sys.path.insert (regresyon) | **v6** (import-boot fix) |
| specialists-pai-v2 | v1 ERROR | DENTEX yaml beklentisi ≠ COCO gerçeklik | **v2-fix** |
| specialists-pai-v3 | fırlatılmadı | aynı build_dentex hatası | kaynak repoda güncellendi |

Sıradaki: iki eğitim COMPLETE → guard zinciri → kanıt push → #287 →
eval-v6-tracka (kilitli havuz, kural birebir: TP≥13 TN≥13 loc≥0.80 conf 0.5
IoU 0.3, düşürme YASAK) + PAI presence eski-yeni eval → PAI-v3 fırlatma.
