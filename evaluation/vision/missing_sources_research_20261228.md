# Eksik Kaynak Araştırması — 80 Bulgunun DATA_INSUFFICIENT Grupları (2026-12-28)

**Sipariş sahibi:** repo owner ("kaggle kısmındaki 80 bulgu için eksik olan kaynakları bulup indir").
**Kapsam:** #287 / PR #286 eksik-veri öncelik listesi (`missing_data_and_blockers.md`).
**Yöntem:** canlı web/API araştırması (PubMed, Zenodo, figshare, Mendeley, Kaggle, HuggingFace, GitHub,
arı Derlemeleri: Uribe 2024 J Dent Res + ITU `dental_datasets_itu` listesi), canlı erişim/lisans
doğrulaması, iki veri setinin gerçekten indirilip içerik envanterinin çıkarılması. Probe kanıtı:
`data_source_access_report_v2.json` (bu klasör).

## 1. Özet

- **43 → 62 kaynak** (19 yeni, `training/source_catalog.py` güncellendi; CI allowlist'i 8 otomatik
  kaynakta sabit — yeni kaynakların hiçbiri automatic_* taşıyıcısı almadı, otomatikleştirme ayrı karar).
- **2 veri seti indirilip içerik düzeyinde doğrulandı** (hash + sınıf envanteri).
- Lisans matrisi yeniden üretildi: 62 kaynak; otomatik 8'in 6'sı commercial_ok, 2'si research_only
  (ayrı test korunarak). Yeni kaynaklardan **7'si commercial_ok** şeridinde.
- Dürüst sonuç: bazı hedef gruplar için **hâlâ genel erişimli kaynak yok** (bkz. §4) — bunlar için
  kapılı başvuru yolları listelendi.

## 2. Yeni kaynakların eksik hedef gruplara eşlemesi

| Eksik hedef grubu | Yeni kaynak(lar) | Durum |
|---|---|---|
| INTRAORAL GINGIVAL_INFLAMMATION / SEVERE_GINGIVITIS (piksel GT) | **gingivitisseg_961** (961 görüntü, piksel düzeyi, CC BY 4.0, açık) | İlk gerçek piksel-düzeyi GT; commercial_ok |
| INTRAORAL DENTAL_PLAQUE | **airc_labden_plaque** (çok modlu, ortodontik hastalarda plak) + **biofilm_prostheses** (protez biyofilm, CC BY 4.0) | İlk aday kaynaklar; ilkinin lisans sayfadan okunmalı |
| INTRAORAL DENTAL_FILLING / CROWN_RESTORATION / IMPLANT (pano) | **pano1667_figshare** (1.667 pano, 21.187 kutu, CC BY 4.0) — İNDİRİLDİ + doğrulandı | commercial_ok; sınıf envanteri raporda |
| PANO CARIES (pediatrik) + süt dişi yardımı | **md_opg_peds** (mixed dentition, JSON annotasyon, CC BY 4.0) — İNDİRİLDİ + doğrulandı | commercial_ok; pediatrik kohort ayrı tutulmalı |
| PANO IMPACTED_THIRD_MOLAR (uzman anotasyonu) | **exan_mtm** (CC BY-NC) + pano1667 (770 impacted-wisdom kutusu) | research lane + commercial lane karışımı |
| PANO TOOTH_FRACTURE / RESIDUAL_ROOT (BDC/BDR sinyali) | **dentalopg_sixclass_232** (6 sınıf, kırık + BDC/BDR; CC BY-NC 4.0) | research_only; BDC/BDR yalnız sinyal |
| PERIAPICAL APICAL_PERIODONTITIS_PAI (piksel) | **periapical_929_jordan** (929 görüntü, piksel düzeyi; CC BY-NC 4.0) | research_only; PAI-5 derece GT değil |
| JAW lezyonları (radyolüsent/opak/mikst) | **dolchid_cbct** (CBCT + histopatoloji, CC BY, 42.6 GB) + **tufts_tdd_pan** (1.000 pano, 5 seviyeli uzman bulgu) | DOLCHID ağır; Tufts form-kapılı |
| PANO DEEP_CARIES (pulp exposure sinyali) | **pulp_exposure_dataset** (CC BY-NC) | research_only |
| Yapısal: FDI/segmentasyon | **opg_seg_numbering** (531 MB, CC BY 4.0) + **akudental_333** (NC) | commercial + research |
| PERIAPICAL_RADIOPACITY (condensing osteitis) yakınsama | **tufts_tdd_pan** "radiodensity" düzeyi | kapılı; nötr kaynak yok |
| Çok merkezli geniş pano havuzu | **multicenter_pan_6580** (6.580 pano; impacted 2.555 / periodontitis 2.735 / caries 1.246) | Baidu-barındırmalı, NC talebi → research |
| Klinik motor değerlendirme (Ekip 20/30 için not) | **emr_pano_clinical** (EMR + pano eşleri), **mmoral_opg_bench** (20.563 pano + 1.3M yönerge örneği) | vizyon GT değil; klinik değerlendirme materyali |

## 3. İndirilip doğrulanan veri setleri (bu oturum)

| Set | Boyut | SHA-256 | Doğrulanan içerik |
|---|---|---|---|
| pano1667_figshare (Dental Dataset.zip) | 106.4 MB | `c62325d93da2e9f2f841b482940c88e3ea2c591ce3ddac33de0eddbe3c68f642` | 1.667 JPG; YOLO 5 sınıf; filling 7.796 / covering(=kron) 7.554 / root canal 3.850 / implant 1.217 / impacted wisdom 770 = **21.187 kutu**; train/valid/test |
| md_opg_peds (MD_OPG.rar) | 252.9 MB | `e793edead90a62fe2b54d6d01a5612a586d23aef91233ae3de7d7ca7fbe81d07` | MD_OPG/OPG_Annotation/P_XXX_Ann_.json (görüntü başına JSON anotasyon) |

Ağır modeller/ağır veriler kurala göre Git'te tutulmaz: dosyalar çalışma ortamında
(`/home/z/my-project/work/data/`), hash + envanter repoya işlendi; Kaggle eğitim
çalışma alanına taşınması eğitim hazırlık adımında yapılacaktır.

## 4. Dürüst boşluk listesi (genel erişimli kaynak YOK bulunamadı)

Bu hedefler için arama tükendi ve mevcut en iyi yol kapılı başvurudur; uydurma veri üretilmez:

1. **TMJ (CONDYLAR_FLATTENING / CONDYLAR_EROSION / CONDYLAR_ASYMMETRY)** — 3.875 kondilli
   2025 çalışması private; Pandent (HF, manuel onay) ve Tufts TDD formu kalıyor.
2. **ROOT_DILACERATION** — 2023 Applied Sciences çalışması private; DATA_INSUFFICIENT kalır.
3. **Pano endo-kalitesi (UNDERFILLED/OVERFILLED_ROOT_CANAL, BROKEN_ENDO_INSTRUMENT)** —
   RCT-PEARL (Zenodo, restricted "Request access") tek derin kaynak; başvuru owner eylemi.
4. **PERIAPICAL_RADIOPACITY / CONDENSING_OSTEITIS_PATTERN** — nötr kaynak yok; Tufts TDD
   "radiodensity" katmanı en yakın kapsül.
5. **WIDENED_PDL / LOSS_OF_LAMINA_DURA** — hiçbir genel kaynak bulunamadı.
6. **PERI_IMPLANT_BONE_LOSS** — public set yok (2021-2026 çalışmaları private).
7. **PAI 5-derece GT** — public dereceli set yok; PRAD-10K başvurusu anahtar
   (github.com/nkicsl/PRAD).

## 5. Kapılı kaynaklar için başvuru yolları (owner eylemleri)

| Kaynak | Nerede | Neyi açar |
|---|---|---|
| PRAD-10K | github.com/nkicsl/PRAD (başvuru) | 10.000 periapical, 9 uzman etiketi; PAI hattı |
| RCT-PEARL | zenodo.org/records/20284981 "Request access" | kanal dolgu kalitesi (under/over/separated/missed) |
| BoneLoss-PAN769 | zenodo.org/records/21114193 "Request access" | CEJ/kret geometri GT (horizontal/vertical) |
| MouthCare/intraoral-sample | HF gated (otomatik onay formu) | 18.000 intraoral, 122.877 poligon |
| Pandent | HF Desperado1103/Pandent (manuel) | TMJ/furkasyon/endo post/sinüs |
| Tufts TDD | tdd.ece.tufts.edu form | 1.000 pano, 5 seviyeli uzman bulgu |

## 6. CI/iplik etkisi

- `tests/test_training_sources.py` → **19 passed** (allowlist 8 otomatik kaynakta sabit; lisans
  bölümmesi testi korunarak yeni kaynaklar non-automatic şeritte eklendi).
- `scripts/license_matrix.py` yeniden koşuldu → `license_matrix.json` 62 kaynak; otomatik 8
  (6 commercial_ok / 2 research_only); yeni 19 kaynağın şerit kararı OBSERVED tablosuna işlendi.

## 7. Kaggle koşusu durumu (bu oturumun canlı kontrolü)

`dentalai-80x80-v4-3-continue` v2 (19 veri seti bağlı) kimlik doğrulamalı API ile kontrol
edildi: **status = queued** (2026-12-28). RUNNING/QUEUED ≠ COMPLETED; output gelmeden metrik
yazılmaz; UNKNOWN_NO_TRAIN_MANIFEST açık kalır (yalnız gerçek train manifesti +
`scripts/manifest_leakage_audit.py` verdict LEAKAGE_FREE_MANIFEST_COMPLETE ile kapanır).
