from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class TrainingSource:
    key: str
    access: str
    locator: str
    modality: str
    target_signals: tuple[str, ...]
    note: str
    # License lane observed at the primary artifact (live API/HTTP check, 2026-12-27).
    # "commercial_ok"  : permissive license observed (CC0/Apache-2.0/CC-BY-4.0) — may enter
    #                    the commercial candidate training pool.
    # "research_only"  : NC/share-alike or otherwise non-commercial terms observed —
    #                    research/test track only, must never silently back a commercial
    #                    production motor.
    # "unknown"        : license not confirmable at the artifact — research/test track only
    #                    until a written license or permission exists.
    license_lane: str = "unknown"


_LICENSE_LANES = ("commercial_ok", "research_only", "unknown")


SOURCES = {
    "kaggle31": TrainingSource(
        key="kaggle31",
        access="automatic_kagglehub",
        locator="lokisilvres/dental-disease-panoramic-detection-dataset",
        modality="PANORAMIC",
        target_signals=(
            "RESIDUAL_ROOT", "TOOTH_FRACTURE", "ROOT_RESORPTION_GENERIC",
            "ENDO_POST", "ORTHODONTIC_APPLIANCE", "PRIMARY_TOOTH_HELPER",
            "MANDIBULAR_CANAL_HELPER", "BONE_LOSS_GENERIC", "CYST_HELPER",
            "BONE_DEFECT_HELPER",
        ),
        note="31-class public panoramic source. Existing pinned nine findings are excluded from retraining.",
        license_lane="commercial_ok",  # Apache 2.0 (live check 2026-12-27)
    ),
    "zenodo14": TrainingSource(
        key="zenodo14",
        access="automatic_http",
        locator="https://zenodo.org/records/15487430/files/panoramic_radiography_yolo_dataset_14_classes.zip?download=1",
        modality="PANORAMIC",
        target_signals=(
            "BONE_LOSS_GENERIC", "RESIDUAL_ROOT", "FURCATION_BONE_LOSS",
            "APICAL_SURGERY", "ROOT_RESORPTION_GENERIC", "ORTHODONTIC_APPLIANCE",
        ),
        note="Open 14-class panoramic source used as a specialist track.",
        license_lane="commercial_ok",  # CC BY 4.0 (live check 2026-12-27)
    ),
    "roboflow_rvg18": TrainingSource(
        key="roboflow_rvg18",
        access="public_dataset_export_required",
        locator="https://universe.roboflow.com/x-f3gb6/rvg-v1",
        modality="DENTAL_XRAY",
        target_signals=(
            "UNERUPTED_TOOTH", "CALCULUS", "TOOTH_FRACTURE", "FURCATION_BONE_LOSS",
            "RESIDUAL_ROOT", "BONE_LOSS_GENERIC", "CYST_HELPER", "SINUS_HELPER",
        ),
        note=(
            "1.1k-image, 18-class instance-segmentation dataset. No public best.pt confirmed. "
            "TUR-4 live re-check 2026-12-29: project page reachable; 1.1k images, 18 classes "
            "(Abscess, Attrition, Bone loss, Calculus, Caries, Crown, Cyst, Filling, Fracture "
            "line, Furcation, Impacted, Implant, Nerve, Root canal treated, Root piece, Sinus, "
            "Unerupted), instance segmentation, CC BY 4.0, public — CONFIRMED LIVE."
        ),
        license_lane="commercial_ok",  # CC BY 4.0 (live check 2026-12-29, TUR-4)
    ),
    "roboflow_caries87": TrainingSource(
        key="roboflow_caries87",
        access="public_dataset_export_required",
        locator="https://universe.roboflow.com/dental-xray-analysis/caries-tsrca-jmwwl",
        modality="DENTAL_XRAY",
        target_signals=(
            "UNERUPTED_TOOTH", "CALCULUS", "TOOTH_FRACTURE", "FURCATION_BONE_LOSS",
            "UNDERFILLED_ROOT_CANAL", "OVERFILLED_ROOT_CANAL", "VERTICAL_BONE_LOSS",
            "PRIMARY_TOOTH_HELPER", "ENDO_POST", "CONDYLE_HELPER", "SINUS_HELPER",
        ),
        note=(
            "3k-image, 87-label instance-segmentation source; exact labels include SHORTENED "
            "RCT, ROOT CANAL BEYOND APEX, Unerupted, Calculus and VERTICAL BONE LOSS. "
            "TUR-4 live re-check 2026-12-29: project page reachable; 3,000 images, 87 classes, "
            "instance segmentation, CC BY 4.0, public — CONFIRMED LIVE."
        ),
        license_lane="commercial_ok",  # CC BY 4.0 (live check 2026-12-29, TUR-4)
    ),
    "roboflow_apex_resorption": TrainingSource(
        key="roboflow_apex_resorption",
        access="hosted_model_or_export_required",
        locator="https://universe.roboflow.com/tooth-g5ed6/apex-detection-resorption",
        modality="DENTAL_XRAY",
        target_signals=("UNERUPTED_TOOTH", "ROOT_RESORPTION_GENERIC"),
        note=(
            "Public 2026 project with explicit Unerupted Tooth and Resorbed Apex labels. "
            "Do not split generic/resorbed-apex evidence into EXTERNAL_ROOT_RESORPTION or "
            "INTERNAL_ROOT_RESORPTION. Local checkpoint SHA and panoramic-only suitability "
            "must be verified before runtime use. 2026-12-29: project page returns "
            "'Proje Bulunamadı' — likely removed; do not rely on this source until reconfirmed. "
            "TUR-3 COZUM 2026-12-29: signals re-homed to live mirror 'roboflow_panoramic31_mirror' "
            "(explicit Root resorption + impacted tooth classes, CC BY 4.0 at project page). "
            "TUR-4 COZUM 2026-12-29: two further live sources with EXPLICIT subtype labels added — "
            "'roboflow_resorption_pano60' + '..._pano60b' ('External resorption' AND 'Internal "
            "resorption' as distinct classes, plus Dilaceration, Root fracture, Yeterli/Yetersiz "
            "canal filling). Entry kept for audit history per test contract."
        ),
    ),
    "roboflow_lamina_pdl": TrainingSource(
        key="roboflow_lamina_pdl",
        access="hosted_model_or_export_required",
        locator="https://universe.roboflow.com/ld-1rvyz/lamina-dura-loss-5-mx-and-mn-2jxyv",
        modality="DENTAL_XRAY",
        target_signals=("LOSS_OF_LAMINA_DURA", "WIDENED_PDL", "FURCATION_BONE_LOSS"),
        note=(
            "Research candidate with lamina-dura/PDL/furcation-related labels. Exact raw-label "
            "semantics, image modality, export rights and a local checkpoint hash are required "
            "before any canonical mapping or PASS."
        ),
    ),
    "roboflow_furcation_detection": TrainingSource(
        key="roboflow_furcation_detection",
        access="hosted_model_or_export_required",
        locator="https://universe.roboflow.com/m-owrxi/furcation-detection",
        modality="DENTAL_XRAY",
        target_signals=("FURCATION_BONE_LOSS",),
        note=(
            "Public trained YOLO project (reported 3,204 images). Treat as a research candidate, "
            "not a local ready weight, until checkpoint export, SHA256, license, panoramic "
            "modality and positive/negative runtime behavior are verified."
        ),
    ),
    "roboflow_tmj_morphology": TrainingSource(
        key="roboflow_tmj_morphology",
        access="hosted_model_or_export_required",
        locator="https://universe.roboflow.com/tesis-lana/tmj-anotation-all-zl04j",
        modality="DENTAL_XRAY",
        target_signals=("TMJ_MORPHOLOGY_HELPER",),
        note=(
            "TMJ morphology research candidate. Class names such as FLATTENED must not be "
            "mapped directly to CONDYLAR_FLATTENING until anatomy/class-code semantics and "
            "panoramic applicability are independently verified. 2026-12-29 TUR-3 link probe: project unreachable. VERIFIED GAP: no open panoramic TMJ-morphology dataset exists today (Choi 2025 3,908 imgs private; Abd Elaziz 2024 3,000 imgs private; Kim 2020 private; scidb TMJ-OD3D 404). Nearest live candidates: zenodo_tmj_us_142 (restricted access) and the CONDYLE_HELPER class of live roboflow_caries87."
        ),
    ),
    "prad_periapical": TrainingSource(
        key="prad_periapical",
        access="gated_application",
        locator="https://github.com/nkicsl/PRAD",
        modality="PERIAPICAL",
        target_signals=("APICAL_PERIODONTITIS_PAI","ROOT_CANAL_TREATED","CROWN","FILLING","IMPLANT","ORTHODONTIC_APPLIANCE"),
        note="PRAD: 5,000 periapical radiographs; nine expert-verified segmentation labels. Access requires application/approval; never treat as automatic.",
    ),
    "mouthcare_intraoral_sample": TrainingSource(
        key="mouthcare_intraoral_sample",
        access="gated_huggingface_auto_approval",
        locator="MouthCare/intraoral-sample",
        modality="INTRAORAL_PHOTO",
        target_signals=("VISIBLE_CARIES","CALCULUS","GINGIVAL_INFLAMMATION","DENTAL_RESTORATION"),
        note="480-image/80-patient evaluation sample with dentist-authored polygon annotations for tooth, gum, tartar, cavity, gingivitis and restoration. Keep patient-level split.",
    ),
    "intraoral_caries_6313": TrainingSource(
        key="intraoral_caries_6313",
        access="restricted_zenodo",
        locator="https://zenodo.org/records/14769743",
        modality="INTRAORAL_PHOTO",
        target_signals=("VISIBLE_CARIES",),
        note="6,313 dentist-verified intraoral caries images with YOLO/COCO/VOC/LabelMe annotations. Record is public but files are restricted; do not assume unattended download.",
    ),
    "gingivitis_caption_1096": TrainingSource(
        key="gingivitis_caption_1096",
        access="public_research_dataset",
        locator="https://doi.org/10.1016/j.dib.2024.110960",
        modality="INTRAORAL_PHOTO",
        target_signals=("GINGIVAL_INFLAMMATION",),
        note="1,096 high-resolution intraoral images labeled by three periodontists with MGI scores; use only after exact downloadable artifact and license are verified.",
    ),
    "panoramic_apical_3926": TrainingSource(
        key="panoramic_apical_3926",
        access="public_mendeley",
        locator="https://data.mendeley.com/datasets/kx52tk2ddj",
        modality="PANORAMIC",
        target_signals=("PERIAPICAL_RADIOLUCENCY", "PAI_SEVERITY_HELPER"),
        note="3,926 original panoramic radiographs with XML lesion localization, selected from 16,519 radiographs and annotated by three experienced dentists. Use originals only; never mix augmented derivatives into locked holdout. LOCATOR FIX 2026-12-29: old DOI 10.17632/3p6rbrp8yb.2 dead ('Dataset Not Found' on Mendeley); same dataset confirmed LIVE at data.mendeley.com/datasets/kx52tk2ddj (3,926 radiographs, 8.31 GB, open access) and PMC11103410 (Do HV 2024). PAI AUDIT 2026-12-29: all 17,004 annotation XMLs downloaded via the Mendeley public API and SHA-256 verified 17,004/17,004; labels are exactly three ordinal PAI grades ('3': 18,547 boxes, '4': 7,597 boxes, '5': 3,075 boxes) — first PAI-severity-graded public GT observed at the artifact; CC BY 4.0 observed live at the dataset page (v3).",
        license_lane="commercial_ok",  # CC BY 4.0 (Mendeley page v3 live + 17,004/17,004 XML SHA-256 verified, 2026-12-29)
    ),
    "implant_system_300": TrainingSource(
        key="implant_system_300",
        access="public_mendeley_verified",
        locator="https://data.mendeley.com/datasets/2ghjcpwphd",
        modality="PERIAPICAL",
        target_signals=("IMPLANT",),
        note="Dental implant periapical set with PASCAL VOC boxes labeled by implant system brand: ITI 95, Astra 74, Bego 68, Bicon 62, MIS 56, Nobel 42 (397 boxes / 300 images / 6 classes) plus author split files (train/val/test/trainval). Downloaded 607/607 files via Mendeley public API, SHA-256 all matched; holdout intersection 0/564. NEW CAPABILITY (implant-system identification) — NOT bone-level geometry GT: does NOT close PERI_IMPLANT_BONE_LOSS; that target still requires CEJ/crest-style measurement evidence.",
        license_lane="commercial_ok",  # CC BY 4.0 (dataset page + 607/607 files SHA-256 verified 2026-12-29)
    ),
    "apico_715": TrainingSource(
        key="apico_715",
        access="public_mendeley_verified",
        locator="https://data.mendeley.com/datasets/9d8mcyp284",
        modality="PANORAMIC",
        target_signals=("PERIAPICAL_RADIOLUCENCY", "ENDO_POST"),
        note="Apicoectomy-need panoramic set: 715 panoramic JPGs with YOLO labels — class 0 = root-canal-treated teeth (2,056 boxes / 535 files; ENDO_POST training support), class 1 = teeth an endodontist judged to need apicoectomy (85 boxes / 68 files; endodontic-failure periapical-lesion evidence). Plus 1,729 single-tooth PNG crops and a per-image binary CSV; author-provided train/test split. Zip downloaded via Mendeley public API, SHA-256 matched (188,112,647 bytes); holdout intersection 0/2,444 images. Kaggle mirror iaaaevent/datav3 exists. The 68 patient-disjoint class-1 positives are a candidate for the 15+15 locked-test extension of PERIAPICAL_RADIOLUCENCY (owner re-lock decision).",
        license_lane="commercial_ok",  # CC BY 4.0 (dataset page + zip SHA-256 verified 2026-12-29)
    ),
    "oral_mamba_3365": TrainingSource(
        key="oral_mamba_3365",
        access="publication_verify_download",
        locator="https://doi.org/10.1186/s12903-024-05072-1",
        modality="INTRAORAL_PHOTO",
        target_signals=("VISIBLE_CARIES","CALCULUS","GINGIVAL_INFLAMMATION"),
        note="3,365 oral endoscopy images with lesion segmentation for caries, supragingival calculus and gingivitis; annotations reviewed by calibrated clinicians. Download artifact/license must be verified before automatic use. 2026-12-29 TUR-3: DOI unresolvable — signals re-homed to existing live 'oral_diseases_attached' (salmansajid05/oral-diseases, 15.4k files: Caries/Calculus/Gingivitis + YOLO-annotated subset; all three target signals covered).",
    ),
    "rct_pearl": TrainingSource(
        key="rct_pearl",
        access="restricted_zenodo",
        locator="https://zenodo.org/records/20284981",
        modality="PERIAPICAL",
        target_signals=("ROOT_CANAL_TREATED","UNDERFILLED_ROOT_CANAL","OVERFILLED_ROOT_CANAL","BROKEN_ENDO_INSTRUMENT"),
        note="RCT-PEARL: periapical RCT dataset with treated-tooth polygons, filling-instance polygons, apex keypoints, filling-quality labels, separated instruments and missed canals. Files restricted; never assume unattended access.",
    ),
    "mouthcare_full": TrainingSource(
        key="mouthcare_full",
        access="gated_huggingface_auto_approval",
        locator="MouthCare/intraoral-sample",
        modality="INTRAORAL_PHOTO",
        target_signals=("VISIBLE_CARIES","CALCULUS","GINGIVAL_INFLAMMATION","DENTAL_RESTORATION"),
        note="Evaluation sample: 480 images/80 patients, patient-disjoint split, 3,632 dentist-authored polygons. Full collection is 18,000 images/3,000 patient series and 122,877 polygons; do not mix patient series across holdout/train.",
    ),
    "mio_periodontal": TrainingSource(
        key="mio_periodontal",
        access="public_zenodo",
        locator="https://zenodo.org/records/22047269",
        modality="INTRAORAL_PHOTO",
        target_signals=("GINGIVAL_INFLAMMATION","PERIODONTITIS_IMAGE_LEVEL"),
        note="MIO 2026: 765 intraoral photographs independently classified by trained dental professionals as healthy gingiva, gingivitis or periodontitis. Image-level classification only; never use as lesion localization GT.",
    ),
    "roboflow_lesi_intraoral": TrainingSource(
        key="roboflow_lesi_intraoral",
        access="public_dataset_export_required",
        locator="https://universe.roboflow.com/oelya-s/lesi_intraoral_rgb",
        modality="INTRAORAL_PHOTO",
        target_signals=("VISIBLE_CARIES","CALCULUS","GINGIVAL_INFLAMMATION","ORAL_ULCER_CANDIDATE"),
        note=(
            "2026 Roboflow instance-segmentation dataset, CC BY 4.0. Classes include Calculus, "
            "Caries, Gingivitis and Ulcer. Verify export/version and class counts before "
            "locked-test use. TUR-4 live re-check 2026-12-29: page reachable; 3.2k images, "
            "4 classes (Calculus, Caries, Gingivitis, Ulcer), instance segmentation, CC BY 4.0, "
            "public — CONFIRMED LIVE."
        ),
        license_lane="commercial_ok",  # CC BY 4.0 (live check 2026-12-29, TUR-4)
    ),
    "brar_pan_periodontal": TrainingSource(
        key="brar_pan_periodontal",
        access="public_figshare",
        locator="https://doi.org/10.6084/m9.figshare.30155974.v3",
        modality="PANORAMIC",
        target_signals=("BONE_LOSS_GENERIC","MISSING_TOOTH","IMPLANT","RESIDUAL_ROOT"),
        note="Expert periodontal panoramic dataset with tooth-level missing teeth, implants, residual roots and adjudicated bone-resorption grading. Grading is not interchangeable with geometric horizontal/vertical subtype localization.",
    ),
    "boneloss_pan769": TrainingSource(
        key="boneloss_pan769",
        access="restricted_zenodo",
        locator="https://zenodo.org/records/21114193",
        modality="PANORAMIC",
        target_signals=("BONE_LOSS_GENERIC",),
        note="769 panoramic radiographs with expert-reviewed CEJ/alveolar-ridge/tooth-crown COCO-compatible annotations. Restricted; use only after access approval and never invent horizontal/vertical subtype labels.",
    ),
    "bitewing_caries_100_multiannotator": TrainingSource(
        key="bitewing_caries_100_multiannotator",
        access="public_mendeley",
        locator="https://data.mendeley.com/datasets/4fbdxs7s7w/1",
        modality="BITEWING",
        target_signals=("CARIES",),
        note="100 bitewings; COCO caries boxes from 8 independent dentist annotators (5 experienced, 3 less experienced). CC BY-NC 3.0. Suitable for caries baseline and annotator-variability analysis.",
    ),
    "periapical_lesions_450": TrainingSource(
        key="periapical_lesions_450",
        access="public_zenodo",
        locator="https://zenodo.org/records/13772918",
        modality="PERIAPICAL",
        target_signals=("APICAL_PERIODONTITIS_PAI",),
        note="450 anterior periapical radiographs classified lesion/no-lesion by five dental specialists. Image-level GT only; never score lesion localization from this source.",
    ),
    "intraoral_caries_6313_open": TrainingSource(
        key="intraoral_caries_6313_open",
        access="public_zenodo",
        locator="https://zenodo.org/records/14827784",
        modality="INTRAORAL_PHOTO",
        target_signals=("VISIBLE_CARIES",),
        note="Public downloadable 2025 release: 6,313 dentist-verified intraoral images with decay localization in YOLO/COCO/VOC/LabelMe. Prefer Benchmarking Dataset.zip for held-out evaluation and preserve patient/view grouping when metadata permits.",
    ),
    "intraoral_lesion_200": TrainingSource(
        key="intraoral_lesion_200",
        access="publication_only_no_verified_download",
        locator="https://pmc.ncbi.nlm.nih.gov/articles/PMC9696071/",
        modality="INTRAORAL_PHOTO",
        target_signals=("CALCULUS","GINGIVAL_INFLAMMATION","DENTAL_ABRASION"),
        note="Study reports 200 original intraoral-camera images with calculus, gingivitis/tartar and worn-surface lesions. Publication evidence only; do not auto-download or use as locked GT until a primary downloadable artifact and license are verified.",
    ),
    "bitewing_caries_124": TrainingSource(
        key="bitewing_caries_124",
        access="public_mendeley",
        locator="https://data.mendeley.com/datasets/f8kr8m5d2v/1",
        modality="BITEWING",
        target_signals=("CARIES",),
        note="124 anonymized bitewing radiographs with dentist caries annotations. Use only the original non-augmented images for locked testing and verify annotation exhaustiveness before deriving negatives.",
    ),
    "bitewing_caries_748": TrainingSource(
        key="bitewing_caries_748",
        access="public_research_dataset",
        locator="https://doi.org/10.1038/s41597-025-05243-3",
        modality="BITEWING",
        target_signals=("CARIES",),
        note="2025 bitewing caries dataset described in Scientific Data; use the primary linked repository only after confirming downloadable files, license, patient grouping and annotation format. 2026-12-29 TUR-3: DOI unresolvable — replaced by existing live 'bitewing_caries_100_multiannotator' (Mendeley 4fbdxs7s7w, 100 bitewings, COCO boxes by 8 dentists, CC BY-NC 3.0).",
    ),
    "periapical_endo_perio_534": TrainingSource(
        key="periapical_endo_perio_534",
        access="public_kaggle_research",
        locator="https://www.kaggle.com/dsv/2664831",
        modality="PERIAPICAL",
        target_signals=("APICAL_PERIODONTITIS_PAI","PERIODONTAL_LESION_HELPER"),
        note="534 periapical radiographs labelled by an experienced radiologist and dentist into five endodontic/periodontal lesion groups. Useful auxiliary positive material; not an exhaustive normal-negative source.",
    ),
    "memosa_oral_mucosa_30039": TrainingSource(
        key="memosa_oral_mucosa_30039",
        access="workbench_gated_mixed_cc",
        locator="https://workbench.memosa.my",
        modality="INTRAORAL_PHOTO",
        target_signals=("ORAL_MUCOSAL_LESION_CANDIDATE","WHITE_ORAL_LESION_CANDIDATE","RED_ORAL_LESION_CANDIDATE","ORAL_ULCER_CANDIDATE"),
        note="MeMoSA 2026: 30,039 clinically labelled oral mucosa images from five countries, including explicit no-lesion cases. Access through MeMoSA Workbench; source cohorts have CC BY 4.0 or CC BY-NC 4.0 terms.",
    ),
    "oral_conditions_10735": TrainingSource(
        key="oral_conditions_10735",
        access="public_research_dataset_verify_primary",
        locator="https://pmc.ncbi.nlm.nih.gov/articles/PMC13366888/",
        modality="INTRAORAL_PHOTO",
        target_signals=("CALCULUS","VISIBLE_CARIES","GINGIVAL_INFLAMMATION","ORAL_ULCER_CANDIDATE","TOOTH_DISCOLORATION","HYPODONTIA_CANDIDATE"),
        note="10,735-image six-condition oral dataset reported with a fixed 1,077-image test split. Use only after the primary downloadable artifact and duplicate/original-image provenance are verified.",
    ),
    "denpar_periapical": TrainingSource(
        key="denpar_periapical",
        access="public_zenodo",
        locator="https://zenodo.org/records/16645076",
        modality="PERIAPICAL",
        target_signals=("PERIODONTAL_BONE_LEVEL_HELPER","TOOTH_SEGMENTATION_HELPER"),
        note="DenPAR v3: public IOPA archive with 1,000 radiographs, CEJ/apex/bone-level keypoints, tooth boxes and segmentation. Useful for periapical structure/bone-loss tests; not APICAL_PERIODONTITIS GT.",
    ),
    "mopg7_pan": TrainingSource(
        key="mopg7_pan",
        access="public_mendeley",
        locator="https://data.mendeley.com/datasets/r43v452t29/4",
        modality="PANORAMIC",
        target_signals=("MISSING_TOOTH","CROWN","ROOT_CANAL_TREATED","CARIES","IMPACTED_THIRD_MOLAR","RESIDUAL_ROOT"),
        note="MOPG-7 v4: expert-reviewed panoramic YOLO/COCO labels plus healthy OPG cases. Use official split metadata and preserve test isolation.",
    ),
    "dentalopg1550": TrainingSource(
        key="dentalopg1550",
        access="public_mendeley",
        locator="https://data.mendeley.com/datasets/rtt726b26d/1",
        modality="PANORAMIC",
        target_signals=("BRIDGE","CROWN","CARIES","FILLING","MISSING_TOOTH","ROOT_CANAL_TREATED","UNERUPTED_TOOTH","PERIAPICAL_RADIOLUCENCY"),
        note="DentalOPG-1550: 1,550 panoramic images with multi-condition labels. Image-level labels only unless downloadable annotations prove localization.",
    ),
    "tl_pano": TrainingSource(
        key="tl_pano",
        access="public_zenodo",
        locator="https://zenodo.org/records/18715533",
        modality="PANORAMIC",
        target_signals=("TOOTH_SEGMENTATION_HELPER","FDI_HELPER","BONE_LOSS_GENERIC","DENTAL_RESTORATION"),
        note="TL-pano: tooth/FDI/alveolar-bone instance segmentation. Supporting structural GT; do not reinterpret composite class as a specific disease.",
    ),
    "intraoral_crack_2026": TrainingSource(
        key="intraoral_crack_2026",
        access="public_zenodo",
        locator="https://zenodo.org/records/21921437",
        modality="INTRAORAL_PHOTO",
        target_signals=("TOOTH_FRACTURE",),
        note="2026 public dental crack dataset with specialist bounding boxes and YOLO/VOC/COCO annotations.",
    ),
    "pandent": TrainingSource(
        key="pandent",
        access="gated_manual_approval",
        locator="Desperado1103/Pandent",
        modality="PANORAMIC",
        target_signals=(
            "UNERUPTED_TOOTH", "FURCATION_BONE_LOSS", "ENDO_POST", "VERTICAL_BONE_LOSS",
            "HORIZONTAL_BONE_LOSS", "MAXILLARY_SINUS_ABNORMALITY", "TMJ_ABNORMALITY",
        ),
        note="9,524 OPG-report pairs with tooth-level/region-level findings; gated access, so it is not a blocking source for the current automatic tracks. 2026-12-29: HF dataset page returns 404 to unauthenticated probes (previously 429); consistent with gated access or removal — verify from an authenticated browser session before any plan. 2026-12-29 TUR-3: gated bekliyor ama sinyal kaybi YOK — UNERUPTED_TOOTH/FURCATION_BONE_LOSS/ENDO_POST/BONE_LOSS kaggle31 + zenodo14 + roboflow_panoramic31_mirror ile, MAXILLARY_SINUS_ABNORMALITY ayni aynin 'maxillary sinus' sinifiyla kapsanmis.",
    ),

    # --- 80x80 continuation line: mounted Kaggle inputs (verified live 2026-12-27) ---
    "oral_diseases_attached": TrainingSource(
        key="oral_diseases_attached",
        access="attached_kaggle_input",
        locator="salmansajid05/oral-diseases",
        modality="INTRAORAL_PHOTO",
        target_signals=(
            "VISIBLE_CARIES", "CALCULUS", "GINGIVAL_INFLAMMATION", "ORAL_ULCER_CANDIDATE",
            "TOOTH_DISCOLORATION", "HYPODONTIA_CANDIDATE",
        ),
        note="Mounted Kaggle source, 246,595,393 bytes, license listed as Unknown (2026-12-27 API check). Condition-folder positives only; other folders are NOT treated as exhaustive negatives. Research/test-track only until a written commercial-use permission exists.",
    ),
    "oral_infection_attached": TrainingSource(
        key="oral_infection_attached",
        access="attached_kaggle_input",
        locator="sizlingdhairya1/oral-infection",
        modality="INTRAORAL_PHOTO",
        target_signals=(
            "VISIBLE_CARIES", "CALCULUS", "GINGIVAL_INFLAMMATION", "ORAL_ULCER_CANDIDATE",
            "TOOTH_DISCOLORATION", "HYPODONTIA_CANDIDATE",
        ),
        note="Mounted Kaggle source, 143,333,774 bytes, CC0 Public Domain (2026-12-27 API check). Folder semantics are consumed only when exact class labels are present; no cross-class negatives are invented.",
    ),
    # --- 2026-12-28 owner-authorized missing-source research (live-verified) ---
    # Research order: 80 bulgu içindeki DATA_INSUFFICIENT grupları için yeni kaynak arama
    # (missing_data_and_blockers.md öncelik listesi). Probe kanıtları:
    # evaluation/vision/data_source_access_report_v2.json
    "pano1667_figshare": TrainingSource(
        key="pano1667_figshare",
        access="public_figshare",
        locator="https://doi.org/10.6084/m9.figshare.32846093.v1",
        modality="PANORAMIC",
        target_signals=("FILLING", "CROWN", "ROOT_CANAL_TREATED", "IMPLANT", "IMPACTED_THIRD_MOLAR"),
        note=(
            "1,667 panoramic radiographs, YOLO export (Roboflow elif-5vzyt/2242002_279645 v12), "
            "21,187 boxes over 5 classes: filling 7,796 / covering(kron) 7,554 / root canal 3,850 / "
            "implant 1,217 / impacted wisdom tooth 770. Zip 106,446,530 B sha256 "
            "c62325d93da2e9f2f841b482940c88e3ea2c591ce3ddac33de0eddbe3c68f642 (downloaded+verified "
            "2026-12-28). 'covering' etiketi CROWN olarak eşlenir; 'impacted wisdom tooth' asla "
            "genel IMPACTED_TOOTH değil, IMPACTED_THIRD_MOLAR sinyalidir."
        ),
        license_lane="commercial_ok",  # CC BY 4.0 (data.yaml + figshare page, 2026-12-28)
    ),
    "md_opg_peds": TrainingSource(
        key="md_opg_peds",
        access="public_zenodo",
        locator="https://zenodo.org/records/17786082",
        modality="PANORAMIC",
        target_signals=("CARIES", "TOOTH_SEGMENTATION_HELPER", "PRIMARY_TOOTH_HELPER"),
        note=(
            "MD-OPG: mixed-dentition pediatric panoramic dataset with per-image JSON annotations "
            "(P_XXX_Ann_.json). Zenodo record open, MD_OPG.rar 252,876,370 B sha256 "
            "e793edead90a62fe2b54d6d01a5612a586d23aef91233ae3de7d7ca7fbe81d07 (downloaded+verified "
            "2026-12-28). Pediatrik kohort: yetişkin holdout istatistikleriyle karistirilmaz."
        ),
        license_lane="commercial_ok",  # CC BY 4.0 (Zenodo record, 2026-12-28)
    ),
    "gingivitisseg_961": TrainingSource(
        key="gingivitisseg_961",
        access="public_zenodo",
        locator="https://doi.org/10.5281/zenodo.21098897",
        modality="INTRAORAL_PHOTO",
        target_signals=("GINGIVAL_INFLAMMATION", "SEVERE_GINGIVITIS"),
        note=(
            "GingivitisSeg (arXiv 2611.15184): 961 intraoral images with PIXEL-LEVEL gingival "
            "inflammation annotations, predefined train 672 / val 144 / test 145 splits. "
            "gingivitis_dataset.zip 3.1 GB. GINGIVAL_INFLAMMATION ve SEVERE_GINGIVITIS hedefleri "
            "icin ilk gercek piksel-duzeyi GT."
        ),
        license_lane="commercial_ok",  # CC BY 4.0 (Zenodo API, 2026-12-28)
    ),
    "opg_seg_numbering": TrainingSource(
        key="opg_seg_numbering",
        access="public_zenodo",
        locator="https://zenodo.org/records/10538750",
        modality="PANORAMIC",
        target_signals=("TOOTH_SEGMENTATION_HELPER", "FDI_HELPER"),
        note=(
            "OPG teeth segmentation and numbering dataset (Niihhaa/Dataset). Structural helper for "
            "FDI numbering/segmentation; zip 531,917,454 B. Not disease GT."
        ),
        license_lane="commercial_ok",  # CC BY 4.0 (Zenodo API, 2026-12-28)
    ),
    "dentex_zenodo_2023": TrainingSource(
        key="dentex_zenodo_2023",
        access="public_zenodo",
        locator="https://zenodo.org/records/7812323",
        modality="PANORAMIC",
        target_signals=("CARIES", "DEEP_CARIES", "PERIAPICAL_RADIOLUCENCY", "IMPACTED_TOOTH", "FDI_HELPER"),
        note=(
            "DENTEX 2023 challenge (MICCAI): 693 quadrant-only + 634 quadrant-enumeration + 1,005 "
            "fully-labeled panoramic X-rays (diagnosis classes: caries, deep caries, periapical "
            "lesion, impacted) + 1,571 unlabeled; training_data.zip 10.9 GB. LICENSE CONFLICT: "
            "Zenodo record cc-by-4.0, HuggingFace mirror (ibrahimhamamci/DENTEX) CC BY-NC-SA 4.0 "
            "— celiski cozulene kadar arastirma seridi."
        ),
        license_lane="research_only",  # license conflict observed (Zenodo BY vs HF NC-SA) — conservative
    ),
    "dentalopg_sixclass_232": TrainingSource(
        key="dentalopg_sixclass_232",
        access="public_mendeley",
        locator="https://data.mendeley.com/datasets/c4hhrkxytw/4",
        modality="PANORAMIC",
        target_signals=("CARIES", "IMPACTED_TOOTH", "PERIAPICAL_RADIOLUCENCY", "TOOTH_FRACTURE", "RESIDUAL_ROOT"),
        note=(
            "232 OPG (604 augmented) six classes: healthy, caries, impacted, infection, fractured "
            "teeth, broken-down crown/root (BDC/BDR). BDC/BDR yalniz RESIDUAL_ROOT sinyalidir, "
            "kesin etiket degil. Use original non-augmented only in any locked pool. "
            "CONTENT-VERIFIED 2026-12-28 (dentalopg_232_content_verification.json): 2187/2187 "
            "dosya SHA-256 API ile birebir; orijinal tespit klasoru 231 etiketli goruntu — "
            "sinif eslemesi sayisal kanitla cozuldu: 0=caries(118 dosya), 1=infection(23), "
            "2=impacted(87), 3=FRACTURED(13 dosya/14 kutu), 4=BDC_BDR(51 dosya/98 kutu), "
            "5=healthy(222); 604 artirilmis etiket 558+23+23 ile teyit. LISANS CATISMASI: "
            "Mendeley kurumu CC BY 4.0 beyan ediyor, ITU listesi/Data Brief NC — katalog "
            "muhafazakar siritte kalir, cozum sahibin karari."
        ),
        license_lane="research_only",  # CC BY-NC 4.0 (ITU dataset list + Data Brief 110970)
    ),
    "periapical_929_jordan": TrainingSource(
        key="periapical_929_jordan",
        access="public_mendeley",
        locator="https://doi.org/10.1016/j.dib.2024.110539",
        modality="PERIAPICAL",
        target_signals=("APICAL_PERIODONTITIS_PAI", "TOOTH_SEGMENTATION_HELPER"),
        note=(
            "929 periapical radiographs with pixel-level segmentation annotations (Jordan). "
            "PAI-5 derece GT DEGIL; APICAL_PERIODONTITIS_PAI icin yardimci piksel materyali."
        ),
        license_lane="research_only",  # CC BY-NC 4.0 (ITU dataset list)
    ),
    "exan_mtm": TrainingSource(
        key="exan_mtm",
        access="public_mendeley",
        locator="https://data.mendeley.com/datasets/t8k59p35p6/1",
        modality="PANORAMIC",
        target_signals=("IMPACTED_THIRD_MOLAR", "MANDIBULAR_CANAL_PROXIMITY"),
        note=(
            "Expert-annotated mandibular third molar dataset; annotation-grade material for "
            "IMPACTED_THIRD_MOLAR and canal-proximity research."
        ),
        license_lane="research_only",  # CC BY-NC observed on Mendeley page
    ),
    "panoradent_1295": TrainingSource(
        key="panoradent_1295",
        access="public_mendeley",
        locator="https://data.mendeley.com/datasets/2w8ppb94s4",
        modality="PANORAMIC",
        target_signals=("MISSING_TOOTH", "CARIES", "BONE_LOSS_GENERIC"),
        note=(
            "PanoraDent: 1,295 de-identified adult OPGs from two hospitals (Sylhet, BD). "
            "License not machine-readable; verify manually before any pool decision."
        ),
        license_lane="unknown",
    ),
    "airc_labden_plaque": TrainingSource(
        key="airc_labden_plaque",
        access="public_mendeley",
        locator="https://doi.org/10.17632/g8yhdvgjy2.3",
        modality="INTRAORAL_PHOTO",
        target_signals=("DENTAL_PLAQUE", "ORTHODONTIC_BRACKET", "INTRAORAL_APPLIANCE"),
        note=(
            "AIRC-LABDEN: multi-modal dental PLAQUE dataset for patients with fixed labial "
            "orthodontic appliances (two-part Mendeley). DENTAL_PLAQUE hedefi icin ilk aday kaynak."
        ),
        license_lane="unknown",  # license must be read from the article page before pool use
    ),
    "varying_views_teeth_9562": TrainingSource(
        key="varying_views_teeth_9562",
        access="public_mendeley",
        locator="https://data.mendeley.com/datasets/6zsnhrds9t/1",
        modality="INTRAORAL_PHOTO",
        target_signals=(),
        note=(
            "9,562 healthy-teeth intraoral photos of children aged 1-14 (India). NEGATIVE-ONLY "
            "source: candidate clean-negative pool for intraoral targets; never a positive source."
        ),
        license_lane="unknown",
    ),
    "multicenter_pan_6580": TrainingSource(
        key="multicenter_pan_6580",
        access="publication_only_no_verified_download",
        locator="https://github.com/qinxin99/qinxini",
        modality="PANORAMIC",
        target_signals=("IMPACTED_TOOTH", "BONE_LOSS_GENERIC", "CARIES"),
        note=(
            "6,580 OPG from 3 Chinese hospitals; image-level labels: impacted teeth (2,555), "
            "periodontitis (2,735), caries (1,246). Baidu-Cloud-hosted with an explicit "
            "no-commercial-use request (README 2026-12-28); no unattended transport."
        ),
        license_lane="research_only",  # owner requests non-commercial use
    ),
    "tufts_tdd_pan": TrainingSource(
        key="tufts_tdd_pan",
        access="public_kaggle_research",
        locator="https://tdd.ece.tufts.edu/",
        modality="PANORAMIC",
        target_signals=("JAW_RADIOLUCENT_LESION", "JAW_RADIOPAQUE_LESION", "CYST_HELPER", "IMPACTED_TOOTH", "PERIAPICAL_RADIOLUCENCY"),
        note=(
            "Tufts Dental Database: 1,000 panoramic radiographs, ~2,845 expert findings annotated "
            "through 5 classification levels (anatomical location, peripheral characteristics, "
            "radiodensity, effects on surrounding structures, abnormality category). Official "
            "channel tdd.ece.tufts.edu is form-gated with no published license. 2026-12-28 Kaggle "
            "sweep found a community mirror 'tommyngx/the-tufts-dental-database-2022' (9,005 "
            "files, 680.27 MB, Expert/Radiographs/Segmentation/Student structure; CC BY-NC-SA "
            "3.0 IGO declared on the mirror page, uploader-declared — original owner confirmation "
            "still recommended; non-commercial IGO terms). Mirror makes research access "
            "unattended; lane stays research_only (NC)."
        ),
        license_lane="research_only",  # CC BY-NC-SA 3.0 IGO observed on Kaggle mirror 2026-12-28 (NC)
    ),
    "dolchid_cbct": TrainingSource(
        key="dolchid_cbct",
        access="public_figshare",
        locator="https://doi.org/10.6084/m9.figshare.30156622",
        modality="PANORAMIC",
        target_signals=("JAW_RADIOLUCENT_LESION", "JAW_RADIOPAQUE_LESION", "MIXED_DENSITY_JAW_LESION"),
        note=(
            "DOLCHID: odontogenic lesion CBCT + histopathology integrated dataset for deep "
            "learning benchmarking. DOLCHID.zip 42.6 GB (very heavy — plan bandwidth before "
            "download). CBCT-derived material; panoramic pipeline consumes only after "
            "reprojection/verification."
        ),
        license_lane="commercial_ok",  # CC BY (figshare API, 2026-12-28)
    ),
    "biofilm_prostheses": TrainingSource(
        key="biofilm_prostheses",
        access="public_zenodo",
        locator="https://doi.org/10.5281/zenodo.22813487",
        modality="INTRAORAL_PHOTO",
        target_signals=("DENTAL_PLAQUE",),
        note=(
            "DentFilm v1.0: expert-annotated clinical images of complete-denture biofilm with "
            "annotation masks; dataset.zip 2.7 GB. DENTAL_PLAQUE sinyali (protez kohortu)."
        ),
        license_lane="commercial_ok",  # CC BY 4.0 (Zenodo API, 2026-12-28)
    ),
    "mmoral_opg_bench": TrainingSource(
        key="mmoral_opg_bench",
        access="huggingface_rate_limited_probe",
        locator="OralGPT/MMOral-OPG-Bench",
        modality="PANORAMIC",
        target_signals=("FDI_HELPER", "TOOTH_SEGMENTATION_HELPER", "BONE_LOSS_GENERIC"),
        note=(
            "MMOral (arXiv 2509.09254, github isbrycee/OralGPT): 20,563 annotated panoramic X-rays "
            "with 1.3M instruction instances (attributes / reports / VQA / chat). HF API 429 at "
            "probe time (2026-12-28); license not yet machine-readable. Report/VQA tarafı klinik "
            "motor değerlendirmesi için ayrıca değerli; vision GT için değil. 2026-12-29: HF "
            "artifact page VERIFIED live — it contains the 100-pano benchmark subset (491 "
            "closed-ended + 578 open-ended questions); the 20,563-image figure is the arXiv "
            "full collection. Do not conflate the two."
        ),
        license_lane="unknown",
    ),
    "emr_pano_clinical": TrainingSource(
        key="emr_pano_clinical",
        access="public_figshare",
        locator="https://doi.org/10.6084/m9.figshare.32219928",
        modality="PANORAMIC",
        target_signals=("BONE_LOSS_GENERIC", "DENTAL_RESTORATION"),
        note=(
            "Multi-physician dental clinical dataset: structured EMR narratives paired with "
            "panoramic radiographs (EN+ZH zips ~224 MB each). License field empty — research use "
            "until clarified. Clinical-engine (Ekip 20/30) evaluation materyali olarak da not edilir."
        ),
        license_lane="unknown",
    ),
    "akudental_333": TrainingSource(
        key="akudental_333",
        access="publication_only_no_verified_download",
        locator="https://doi.org/10.1186/s12903-025-07645-0",
        modality="PANORAMIC",
        target_signals=("TOOTH_SEGMENTATION_HELPER", "FDI_HELPER"),
        note=(
            "AKUDENTAL (Akdeniz Univ.): 333 panoramic radiographs with instance-level polygon "
            "segmentation/numbering. Publicly available for NON-COMMERCIAL academic research "
            "(article terms). GitHub link in publication. 2026-12-29 TUR-3: DOI unresolvable — replaced by existing live sources: 'opg_seg_numbering' (Zenodo 10538750, exact TOOTH_SEGMENTATION_HELPER + FDI_HELPER match, CC BY 4.0) + 'dentex_zenodo_2023' (FDI quadrant-enumeration-diagnosis)."
        ),
        license_lane="research_only",
    ),
    "pulp_exposure_dataset": TrainingSource(
        key="pulp_exposure_dataset",
        access="public_figshare",
        locator="https://doi.org/10.6084/m9.figshare.23930368.v1",
        modality="INTRAORAL_PHOTO",
        target_signals=("VISIBLE_CARIES", "DEEP_CARIES"),
        note=(
            "Pulp Exposure dataset (BMC Oral Health 2023): annotated deep-caries/pulp-exposure "
            "images from 3 countries. DEEP_CARIES sinyali icin yardimci kaynak."
        ),
        license_lane="unknown",  # license must be read from the article before pool use
    ),

    # --- 80x80 V4.2 continuation: six additional acquisition candidates (verified live 2026-12-27) ---
    "children_pano_80x80": TrainingSource(
        key="children_pano_80x80",
        access="automatic_kagglehub",
        locator="truthisneverlinear/childrens-dental-panoramic-radiographs-dataset",
        modality="PANORAMIC",
        target_signals=(
            "CARIES", "FILLING", "CROWN", "MISSING_TOOTH", "ROOT_CANAL_TREATED",
        ),
        note="Children's panoramic dataset, 2,212,146,628 bytes, CC0 Public Domain (2026-12-27 API check). Pediatric cohort: never mix with adult holdout statistics; exact-class mapping only (PAN_EXACT line of the 80x80 continuation).",
        license_lane="commercial_ok",  # CC0 (live check 2026-12-27)
    ),
    "periapical_extra_80x80": TrainingSource(
        key="periapical_extra_80x80",
        access="automatic_kagglehub",
        locator="nadaaglan/dental-periapical-x-rays",
        modality="PERIAPICAL",
        target_signals=("APICAL_PERIODONTITIS_PAI",),
        note="Dental periapical X-rays, 83,473,574 bytes, Apache 2.0 (2026-12-27 API check). Exact labels 'apical periodontitis'/'periapical lesion' map to APICAL_PERIODONTITIS_PAI only.",
        license_lane="commercial_ok",  # Apache 2.0 (live check 2026-12-27)
    ),
    "dental_xray_seg64_80x80": TrainingSource(
        key="dental_xray_seg64_80x80",
        access="automatic_kagglehub",
        locator="killa92/dental-x-ray-images-dataset",
        modality="PANORAMIC",
        target_signals=("TOOTH_SEGMENTATION_HELPER", "FDI_HELPER"),
        note="Semantic segmentation/object detection dataset, 59,915,086 bytes, CC BY-NC-SA 4.0 (2026-12-27 API check). NON-COMMERCIAL: research/test-track only; must never silently back a commercial production motor.",
        license_lane="research_only",  # CC BY-NC-SA 4.0 — NC: commercial training pool forbidden
    ),
    "oral_cancer_photo_80x80": TrainingSource(
        key="oral_cancer_photo_80x80",
        access="automatic_kagglehub",
        locator="muhammadatef/oral-cancer-images-for-classification",
        modality="INTRAORAL_PHOTO",
        target_signals=("ORAL_MUCOSAL_LESION_CANDIDATE",),
        note="Oral cancer classification photos, 212,576,712 bytes, Apache 2.0 (2026-12-27 API check). Image-level classification only; never used as localization GT. Output is a lesion CANDIDATE signal, never an oral-cancer diagnosis.",
        license_lane="commercial_ok",  # Apache 2.0 (live check 2026-12-27)
    ),
    "mouth_oral_diseases_80x80": TrainingSource(
        key="mouth_oral_diseases_80x80",
        access="automatic_kagglehub",
        locator="javedrashid/mouth-and-oral-diseases-mod",
        modality="INTRAORAL_PHOTO",
        target_signals=(
            "VISIBLE_CARIES", "CALCULUS", "GINGIVAL_INFLAMMATION", "ORAL_ULCER_CANDIDATE",
            "TOOTH_DISCOLORATION", "HYPODONTIA_CANDIDATE",
        ),
        note="Mouth and oral diseases photos, 3,997,185 bytes, license listed as Unknown (2026-12-27 API check). Research/test-track only until the license is confirmed.",
        license_lane="unknown",  # license not confirmable — research/test track only
    ),
    "oral_lesion_malignancy_80x80": TrainingSource(
        key="oral_lesion_malignancy_80x80",
        access="automatic_kagglehub",
        locator="mohamedgobara/oral-lesions-malignancy-detection-dataset",
        modality="INTRAORAL_PHOTO",
        target_signals=("ORAL_MUCOSAL_LESION_CANDIDATE",),
        note="Oral lesions malignancy color images, 90,698,249 bytes, Apache 2.0 (2026-12-27 API check). malignant/benign folders map to ORAL_MUCOSAL_LESION_CANDIDATE only; never a definitive malignancy claim.",
        license_lane="commercial_ok",  # Apache 2.0 (live check 2026-12-27)
    ),
    "roboflow_panoramic31_mirror": TrainingSource(
        key="roboflow_panoramic31_mirror",
        access="public_dataset_export_required",
        locator="https://universe.roboflow.com/saadfyp/dental-x-ray-panoramic-dataset-ewhpw",
        modality="PANORAMIC",
        target_signals=("UNERUPTED_TOOTH", "ROOT_RESORPTION_GENERIC"),
        note=(
            "TUR-3 REPLACEMENT for roboflow_apex_resorption (project removed, 2026-12-29). "
            "Live Roboflow universe mirror (~14k images, 31 classes) with explicit 'Root "
            "resorption', 'impacted tooth', 'Retained root', 'Root Piece' labels; same "
            "31-class family as kaggle31 — never double-count with kaggle31. Export required; "
            "CC BY 4.0 at the project page. Do not split generic resorption into "
            "EXTERNAL/INTERNAL subtypes."
        ),
        license_lane="commercial_ok",  # CC BY 4.0 (live check 2026-12-29)
    ),
    "roboflow_resorption_pano60": TrainingSource(
        key="roboflow_resorption_pano60",
        access="public_dataset_export_required",
        locator="https://universe.roboflow.com/prime-snf1v/step-1-o18pv",
        modality="DENTAL_XRAY",
        target_signals=(
            "EXTERNAL_ROOT_RESORPTION", "INTERNAL_ROOT_RESORPTION", "ROOT_DILACERATION",
            "ROOT_FRACTURE", "UNDERFILLED_ROOT_CANAL", "UNERUPTED_TOOTH",
            "ROOT_CANAL_TREATED", "SUPERNUMERARY_TOOTH", "CALCULUS",
        ),
        note=(
            "TUR-4 2026-12-29: live-verified CC BY 4.0 project, 742 images, object detection, "
            "~60 classes with EXPLICIT 'External resorption' AND 'Internal resorption' as "
            "distinct labels (real subtype GT — unlike generic mirrors, the subtype split here "
            "is source-labelled, not inferred), plus 'Dilaserasgon' (dilaceration), 'Root "
            "fracture', 'Yeterli canal filling' (adequate) / 'Yetersiz canal filling' "
            "(deficient/underfilled), Hypercementosis, Pulp stone, Open Apex, 5 impacted-tooth "
            "subtypes. Covers three previously-honest gaps: ROOT_DILACERATION, endo fill "
            "quality (UNDERFILLED), explicit resorption subtypes. Turkish class names at "
            "source; export + exact-image-modality check required before any use; no "
            "double-count with roboflow_resorption_pano60b (same-family variant)."
        ),
        license_lane="commercial_ok",  # CC BY 4.0 (live check 2026-12-29, TUR-4)
    ),
    "roboflow_resorption_pano60b": TrainingSource(
        key="roboflow_resorption_pano60b",
        access="public_dataset_export_required",
        locator="https://universe.roboflow.com/blah-uj3y7/tooth-yfze6",
        modality="DENTAL_XRAY",
        target_signals=(
            "EXTERNAL_ROOT_RESORPTION", "INTERNAL_ROOT_RESORPTION", "ROOT_DILACERATION",
            "ROOT_FRACTURE", "UNDERFILLED_ROOT_CANAL", "UNERUPTED_TOOTH",
            "ROOT_CANAL_TREATED", "SUPERNUMERARY_TOOTH", "CALCULUS",
        ),
        note=(
            "TUR-4 2026-12-29: live-verified CC BY 4.0 project, 739 images, object detection, "
            "same ~60-class family as roboflow_resorption_pano60 (external fork/variant — "
            "class list near-identical incl. External/Internal resorption, Dilaceration, Root "
            "fracture, Yeterli/Yetersiz canal filling). NEVER double-count with "
            "roboflow_resorption_pano60; treat as redundant mirror until provenance "
            "disambiguation at export time."
        ),
        license_lane="commercial_ok",  # CC BY 4.0 (live check 2026-12-29, TUR-4)
    ),
    "roboflow_rvg_dadad2800": TrainingSource(
        key="roboflow_rvg_dadad2800",
        access="public_dataset_export_required",
        locator="https://universe.roboflow.com/arshs-workspace414141/dadad-rvg",
        modality="DENTAL_XRAY",
        target_signals=(
            "ROOT_RESORPTION_GENERIC", "TOOTH_FRACTURE", "PERIAPICAL_RADIOLUCENCY",
            "FURCATION_BONE_LOSS", "ROOT_CANAL_TREATED", "ENDO_POST", "CARIES",
            "DEEP_CARIES", "CALCULUS", "IMPLANT", "RESIDUAL_ROOT", "UNERUPTED_TOOTH",
        ),
        note=(
            "TUR-4 2026-12-29: live-verified CC BY 4.0 project, 2.8k RVG (periapical digital) "
            "images, object detection, 53 raw classes incl. 'root resorption', 'fracture', "
            "'periapical lesion', 'furcation', 'bone loss', 'rct'/'root canal treatment', "
            "'rct treated tooth', 'secondary caries', 'root stump(s)', 'impacted', 'implant'. "
            "Label hygiene required at export (spelling variants: 'impant', 'rootstump', "
            "'working legth'). Research candidate until export/version/class-count check; "
            "do not split generic resorption into subtypes (source label is generic)."
        ),
        license_lane="commercial_ok",  # CC BY 4.0 (live check 2026-12-29, TUR-4)
    ),
    "roboflow_rgbteeth2500": TrainingSource(
        key="roboflow_rgbteeth2500",
        access="public_dataset_export_required",
        locator="https://universe.roboflow.com/cv-v0ynj/rgb-teeth",
        modality="INTRAORAL_PHOTO",
        target_signals=("VISIBLE_CARIES", "CARIES", "TOOTH_FRACTURE"),
        note=(
            "TUR-4 2026-12-29: live-verified CC BY 4.0 project, 2.5k RGB intraoral photo "
            "images, object detection, 4 classes (Crack, Tooth, Caries, Cavity). Photo-lane "
            "caries/crack evidence — NOT radiographic; do not merge with X-ray lanes; "
            "photo-crack is a visible-surface finding, treat 'TOOTH_FRACTURE' as "
            "photo-candidate only pending clinical review."
        ),
        license_lane="commercial_ok",  # CC BY 4.0 (live check 2026-12-29, TUR-4)
    ),
    "roboflow_oral_lesion195": TrainingSource(
        key="roboflow_oral_lesion195",
        access="public_dataset_export_required",
        locator="https://universe.roboflow.com/framejframej-1-krvqf/oral-lesion-s57sl",
        modality="INTRAORAL_PHOTO",
        target_signals=("ORAL_MUCOSAL_LESION_CANDIDATE",),
        note=(
            "TUR-4 2026-12-29: live-verified CC BY 4.0 project, 195 images, object detection, "
            "2 classes ('common-oral-lesion', 'precancerous-oral-lesion'). First open "
            "precancerous-lesion-labeled RGB source for the mucosal-lesion photo lane; "
            "small volume — candidate evidence only, not pass evidence. Precancerous label "
            "semantics (source's clinical basis) must be reviewed by a clinician before use."
        ),
        license_lane="commercial_ok",  # CC BY 4.0 (live check 2026-12-29, TUR-4)
    ),
    "roboflow_intraoral_scanner5758": TrainingSource(
        key="roboflow_intraoral_scanner5758",
        access="public_dataset_export_required",
        locator="https://universe.roboflow.com/intraoral-scanner-vgggs/intra-oral-scanner-r4xwu",
        modality="INTRAORAL_PHOTO",
        target_signals=("GINGIVAL_INFLAMMATION", "ORAL_MUCOSAL_LESION_CANDIDATE"),
        note=(
            "TUR-4 2026-12-29: live-verified CC BY 4.0 project; classification (ResNet50, "
            "reported accuracy 0.43 — weak, honesty recorded); project page 1.9k images / "
            "dataset v2 5,758 images; 9 classes incl. Normal, Gingiva, Gingiva Malocclusion, "
            "Gingiva OSMF, Malocclusion, OSMF (oral submucous fibrosis). Image-level labels "
            "only (no boxes); gingiva/OSMF classes map to mucosal photo lane as candidates. "
            "Weak classifier accuracy — evidence-of-coverage only, not quality evidence."
        ),
        license_lane="commercial_ok",  # CC BY 4.0 (live check 2026-12-29, TUR-4)
    ),
    "roboflow_opg_cfi1300": TrainingSource(
        key="roboflow_opg_cfi1300",
        access="public_dataset_export_required",
        locator="https://universe.roboflow.com/opg-unbmz/dental-radiography",
        modality="PANORAMIC",
        target_signals=("CARIES", "FILLING", "UNERUPTED_TOOTH", "IMPLANT"),
        note=(
            "TUR-4 2026-12-29: live-verified CC BY 4.0 project, ~1.3k images, object "
            "detection, 4 classes (Cavity, Fillings, Impacted Tooth, Implant). Redundant "
            "coverage for already-covered targets — capacity/CARIES backup, not a new "
            "gap-closer; modality labelled by project owner as panoramic (verify at export)."
        ),
        license_lane="commercial_ok",  # CC BY 4.0 (live check 2026-12-29, TUR-4)
    ),
    "zenodo_tmj_us_142": TrainingSource(
        key="zenodo_tmj_us_142",
        access="gated_manual_approval",
        locator="https://zenodo.org/records/14760859",
        modality="ULTRASOUND",
        target_signals=("TMJ_MORPHOLOGY_HELPER",),
        note=(
            "TUR-3: nearest live TMJ source after roboflow_tmj_morphology removal "
            "(2026-12-29). 142 high-resolution TMJ ultrasound images with condyle / joint "
            "space / glenoid fossa segmentation (107 train + 35 test, GE Versana Premier "
            "8-18 MHz probe). CC BY-NC 4.0 BUT files restricted: login + access request "
            "required. VERIFIED GAP: no open panoramic TMJ-morphology dataset exists today. "
            "TMJ_MORPHOLOGY_HELPER stays research-only; never map to CONDYLAR_FLATTENING / "
            "CONDYLAR_EROSION without panoramic evidence."
        ),
        license_lane="research_only",  # CC BY-NC 4.0, files restricted (2026-12-29)
    ),
}


def automatic_sources() -> list[TrainingSource]:
    """Sources whose artifact can be fetched unattended (automatic_* access).

    This is a TRANSPORT property only: it says the bytes are downloadable,
    not that the license allows commercial training use. Pool selection
    must go through commercial_training_sources() / research_test_sources().
    """
    return [s for s in SOURCES.values() if s.access.startswith("automatic_")]


def commercial_training_sources() -> list[TrainingSource]:
    """Automatic sources whose observed license allows commercial use.

    Only 'commercial_ok' lanes (CC0 / Apache-2.0 / CC-BY-4.0 observed at the
    primary artifact) may back the commercial candidate training pool.
    NC/share-alike and unknown-license sources are structurally excluded.
    """
    return [s for s in automatic_sources() if s.license_lane == "commercial_ok"]


def research_test_sources() -> list[TrainingSource]:
    """Automatic sources restricted to the research/test track.

    Non-commercial (e.g. CC BY-NC-SA) or unverifiable licenses. These may be
    used for internal research evaluation only and must never silently back a
    commercial production motor.
    """
    return [s for s in automatic_sources() if s.license_lane in ("research_only", "unknown")]


def license_lane_is_valid(lane: str) -> bool:
    return lane in _LICENSE_LANES
