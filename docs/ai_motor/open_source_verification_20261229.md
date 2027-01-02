# Açık kaynak doğrulaması — 29.12.2026 (00 koordinatör turu)

**Referanslar:** `evaluation/vision/missing_data_and_blockers.md` §3/§5 · `evaluation/vision/new_sources_20261229/missing_targets_evidence_20261229.md` (kesintili MDPI izi) · `evaluation/vision/missing_sources_research_20261228.md` §4/§5.
**Amaç:** Diğer ekiplerin açık bıraktığı üç doğrulama kalemini kapatmak: (1) Fırat Üniv. MDPI "minimal dataset" bağlantısı (29.12 denetiminde kesildi), (2) `bitewing_caries_748` birincil depo yeniden bulma, (3) Roboflow bot-gate'li 7 projeden tarayıcı doğrulaması.
**Yöntem:** Europe PMC REST (tam metin XML) + Crossref REST + Zenodo REST + WebFetch render (Cloudflare interstitial'ı geçti; headless Chrome geçemedi). İndirme kanıt zinciri: dosya lokalde `work/data/`, hash'ler aşağıda. Hiçbir Training/GPU/kernel işlemi yapılmadı; Ekip 10'un koşan eval-v3 hattına dokunulmadı.

---

## 1) Fırat Üniversitesi RCFCQ minimal veri seti — UNDER/OVERFILLED_ROOT_CANAL + BROKEN_ENDO_INSTRUMENT hedeflerine ilk AÇIK anotasyon GT

**Makale (PAGE_VERIFIED, Crossref + Europe PMC):** Oztekin F., Katar O., Eskibaglar M., Konus F., Atik M.R., Ozdogan N., Cosgun Baybars S. — *Deep Learning for Root Canal Filling Quality on Panoramic Radiographs with Detection and Grading Measured Separately*, **Diagnostics 16(20):3371**, published 2026-10-16. DOI `10.3390/diagnostics16203371` · PMID 42938210 · PMCID PMC13703338. Kurum: Fırat Üniversitesi, Elazığ (Endodonti + Yazılım Mühendisliği) + Yozgat Bozok Üniv. Funder: **Fırat Üniv. BAP, proje DHF.25.14** (Crossref funding). Makale lisansı **CC BY 4.0** (Crossref `license` alanı). Corresponding author: `foztekin@firat.edu.tr`.

**Sayısal uyum (Ekip 10'un 29.12 iziyle birebir):** 830 panoramic radyograf (24 salt-separated-instrument görüntü ayıklandı → çalışma seti 806); anotasyon: Adequate 810 / Deficient condensation 410 / Short filling 371 / Separated instrument 95 / Non-homogeneous 77 → toplam 1.763 (separated ayıklanınca 1.668).

**Veri beyanı (PMC13703338 tam metinden birebir alıntı):** *"The minimal dataset supporting the findings of this study, comprising the adjudicated annotations under pseudonymised image identifiers, the data partition, the model predictions, the measurement files, including the experiment ledger, and the analysis code, is openly available in Zenodo at https://doi.org/10.5281/zenodo.22956835."*

**Zenodo kaydı (API-verified 29.12.2026):** kayıt `22956835` · başlık "Minimal dataset for: Deep Learning for Root Canal Filling Quality on Panoramic Radiographs..." · `access_right: open` · **`license: cc-by-4.0`** · created 2026-09-25 · tek dosya `minimal_dataset_Diagnostics.zip` **30.309.714 bayt** · MD5 **`6b2b52970f976804cc55e67bbe44227f`** (API checksum ile birebir) · SHA-256 **`bd85a529e0507a47a4a9f978a8b91ceeafd6b1484e79f05f9a6a419b4bb4ba34`** (indirildi + yeniden hesaplandı).

**İçerik envanteri (zip açıldı; 2.823 dosya):**
- **830 benzersiz pseudonymised görüntü kimliği R0001–R0830**; `annotations/image_sizes.csv` 830 satır (2800×1316 px).
- `annotations/source_5class/`: 830 YOLO txt — sınıflar **Adequate filling / Deficient condensation / Short filling / Separated instrument / Non-homogeneous filling** (beşi; tam hedef eşlemesi).
- `annotations/L1_binary/`: 806 txt (Adequate/Defective) · `annotations/L2_axis_resolved/`: 806 txt (**Adequate/Length/Density** — uzunluk-yoğunluk ekseni çözülmüş kalite).
- `splits/partition.json` (+L2 / L2_lc40 / L2_lc70) · `predictions/development_out_of_fold` 174 dosya + `predictions/locked_test` 50 dosya (makalenin kendi model çıktıları).
- `measurements/`: 61 dosya (experiment_ledger.jsonl, bootstrap_*, attribution_*) · `code/`: 59 .py + 3 model config (YOLO11m RASA/WVB) · README.md.

**Dürüst sınır (README birebir):** *"The panoramic radiographs are clinical images held under the institutional data protection policy of Firat University and are not distributed."* → **Görüntü yok**; yalnız anotasyon/bölme/tahmin/kod paketi. Aşama: `DISCOVERED → PAGE_VERIFIED → FILE_DOWNLOADED → CONTENT_INVENTORIED → LICENSE_VERIFIED (paket CC BY 4.0)`. **TRAIN_ELIGIBLE yazılmaz** — görüntü katmanı yalnız kurum veri talebiyle açılır (yol: corresponding author e-posta + DHF.25.14 proje referansı).

**Etki:** UNDER/OVERFILLED_ROOT_CANAL + BROKEN_ENDO_INSTRUMENT grupları için **açık lisanslı (CC BY 4.0) anotasyon GT ilk kez mevcut**; RCT-PEARL artık tek derin kaynak değil. Görüntü erişimi sağlanırsa 3 hedef grubun veri yolu kapanır; sağlanamazsa bile anotasyon geometrisi, partition protokolü ve ordinal/eksen kalite şeması yeni eğitim turlarının tasarımla eşleşir ("mantığı öğret" — eksen çözülmüş kalite başlıkları).

---

## 2) `bitewing_caries_748` — katalog kaydı KANITSIZ ATIF; düzeltme önerisi

- DOI `10.1038/s41597-025-05243-3`: doi.org → **"DOI Not Found"**; Crossref works API → **"Resource not found"** (ikisi de 29.12.2026, iki bağımsız sistem). DOI sisteminde kayıtlı değil.
- Web taraması: **748 görüntülük genel erişimli bitewing caries seti bulunamadı.** Bilinen gerçek bitewing kaynakları: Mendeley `4fbdxs7s7w` (100 img, CC BY-NC 3.0 — katalogda zaten var) ve Roboflow bitewing projeleri (bkz. §3).
- **Öneri:** `training/source_catalog.py` içindeki `bitewing_caries_748` kaydı `UNVERIFIED_CITATION` olarak işaretlenmeli veya kaldırılmalı; şerit kararı verilmeden hiçbir hatta kaynak yapılmamalı. Ekip 10'un raporladığı "handle API 404" yanlış çözümleyici kullanımından kaynaklanıyor (DOI handle API'siyle çözülmez) — kök neden kayıt bozuk, ağ değil.

---

## 3) Roboflow Universe — bot-gate geçildi; 3/7 proje doğrulandı (4'ü sonraki tura)

Yöntem notu: `agent-browser` (headless Chrome) Cloudflare "Just a moment..." interstitial'ını **geçemedi** (3 deneme: arama sayfası + proje sayfası + reload). WebFetch render hattı **geçti** — proje metaverisi (görsel sayısı, sınıf adları, lisans, sürüm) sayfadan okundu.

| Proje | Workspace | Görüntü | Sınıflar | Lisans | Sürüüm | Hedef grubu |
|---|---|---|---|---|---|---|
| `tmj-anotation-all-zl04j` | Tesis Lana | 350 | C1-OVAL, C2-DIAMOND, C3-BIRD_BEAK, C4-CROOKED_FINGER, E1-BOX, E2-SIGMOID, **E3-FLATTENED**, F1-TRIANGULAR, F2-TRAPEZOIDAL, F3-OVAL, F4-ROUND | **CC BY 4.0** | 4 (3 model) | TMJ morfoloji |
| `lamina-dura-loss-5-mx-and-mn-2jxyv` | LD | 127 | AP, Furcation bone loss, W, W Mn, W Mx | **CC BY 4.0** | 1 | WIDENED_PDL / LOSS_OF_LAMINA_DURA — **ilk aday kaynak** |
| `furcation-detection` | m | ~1.700 (1.7k) | mild, severe | **CC BY 4.0** | 2 | FURCATION_BONE_LOSS — **ilk büyük açık aday** (gradeli) |

**Semantik uyarılar (yazılı eşleme kuralı §4.4 uygulanır):**
- TMJ seti **şekil-morfoloji taksonomisidir** (kondil şekilleri: oval/diamond/bird-beak/crooked-finger; fossa şekilleri). `E3-FLATTENED` bir şekil kategorisidir, klinik **CONDYLAR_FLATTENING patolojisi DEĞİLDİR** — eşleme yazılı yapılmadan patoloji GT'si türetilemez. CONDYLAR_EROSION sınıfı yok.
- `lamina-dura-loss` sınıf adları kriptik (W/W-Mn/W-Mx = widened PDL bölgesel mi? AP = apikal periodontitis mi?) — proje sayfasından veya yazarla semantik teyit gerekir.
- CC BY 4.0 görünse de export hakları sayfa başına teyitli değildir (Roboflow export sunucu tarafı); indirmeden önce sürüm export denemesiyle doğrulanmalı.

**Sonraki turda doğrulanacaklar (fetch limiti bu turda doldu):** `tooth-g5ed6/apex-detection-resorption` (ROOT_RESORPTION!), `dental-xray-analysis/caries-tsrca-jmwwl`, `oelya-s/lesi_intraoral_rgb`, `x-f3gb6/rvg-v1`.

---

## 4) Sahip kararı/kapatma yolları (özet)

1. **Fırat görüntü talebi:** `foztekin@firat.edu.tr` (DHF.25.14 referansıyla; amaç: araştırma, kilitli havuz dışı eğitim + OOD; anotasyon paketi CC BY 4.0 zaten açık ve indirildi). Açılırsa UNDER/OVERFILLED_ROOT_CANAL + BROKEN_ENDO_INSTRUMENT için veri yolu biter.
2. **Katalog düzeltmesi:** `bitewing_caries_748` → `UNVERIFIED_CITATION` (kanıt §2).
3. **Roboflow kalan 4 proje** aynı yöntemle doğrulanır; TMJ/lamina-dura/furcation sınıf semantiği için yazılı eşleme taslağı (sahip onayı olmadan kilitli havuza dokunulmaz).

*Bu dosya kanıt amaçlıdır; hiçbir eğitim koşusu, kernel, checkpoint veya kilitli havuz değişikliği içermez. Kimlik bilgisi yazdırılmadı/persist edilmedi.*
