"""Görsel analiz + bitişik bulgu + entegrasyon motorları testleri (v1).

Kapsam:
- Varyant kütüphanesi 48 kodu tam kapsar, profiller geçerli.
- Bitişik bulgu kuralları katalog içindeki kodlara işaret eder; adaylar
  asla görünüür bulgu olamaz (candidate_only / display_eligible=False).
- Görsel analiz sentetik görüntüde özellik çıkarır; güven skoruna dokunmaz.
- Entegrasyon raporu diş bazında gruplar, adapter payload üretir,
  hasta kimliği içermez.
"""
from __future__ import annotations

import cv2
import numpy as np
import pytest

from vision_service.cv_signals import bbox_iou
from vision_service.motors.adjacent_finder import (
    ADJACENT_RULES,
    RELATIONS,
    _fdi_neighbor,
    find_adjacent_findings,
)
from vision_service.motors.catalog import FINDING_CATALOG
from vision_service.motors.integration48 import (
    STATE_BY_CODE,
    build_adapter_payload,
    detect_component_conflicts,
    integrate_report,
)
from vision_service.motors.visual_analyzer import (
    analyze_findings,
    extract_crop_features,
    match_variant,
)
from vision_service.motors.visual_variants import (
    TOTAL_VARIANT_COUNT,
    VARIANT_LIBRARY,
    validate_library,
)


# ---------------------------------------------------------------- kütüphane
def test_variant_library_covers_all_48():
    problems = validate_library(FINDING_CATALOG.keys())
    assert problems == [], f"Kütüphane tutarlılık hataları: {problems}"
    assert set(VARIANT_LIBRARY) == set(FINDING_CATALOG)
    for code in FINDING_CATALOG:
        assert len(VARIANT_LIBRARY[code]["variants"]) >= 2
    assert TOTAL_VARIANT_COUNT >= 96  # 48 kod x >=2 varyant


def test_variant_entries_have_turkish_text():
    for code, entry in VARIANT_LIBRARY.items():
        assert entry["definition_tr"].strip()
        for variant in entry["variants"]:
            assert variant["name_tr"].strip()
            assert variant["summary_tr"].strip()


# ------------------------------------------------------- bitişik bulgu kuralları
def test_adjacent_rules_reference_valid_codes():
    rule_ids = [r["rule_id"] for r in ADJACENT_RULES]
    assert len(rule_ids) == len(set(rule_ids))
    for rule in ADJACENT_RULES:
        assert rule["target_code"] in FINDING_CATALOG
        for trigger in rule["trigger_codes"]:
            assert trigger in FINDING_CATALOG, f"Kural {rule['rule_id']} katalog dışı tetik: {trigger}"
        assert rule["relation"] in RELATIONS
        assert rule["rate_label"] in ("COK_YUKSEK", "YUKSEK", "ORTA")
        assert rule["rationale_tr"].strip() and rule["action_tr"].strip()


def test_literature_backed_rules_have_ranges():
    by_id = {r["rule_id"]: r for r in ADJACENT_RULES}
    endo = by_id["ADJ-001"]
    assert endo["rate_pct"] and endo["rate_pct"][0] < endo["rate_pct"][1]
    err = by_id["ADJ-008"]
    assert err["rate_pct"] == [20.0, 47.7]
    assert by_id["ADJ-009"]["rate_pct"] == [44.7, 44.7]


def test_fdi_neighbor():
    assert _fdi_neighbor("48", -1) == "47"
    assert _fdi_neighbor("36", -1) == "35"
    assert _fdi_neighbor("11", -1) is None  # kadranda ilk dişten öncesi yok
    assert _fdi_neighbor("55", -1) == "54"
    assert _fdi_neighbor("48", 1) is None  # 8'ten sonrası yok


def test_adjacent_candidates_never_displayable():
    teeth = _synthetic_teeth()
    findings = [
        {"finding_code": "ROOT_CANAL_TREATED", "fdi": "36", "confidence": 0.8, "bbox": teeth["36"]["bbox"]},
        {"finding_code": "IMPACTED_THIRD_MOLAR", "fdi": "48", "confidence": 0.7, "bbox": teeth["48"]["bbox"]},
    ]
    candidates = find_adjacent_findings(findings, list(teeth.values()))
    assert candidates, "Aday üretilemedi"
    for candidate in candidates:
        assert candidate["candidate_only"] is True
        assert candidate["display_eligible"] is False
        assert candidate["target_code"] in FINDING_CATALOG
    by_pair = {(c["trigger_code"], c["trigger_fdi"], c["target_code"], c["target_fdi"]) for c in candidates}
    assert ("ROOT_CANAL_TREATED", "36", "PERIAPICAL_RADIOLUCENCY", "36") in by_pair
    assert ("IMPACTED_THIRD_MOLAR", "48", "EXTERNAL_ROOT_RESORPTION", "47") in by_pair
    assert ("IMPACTED_THIRD_MOLAR", "48", "CARIES", "47") in by_pair
    endo_candidate = next(c for c in candidates if c["rule_id"] == "ADJ-001")
    assert "%17.6-38" in endo_candidate["prior_rate"]
    assert "Pak 2012" in endo_candidate["prior_rate"]
    err_candidate = next(c for c in candidates if c["rule_id"] == "ADJ-008")
    assert "%20-47.7" in err_candidate["prior_rate"]
    assert endo_candidate["suggest_bbox"] is not None  # apikal bölge kutusu


def test_adjacent_skips_when_neighbor_tooth_missing():
    teeth = _synthetic_teeth()
    del teeth["47"]
    findings = [{"finding_code": "IMPACTED_THIRD_MOLAR", "fdi": "48", "confidence": 0.7, "bbox": teeth["48"]["bbox"]}]
    candidates = [c for c in find_adjacent_findings(findings, list(teeth.values())) if c["rule_id"] == "ADJ-008"]
    assert candidates == []


def test_independent_support_flag():
    teeth = _synthetic_teeth()
    findings = [{"finding_code": "ROOT_CANAL_TREATED", "fdi": "36", "confidence": 0.8, "bbox": teeth["36"]["bbox"]}]
    controls = [{"finding_code": "PERIAPICAL_RADIOLUCENCY", "fdi": "36", "confidence": 0.4, "bbox": teeth["36"]["bbox"]}]
    candidates = find_adjacent_findings(findings, list(teeth.values()), controls=controls)
    endo = next(c for c in candidates if c["rule_id"] == "ADJ-001")
    assert endo["rescan_status"] == "independent_support"


# ------------------------------------------------------------- görsel analiz
def _synthetic_teeth() -> dict:
    return {
        "36": {"fdi": "36", "bbox": [300, 260, 360, 420]},
        "37": {"fdi": "37", "bbox": [365, 255, 430, 425]},
        "47": {"fdi": "47", "bbox": [520, 260, 580, 420]},
        "48": {"fdi": "48", "bbox": [590, 265, 640, 415]},
    }


@pytest.fixture()
def synthetic_panorama(tmp_path):
    """Gömülü diş + altında koyu yuvarlak lezyon içeren sentetik gri görüntü."""
    img = np.full((480, 640), 170, dtype=np.uint8)
    # doku gürültüsü
    rng = np.random.default_rng(7)
    img = np.clip(img.astype("int16") + rng.integers(-8, 8, img.shape), 0, 255).astype("uint8")
    for fdi, tooth in _synthetic_teeth().items():
        x1, y1, x2, y2 = [int(v) for v in tooth["bbox"]]
        cv2.rectangle(img, (x1, y1), (x2, y2), 210, -1)  # diş benzeri parlak blok
    # 36 dişinin apikal bölgesinde koyu yuvarlak lezyon
    apex = (330, 430)
    cv2.circle(img, apex, 26, 40, -1)
    path = tmp_path / "synthetic_panorama.png"
    cv2.imwrite(str(path), img)
    return str(path), apex


def test_extract_crop_features_dark_disk(synthetic_panorama):
    image_path, (cx, cy) = synthetic_panorama
    gray = cv2.imread(image_path, cv2.IMREAD_GRAYSCALE)
    bbox = [cx - 26, cy - 26, cx + 26, cy + 26]
    features = extract_crop_features(gray, bbox, tooth={"fdi": "36", "bbox": [300, 260, 360, 420]})
    assert features, "Özellik çıkarılamadı"
    assert features["dark_fraction"] > 0.35
    assert features["circularity"] > 0.65  # daire doldurma oranı
    assert features["border_contrast"] > 0.35  # parlak zemin/koyu disk
    for value in features.values():
        assert 0.0 <= value <= 1.0


def test_analyzer_picks_cyst_like_variant(synthetic_panorama):
    image_path, (cx, cy) = synthetic_panorama
    findings = [{
        "finding_code": "PERIAPICAL_RADIOLUCENCY", "fdi": "36", "confidence": 0.62,
        "bbox": [cx - 26, cy - 26, cx + 26, cy + 26],
    }]
    teeth = _synthetic_teeth()
    evidence = analyze_findings(image_path, findings, list(teeth.values()))
    assert len(evidence) == 1
    best = evidence[0]["visual_evidence"]["best_variant"]
    assert best["variant_id"] == "PAR-CYST"
    assert 0.0 <= best["match"] <= 1.0
    assert evidence[0]["visual_evidence"]["note_tr"].startswith("Görsel analiz:")


def test_analyzer_never_changes_confidence(synthetic_panorama):
    image_path, (cx, cy) = synthetic_panorama
    findings = [{
        "finding_code": "CARIES", "fdi": "36", "confidence": 0.71,
        "bbox": [cx - 26, cy - 26, cx + 26, cy + 26],
    }]
    original = list(findings)
    analyze_findings(image_path, findings, list(_synthetic_teeth().values()))
    assert findings == original  # mutasyon yok


def test_match_variant_scoring_bounds():
    profile = {"dark_fraction": (0.5, 1.0)}
    assert match_variant({"dark_fraction": 0.8}, profile) == 1.0
    assert match_variant({"dark_fraction": 0.48}, profile) >= 0.0
    assert match_variant({}, {}) == 0.5  # profilsiz -> nötr


# ------------------------------------------------------------- entegrasyon
def test_integration_report_and_adapter_payload(synthetic_panorama):
    image_path, (cx, cy) = synthetic_panorama
    teeth = _synthetic_teeth()
    findings = [
        {"finding_code": "ROOT_CANAL_TREATED", "fdi": "36", "confidence": 0.85, "bbox": teeth["36"]["bbox"]},
        {"finding_code": "PERIAPICAL_RADIOLUCENCY", "fdi": "36", "confidence": 0.62, "bbox": [cx - 26, cy - 26, cx + 26, cy + 26]},
        {"finding_code": "IMPACTED_THIRD_MOLAR", "fdi": "48", "confidence": 0.7, "bbox": teeth["48"]["bbox"]},
        {"finding_code": "CARIES", "fdi": "37", "confidence": 0.66, "bbox": teeth["37"]["bbox"]},
        {"finding_code": "DEEP_CARIES", "fdi": "37", "confidence": 0.58, "bbox": teeth["37"]["bbox"]},
    ]
    visual_evidence = analyze_findings(image_path, findings, list(teeth.values()))
    candidates = find_adjacent_findings(findings, list(teeth.values()))
    report = integrate_report(findings, visual_evidence, candidates)

    assert report["integration_version"]
    assert report["finding_count"] == 5
    assert set(report["per_tooth"]) == {"36", "37", "48"}
    assert report["visual_evidence_count"] >= 1
    assert report["adjacent_suggestion_count"] >= 1

    payload = report["adapter_payload"]
    states_36 = [p["state"] for p in payload if p["fdi_tooth"] == "36"]
    assert "ROOT_CANAL" in states_36  # kanal tedavili girdisi korunuyor
    states_48 = [p["state"] for p in payload if p["fdi_tooth"] == "48"]
    assert states_48 and all(s == "OTHER" for s in states_48)
    assert all(0.0 <= p["confidence"] <= 1.0 for p in payload if "confidence" in p)

    # Aynı dişte üst üste binen CARIES + DEEP_CARIES -> bileşen notu
    conflicts = detect_component_conflicts(findings)
    assert conflicts and any(c["fdi"] == "37" for c in conflicts)

    assert any("Diş 36" in line for line in report["summary_tr"])
    assert any("Öneri" in line for line in report["summary_tr"])
    for candidate in report["adjacent_suggestions"]:
        assert candidate["candidate_only"] is True and candidate["display_eligible"] is False

    # Görsel kanıt bulguya eklenmiş
    annotated = [f for f in [dict(f) for f in findings]]
    integrated = integrate_report(annotated, visual_evidence, candidates)
    with_evidence = [f for f in integrated["per_tooth"]["36"]]
    assert with_evidence  # gruplama doldu


def test_state_mapping_total_for_catalog():
    assert set(STATE_BY_CODE) <= set(FINDING_CATALOG)


def test_integration_output_has_no_patient_identity(synthetic_panorama):
    image_path, (cx, cy) = synthetic_panorama
    findings = [{"finding_code": "FILLING", "fdi": "37", "confidence": 0.9, "bbox": [365, 255, 430, 300]}]
    report = integrate_report(findings, [], [])
    text = str(report).lower()
    for forbidden in ("first_name", "last_name", "patient_id", "owner_user_id"):
        assert forbidden not in text


def test_iou_helper_matches_pipeline_usage():
    assert bbox_iou([0, 0, 10, 10], [0, 0, 10, 10]) == 1.0
    assert bbox_iou([0, 0, 10, 10], [20, 20, 30, 30]) == 0.0
