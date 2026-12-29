from __future__ import annotations

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPECIALTIES = ROOT / "specialists_knowledge" / "specialties"
ENVANTER = ROOT / "specialists_knowledge" / "literadent_references" / "tedavi_metin_envanteri.json"
AUDIT = ROOT / "specialists_knowledge" / "literadent_references" / "tedavi_referans_dogrulama.json"


def _rows():
    paths = sorted(SPECIALTIES.glob("*/units_tedavi_metin.jsonl"))
    rows = []
    for path in paths:
        # Not: içerik U+2028/U+2029 taşıyabilir; splitlines() JSONL satırlarını
        # bu ayırıcılardan böler. Yalnız \n üzerinde böl.
        for line in path.read_text(encoding="utf-8").split("\n"):
            if line.strip():
                rows.append((path.parent.name, json.loads(line)))
    return rows


def test_content_layer_units_are_full_text_or_abstract_only():
    rows = _rows()
    assert rows, "units_tedavi_metin.jsonl katmanı boş olamaz"
    kinds = {row["unit_kind"] for _, row in rows}
    assert kinds <= {"article_fulltext", "article_abstract"}


def test_every_content_unit_traces_back_to_audit_reference_with_status():
    audit = json.loads(AUDIT.read_text(encoding="utf-8"))["referanslar"]
    by_id = {r["id"]: r for r in audit}
    for _, row in _rows():
        ref_id = row["subtopic"].split(" · ", 1)[0]
        assert ref_id in by_id, f"bilinmeyen atıf: {ref_id}"
        durum = by_id[ref_id]["durum"]
        assert row["source_section"].endswith(f"({durum})"), row["source_section"]


def test_content_units_are_not_bibliographic_only_and_carry_license():
    from app.specialists.knowledge_pack import KnowledgeItem
    from app.specialists.grading import tier_for_unit

    for spec, row in _rows():
        item = KnowledgeItem(
            specialty=spec,
            topic=row["topic"],
            subtopic=row["subtopic"],
            unit_kind=row["unit_kind"],
            statement=row["statement"],
            details=row.get("details") or "",
            source_file=row["source_file"],
            source_section=row["source_section"],
            source_page=row.get("source_page"),
            origin="notes",
        )
        assert not item.is_bibliographic_only
        assert item.clinical_use is True
        assert item.full_text_available is True
        assert "İçerik lisansı" in item.details
        tier = tier_for_unit(unit_kind=item.unit_kind, source_file=item.source_file,
                             details=item.details, origin=item.origin)
        assert tier in {"official", "systematic", "level_1", "reference"}


def test_fulltext_chunks_have_no_reference_list_boilerplate():
    for _, row in _rows():
        if row["unit_kind"] != "article_fulltext":
            continue
        s = row["statement"].lower()
        assert "this article is protected by copyright" not in s
        assert "downloaded from" not in s[:120]
        assert not re.match(r"^\s*references\s*$", s[:30])


def test_envanter_matches_disk_counts():
    env = json.loads(ENVANTER.read_text(encoding="utf-8"))
    disk_rows = _rows()
    assert env["toplam_birim"] == len(disk_rows)
    assert len(env["atflar"]) == 78  # özet veya tam metin alınan atıf
    full_ids = {a["id"] for a in env["atflar"] if a.get("tam_metin")}
    assert len(full_ids) == 29
    # tam metinli atıfın her biri envanterde parça sayısı taşıyor
    for a in env["atflar"]:
        if a.get("tam_metin"):
            assert a.get("parca_sayisi", 0) >= 1
