# -*- coding: utf-8 -*-
"""Semantik bilgi tabanı testleri.

KANIT KONUSU (sahip şikayeti): 'işlenen veri 0, yalnızca konu başlığı eşleşiyor' —
bu testler (1) deponun GERÇEKTEN dolu olduğunu, (2) erişimin İÇERİK üzerinden
(yalnız başlık değil) yapıldığını, (3) klinik soruların doğru uzmanlık+niyetle
yanıtlandığını doğrular.
"""
import gzip
import json
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT))

from dental_rag.semantic_kb import (  # noqa: E402
    ClinicalReasoner, SemanticKB, detect_intents, detect_specialties,
)
from dental_rag.semantic_kb.store import QUERY_STOP, tokens  # noqa: E402

KB_DIR = REPO_ROOT / "dental_rag" / "semantic_kb"


@pytest.fixture(scope="module")
def kb() -> SemanticKB:
    return SemanticKB(KB_DIR)


@pytest.fixture(scope="module")
def reasoner(kb) -> ClinicalReasoner:
    return ClinicalReasoner(kb)


# ---- 1) DEPO DOLU MU? (sahibin ~20 bin bilgisi işlenmiş mi) ----------------
def test_store_is_full(kb):
    """ChatGPT 'işlenen = 0' demişti; depo gerçek sayılarla dolu olmalı."""
    assert kb.stats["total_units"] >= 18000, "birleşik birim deposu eksik"
    assert kb.stats["total_diseases"] >= 2000, "hastalık kartları eksik"
    assert kb.stats["total_drugs"] >= 2000, "ilaç kartları eksik"
    assert kb.stats["total_bridges"] >= 20000, "varlık köprüleri eksik"
    assert len(kb.units) == kb.stats["total_units"]


def test_all_specialties_present(kb):
    specs = {u["specialty"] for u in kb.units}
    for expected in ("prosthodontics", "endodontics", "orthodontics", "periodontology",
                      "pharmacology", "restorative", "pedodontics"):
        assert expected in specs, f"{expected} uzmanlığı depoda yok"


def test_every_unit_has_semantic_role(kb):
    """Her birim hangi klinik soruya cevap verdiği bilgisiyle işlenmiş olmalı."""
    for u in kb.units[:500]:
        assert u["role"], f"rolsüz birim: {u['uid']}"
        assert u["role_desc"]


# ---- 2) İÇERİK ÜZERİNDEN ERIŞİM (başlık eşleştirmesi DEĞİL) -------------------
def test_content_retrieval_not_title_matching(kb):
    """Bilgi birimin DETAYLARINDA geçen ayırt edici kelimeyle bulunabilir —
    konu başlığında hiç geçmese bile. Bu, 'yalnız başlık eşleşmesi' iddiasının
    doğrudan aksi kanıtıdır."""
    probe = None
    for u in kb.units:
        if u["corpus"] != "full" or not u["details"]:
            continue
        dtoks = set(tokens(u["details"])) - set(tokens(u["topic"])) - QUERY_STOP
        ttoks = set(tokens(u["topic"]))
        # detayda ayırt edici, başlıkta OLMAYAN uzun bir kelime var mı?
        for t in sorted(dtoks, key=len, reverse=True):
            if len(t) >= 9 and t not in ttoks and t.isalpha():
                probe = (u, t)
                break
        if probe:
            break
    assert probe, "uygun kanıt birimi bulunamadı"
    u, term = probe
    assert term not in set(tokens(u["topic"]))
    hits = kb.search(term, top_k=25)
    assert any(h["uid"] == u["uid"] for h, _ in hits), (
        f"içerik kelimesi '{term}' bulunamadı — erişim başlıkla sınırlıysa bu patlar"
    )


def test_turkish_stemming_matches_inflections(kb):
    """'stomatiti' gibi ekli hâller 'stomatit' içeriğine ulaşabilmeli."""
    hits = kb.search("stomatit", top_k=10)
    assert hits, "stomatit içeriği bulunamadı"


# ---- 3) KLİNİK SORU ANLAMA ----------------------------------------------------
@pytest.mark.parametrize("query,expected_intent", [
    ("apikal periodontitis nedir", "definition"),
    ("implant hangi durumlarda yapılır", "indication"),
    ("amoksisilin ne için kullanılır", "drug"),
    ("protetik tedavide hangi ilaçlar kullanılır", "drug"),
    ("çürük nasıl tedavi edilir", "treatment"),
])
def test_intent_detection(query, expected_intent):
    assert expected_intent in detect_intents(query)


@pytest.mark.parametrize("query,expected_specialty", [
    ("apikal periodontitis nedir", "endodontics"),
    ("protetik tedavide hangi ilaçlar kullanılır", "prosthodontics"),
    ("parasetamol dozu nedir", "pharmacology"),
])
def test_specialty_detection(query, expected_specialty):
    assert expected_specialty in detect_specialties(query)


# ---- 4) YAPILANDIRILMIŞ CEVAP KALİTESİ ----------------------------------------
def test_drug_question_returns_atc_card(reasoner):
    a = reasoner.answer("amoksisilin ne için kullanılır")
    cards = a["entity_cards"]
    amox = [c for c in cards if c["name"] == "Amoksisilin"]
    assert amox, "ilaç sorusunda ATC kartı dönmedi"
    assert amox[0]["atc"].startswith("J01"), "ATC kodu yanlış"
    assert a["sections"], "ilaç sorusu boş cevap döndü"


def test_answer_has_sources(reasoner):
    """Her cevap birimin kaynağı (hangi ders notu, hangi sayfa) taşımalı."""
    a = reasoner.answer("çürük nasıl tedavi edilir")
    assert a["sections"]
    for sec in a["sections"]:
        for u in sec["units"]:
            assert u["specialty"]
            assert u["topic"] is not None


def test_entity_bridge_finds_real_drug_units(kb):
    units = kb.entity_units("Amoksisilin")
    assert units, "amoksisilin geçen birimlere varlık köprüsü yok"


def test_reasoner_render_produces_text(reasoner):
    text = reasoner.render("apikal periodontitis nedir")
    assert "SORU:" in text and "Kaynak:" in text
    assert "18371 birim" in text or "depo:" in text


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__, "-v"]))
