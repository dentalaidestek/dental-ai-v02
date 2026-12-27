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
        note="1.1k-image, 18-class instance-segmentation dataset. No public best.pt confirmed.",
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
        note="3k-image, 87-label instance-segmentation source; exact labels include SHORTENED RCT, ROOT CANAL BEYOND APEX, Unerupted, Calculus and VERTICAL BONE LOSS.",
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
            "must be verified before runtime use."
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
            "panoramic applicability are independently verified."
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
        locator="https://doi.org/10.17632/3p6rbrp8yb.2",
        modality="PANORAMIC",
        target_signals=("PERIAPICAL_RADIOLUCENCY",),
        note="3,926 original panoramic radiographs with XML lesion localization, selected from 16,519 radiographs and annotated by three experienced dentists. Use originals only; never mix augmented derivatives into locked holdout.",
    ),
    "oral_mamba_3365": TrainingSource(
        key="oral_mamba_3365",
        access="publication_verify_download",
        locator="https://doi.org/10.1186/s12903-024-05072-1",
        modality="INTRAORAL_PHOTO",
        target_signals=("VISIBLE_CARIES","CALCULUS","GINGIVAL_INFLAMMATION"),
        note="3,365 oral endoscopy images with lesion segmentation for caries, supragingival calculus and gingivitis; annotations reviewed by calibrated clinicians. Download artifact/license must be verified before automatic use.",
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
        note="2026 Roboflow instance-segmentation dataset, CC BY 4.0. Classes include Calculus, Caries, Gingivitis and Ulcer. Verify export/version and class counts before locked-test use.",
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
        note="2025 bitewing caries dataset described in Scientific Data; use the primary linked repository only after confirming downloadable files, license, patient grouping and annotation format.",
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
        note="9,524 OPG-report pairs with tooth-level/region-level findings; gated access, so it is not a blocking source for the current automatic tracks.",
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
    used for internal research evaluation only and must never silently back
    a commercial production motor.
    """
    return [s for s in automatic_sources() if s.license_lane in ("research_only", "unknown")]


def license_lane_is_valid(lane: str) -> bool:
    return lane in _LICENSE_LANES
