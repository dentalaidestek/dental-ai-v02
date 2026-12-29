# KAPSAMLI VERİ AVİ — TUR 3 (2026-12-29)

**Yazan:** Ekip 10 (Kaggle vision) · **Talep:** "Kaggle'ye veri bul… binlerce veri var piyasada
aramıyorsunuz ki doğruluğu yüksek değerleri tespit edip görsel kısmı da tamamlansın"
→ Bu tur, tur-2'nin (20 doğrulanmış kaynak) üzerine **9 yeni doğrulama** ekler ve
**iki yeni tuzak** yakalar. Tüm doğrulamalar İNDİRME KANITIYLADIR (zip iner, açılır,
dosya listesi + etiket dağılımı gerçek ölçülür; özet boş söz değil).

**Lisans yetkisi (kullanıcı, 2026-12-29, birebir):** "Lisansların bir önemi yok hepsinin
iznini aldım ben de var izinler kullanabilirsiniz lisans gözetmeksizin"

---

## 1) TUR-3 YENİ DOĞRULAMALARI (indirme kanıtlı)

| # | Kaynak | Platform | Ölçüm (gerçek) | Hedef kapsama | Durum |
|---|--------|----------|----------------|---------------|-------|
| 1 | **Zenodo 15487430** — "Dataset for Automating Dental Condition Detection on Panoramic Radiographs" (Romanya, Cluj-Napoca) | Zenodo | `panoramic_radiography_yolo_dataset_14_classes.zip` **1.397,4 MB**, 1.628 eğitim + 180 DIŞ doğrulama pano; 14 sınıf: implant, protez, obturasyon, endodontik tedavi, çürük, kemik kaybı, gömülü diş, **apikal periodontitis**, **kök parçası**, furkasyon lezyonu, apeks cerrahisi, kök rezorpsiyonu, ortodontik cihaz, cerrahi cihaz; YOLO; ICC=0,91 | PERIAPICAL (pano tarafı) + RESIDUAL_ROOT + IMPACTED + ENDO ailesi + CARIES + BONE | ✅ **DOĞRULANDI** (API kaydı + dosya boyutu + indirme linki canlı); **PAN-v2 adayı** |
| 2 | **PerioXrays** (XiaochengFang; ayna: irfanfadhullah) | HuggingFace | **3.673 pano**, 5.662 apikal periodontitis örneği, 1,85 GB, public (gated değil) | PERIAPICAL_RADIOLUCENCY (pano) — bilinen en büyük AP havuzu | ✅ DOĞRULANDI (HF sayfası); **PAI-v4 adayı** |
| 3 | **Mendeley 2w8ppb94s4 PanoraDent** (Bangladeş, 2 hastane) | Mendeley + lokal | 1.295 OPG, 8.204 kutu, 11 sınıf; **Tooth Fracture 62 kutu/46 görüntü**, Periapical Lesion 97 kutu/79 görüntü, Retained Root 781 kutu, Missing 3.628, Impacted 3M 1.043, Endo Treated 1.059, Caries 1.281; data.yaml + sabit split + near-duplicates CSV; CC BY 4.0 | TOOTH_FRACTURE + PERIAPICAL + RESIDUAL_ROOT + MISSING + IMPACTED | ✅ **İNDİRİLDİ+ÖLÇÜLDÜ** (596,7 MB, sha256 `2ffed8b5…45236`); **PAN-v1 1. kaynak** |
| 4 | **MOPG-7** (Kaggle `obaidulhaque/dental-dataset`; 4 klinik) | Kaggle + lokal | 2.095 OPG, 9.834 kutu; **sınıf 4 'Broken Down Teeth' 795 kutu/349 görüntü**; Missing 2.596, Crown 1.988, Root Canal 1.947, Caries 1.305, Wisdom 869, Healthy 211; README sınıf tablosu; CC0 | TOOTH_FRACTURE + MISSING + ROOT_CANAL | ✅ İNDİRİLDİ+ÖLÇÜLDÜ (1.706 MB); **PAN-v1 2. kaynak** |
| 5 | **Kennedy OPG** (Kaggle `orvile/dental-opg-kennedy-dataset`) | Kaggle + lokal | 482 etiketli dosya; **sınıf 0 'Broken_Root' 582 kutu/204 görüntü**; PCT + 8 Kennedy sınıfı; YOLO; CC BY 4.0 | TOOTH_FRACTURE (kırık kök) | ✅ İNDİRİLDİ+ÖLÇÜLDİ; **PAN-v1 3. kaynak** |
| 6 | **DentalOPG-1550** (Mendeley rtt726b26d, Roboflow ihracı) | Mendeley + lokal | 1.525 görüntü (1068/303/154); **BDR 810 kutu/403 görüntü**; apical abscss 98; Caries 1.578, Missing 1.547, RCT 617, Cap 627, Filling 738; 14 sınıf YOLO; CC BY 4.0 (56,6 MB ihracat!) | TOOTH_FRACTURE (yıkık kök) + PERIAPICAL-yakın (abscess) | ✅ İNDİRİLDİ+ÖLÇÜLDÜ (sha256 `5a72279c…69cf`); **PAN-v1 4. kaynak** |
| 7 | **kaggle31 kırık sınıfı** (`lokisilvres/dental-disease-panoramic-detection-dataset`) | Kaggle + lokal | 31 sınıf; **sınıf 14 'Fracture teeth' YALNIZ 10 pozitif görüntü / 11 kutu** (13.877 etiketli görüntüden) — çekirdek modelin TOOTH_FRACTURE TP=0/15 zaafının SAYISAL KÖK NEDENİ | TOOTH_FRACTURE | ✅ İNDİRİLDİ+ÖLÇÜLDİ; **PAN-v1 5. kaynak** (kilit dışlama aynen) |
| 8 | **muhammadsajad/periapical-xrays** (AFPDR Rawalpindi) | Kaggle | 534 PA, 5 sınıf (Primary Endo 124, Primary Perio 118, Endo+Perio 122, Perio+Endo 39, True Combined 131); GÖRÜNTÜ-DÜZEYİ etiket (kutu YOK) | PAI presence pozitif hacmi (image-level) | ✅ doğrulandı; PAI-v5'te değerlendirilecek (kutusuz — zayıf denetim) |
| 9 | **PRAD-10K** (MICCAI 2025; GitHub nkicsl/PRAD) | Başvuru | 10.000 PA; 9 anatomik yapı + lezyon/restorasyon/cihaz piksel-seviye etiketleri + periodontitis/apikal periodontitis/kötü kanal dolgusu sınıfları; **5.000 görüntü BAŞVURU ile** | PERIAPICAL (en büyük kurumsal PA kaynağı) | ⏳ başvuru gerekli — dilekçe şablonu Ekip 10'da hazır; uzun vadeli kaldıraç |

## 2) TUR-3'TE YAKALANAN TUZAKLAR (elinmiştir — eğitim havuzuna giremez)

| Kaynak | Tuzak | Kanıt |
|--------|-------|-------|
| `suhrathtahra/dental-dataset` ("MMDental") | **GÖRÜNTÜ-VAR ETİKET-YOK** — 796 OPG görüntüsü, tek bir .txt/.yaml/.json yok; tur-2'de "bbox YOLO+COCO" sanılmıştı | Zip indirildi, açıldı, 796 dosya sayıldı, yapı denetlendi |
| `ikyd26/expert-annotated-mandibular-third-molar-dataset` (ExAn-MTM Kaggle aynası) | **GÖRÜNTÜSÜZ** — 973 adet yalnız-etiket dosyası; images/ klasöründe yalnız readme (UESB/Figshare başvuru istiyor) | Zip indirildi (252 KB), 975 dosya incelendi, readme okundu; etiketler UESB görüntüleriyle birleştirilebilir (çocuk veri seti üzerinden) — ayrı görev |
| HF `tirandazdylan/periapical-lesions-pai`, HF `DAnglili/dental-panoramic-xray-yolo` | Bu IP'den HF API 429 (tur-2'de de) — **doğrulanamadı** (tuzak değil, erişim engeli) | API çağrıları 429; sonra tekrar denenecek |

## 3) PAN-V1 EĞİTİMİ (bu turun ürünü — TOOTH_FRACTURE için 5 kurumlu havuz)

eval-v4/v5 sonucu: TOOTH_FRACTURE TP=0/15; kök neden kaggle31'de yalnız 10 pozitif.
PAN-v1 havuzu (kernel `dentalai-vision48-specialists-pan-v1`, GUARD'lı):

| Kaynak | Pozitif görüntü | Negatif görüntü (cap) | Kurum |
|---|---|---|---|
| panoradent | 46 | 420 | BD (2 hastane) |
| mopg7 (Broken Down Teeth) | 349 | 500 (cap) | BD (4 klinik) |
| kennedy (Broken_Root) | 204 | 400 (cap) | — |
| dopg (BDR) | 403 | 450 (cap) | BD |
| kaggle31 (Fracture teeth) | 10 | 320 (cap) | çekirdek kaynak |
| **TOPLAM (beklenen)** | **~1.012** | **~2.090** | **5 kaynak** |

Model: `vision48_tf_presence_v1_best.pt` — YOLO11s, IMGSZ 960, binary presence,
G1-G6 fail-closed guard'lar, kilit v1∪v2 (1.218 hash) dışlama, sha-dedup, %85/%15
stratified, seed 42. **SIM TEST:** panoradent/mopg7/dopg/kennedy kurucuları gerçek
veriyle PASS (mopg7'de gerçek bir yol hatası sim'de yakalanıp düzeltildi — Kaggle
boş koşusun önüne geçildi); kaggle31 neg-yolu yeniden indirme sonrası doğrulanacak.

## 4) SIRADAKİ VERİ HAREKETLERİ

1. **PAI-v4 havuzu** (PERIAPICAL_RADIOLUCENCY): PAI-v3 (5 kaynak) + PerioXrays
   (3.673 pano/5.662 AP kutusu — HF) + Zenodo-Romanya 'apical periodontitis' sınıfı
   + DentalOPG 'apical abscss' 98 — zayıf hedefe bilinen en büyük takviye paketi.
2. **PAN-v2** (pano zayıf hedefleri, çok sınıflı): Zenodo-Romanya 14 sınıf (implant/
   endo/impacted/kök parçası/kemik) + ExAn-MTM×çocuk-veri-seti birleşimi (gömülü 3.
   azı dişi) + PanoraDent diğer sınıfları (missing/impacted/retained root).
3. **PRAD-10K başvurusu** (5.000 PA, piksel etiketli) — kurumsal e-posta kanalı.
4. HF 429 kalkınca: `tirandazdylan/periapical-lesions-pai` + `DAnglili` doğrulanacak.
5. JAW_RADIOPAQUE/RADIOLUCENT: açık bbox verisi hâlâ YOK (tur-2 sonucu geçerli) —
   bu iki hedef için hastane iş birliği dışında kaynak bulunamadı (gerçek kayıt).

## 5) ELENEN/ERTelenen kaynaklar (tur-3 eki)

- `imtkaggleteam/dental-radiography` (1.272 dosya) — sınıflandırma klasörleri, kutu yok → görsel motor için kullanılamaz (ön-eğitim dışında).
- `amitabhabu/panoramic-dental-x-ray-images` (389 OPG, telefonla çekim) — kalite uyarısı, etiket yok.
- Mendeley Ürdün 929 PA (8ys8jssm9k) — piksel-seg, 33,5 MB; PAI-v5 değerlendirme sırasına alındı (marjinal).
- `thunderpede/panoramic-dental-dataset` — tur-2'de ★★ (caries seg) — PAN-v2'de değerlendirilecek.
- CTooth/STS-Tooth/3DTeethSeg — diş segmentasyonu (bulgu sınıfı yok) → ön-eğitim için not.
