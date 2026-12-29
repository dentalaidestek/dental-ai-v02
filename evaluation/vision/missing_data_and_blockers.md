# Missing Data and Blockers — Vision Team (Team 10)

**Branch:** `ai-motor/10-kaggle-vision-20261227` · **Date:** 2026-12-27
Statuses follow the project rule: `DATA_INSUFFICIENT` is written explicitly, never silently
omitted. "L0" = blocks production candidate promotion; "L1" = blocks specific targets;
"L2" = operational/coordination blocker.

---

## 1. DATA_INSUFFICIENT targets (locked test pool)

Historical 80x80 V4 artifact (570 locked cases / 564 unique hashes, run 2026-09-23):
**62 of 80 targets were TEST_DATA_INSUFFICIENT.** The 17 targets with real 30-case results
are in `baseline_vs_current_report.md`; 1 ACCEPT (TOOTH_DISCOLORATION, intraoral).

Top missing-data needs (15 positive + 15 negative per target, patient-disjoint, license-clean):

| Target group | Specific missing needs |
|---|---|
| Panoramic endo-quality | UNDERFILLED_ROOT_CANAL, OVERFILLED_ROOT_CANAL, BROKEN_ENDO_INSTRUMENT — no public panoramic GT confirmed; RCT-PEARL (Zenodo, restricted) is the only deep source and requires manual approval |
| Panoramic pathology subtypes | PERIAPICAL_RADIOPACITY, WIDENED_PDL, LOSS_OF_LAMINA_DURA, CONDENSING_OSTEITIS_PATTERN, EXTERNAL/INTERNAL_ROOT_RESORPTION, ROOT_DILACERATION, ROOT_FRACTURE, JAW_RADIOLUCENT/RADIOPAQUE/MIXED_DENSITY_LESION — each needs a dedicated annotated source; generic helpers are not substitutes |
| Panoramic periodontal | HORIZONTAL/VERTICAL_BONE_LOSS and FURCATION_BONE_LOSS need geometry-grade GT (CEJ/crest); Zenodo restricted records (boneloss_pan769) and gated PRAD/Pandent require approval |
| TMJ | CONDYLAR_FLATTENING, CONDYLAR_EROSION — no public panoramic checkpoint or clean GT confirmed (Roboflow TMJ project unverifiable from sandbox: bot-gated 403) |
| Bitewing | 9 targets (CARIES has 2 public sources; others insufficient) — bitewing_caries_748's DOI did NOT resolve via the handle API (404): primary repository must be re-located manually |
| Periapical (PAI) | PRAD (5,000 images) is gated-by-application; only 2 accessible small sources cover it partially |

## 2. License / commercial-use blockers (L0 — must not become production dependencies)

Verified live 2026-12-27:

| Asset / source | License observed | Production rule |
|---|---|---|
| optional motors: liodon3, tvem11, tvem_bone_loss, tvem_canal_sinus, tvem_periapical3 | CC BY-NC 4.0 | research/control only (`production_license_blockers()` REPORTS these blockers; execution exclusion must be enforced by the caller — it is not a runtime gate) |
| `dental_xray_seg64_80x80` (killa92/dental-x-ray-images-dataset) | CC BY-NC-SA 4.0 | research/test-track only |
| `tl_pano` (Zenodo 18715533) | CC BY-NC-SA 2.0 | research/test-track only |
| `oral_conditions_10735` (PMC13366888) | CC BY-NC-ND 4.0 | research/test-track only |
| `bitewing_caries_100_multiannotator` (Mendeley 4fbdxs7s7w) | CC BY-NC 3.0 | research/test-track only |
| `oral_diseases_attached` (salmansajid05/oral-diseases) | Unknown | written permission required before any commercial role |
| `mouth_oral_diseases_80x80` (javedrashid/mouth-and-oral-diseases-mod) | Unknown | written permission required |
| `prad_periapical` (github.com/nkicsl/PRAD) | **NO LICENSE FILE on the repo** | written permission required; treat as all-rights-reserved |
| `intraoral_lesion_200` (PMC9696071) | **not observed at artifact** (publication-only; earlier "CC BY" note retracted 2026-12-28) | production-track use BLOCKED until a downloadable artifact + its own license are verified |
| `memosa_oral_mucosa_30039` | mixed CC BY / CC BY-NC per cohort | must split cohorts by license before any commercial use |
| optional motors yolo31 / insmile12 / panoreader_* | unverified (no license tag found) | license must be confirmed before any production role |
| `bitewing_caries_748` (10.1038/s41597-025-05243-3) | DOI not resolvable (404 via handle API) | verify primary repo + license manually |

Commercial-clean verified sources (usable for production-track data):
kaggle31 (Apache 2.0), zenodo14 (CC BY 4.0), children_pano_80x80 (CC0),
periapical_extra_80x80 (Apache 2.0), oral_cancer_photo_80x80 (Apache 2.0),
oral_lesion_malignancy_80x80 (Apache 2.0), oral_infection_attached (CC0),
dentalopg1550 (CC BY 4.0), periapical_lesions_450 /
intraoral_caries_6313_open / denpar_periapical / intraoral_crack_2026 / mio_periodontal /
rct_pearl (CC BY 4.0 metadata; rct_pearl + intraoral_caries_6313 + boneloss_pan769 files
RESTRICTED → approval required before use).

## 3. Access blockers (live-probed 2026-12-27)

- **Roboflow universe projects (7):** HTTP 403 bot-gate from the build sandbox — cannot be
  verified unattended; a browser session must confirm export rights, exact labels and
  versions before any locked-pool use.
- **Hugging Face gated datasets:** MouthCare/intraoral-sample (auto-approval gate) and
  Desperado1103/Pandent (manual gate) — API rate-limited (429) at probe time; both require
  the approval flow in any case, so they remain non-automatic.
- **Restricted Zenodo records (3):** intraoral_caries_6313, rct_pearl, boneloss_pan769 —
  metadata public (CC BY 4.0) but file downloads restricted; approval needed.
- **Kaggle kernel outputs:** API returns 404 — no retained run outputs; the only retained
  state is the embedded artifact (decoded, hash recorded).

## 4. Process/coordination blockers

1. **No authoritative ClinicalEvidenceBundle schema in the repo** (search: 0 results) and no
   `ai-motor/00-*` branch / coordination issue existed at start of work. Vision contract
   shipped as PROPOSAL v1 (`vision_integration_contract_v1.md`); Team 00 must confirm.
2. **Training-leakage audit gap — PARTIALLY CLOSED (2026-12-28):** the 564 locked holdout
   hashes are now FILED in the repo (`locked_holdout_hashes_564.txt` + provenance, extracted
   from the RUNNING V4.3 kernel's embedded artifact) and the machine audit is ready
   (`scripts/manifest_leakage_audit.py`; verdict must be `LEAKAGE_FREE_MANIFEST_COMPLETE`).
   What is still open: the vision48 training line has never produced a train-hash manifest —
   `UNKNOWN_NO_TRAIN_MANIFEST` closes ONLY when a real training pool/manifest is hashed
   end-to-end and audited against the filed 564-hash set. Until then no new-vs-old model
   comparison may be published.
3. **Training resumability gap:** `vision48_specialists.py` defaults its workspace to a
   Colab Drive path that is unreachable from Kaggle; before the next GPU session the
   workspace must be pinned to a persistent Kaggle Dataset (or the Drive must be attached).
4. **Label-semantics risks to keep explicit:** never merge class synonyms without a written
   mapping; "periapical infection" maps to PERIAPICAL_RADIOLUCENCY (V4.2 rule) but
   "Wisdom Tooth" must never become IMPACTED_TOOTH; TMJ "FLATTENED" is not
   CONDYLAR_FLATTENING until anatomy semantics are verified.
5. **GPU quota:** Kaggle T4 quota is the only existing free compute; long-run continuation
   must be scheduled so it does not collide with the other teams' needs.

## 5. Immediately actionable next steps (priority order)

1. Team 00 publishes the authoritative bundle schema → adapt adapter (single file + tests).
2. **V4.3 v2 COMPLETED 2026-12-27T22:29:44Z (complete probe 22:30:55Z, authenticated API) —
   baseline REPRODUCTION VERIFIED:** identical to the V4.2 historical artifact (80 targets,
   17 strict-ready, decisions 1 ACCEPT / 1 HISTORICAL / 62 TEST_DATA_INSUFFICIENT / 16 TRAIN,
   locked pool 570/564, 17/17 per-target metrics equal — `kaggle_v43_v2_baseline_reproduction.md`,
   artifacts SHA-256 in `kaggle_v43_v2_artifacts_sha256.json`). Sources 19/20 OK (only
   `alpha_dent` failed: Kaggle competition-rules acceptance needed — owner UI action, still open).
   GITHUB_MODEL_TOKEN account secret still missing (repo-clone motor tests in-kernel degraded) —
   owner action, unchanged.
3. **Specialist training COMPLETE and leakage-audited** (`cihanakak47/dentalai-vision48-specialists-v1`
   v2, complete ~2026-12-28T01:40Z, 165 min): vision48_core31_best.pt (mAP50 0.509 /
   mAP50-95 0.252; SHA-256 `32d56db6…`) and vision48_zenodo14_best.pt (mAP50 0.376 /
   mAP50-95 0.161; SHA `5e1cf003…`); **347 locked-pool images excluded pre-training**; both
   per-track train manifests passed the repo audit with **LEAKAGE_FREE_MANIFEST_COMPLETE
   (overlap=0)** → **UNKNOWN_NO_TRAIN_MANIFEST is CLOSED for the training line.**
   Evidence in-repo: `kaggle_specialists_v2_*` (manifests, exclusions, audits, artifact
   hashes, results doc). HONEST per-class gaps remain: 7 of 10 Track-A classes and 2 of 6
   Track-B classes are DATA_INSUFFICIENT (1–36 images) — no per-class claim for those.
   NEXT: run the SAME 564-hash locked pool through the two new best.pt files and produce the
   old-vs-new comparison (`compare_reports`); then source new data for the insufficient classes.
4. Secure approvals for the 3 restricted/gated high-value sources (PRAD, RCT-PEARL,
   boneloss_pan769, MouthCare) — they unblock 3 of the biggest DATA_INSUFFICIENT groups.


---

## 6. V4.3 v2 run COMPLETED — output validated (2026-12-28, 2026-12-27T22:57:06Z)

**Kernel:** `cihanakak47/dentalai-80x80-v4-3-continue` version 2 · status `complete` (API-verified
2026-12-27T22:50:52Z; output fetched 22:37Z, 17 files, all SHA-256 recorded in
`kaggle_v43_v2_artifacts_sha256.json`; artifact zip `a70a9563fc390497…`).

**Result (data-control / motor-verification only — NO training, NO new model metric):**

- Guard passed: `SELF_CHECK: canonical=80, önceki locked>=525, duplicate=0 — OK`.
  Locked pool: 570 cases / 564 unique hashes; 179,291 unique classified cases; 43,170 images hashed.
- 80-target decision table: **final_decision identical to the V4.2 artifact** (0 diffs):
  ACCEPT 1 · TRAIN 16 · TEST_DATA_INSUFFICIENT 62 · HISTORICAL_TESTED_ARTIFACT_REQUIRED 1.
  All 17 tested targets' TP/FN/TN/FP byte-identical. Single change: PANORAMIC
  SUPERNUMERARY_TOOTH `previous_evidence` NONE→TRAIN. Table: `kaggle_v43_v2_output_final_80_status.json`.
- Motor phase completed (17 result records) with the predicted degradation: in-kernel repo clone
  unavailable (`GITHUB_MODEL_TOKEN` account secret still missing) — recorded, non-fatal.

**New finding — pool identity drift 6/564 (1.06%), recorded NOT hidden
(`kaggle_v43_v2_pool_identity_audit.json`):**

- The v2 rebuilt pool substitutes 6 DENTEX PANORAMIC DEEP_CARIES positives (dataset variant:
  `quadrant`/`quadrant-enumeration-disease` files instead of the V4.2
  `quadrant_enumeration`/`unlabelled` files). 558/564 hashes identical; case count preserved (570/564).
- Leakage direction is NONE: the 6 filed-lock hashes appear nowhere in the v2 output, and the run
  produced **no train material at all** (`after_training=false`; kernel audit
  `UNKNOWN_NO_TRAIN_MANIFEST`, manifest_files=[], overlap=0).
- Ordered audit `scripts/manifest_leakage_audit.py` vs the filed 564 hashes: **no train material in
  output → NOT_APPLICABLE**; `UNKNOWN_NO_TRAIN_MANIFEST` **stays open** by rule (it closes only when a
  real training manifest audits `LEAKAGE_FREE_MANIFEST_COMPLETE`). The supplementary pool-identity run
  of the tool on the normalized pool manifest reads `LEAKAGE_DETECTED/overlap=558` raw — that is the
  locked evaluation pool sharing hashes with the filed lock BY DESIGN, not train leakage
  (full interpretation in `kaggle_v43_v2_leakage_audit.json`).
- The filed `locked_holdout_hashes_564.txt` was intentionally NOT rewritten; re-locking after dataset
  version pinning is an owner decision.

**Blockers still open after this run:** `GITHUB_MODEL_TOKEN` secret (in-kernel repo clone),
alpha-dent rules acceptance (optional), dentex dataset version pinning + re-lock decision,
and the previously listed data gaps (62 TEST_DATA_INSUFFICIENT targets unchanged).


---

## 7. Locked-pool eski-yeni karşılaştırma kerneli fırlatıldı (2026-12-28, 2026-12-28T07:36:32Z)

**Kernel:** `cihanakak47/dentalai-vision48-specialists-eval-v1` v1 (notebook) · ilk probe
`queued @ 07:36:13Z`. Amaç: eğitilen iki specialist checkpoint'ini **aynı 564-hash kilitli
havuzda** koşup tarihsel baz çizgisiyle karşılaştırmak (bu, yeni model metriği yayınlamanın ön
koşuludur). Kapsanan kilitli hedefler (baz çizgisinde recall 0/15): PANORAMIC RESIDUAL_ROOT
(A+B), ORTHODONTIC_APPLIANCE (A+B), ENDO_POST (A), TOOTH_FRACTURE (A).

Fail-closed garantiler: checkpoint ve train manifest SHA-256 doğrulaması (uyuşmazlıkta koşu
durdurulur), kilitli havuz ∩ train manifest kesişimi 0 olmalı, model sınıf kümeleri doğrulanır.
QUEUED ≠ COMPLETED — çıktı çekilip denetlenene kadar hiçbir karşılaştırma metriği
yayımlanmayacak. Devam izleme: saatlik cron `DentalAI V4.3 Kaggle run monitor (Team 10)`.
**SONUÇ — KERNEL ERROR, guard başarısız (2026-12-28T16:31Z probe; çıktı 16:34Z'de çekildi).**
Kernel kendi fail-closed self-check'inde durdu: `In[8]` hücresinde
`AssertionError: Önceki 525 kilitli vaka korunamadı` — yeniden kurulan kilitli havuz
**435 case / 426 benzersiz hash** (beklenen: V4.3 v2 ile aynı 564-hash havuz). Sızıntı
denetimi ve checkpoint SHA-256 eşleşmeleri artifact düzeyinde GEÇTİ (train-overlap=0,
manifest doğrulandı; 32d56db6… ve 5e1cf003… birebir), ancak **herhangi-bir-guard-fail**
kuralı gereği **hiçbir karşılaştırma metriği yayımlanmadı**; comparison JSON'ında
track_A/track_B hücreleri null (eski-yeni sayı üretilmedi). Yan gözlemler: 19 havuz
dataset'i sorunsuz bağlandı; `competition:alpha-dent` kurallar kabul edilmediği için
eklenemedi (manuel yüksek-değer grubu, kısalığın kanıtlanmış nedeni DEĞİL); kernel içi
repo erişimi `GITHUB_MODEL_TOKEN okunamadı: ConnectionError` dedi (pool-rebuild farkı için
aday hipotez, kanıtlanmadı). Yeniden koşu öncesi şart: pool-rebuild hücrelerinin V4.3 v2
kopyasıyla birebir diff'i ve havuz kısalığının kaynağının bulunması. Kanıt dosyaları
SHA-256 ile `kaggle_v43_launch.json` (şema 12) içine işlendi.

**GÜNCELLEME — KÖK NEDEN BULUNDU + v2 Fırlatıldı (2026-12-28T19:00Z).** Pool-rebuild kodu
V4.3 v2 ile bayt bayt aynıydı; fark dataset MOUNT düzenindeydi (`/kaggle/input/<slug>/` →
`/kaggle/input/datasets/<owner>/<slug>/`). Yeni düzende kaggle31'in YOLO+COCO kayıtları aynı
görüntülere çözümlendi; merge `names` haritasını yalnız kutusu olan sınıflara daraltınca
kaggle31'in 12 PANORAMIC hedefteki negatif katkısı sıfırlandı (v2: 27.864 kayıt → eval: 13.932;
"Unique Case" 179.291 → 52.711; NEG 12.857→0 vb.) → havuz 435 → guard durdurdu (fail-closed
çalıştı). Düzeltme: **kernel sürüm 2** fırlatıldı — merge bildirilen sınıf BİRLİĞİNİ koruyor +
4 kapsanan hedefin havuzu V4.3 v2 manifestinden sabitlendi (15+15 birebir değilse yine
fail-closed). Yerel birim testi geçti; çekirdek vision paketi 26/26 yeşil. Kanıt:
`kaggle_specialists_eval_v1_pool_rebuild_diagnosis.md`. Sürüm 2 kuyrukta (19:01:06Z); sonuç
guard'lar doğrulanmadan metrik yayımlanmayacak. Ayrıca not: DENTEX yine kaymış (v2'deki 15
DEEP_CARIES pozitifi birebir değişmiş) — kapsanan 4 hedefi etkilemiyor, bilgi amaçlı raporlanacak.

