# Specialists Eval v1 — Kilitli Havuz Çöküşü Kök Neden Analizi (2026-12-28)

**Kernel:** `cihanakak47/dentalai-vision48-specialists-eval-v1` sürüm 1 → **ERROR** (fail-closed, tasarlandığı gibi)
**Düzeltme:** sürüm 2 fırlatıldı (2026-12-28T19:00Z, kuyrukta) — bu belgenin 4. bölümü.
**Kural:** hiçbir karşılaştırma metriği yayımlanmadı; guard'lar doğrulanana kadar yayımlanmayacak.

## 1. Belirti

- Çalıştırma sonunda `In[8]`: `AssertionError: Önceki 525 kilitli vaka korunamadı`
  (`len(locked_manifest.cases) >= 525`); koşu ~53 dk sonra fail-closed durdu.
- Kilitli havuz **435 vaka / 426 benzersiz hash** (V4.3 v2 kontrol koşusu: 570 vaka / 564 hash).
- Eski-yeni karşılaştırma JSON'unda track_A/track_B hücreleri null — koşu guard'a takılmadan
  önce karşılaştırma tamamlanmadı; hiçbir sayı yayımlanmadı.

## 2. Kanıt zinciri (her adım iki koşunun gerçek çıktılarıyla doğrulandı)

| Adım | Bulgu | Kanıt |
| --- | --- | --- |
| Dataset bağlama | 19 havuz dataseti İKİ koşuda da ok/attached | `source_status.json` birebir aynı |
| Dataset meta | 19/19 dataset, aynı sınıf haritaları + görüntü sayıları (kaggle31: YOLO 13.932 + COCO train 9.481 + valid 2.871 + test 1.580) | `dataset_meta.json` birebir aynı |
| Notebook kodu | Pool-rebuild hücreleri (2-6) V4.3 v2 ile **bayt bayt aynı** | çekilen iki notebook hücre SHA karşılaştırması |
| Eğitim manifesti dışlaması | v2-only 198 hash'in **0'ı** specialist eğitim manifestlerinde | `train_manifest_track_A/B.json` kesişim testi |
| GitHub erişimi | İKİ koşuda da `GITHUB_MODEL_TOKEN ConnectionError` — fark yaratmıyor | iki kernel logu |
| Parse özeti | **kaggle31: v2 27.864 kayıt (YOLO 13.932 + COCO 13.932) → eval 13.932 kayıt**; "Unique classified Case" 179.291 → 52.711 | iki kernel logu `ANNOTATION:` satırları |
| Katkı tablosu | kaggle31 POZİTİF katkıları birebir (RESIDUAL_ROOT 1018→1018); **TÜM negatif katkılar 0'a çökmüş** (12857→0 vb., 12 hedefin tamamı) | `source_target_contribution.json` |
| Mount yolu | v2 manifest yolları `/kaggle/input/<slug>/…`, eval manifest yolları `/kaggle/input/datasets/<owner>/<slug>/…` — Kaggle yeni mount düzeni | iki `locked_manifest.json` |
| DENTEX | v2 havuzundaki 15 DEEP_CARIES pozitifi eval'de 0 birebir çakışmayla değişmiş (bilinen 6-hash kaymasının devamı; kapsanan 4 hedefin HİÇBİRİNİ etkilemiyor) | iki manifest hash kesişimi |

## 3. Kök neden (mekanizma)

1. Kaggle, iki koşu arasındaki dataset mount düzenini değiştirdi
   (`/kaggle/input/<slug>/` → `/kaggle/input/datasets/<owner>/<slug>/`).
2. kaggle31 aynı 13.932 görüntüyü hem YOLO hem COCO formatında içeriyor. V2'de iki parser
   FARKLI fiziksel kopyalara çözümleniyordu (27.864 kayıt). Yeni mountta AYNI görüntülere
   çözümlendiler → `merge_annotation_records` çift kayıtları birleştirmeye başladı.
3. Merge fonksiyonundaki hata: birleşen kaydın `names` haritası **yalnız kutusu olan sınıflardan**
   yeniden kuruluyor; bildirilen (declared) sınıf haritası kayboluyor.
4. Cell 5'te negatif üretimi `ids` boşsa atlıyor (`if not ids: continue`) → kutusu olmayan
   sınıflar için negatif kanıt ÜRETİLEMİYOR → kaggle31'in 12 PANORAMIC hedefteki negatif
   katkısı tamamen sıfırlandı.
5. Kilitli havuz koruması negatifleri bulamayınca çöktü: 15 pozitif korundu, 15 negatif kayboldu
   (9 PANORAMIC hedef 30→15) → 435 vaka < 525 → **fail-closed guard koşuyu haklı olarak durdurdu.**

## 4. Düzeltme (sürüm 2, aynı kernel slug'ı)

- **Cell 4 merge fix:** `names` artık birleşen kayıtların BİLDİRİLEN sınıf haritalarının
  birliğinden kurulur (kutu listesi değil). Yerel birim testi: v1 davranışında CROWN negatifi
  üretilemiyor (ids=0), v2'de üretiliyor; pozitifler ve etiketler değişmiyor.
- **Cell 8 hard guard (yeni):** 4 kapsanan hedefin (RESIDUAL_ROOT, ORTHODONTIC_APPLIANCE,
  ENDO_POST, TOOTH_FRACTURE) havuzu V4.3 v2 kontrol koşusu manifestinden sabitlendi —
  15+15 (polarity,sha256) çifti BİREBİR olmalı; değilse koşu yine fail-closed durur.
  Bu 4 hedef %100 kaggle31 kaynaklıdır; DENTEX/opg kaymalarından etkilenmezler.
- **Bilgi amaçlı:** run_summary'ye v2-564 havuzuna göre shared/missing/new sayıları eklenir
  (DENTEX kayması dürüstçe raporlanır; guard'a girmez).
- Var olan guard'lar değişmedi: locked>=525, train-overlap=0, checkpoint SHA-256 fail-closed.
- Üretim, Modal, 9 üretim checkpoint'i, main: DOKUNULMADI.

## 5. Sırada ne var

- Sürüm 2 koşusu tamamlanınca: çıktı çekilecek, SHA-256 tablosu + kanıt dosyaları repoya
  işlenecek, 4 hedef için eski-yeni karşılaştırması (baseline vs track_A/track_B TP/FN/TN/FP,
  recall, specificity, localization, comparison_validity) raporlanacak — yalnız guard'lar
  geçerse. Aksi halde engel kaydı + dürüst rapor.
