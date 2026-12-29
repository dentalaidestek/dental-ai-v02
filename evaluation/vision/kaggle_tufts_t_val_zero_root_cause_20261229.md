# KNOWN_ISSUE_T_VAL_ZERO — KÖK NEDEN KANITLANDI + DÜZELTME + YENİDEN EĞİTİM — 2026-12-29

**Kapsam:** specialists-v3 Track T (Tufts research-lane, 3 hedef) val mAP'ının 80 epoch
boyunca 0.000 olması. Bu belge kök nedeni kernel'in GERÇEK log'u ve çıktı dosyalarından
kanıtlar, kod düzeltmesini ve yerel dry-run doğrulamasını kaydeder, yeniden eğitim
fırlatmasını belgeler.

## 1) Kanıt zinciri (orijinal v3 koşusundan)

Kernel `cihanakak47/dentalai-vision48-specialists-v3` (complete ~2026-12-29 01:40Z) log satırları:

```
[v3 22:17:10] tufts candidates: positives=172 excluded_only=168 none_images=660
[v3 22:18:03] tufts lock-excluded images: 45 (train havuzundan çıkarıldı, kilit test malzalesi)
[v3 22:18:03] tufts split: train=533 val=82 | per-class images train={0: 0, 1: 0, 2: 0} val={0: 0, 1: 0, 2: 0}
WARNING ⚠️ Labels are missing or empty in /kaggle/working/tufts_train/labels/train.cache, training may not work correctly.
```

- `positives=172` → crosswalk ve zip etiket okuma DOĞRU çalıştı (repo tarafında aynı zip ile
  yerelden yeniden hesaplandı: birebir 172).
- Ama `per-class images train={0:0, 1:0, 2:0}` → tek bir pozitif etiketi bile yazılmadı.
- Çıktıdaki T etiket dosyaları: `tufts_train/labels/{train,val}/*.txt` TAMAMINA YAKINI **0 bayt**
  (indirildi, bayt-bayt doğrulandı).
- `runs/tufts_research_v3/results.csv`: epoch 1'den itibaren `train/box_loss=0`, `train/dfl_loss=0`,
  `val/box_loss=0` — kutu içeren tek bir örnek YOK; yalnız `cls_loss` background'a yakınsadı.
- eval-v3 (kilitli havuz 90 vaka): 3 Tufts hedefi 0/15 TP — arızalı modelin tutarlı sonucu.

## 2) Kod düzeyinde kök neden

`track_t_tufts` (v3 kernel kaynağı, kernel pull'u ile birebir alındı):

```python
# pozitif adaylar ZIP ETİKET DOSYA ADININ STEM'İ ile anahtarlanır:
#   "labels/1.txt" -> stem "1"   (UZANTISIZ)
candidates[stem] = mapped                      # rid = "1"
# negatifler expert.json "External ID" ile gelir: "330.JPG" (UZANTILI)
none_images.append(rid)
...
for pos, (rid, is_pos) in enumerate(pool):
    img_path = radiographs_dir / rid           # "1" aranır, gerçek dosya "1.JPG"
    if not img_path.is_file():
        continue                               # <-- 172 POZİTİFİN TAMAMI SESSİZCE ATILDI
```

Gerçek Tufts radyografi dosyaları `<id>.JPG` biçiminde (ör. `559.JPG`, `264.JPG`;
`tufts_v2_cases.json` ve kilit dışlama kayıtlarıyla doğrulandı). Pozitif aday anahtarları
uzantısız stem olduğu için `is_file()` hep False döndü; negatifler (uzantılı rid) sağlam kaldı.
Sonuç: 533+82=615 **background-only** görüntü, 0 kutu, val mAP 0.000 — "train loss
konverjansı" tek başına cls_loss'un background'a çökmesiydi.

## 3) Düzeltme (`dentalai-vision48-specialists-tufts-v2`)

1. `fname_by_stem = {p.stem: p.name ...}` haritası `radiographs_dir` listesinden kurulur;
   pozitifler `rid_file = fname_by_stem.get(rid, rid)` ile uzantıya çözümlenir — bul ve
   **kopyala** adımlarının İKİSİNDE (ikinci hata dry-run testte yakalandı: kopya uzantısızdı).
2. FAIL-CLOSED guard'lar eklendi (aynı arıza sessizce tekrar edemez):
   - train VE val'de >0 pozitif görüntü zorunlu,
   - her crosswalk sınıfında >=1 train etiketi zorunlu,
   - değilse eğitim BAŞLAMADAN durur.

## 4) Yerel dry-run doğrulaması (push'tan önce)

`scripts/test_tufts_v2_dryrun.py` — gerçek zip + crosswalk, gerçek Tufts ID evreni
(1000 radyograf, kimlikler 1..1051 aralığında sürekli değil; findings map'ten doğrulandı):

```
tufts candidates: positives=172 excluded_only=168 none_images=660
tufts split: train=708 val=124 | per-class images train={0: 35, 1: 64, 2: 46} val={0: 8, 1: 14, 2: 12} | unresolved=0
tufts POSITIVE images written: train=145 val=34
DRY-RUN PASS: fix resolves all 172 positives; labels non-empty; images align with labels
```

(Boş kilit ile; gerçek koşuda 45 kilitli-pozitif hash ile eğitim dışı kalır → ~127 pozitif
beklenir. Kilitli 45 pozitif stem'inin tamamı adaylar arasında yerelden doğrulandı.)

## 5) Yeniden eğitim fırlatma

- Kernel: `cihanakak47/dentalai-vision48-specialists-tufts-v2` v1 (script, GPU, internet;
  yalnız `tommyngx/the-tufts-dental-database-2022` bağlı; lock v1/v2 + etiket zip'i
  SHA-doğrulamalı gömülü; yolo11s @ 960, batch 8, 80 epoch, seed 42 — v3 ile aynı).
- Push: 2026-12-29 ~04:55Z (Kaggle kabulü: "Kernel version 1 successfully pushed").
- Track I ve Track P DEĞİŞMEDİ (specialists-v3 çıktısı geçerli; paralel-koşu kuralı).
- RUNNING/QUEUED != COMPLETE; tamamlanana kadar hiçbir metrik iddiası yok. Tamamlanınca:
  guard doğrulaması (pozitif etiket > 0, kilit kesişimi 0, checkpoint SHA) + kilitli havuz
  v2 90 vaka (3x15+15) eski-yeni değerlendirmesi ayrı eval koşusunda.
