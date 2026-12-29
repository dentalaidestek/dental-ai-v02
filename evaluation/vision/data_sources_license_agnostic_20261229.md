# Lisans-Farketmeksizin Eğitim Verisi Araştırması — Kaggle Taraması 2026-12-29

**Sahip emri (2026-12-29):** "eğitimler için lisans farketmeksizin eğitim verisi bulun" —
araştırma/eğitim hatları için lisans engeli kaldırıldı. **Disiplin aynı:** her kaynak için
gözlenen lisans YİNE kaydedilir (`license_matrix` konvansiyonu); yalnızca ÜRETIM dağıtım
hatlarında (commercial lane) lisans filtresi değişmeden kalır. Bu doküman 66 kaynaklı
TUR-3 kataloğundaki BOŞLUKLARA odaklanır (zaten bulunan kaynaklar tekrar araştırılmaz —
tekrar-koşurma yasağı, örüntü 10).

## 1) Bu turda bulunan YENİ Kaggle kaynakları (canlı API taraması, 2026-12-29)

### A) rojannessari1/dental-vzrad2-yolo26 — EN KRİTİK BULGU

- **İçerik:** kaggle31'in AYNI panoramik görüntü ailesi (dosya adları birebir örtüşüyor:
  `000dc27f-NAJIB_MARDANLOO…` ailesi), Roboflow "vzrad2" projesi v6, YOLO formatlı,
  14 sınıf: `Caries, Crown, Filling, Implant, Malaligned, Mandibular Canal, Missing teeth,
  Periapical lesion, Retained root, Root Canal Treatment, Root Piece, croen(crown), impacted
  tooth, maxillary sinus`.
- **Lisans (data.yaml içinde): CC BY 4.0 → commercial_ok!**
- **Neden değerli:** zayıf/eksik sınıfların doğrudan GT'si: **MANDIBULAR_CANAL_HELPER**
  (Track A'da 488 kutuyla var ama destek zayıf), **RESIDUAL_ROOT ailesi (Retained root +
  Root Piece ayrımı)**, **PERIAPICAL_RADIOLUCENCY** (eval'de en zayıf: TP 4/15), impacted tooth.
- **SIZINTI RİSKİ (dikkat):** görüntüler kaggle31 ile aynı → kilitli havuzdaki kaggle31
  görüntüleriyle hash kesişimi ZATEN dışlanıyor (lock v1/v2 disiplini aynen uygulanır);
  vzrad2 etiketleri kilitli havuz TEST ETİKETLERİYLE karıştırılmaz, yalnız eğitim havuzuna
  hash-filtreyle girer. Kilit v2 dışlama sayısı bu kaynakla artabilir — eğitim öncesi
  `manifest_leakage_audit.py` koşulmadan bu kaynak kullanılamaz.
- **Eylem (sonraki eğitim turu):** vzrad2-v6 indir → SHA-256 manifest → kilit v1+v2 dışla →
  Track A sınıf-zenginleştirme eğitimi.

### B) orvile/dental-opg-kennedy-dataset (1.67 GB, 2025-04)

- **İçerik:** Kennedy sınıflaması (kısmi dişsizlik) OPG — YOLO formatlı (data.yaml + names.txt),
  test/train klasörleri; `Dataset_all Statistics.txt` dahil.
- **Lisans:** Kaggle sayfasında açık lisans etiketi yok → unknown hattı; sahibin lisans-farketmeksizin
  emriyle ARAŞTIRMA eğitim havuzuna girebilir.
- **Neden değerli:** MISSING_TOOTH / kısmi dişsizlik desenleri için tek YOLO-formatlı kaynak;
  dişsayısı/protetik planlama sinyalleri (MISSING_TOOTH şu an brar/pan'dan geliyor).
- **Eylem:** indir + etiket şeması doğrula + lock dışlama + havuza al.

### C) thunderpede/panoramic-dental-dataset (256 MB, 2048×1088, 2019 kÖKLÜ set)

- **İçerik:** ~2048 panoramik + `annotations/bboxes_caries/…txt` kutu dosyaları (YOLO-uyumlu
  koordinatlar değil — format kontrolü şart).
- **Lisans:** unknown (yayın sayfasında açıkça CC değil) → araştırma hattı.
- **Neden değerli:** CARIES pano GT + yaş/cinsiyet metadata; caries sınıfına derinlik.
- **Eylem:** koordinat formatını doğrula (normalize vs piksel), sonra Track A caries zenginleştirme.

### D) dnkumars/panoramic-dental-radiographs-opg-across-ages (21 MB, 2026-09)

- **İçerik:** yaş/cinsley dosya adlı OPG'ler (`14-F-1294.jpg`), ETİKETSİZ.
- **Kullanım:** negatif/augmentation havuzu + yaş kaynaklı denge; tek başına GT değil.
- **Lisans:** unknown → araştırma hattı.

### E) Diğer taranan (kayıt altında, öncelik düşük)

- `orvile/dental-opg-xray-dataset` (206 MB, sınıflandırma klasörleri BDC-BDR…) — sınıf klasör
  adları sonraki turda çözümlenmeli (BDC-BDR ilk sayfada tek görünür klasör).
- `kvipularya/a-collection-of-dental-x-ray-images-for-analysis` (596 MB) — yalnız ham görüntü,
  etiket yok → şimdilik atlandı.
- `volodymyrpivoshenko/panoramic-dental-x-rays-with-segmented-mandibles` (325 MB) — mandibula
  segmentasyonu (MANDIBULAR_CANAL komşu sinyali), etiket şeması doğrulanmalı.
- `trickykestral/maxident-bbox…` (maxillary oriented bbox, 482 MB) — üst çene FDI kutuları.
- `ikyd26/m-tm-dataset` + `expert-annotated-mandibular-third-molar` — mandibular 3. molar
  (impacted/konum) küçük ama uzman-etiketli.
- `humansintheloop/teeth-segmentation-on-dental-x-ray-images` (4.4 GB) — segmentasyon GT;
  TOOTH_SEGMENTATION_HELPER hattını güçlendirir (lisans kontrolü şart).
- `suhrathtahra/dental-dataset` (248 MB, 2026-10), `obaidulhaque/dental-dataset` (1.7 GB),
  `rojannessari1/dental-vzrad2-yolo26`'nın akrabaları — içerik örtüşmesi kataloğa eklenmeden
  hash-dedup ile kontrol edilmeli.
- `daverattan/dental-xrary-tfrecords` (6 MB TFRecords, 2021) — eski format, düşük öncelik.

## 2) Kaggle'da hâlâ BULUNAMAYAN gerçek boşluklar (dürüst kayıt)

Aşağıdaki sorgular Kaggle API'de **"No datasets found"** döndü (2026-12-29):

- "TMJ panoramic condyle" → yok. (zenodo_tmj_us_142 ULTRASON'dur; pano TMJ hâlâ gerçek boşluk;
  roboflow_tmj_morphology bot-gated 403.)
- "peri-implant bone loss radiograph" → **yok. PERI_IMPLANT_BONE_LOSS kapanmadı** (implant
  çevresi radyolusensi GT'si hiçbir açık kaynakta yok; en yakın aday: implant_system_300 +
  vzrad2 Implant etiketlerinin komşuluk analizi — Peri-implant lezyon kutusu üretilirse
  pseudo-GT ön-arastirmasi yazılabilir, ama bu GT DEĞİLDİR).
- "jaw lesion panoramic radiograph" → yok (Tufts T hattı + dolchid_cbct zaten atanmış).
- "condensing osteitis OR periapical" → yok (PERIAPICAL_RADIOPACITY yalnız Tufts'ta).

**Bu boşluklar için sıradaki arama hattı:** Roboflow Universe (browser erişimi gerekli,
bot-gated), Hugging Face gated (MouthCare), Zenodo/Mendeley restricted kayıtları —
bunlar TUR-3'ün kalan 6 erişim-kayıdına denk düşer; sahibin lisans emri bu gated
kaynaklara BAŞVURU gönderme engelini de kaldırır (rct_pearl, boneloss_pan769,
PRAD, intraoral_caries_6313).

## 3) Öncelik sırası (sonraki eğitim turu için somut plan)

1. **vzrad2-v6** (CC BY 4.0) → Track A zenginleştirme: Mandibular Canal / Retained root /
   Periapical lesion / impacted (hash-dedup + lock v1/v2 dışlama + audit ZORUNLU).
2. **Kennedy OPG** → MISSING_TOOTH deseni güçlendirme.
3. **thunderpede caries bbox** → format doğrula → CARIES derinliği.
4. Gated kaynaklara erişim başvuruları (PRAD 5000 PAI görüntüsü — PAI hattının en büyük
   potansiyel sıçraması; rct_pearl endo kalite hedefleri).
5. tufts-v2 zayıf sınıflar (0 ve 2) için Tufts crosswalk zenginleştirme (excluded 7 sınıf
   yeniden gözden geçirilebilir — yalnız 3 hedef crosswalk'u kullanıldı).
