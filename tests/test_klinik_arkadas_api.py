"""Klinik Arkadaşım — mesaj kutusu ucu kilitleri (tur 6, 2027-01-02).

Sözleşme (sahibin emri): ekranda YALNIZ sorular ve cevaplar görünür —
KAYNAK DAHİL başka hiçbir şey. Kaynaklar sunucuda SpecialistConsultation
kaydında yaşamaya devam eder (denetlenebilirlik korunur).
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

BASE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BASE))
os.environ.setdefault("SPECIALIST_PACK_ROOT", str(BASE / "specialists_knowledge"))
os.environ.setdefault("SPECIALIST_AGENTS_ENABLED", "1")

from app.klinik_arkadas_api import _strip_sources, _dialogue_from_history


def test_strip_sources_removes_section():
    answer = ("Kanal tedavisi pulpa hastalıklarında uygulanır.\n\n"
              "Kullanılan kaynaklar:\n"
              "- Endodonti notları s.12\n- Kılavuz 2025 s.4")
    cleaned = _strip_sources(answer)
    assert "Kanal tedavisi pulpa hastalıklarında uygulanır." in cleaned
    assert "Kullanılan kaynaklar" not in cleaned
    assert "Endodonti notları" not in cleaned


def test_strip_sources_keeps_plain_answer():
    assert _strip_sources("Basit cevap.") == "Basit cevap."


def test_dialogue_from_history_format():
    """Geçmiş, motorun anladığı 'Kullanıcı/Asistan' biçimine döner."""
    history = [
        {"role": "user", "content": "Kanal tedavisi nasıl yapılır?"},
        {"role": "motor", "content": "Kanal tedavisi adımları şudur…"},
        {"role": "user", "content": "Ben bunu anlamadım, daha detaylı anlat"},
    ]
    dialogue = _dialogue_from_history(history)
    assert "Kullanıcı: Kanal tedavisi nasıl yapılır?" in dialogue
    assert "Asistan: Kanal tedavisi adımları şudur…" in dialogue
    assert "Kullanıcı: Ben bunu anlamadım" in dialogue


def test_dialogue_limited_to_six_turns():
    history = [{"role": "user", "content": f"soru {i}"} for i in range(20)]
    dialogue = _dialogue_from_history(history)
    assert "soru 0" not in dialogue
    assert "soru 19" in dialogue


def test_dialogue_tolerates_garbage():
    assert _dialogue_from_history(None) == ""
    assert _dialogue_from_history("not-a-list") == ""
    assert _dialogue_from_history([None, 5, {}]) == ""


def test_orchestrator_clarification_flow_through_api_shape():
    """Bağlamsız devam sorusu → netleştirme kaydı: 'clarification' bayrağı.

    answer_question'i çağırmadan turkish_followup katmanının uç davranışı
    doğrulanır (aynı sözleşme devam_sorusu_testleri'nde canlı ölçüldü).
    """
    from app.specialists import turkish_followup
    intent = turkish_followup.detect_followup("Ben bunu anlamadım, daha detaylı anlat")
    assert intent, "devam niyeti tespit edilmeli"
    # Bağlamsız + netleştirme: API yanıtında clarification=True dönmeli
    # (kayıt üretimi answer_question içinde; işaret _clarification_record'tan gelir)
    from app.specialists.orchestrator import _clarification_record
    rec = _clarification_record("Ben bunu anlamadım", intent)
    assert rec["clarification"] is True
    assert rec["final_answer"]


def test_followup_with_dialogue_resolves():
    """Bağlamlı devam: ara-soru üretilir (netleştirme DEĞİL)."""
    from app.specialists import turkish_followup
    intent = turkish_followup.detect_followup("Peki onun yerine ne var?")
    assert intent
    resolved = turkish_followup.resolve_followup(
        "Peki onun yerine ne var?",
        "Kullanıcı: İmplant nedir, kimlere yapılır?\nAsistan: İmplant, çekilmiş dişin yerine yerleştirilen titanyum bir vida sistemidir.",
        intent)
    # Türkçe büyük-İ: 'İmplant'.lower() birleştirme noktası üretir; kök 'mplant' aranır
    assert "mplant" in resolved.lower() or "protez" in resolved.lower()
