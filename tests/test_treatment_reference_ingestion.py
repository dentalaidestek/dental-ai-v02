from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPECIALTIES = ROOT / "specialists_knowledge" / "specialties"
AUDIT = ROOT / "specialists_knowledge" / "literadent_references" / "tedavi_referans_dogrulama.json"


def test_only_fully_verified_treatment_references_enter_knowledge_pack():
    paths = sorted(SPECIALTIES.glob("*/units_tedavi_referansi.jsonl"))
    rows = [json.loads(line) for path in paths for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    assert len(rows) == 72
    assert all((row.get("source_section") or "").endswith("(DOGRULANDI)") for row in rows)
    assert all(row.get("unit_kind") == "reference" for row in rows)


def test_unverified_and_partial_references_remain_audit_only():
    audit = json.loads(AUDIT.read_text(encoding="utf-8"))
    counts = {}
    for row in audit["referanslar"]:
        status = row["durum"]
        counts[status] = counts.get(status, 0) + 1
    assert counts == {
        "DOGRULANDI": 72,
        "KISMEN_DOGRULANDI": 17,
        "DOGRULANAMADI": 20,
    }
    active_ids = {
        json.loads(line)["subtopic"].split(" · ", 1)[0]
        for path in SPECIALTIES.glob("*/units_tedavi_referansi.jsonl")
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    }
    audit_ids = {row["id"] for row in audit["referanslar"]}
    assert active_ids <= audit_ids


def test_literadent_app_treatment_references_use_reference_evidence_tier():
    from app.specialists.grading import tier_for_unit

    assert tier_for_unit(
        unit_kind="reference",
        source_file="literadent.app — Tedavi Yöntemleri modülü referans listesi",
        details="",
        origin="notes",
    ) == "reference"


def test_unverified_public_health_references_remain_quarantined():
    candidates = (
        ROOT / "specialists_knowledge" / "literadent_references"
        / "public_health_candidates_unverified.jsonl"
    )
    rows = [
        json.loads(line)
        for line in candidates.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    assert len(rows) == 47
    assert all(row.get("verification_status") == "UNVERIFIED" for row in rows)
    assert all(row.get("clinical_use") is False and row.get("candidate_only") is True for row in rows)
    assert not (SPECIALTIES / "public_health" / "units_references.jsonl").exists()


def test_verified_treatment_reference_metadata_is_not_mistaken_for_full_text_evidence():
    from app.specialists.knowledge_pack import KnowledgeItem

    paths = sorted(SPECIALTIES.glob("*/units_tedavi_referansi.jsonl"))
    for file in paths:
        for line in file.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            row = json.loads(line)
            # 00'ın kanonik KnowledgeItem şeması (bibliographic-only disiplini):
            # reference birimler LiteraDENT künye satırlarıdır — tam metin DEĞİL;
            # klinik kanıt olarak kullanılamaz (clinical_use/full_text_available
            # türetilmiş property'ler; kayıt asla "tam metin var" sanılmaz).
            item = KnowledgeItem(
                specialty=file.parent.name,
                topic=row.get("topic") or "",
                subtopic=row.get("subtopic") or "",
                unit_kind=row["unit_kind"],
                source_file=row["source_file"],
                source_section=row["source_section"],
                source_page=row.get("source_page"),
                statement=row["statement"],
                details=row.get("details") or "",
                origin=row.get("origin") or "notes",
            )
            assert item.unit_kind == "reference"
            assert item.is_bibliographic_only
            assert item.clinical_use is False
            assert item.full_text_available is False
            ctx = item.as_context_line()
            assert "kaynakça" in ctx.lower() or "bibliyograf" in ctx.lower() or "reference" in ctx.lower()

def test_knowledge_item_source_id_survives_citation():
    from app.specialists.knowledge_pack import KnowledgeItem

    item = KnowledgeItem(
        specialty="endodontics",
        topic="Travma",
        subtopic="Kök kırığı",
        unit_kind="clinical",
        source_file="Endodonti/notlar.pdf",
        source_section="Kök kırıkları",
        source_page=12,
        statement="Klinik bulgu örneği.",
        details="Kaynak alıntısı.",
        origin="notes",
        source_id="unit:endo:root-fracture:12",
    )
    citation = item.citation()
    assert citation["source_id"] == "unit:endo:root-fracture:12"
