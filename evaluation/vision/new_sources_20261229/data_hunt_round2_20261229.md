# KAPSAMLI VERİ AVI — Tur 2 (2026-12-29)

**Yazan:** Ekip 10 (Kaggle vision) · **Talep sahibi talimatı:** "veri eksikse neden kimse
bütün verileri bulmuyor biri bunun için çalışsın" → bu tarama yanıt olarak yapıldı.
**Tarama kapsamı:** 20+ sorgu; Kaggle, Mendeley Data, Zenodo, Figshare, OSF/SHARE,
GitHub, IEEE DataPort, grand-challenge.org, Roboflow Universe, HuggingFace.
**Doğrulama disiplini:** her adayda indirme kanıtı arandı (dosya listesi + byte boyutu /
"Download All" boyutu / klasör yapısı). Görüntüsüz (yalnız anotasyon) setler ELENDİ
(Fırat RCFCQ tuzağı tekrarına izin verilmedi). HuggingFace bu IP'den 429 — ileride
tekrar taranmalı; Roboflow/grand-challenge bot engeli — elle kontrol önerilir.

## 1) DOĞRULANMIŞ YENİ KAYNAKLAR (özet tablo)

| # | Kaynak | Platform | Görüntü | Modality | İlgili sınıflar | Anotasyon | Erişim | Zayıf hedef kapsaması |
|---|--------|----------|---------|----------|-----------------|-----------|--------|----------------------|
| 1 | Periapical Lesions/Restorations/Caries DB (`zaidalshafi/periapical-x-rays-caries-lesions-restorations`; orijinal Mendeley znby8r7bvc) | Kaggle + Mendeley | 916 PA | Periapikal | PERIAPICAL_RADIOLUCENCY (798 diş), CARIES (352), restorasyon (1.337) | bbox, Ultralytics YOLO dizin yapısı hazır | Hemen (684 MB) | ★★★★★ PL + CARIES + restorasyon |
| 2 | MMDental (`suhrathtahra/dental-dataset`) | Kaggle | 1.000 (700 PA + 300 OPG) | PA + Pano | 21 sınıf: periapical lesion, fracture tooth, missing, impacted, endodontically treated, root resorption, broken tooth, caries, implant, bone loss, attrition, failed restoration + 7 anatomik | bbox YOLO .txt + COCO (12.000+ kutu, diş hekimi doğrulamalı) | Hemen (CC0) | ★★★★★ PL + TOOTH_FRACTURE + MISSING + IMPACTED + ROOT_CANAL_TREATED |
| 3 | PanoraDent (Mendeley 2w8ppb94s4) | Mendeley | 1.295 OPG | Pano | 8.204 kutu, 11 sınıf; 7 hedef: missing tooth, caries, endodontically treated, impacted third molar, retained root, periapical lesion, tooth fracture | bbox YOLO + COCO, 5-fold CV + sabit split | Hemen (569 MB, CC BY 4.0) | ★★★★★ pano zayıf hedeflerinin tamamı |
| 4 | DentalOPG-1550 (Mendeley rtt726b26d) | Mendeley | 1.550 (1.525 anotasyonlu) | Pano | 14 sınıf/14.497 örnek: Missing 1.547, Caries 1.578, RCT 894, BDR (kırık/reze kök) 810, Filling 738, Cap 636, Unerupted 316, Horizontal 277, Distoangular 118, APICAL ABSCESS 98, Mixed 95, Bridge 56, Periodontitis 54 | bbox YOLOv8 (1068/303/154 split) | Hemen (4.05 GB, CC BY 4.0) | ★★★★★ MISSING + RCT + IMPACTED + RESIDUAL_ROOT(BDR) + PL-yakın(abscess) |
| 5 | MOPG-7 (`obaidulhaque/dental-dataset`; orijinal Mendeley 24wytrvtcz) | Kaggle + Mendeley | 1.941-2.095 OPG (4 klinik) | Pano | 7 sınıf/9.623 kutu: Missing 2.596, Crown 1.988, Root Canal 1.947, Caries 1.305, Wisdom 844, BROKEN DOWN TEETH 790 | bbox YOLO + COCO (1551/192/198) | Hemen (1.49 GB, CC0) | ★★★★ MISSING + ROOT_CANAL + TOOTH_FRACTURE-yakın |
| 6 | RCT-PEARL (Zenodo 24033967) | Zenodo | ? (171 MB; IOPA PA) | Periapikal | RCT'li diş poligonları, kanal dolgusu instance, apex keypoint, dolgu kalitesi, ayrılmış enstrüman | polygon + keypoint + sınıf | Hemen (CC BY 4.0) | ★★★★ ROOT_CANAL_TREATED + ENDO_POST-benzeri |
| 7 | `tiarapretty/dental-yolov8-3class-70-15-15` | Kaggle | 13.221 img / 43.993 kutu | PA (İran klinik; DENTEX benzeri dosya adları — örtüşme riski) | Periapical lesion, Caries, Impacted | bbox YOLO (70/15/15) | Hemen (CC0) | ★★★☆ PL hacmi; DEDUP ZORUNLU |
| 8 | `orvile/dental-opg-kennedy-dataset` | Kaggle | ? (1.59-1.93 GB) | Pano | Broken roots, periodontally compromised teeth, Kennedy I-IV | bbox (YOLO klasör yapısı doğrulandı) | Hemen (CC BY 4.0) | ★★★ TOOTH_FRACTURE (kırık kök) + MISSING |
| 9 | `orvile/dental-opg-xray-dataset` (= Mendeley c4hhrkxytw; `arfintanim/dental-opg-xray` aynası) | Kaggle + Mendeley | 232 orijinal + 604 augment | Pano (telefonla çekim — kalite uyarısı) | Healthy 223, Caries 119, Impacted 87, Broken Down Crown/Root 52, Infection 23, Fractured Teeth 13 | bbox (JPG + JSON, YOLO) | Hemen (CC BY 4.0) | ★★ TOOTH_FRACTURE az ama gerçek |
| 10 | `truthisneverlinear/childrens-dental-panoramic-radiographs-dataset` | Kaggle | ~1.500+ | Pano (çocuk) | Çocuk caries instance seg + pediatric disease detection (bbox) | seg + bbox | Hemen (CC0) | ★★★ CARIES + çocuk pano |
| 11 | `thunderpede/panoramic-dental-dataset` | Kaggle | ? (244-277 MB; GitHub Zzz512/MLUA) | Pano | Caries seg maskeleri + caries bbox + diş bbox | seg + bbox | Hemen | ★★ CARIES |
| 12 | TSD — Tooth Structured Instance Segmentation (GitHub Zzz512/TSD) | GitHub + GDrive | ? (TSD.zip) | Pano | Diş + decay poligonları + restorasyon materyalleri + pulp/dentin | instance polygon | Drive CANLI | ★★ CARIES + restorasyon/ENDO |
| 13 | DENIMPACT (GitHub hexiaomo624; IEEE Access 2025) | GitHub + GDrive | ? (impact.rar) | Pano | Pano hastalık tespiti (impacted + lezyonlar; sınıf listesi ?) | bbox (?) | Drive CANLI; içerik ? | ★★ IMPACTED |
| 14 | `muhammadsajad/unlabeled-periapical-xrays` | Kaggle | ? (2.451 MB) | Periapikal | ETİKETSİZ | yok | Hemen | ★★ PL pseudo-label / yarı denetim |
| 15 | `kosett/unified-dental-panoramic-fdi-yolo` | Kaggle | 5.124 pano / 139.493 FDI kutu | Pano | UFBA-425 + DENTEX + Roboflow + NTU birleşik; diş tespiti (FDI) | bbox YOLO | Hemen (Apache 2.0) | ★ diş tespit altyapısı (DENTEX örtüşür) |
| 16 | `santanissantanis/mrradio-periapical` | Kaggle | ? (2.54 GB) | Periapikal (birleşik) | COCO annotations; çocuk + dental-periapical birleşimi | bbox (COCO) | Hemen (CC0) | ★★ PA hacim |
| 17 | STS-Tooth (Zenodo 10597292) | Zenodo | 4.000 pano + CBCT | Pano | Diş segmentasyonu (bulgu yok) | segmentation | Hemen | ★ ön-eğitim |
| 18 | `humansintheloop/teeth-segmentation-on-dental-x-ray-images` | Kaggle | 598 / 15.318 poligon | Pano | Diş instance seg | polygon | Hemen (CC0) | ★ altyapı |
| 19 | BoneLoss-PAN769 (Zenodo 21939261) | Zenodo | 769 OPG | Pano | Kron + alveolar kret (kemik kaybı) | COCO | Hemen (CC BY 4.0) | ★ periodontal |
| 20 | Jadara Üniv. PA seti (Mendeley 8ys8jssm9k) | Mendeley | ? (33.5 MB rar) | Periapikal | ? | ? | Hemen (CC BY 4.0) | ★ küçük PA |

**Not:** Mendeley `kx52tk2ddj` (Hanoi Medical Univ., 3.926 pano) mevcut
`apical3926` kaynağımızın orijinali — yeniden önerilmez (özelşmiştir).

## 2) PERIAPICAL_RADIOLUCENCY (en zayıf hedef, TP=4/15) için ilk 3

1. **`zaidalshafi/periapical-x-rays-caries-lesions-restorations`** — 916 gerçek PA,
   798 PL kutusu, YOLO-dizin hazır, anında pin'lenebilir. Sınıfın en temiz kaynağı.
2. **MMDental** — 700 PA içinde PL + 21 sınıf bağlamı (implant, endo, kırıkla birlikte).
3. **PanoraDent** — 1.295 OPG'de PL + 6 zayıf hedef; pano tarafını kaldırır.
   Bonus: `tiarapretty` 13.221 img PL hacmi (DEDUP şart) + DentalOPG-1550 "Apical
   Abscess" 98 örnek (pano-PL dolaylı).

## 3) TOOTH_FRACTURE + JAW lezyonları

- **TOOTH_FRACTURE (TP=0/15):** PanoraDent (tooth fracture) + MMDental (fracture tooth,
  broken tooth) + DentalOPG-1550 (810 BDR) + MOPG-7 (790 broken) + kennedy seti (broken
  roots) → beşini birleştirince anlamlı havuz; tek kaynak yeterli değil.
- **JAW_RADIOPAQUE / JAW_RADIOLUCENT LESION (TP=0/15):** **Açık bbox'lı veri YOK.**
  Kaggle/Mendeley/Zenodo/Figshare/GitHub/OSF tarandı; vaka raporu PDF'leri dışında
  sonuç yok. Bu iki sınıfta beklenti yönetilmeli: hastane iş birliği veya makale
  supplementary görsel toplama gerekir. En yakın dolaylı: DentalOPG-1550 apical
  abscess + mevcut DENTEX/kaggle31 lesion etiketleri.

## 4) ELENEN KAYNAKLAR (tuzak/çürük — kullanılmayacak)

| Kaynak | Gerekçe |
|--------|---------|
| `hieera/ufbadataset` | GÖRÜNTÜSÜZ — yalnız 199 adet YOLO .txt (Fırat RCFCQ tipi tuzak) |
| `baiqianglee/Dental-Panoramic-Keypoint-Dataset` | Görüntü yok — yalnız 64-keypoint JSON |
| Mendeley `pt5rvhdh22` | "Files not available — only metadata" |
| Mendeley `khjmx8dyn6` (1.427 pano) | "access upon reasonable request" — kapalı |
| `faizan729/dental-cancer...`, `singh868/...`, `salmansajid05/...`, `jhirshaikh/...` | Klinik FOTOĞRAF — radyografi değil |
| AKUDENTAL (GitHub) | "yayın sonrası açılacak" — erişilemez |
| CariXray | Drive oturum yönlendirmesi — doğrulanamadı |
| `selimkhwaga/periapical-lesion-yolo-dataset` | İçerik deney çıktısı (570/600 dosya results görseli) |
| `piyushraj25/furcation-dataset` | Sınıf örtüşmesi yok |

## 5) ÖNERİLEN SIRA (hemen eğitime eklenecekler)

1. `zaidalshafi/periapical-x-rays-caries-lesions-restorations` → **PAI-presence v3**
   eğitiminin 5. kaynağı (PL için en hızlı kazanç; pin + hash-dedup).
2. `suhrathtahra/dental-dataset` (MMDental, CC0) → PL + TOOTH_FRACTURE çok-kurumlu takviye.
3. PanoraDent (Mendeley) → pano zayıf hedefleri (fracture/retained root/impacted/endo).
4. `obaidulhaque/dental-dataset` (MOPG-7, CC0) → MISSING + ROOT_CANAL + BROKEN hacmi.
5. DentalOPG-1550 (Mendeley) → 14 sınıf geniş pano takviyesi.

**Uygulama notları:** (1) Tüm yeni setler mevcut ~3.434 hash'lik manifest ile
hash-dedup — özellikle `tiarapretty` (DENTEX dosya-adı şablonu) ve `kosett`
(DENTEX içerir) riskli. (2) Kilit havuz (lock v1 ∪ v2, 564/654 hash) fail-closed
dışlama disiplini aynen korunacak. (3) JAW lezyon sınıfları için açık veri yok —
kaynak planı ayrı yazılacak. (4) Lisans: kullanıcı yetkisi 2026-12-29'da birebir
kayıtlı ("Lisansların bir önemi yok hepsinin iznini aldım... lisans gözetmeksizin
kullanabilirsiniz").
