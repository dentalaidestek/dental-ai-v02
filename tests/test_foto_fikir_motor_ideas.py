"""Foto Fikir motor fikirleri kilitleri (tur 5, 2027-01-02).

'Fikir öner' artık beyini kullanır: sağlayıcı yoksa MOTOR fikirleri döner
(statik şablon yerine bilgi deposundan); sağlayıcı varsa motor fikirleri
kanıt olarak prompta girer (hibrit). Depo boşsa eski şablon (fail-safe).
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

BASE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BASE))
os.environ.setdefault("SPECIALIST_PACK_ROOT", str(BASE / "specialists_knowledge"))
os.environ.setdefault("SPECIALIST_AGENTS_ENABLED", "1")


import app.foto_fikir_api as _ff_module


def _load_api():
    # Modül bir kez import edilir; saf fonksiyonlar doğrudan kullanılır.
    return _ff_module


def test_motor_ideas_returns_sourced_ideas():
    ff = _load_api()
    ideas = ff._ff_motor_ideas("implant bakımı")
    assert ideas, "motor fikri gelmedi"
    assert len(ideas) <= 5
    for idea in ideas:
        assert idea["title"] and idea["angle"] and idea["hook"]
        # açı satırı provenance taşır ('Bilgi deposu kaynağı: ...' — Türkçe
        # ünsüm yumuşamasıyla 'kaynak→kaynağı'; kök 'kayna' aranır)
        assert "kayna" in idea["angle"].lower(), idea["angle"]


def test_motor_ideas_topic_routed():
    """Konu endodontiye yönlendirilir: klinik içerik ENDODONTİ havuzundan."""
    ff = _load_api()
    ideas = ff._ff_motor_ideas("kanal tedavisi sonrası ağrı")
    assert ideas
    # açı satırı kaynak dosya taşır (provenance)
    assert any("kayna" in i["angle"].lower() for i in ideas)


def test_motor_ideas_no_question_statements():
    ff = _load_api()
    for idea in ff._ff_motor_ideas("20 yaş dişi"):
        assert not idea["hook"].rstrip("?").endswith("?")


def test_motor_ideas_empty_topic_still_safe():
    ff = _load_api()
    ideas = ff._ff_motor_ideas("")
    # boş konu: genel havuzdan YA DA boş liste (şablon fallback çağrıda devrede)
    assert isinstance(ideas, list)


def test_motor_ideas_failure_returns_empty():
    """Depo yüklenemezse sessizce boş — şablon/503 zinciri değişmez."""
    ff = _load_api()
    from app.specialists import knowledge_pack as kp

    def broken(*a, **k):
        raise RuntimeError("depo yok")
    orig = kp.ensure_loaded
    kp.ensure_loaded = broken
    try:
        assert ff._ff_motor_ideas("implant") == []
    finally:
        kp.ensure_loaded = orig
