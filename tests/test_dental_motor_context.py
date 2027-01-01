"""Dental AI ↔ motor kanıt köprüsü kilitleri (tur 5, 2027-01-02).

app/main.py::_get_specialty_rag_context artık eski kartlara EK olarak
Tek Bilgi Deposu'ndan (knowledge_unified) kanıt alır. Fail-safe sözleşme:
bayrak kapalı/depo yüklenemezse bölüm boş döner, Dental AI eski akışla sürer.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

BASE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BASE))
os.environ.setdefault("SPECIALIST_PACK_ROOT", str(BASE / "specialists_knowledge"))
os.environ.setdefault("SPECIALIST_AGENTS_ENABLED", "1")

from app.dental_motor_context import motor_context_block


def test_motor_block_returns_units_with_provenance():
    """Klinik soru → motor bölümü dosya/bölüm kaynaklı birimler taşır."""
    block = motor_context_block(
        "46 numaralı dişte derin çürük, soğukta uzun süren ağrı, hastanın yaşı 30",
        ["endodontics", "restorative"],
        tooth_number="46",
        clinical_notes="derin çürük, soğuk hassasiyeti",
    )
    assert block, "motor bloğu boş döndü"
    assert "[endodontics — MOTOR]" in block
    assert "KAYNAK" in block  # provenance her birimde


def test_motor_block_patient_language_expansion():
    """Klinik not hasta anlatımıysa genişletme devrede ('dolgam kırıldı')."""
    block = motor_context_block(
        "Hasta dolgam kırıldı diyor, 46 numaralı dişte",
        ["restorative"],
    )
    assert block, "genişletmeli sorgu boş döndü"


def test_motor_block_respects_flag_off():
    """DENTAL_MOTOR_CONTEXT=0 → bölüm boş (kartlar tek başına yeter)."""
    os.environ["DENTAL_MOTOR_CONTEXT"] = "0"
    try:
        assert motor_context_block("kanal tedavisi ağrısı", ["endodontics"]) == ""
    finally:
        os.environ.pop("DENTAL_MOTOR_CONTEXT", None)


def test_motor_block_agents_disabled():
    """SPECIALIST_AGENTS_ENABLED=0 → sessiz boş (motor dağıtımda kapalı)."""
    from app.specialists import orchestrator
    os.environ["SPECIALIST_AGENTS_ENABLED"] = "0"
    try:
        assert motor_context_block("kanal tedavisi ağrısı", ["endodontics"]) == ""
    finally:
        os.environ["SPECIALIST_AGENTS_ENABLED"] = "1"


def test_specialty_key_mapping():
    """Klinik router anahtarları motor havuzlarına eşlenir."""
    from app.dental_motor_context import _KEY_MAP
    assert _KEY_MAP["dental_public_health"] == "public_health"
    assert _KEY_MAP["orofacial_pain"] == "occlusion"
    assert _KEY_MAP["oral_medicine"] == "oral_pathology"


def test_empty_query_returns_empty():
    assert motor_context_block("", ["endodontics"]) == ""
    assert motor_context_block("   ", ["endodontics"]) == ""
