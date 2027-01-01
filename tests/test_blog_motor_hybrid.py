"""Blog AI taslağı hibrit köprüsü kilitleri (tur 5, 2027-01-02).

Sözleşme: sağlayıcı varken bile beyin devrede — motor kanıt birimleri
LLM'in yazı temeli; depo yoksa sessizce salt-LLM; sağlayıcı yoksa
motor_draft_post tam-motor taslak (önceki davranış birebir korunur).
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

BASE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BASE))
os.environ.setdefault("SPECIALIST_PACK_ROOT", str(BASE / "specialists_knowledge"))
os.environ.setdefault("SPECIALIST_AGENTS_ENABLED", "1")

from app import site_builder


def test_motor_evidence_units_returns_sourced_units():
    units = site_builder.motor_evidence_units("diş eti kanaması neden olur")
    assert units, "kanıt birimi gelmedi"
    for statement, source in units:
        assert 30 <= len(statement) <= 420
        assert source  # künye zorunlu


def test_motor_evidence_units_no_question_units():
    """Soru-birimi kanıt sayılmaz (tur-4 ders)."""
    units = site_builder.motor_evidence_units("implant bakımı")
    for statement, _src in units:
        assert not statement.rstrip('"').endswith("?")


def test_motor_evidence_units_empty_topic():
    assert site_builder.motor_evidence_units("") == []
    assert site_builder.motor_evidence_units("   ") == []


def test_ai_draft_post_prompt_carries_evidence():
    """Evidence verilirse prompta BİLGİ BİRİMLERİ bloğu girer."""
    captured = {}

    def fake_ask(prompt):
        captured["prompt"] = prompt
        return "## Başlık\\niçerik"

    out = site_builder.ai_draft_post(
        fake_ask, "kanal tedavisi", "Klinik",
        evidence=[("Kanal tedavisi pulpa hastalıklarında uygulanır.",
                   "Endodonti notları s.12")])
    assert out
    assert "BİLGİ BİRİMLERİ" in captured["prompt"]
    assert "Endodonti notları s.12" in captured["prompt"]
    assert "## Kaynaklar" in captured["prompt"] or "Kaynaklar" in captured["prompt"]


def test_ai_draft_post_without_evidence_unchanged():
    """Evidence yoksa prompt eskisi gibi (geriye uyumluluk)."""
    captured = {}

    def fake_ask(prompt):
        captured["prompt"] = prompt
        return "başlık"

    site_builder.ai_draft_post(fake_ask, "kanal tedavisi", "Klinik")
    assert "BİLGİ BİRİMLERİ" not in captured["prompt"]
    assert "Konu: kanal tedavisi" in captured["prompt"]


def test_ai_draft_post_none_provider():
    assert site_builder.ai_draft_post(None, "x", "K") is None
