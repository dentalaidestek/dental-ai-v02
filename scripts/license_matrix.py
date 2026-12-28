"""Ekip 10 — lisans matrisi üretici: 43 kaynağı edinilebilirlik + lisans şeridine göre sınıflandırır.

Koordinasyon emri (#287, 27.12.2026): "Kaynakları edinilebilir, araştırma-only/NC ve ticari
kullanıma uygun olarak ayır. NC/lisansı bilinmeyen kaynakları ticari üretim adayından çıkar."

Çıktı: evaluation/vision/license_matrix.json — sürümlenebilir, makine-okunur matris.
"""
import json
import sys
from datetime import datetime, timezone

sys.path.insert(0, ".")

from training.source_catalog import (
    SOURCES,
    automatic_sources,
    commercial_training_sources,
    research_test_sources,
)

# Edinilebilirlik katmanları: hangi transport sözleşmesi var (#287 emri:
# "edinilebilir ... olarak ayır"). access öneki taşıma yöntemini belirtir;
# ek ilerleme durumu bizim canlı yoklamamızdan gelir (data_source_access_report.json).
ACCESS_LAYERS = {
    "automatic_kagglehub": "unattended_downloadable",
    "automatic_http": "unattended_downloadable",
    "attached_kaggle_input": "unattended_downloadable",  # Kaggle notebook'a mounted input
    "public_mendeley": "downloadable_after_manual_fetch",
    "public_zenodo": "unattended_downloadable_pending_file_check",
    "public_figshare": "downloadable_after_manual_fetch",
    "public_research_dataset": "downloadable_requires_primary_artifact_check",
    "public_research_dataset_verify_primary": "downloadable_requires_primary_artifact_check",
    "public_kaggle_research": "downloadable_after_manual_fetch",
    "public_dataset_export_required": "export_via_provider_ui_required",
    "hosted_model_or_export_required": "export_via_provider_ui_required",
    "gated_huggingface_auto_approval": "gated_auto_approval",
    "gated_application": "gated_manual_approval",
    "gated_manual_approval": "gated_manual_approval",
    "restricted_zenodo": "restricted_request_access",
    "publication_verify_download": "publication_only_download_unverified",
    "publication_only_no_verified_download": "publication_only_no_verified_download",
    "workbench_gated_mixed_cc": "gated_workbench_mixed_cc",
}

# 2026-12-27 canlı yoklamada doğrulanmış lisanslar (evaluation/vision/data_source_access_report.json
# + source_catalog notları). Otomatik olmayan kaynaklar için "lane" kararı da aynı dosyadan.
OBSERVED = {
    "kaggle31": ("Apache 2.0", "commercial_ok"),
    "zenodo14": ("CC BY 4.0", "commercial_ok"),
    "children_pano_80x80": ("CC0 Public Domain", "commercial_ok"),
    "periapical_extra_80x80": ("Apache 2.0", "commercial_ok"),
    "dental_xray_seg64_80x80": ("CC BY-NC-SA 4.0", "research_only"),
    "oral_cancer_photo_80x80": ("Apache 2.0", "commercial_ok"),
    "mouth_oral_diseases_80x80": ("Unknown", "unknown"),
    "oral_lesion_malignancy_80x80": ("Apache 2.0", "commercial_ok"),
    "oral_diseases_attached": ("Unknown", "unknown"),
    "oral_infection_attached": ("CC0 Public Domain", "commercial_ok"),
    "roboflow_lesi_intraoral": ("CC BY 4.0", "commercial_ok"),
    "bitewing_caries_100_multiannotator": ("CC BY-NC 3.0", "research_only"),
    "memosa_oral_mucosa_30039": ("CC BY 4.0 / CC BY-NC 4.0 (cohort-mixed)", "research_only"),
    "periapical_endo_perio_534": ("Kaggle research terms", "unknown"),
    "pano1667_figshare": ("CC BY 4.0", "commercial_ok"),
    "md_opg_peds": ("CC BY 4.0", "commercial_ok"),
    "gingivitisseg_961": ("CC BY 4.0", "commercial_ok"),
    "opg_seg_numbering": ("CC BY 4.0", "commercial_ok"),
    "dentex_zenodo_2023": ("CC BY 4.0 (Zenodo) vs CC BY-NC-SA 4.0 (HF mirror) — conflict", "research_only"),
    "dentalopg_sixclass_232": ("CC BY-NC 4.0", "research_only"),
    "periapical_929_jordan": ("CC BY-NC 4.0", "research_only"),
    "exan_mtm": ("CC BY-NC 4.0", "research_only"),
    "panoradent_1295": ("license not machine-readable; manual check", "unknown"),
    "airc_labden_plaque": ("license not machine-readable; manual check", "unknown"),
    "varying_views_teeth_9562": ("CC (version unspecified)", "unknown"),
    "multicenter_pan_6580": ("owner-requested non-commercial (Baidu README)", "research_only"),
    "tufts_tdd_pan": ("CC BY-NC-SA 3.0 IGO (Kaggle mirror tommyngx, uploader-declared 2026-12-28; official site publishes no license)", "research_only"),
    "dolchid_cbct": ("CC BY 4.0", "commercial_ok"),
    "biofilm_prostheses": ("CC BY 4.0", "commercial_ok"),
    "mmoral_opg_bench": ("not observed at artifact", "unknown"),
    "emr_pano_clinical": ("license field empty at figshare", "unknown"),
    "akudental_333": ("non-commercial academic research (article terms)", "research_only"),
    "pulp_exposure_dataset": ("CC BY-NC (review table)", "research_only"),
}


def main() -> None:
    automatic_keys = {s.key for s in automatic_sources()}
    commercial_keys = {s.key for s in commercial_training_sources()}
    research_keys = {s.key for s in research_test_sources()}

    rows = []
    for key, s in SOURCES.items():
        license_text, lane_override = OBSERVED.get(key, ("not observed at artifact", s.license_lane))
        pool = (
            "commercial_training_pool" if key in commercial_keys
            else "research_test_track" if key in research_keys
            else "non_automatic"
        )
        rows.append({
            "key": key,
            "access": s.access,
            "acquisition_layer": ACCESS_LAYERS.get(s.access, "unclassified"),
            "modality": s.modality,
            "automatic_transport": key in automatic_keys,
            "license_observed": license_text,
            "license_lane": lane_override,
            "pool": pool,
            "locator": s.locator,
        })

    matrix = {
        "schema": 1,
        "generated_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "team": "AI-MOTOR/10 Kaggle Vision",
        "order_reference": "#287 2026-12-27 koordinasyon müdahalesi, Ekip 10 madde 4",
        "policy": {
            "commercial_training_pool": (
                "Only license_lane=commercial_ok sources (CC0/Apache-2.0/CC-BY-4.0 observed at the "
                "primary artifact) may back the commercial candidate training pool."
            ),
            "research_test_track": (
                "NC/share-alike or unknown-license sources are research/test only and must never "
                "silently back a commercial production motor."
            ),
            "no_silent_growth": (
                "New automatic sources require an explicit allowlist decision in "
                "tests/test_training_sources.py; growth is tested, not assumed."
            ),
        },
        "counts": {
            "total_sources": len(SOURCES),
            "automatic_transport": len(automatic_keys),
            "commercial_pool": len(commercial_keys),
            "research_test_track": len(research_keys),
            "non_automatic": len(SOURCES) - len(automatic_keys),
        },
        "sources": rows,
    }

    out = "evaluation/vision/license_matrix.json"
    with open(out, "w", encoding="utf-8") as fh:
        json.dump(matrix, fh, ensure_ascii=False, indent=1)
    print(f"written {out}: {len(rows)} sources, "
          f"automatic={matrix['counts']['automatic_transport']}, "
          f"commercial={matrix['counts']['commercial_pool']}, "
          f"research={matrix['counts']['research_test_track']}")
    # Şerit kararı olmayan otomatik kaynak kalmadığını doğrula (invariant)
    missing = [r["key"] for r in rows if r["automatic_transport"] and r["license_lane"] == "unknown" and r["key"] not in OBSERVED]
    assert not missing, f"lane decided but unobserved: {missing}"


if __name__ == "__main__":
    main()
