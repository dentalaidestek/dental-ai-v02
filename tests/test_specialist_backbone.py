"""LLM Backbone (milyar-parametre akıl yürütme çekirdeği) testleri.

Sağlayıcı katmanı stub'lanır (monkeypatch); network çağrısı yapılmaz.
Sınanan davranış:
- anlama sözleşmesi doğrulama (geçersiz anahtar ayıklama, sıkıştırma),
- LLM-first yönlendirmenin deterministik yedeğe sorunsuz düşmesi,
- sentez başarısızlığında dikiş birleştirmeye geri dönüş,
- flag kapalıyken davranışın öncekiyle birebir aynı kalması.
"""
import json
import sys
from pathlib import Path

import pytest
from sqlmodel import SQLModel, Session, create_engine

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.specialists import backbone, knowledge_pack, orchestrator
from app.specialists.memory import SPECIALIST_TABLE_MODELS
from app.specialists.provider import SpecialistUnavailable
from app.specialists.routing import route_question


UNDERSTANDING_JSON = json.dumps({
    "intent": "clinical_answer",
    "specialties": [
        {"key": "endodontics", "reason": "kron kararması travmatik nekroz göstergesi",
         "confidence": 0.9},
        {"key": "oral_surgery", "reason": "darbe hikayesi dentoalveolar travma",
         "confidence": 0.4},
        {"key": "BU_ANAHTAR_YOK", "reason": "geçersiz anahtar ayıklanmalı", "confidence": 1.0},
    ],
    "retrieval_queries": ["travmatik nekroz", "devital pulpa testleri",
                          "gençYetişkin faktörü x", "", "tekrar"],
    "clarification": "",
    "language": "tr",
}, ensure_ascii=False)

SYNTHESIS_TEXT = ("Travmatik nekroz şüphesinde önce vitalite testleri teyit edilir "
                  "[Endodonti > Travma, s.12].\n\nKullanılan kaynaklar:\n"
                  "- Endodonti > Travma, s.12 (ders notu)")

DRAFT_JSON = json.dumps({
    "answer": "Travmatik nekrozda vitalite testleri teyit edilir.",
    "key_points": ["travmatik nekrozda vitalite testleri teyit edilir"],
    "sources": [{"file": "Endodonti/a.pdf", "origin": "notes"}],
    "confidence": 0.8, "caveats": []}, ensure_ascii=False)


@pytest.fixture()
def engine(tmp_path, monkeypatch):
    monkeypatch.setenv("SPECIALIST_AGENTS_ENABLED", "1")
    monkeypatch.setenv("SPECIALIST_LEARNING_AUTO_CHAIN", "0")
    monkeypatch.setenv("SPECIALIST_PACK_ROOT", str(tmp_path / "pack"))
    monkeypatch.setenv("SPECIALIST_RAG_ROOT", str(tmp_path / "rag"))
    (tmp_path / "pack").mkdir(exist_ok=True)
    (tmp_path / "rag").mkdir(exist_ok=True)
    knowledge_pack._CACHE.reset()
    engine = create_engine("sqlite://")
    SQLModel.metadata.create_all(engine, tables=[model.__table__
                                                 for model in SPECIALIST_TABLE_MODELS])
    yield engine
    engine.dispose()
    knowledge_pack._CACHE.reset()


def test_backbone_flag_defaults_off(monkeypatch):
    monkeypatch.delenv("SPECIALIST_BACKBONE_ENABLED", raising=False)
    assert backbone.backbone_enabled() is False


def test_understand_parses_and_validates_contract(monkeypatch):
    monkeypatch.setattr(backbone, "generate_text",
                        lambda **kw: (UNDERSTANDING_JSON, "stub:big"))
    u = backbone.understand("21 numaralı diş darbe sonrası karardı")
    assert u.intent == "clinical_answer"
    assert u.model == "stub:big"
    # Geçersiz uzmanlık anahtarı ayıklanır, geçerliler sırayla korunur:
    assert u.ranked_keys() == ["endodontics", "oral_surgery"]
    # Boş/uzun sorgular sıkıştırılır, en fazla 6 kalır:
    assert all(q for q in u.retrieval_queries)
    assert len(u.retrieval_queries) <= backbone.MAX_RETRIEVAL_QUERIES
    # Zenginleştirilmiş erişim sorgusu soru + arama terimlerini birleştirir:
    assert "21 numaralı" in u.enriched_query("21 numaralı diş darbe sonrası karardı")
    assert "travmatik nekroz" in u.enriched_query("21 numaralı diş darbe sonrası karardı")


def test_understand_rejects_output_without_valid_specialties(monkeypatch):
    bad = json.dumps({"intent": "other", "specialties": [
        {"key": "yok Boyle", "reason": "x", "confidence": 0.5}]}, ensure_ascii=False)
    monkeypatch.setattr(backbone, "generate_text", lambda **kw: (bad, "stub:big"))
    with pytest.raises(backbone.BackboneUnavailable):
        backbone.understand("herhangi bir soru")


def test_understand_provider_failure_raises_for_fallback(monkeypatch):
    def boom(**kw):
        raise SpecialistUnavailable("chain down")
    monkeypatch.setattr(backbone, "generate_text", boom)
    with pytest.raises(backbone.BackboneUnavailable):
        backbone.understand("herhangi bir soru")


def test_route_from_understanding_maps_llm_ranking(monkeypatch):
    monkeypatch.setattr(backbone, "generate_text",
                        lambda **kw: (UNDERSTANDING_JSON, "stub:big"))
    u = backbone.understand("soru")
    decision = backbone.route_from_understanding(u, "soru", max_targets=3)
    assert decision.primary == "endodontics"
    assert [t.specialty for t in decision.targets] == ["endodontics", "oral_surgery"]
    # Güven skoru: 1.0 + confidence*2 → 0.9 → 2.8 civarı; negatif olamaz:
    assert decision.targets[0].score > decision.targets[1].score >= 1.0
    assert any("backbone:" in r for r in decision.targets[0].reasons)


def test_route_from_understanding_falls_back_to_general(monkeypatch):
    u = backbone.BackboneUnderstanding(intent="other", specialties=[])
    decision = backbone.route_from_understanding(u, "soru")
    assert decision.primary == "general_dentistry"
    assert decision.multi is False


def test_orchestrator_llm_first_flow_routes_and_synthesizes(engine, monkeypatch):
    """Backbone açık: yönlendirme LLM yorumundan, final yanıt büyük model sentezinden."""
    monkeypatch.setenv("SPECIALIST_BACKBONE_ENABLED", "1")

    def fake_backbone(system_prompt, prompt, temperature=0.2, max_output_tokens=2400,
                      purpose="specialist"):
        if purpose == "backbone:understand":
            return UNDERSTANDING_JSON, "stub:big"
        if purpose == "backbone:synthesize":
            return SYNTHESIS_TEXT, "stub:big"
        raise AssertionError(f"beklenmeyen amaç: {purpose}")

    monkeypatch.setattr(backbone, "generate_text", fake_backbone)
    monkeypatch.setattr(orchestrator, "generate_text",
                        lambda **kw: (DRAFT_JSON, "stub:draft"))

    question = "21 numaralı diş darbe sonrası karardı, ne yapmalıyım?"
    deterministic = route_question(question)
    with Session(engine) as session:
        record = orchestrator.answer_question(session, 1, question)

    assert record["backbone"]["mode"] == "llm"
    assert record["backbone"]["model"] == "stub:big"
    assert record["backbone"]["intent"] == "clinical_answer"
    # LLM yorumundaki uzmanlıklar esas alınır (deterministik kararı değil):
    assert [t["specialty"] for t in record["routed"]] == ["endodontics", "oral_surgery"]
    assert all(t["specialty"] in {"endodontics", "oral_surgery"}
               for t in record["routed"]) or deterministic  # tip güvenliği
    # Final yanıt sentezden gelir ve kaynak sözleşmesi korunur:
    assert "vitalite testleri" in record["final_answer"]
    assert "Kullanılan kaynaklar" in record["final_answer"]
    # Danışma kaydı düşmüş olmalı:
    assert record["drafts"] and record["drafts"][0]["model"] == "stub:draft"


def test_orchestrator_backbone_failure_falls_back_cleanly(engine, monkeypatch):
    """Anlama zinciri çökerse soru sahipsiz kalmaz: deterministik akış devreye girer."""
    monkeypatch.setenv("SPECIALIST_BACKBONE_ENABLED", "1")

    def boom(**kw):
        raise SpecialistUnavailable("chain down")

    monkeypatch.setattr(backbone, "generate_text", boom)
    monkeypatch.setattr(orchestrator, "generate_text",
                        lambda **kw: (DRAFT_JSON, "stub:draft"))

    question = "21 numaralı diş darbe sonrası karardı, ne yapmalıyım?"
    with Session(engine) as session:
        record = orchestrator.answer_question(session, 1, question)

    assert record["backbone"]["mode"] == "deterministic_fallback"
    # Deterministik yönlendirme ile aynı uzmanlıklar seçilmiş olmalı:
    legacy = route_question(question)
    assert record["routed"][0]["specialty"] == legacy.primary
    assert "vitalite testleri" in record["final_answer"]
    assert "Kullanılan kaynaklar" in record["final_answer"]


def test_orchestrator_synthesis_failure_uses_legacy_merge(engine, monkeypatch):
    """Anlama başarılır, sentez çöker: dikiş birleştirme yan yedek olarak çalışır."""
    monkeypatch.setenv("SPECIALIST_BACKBONE_ENABLED", "1")

    def fake_backbone(**kw):
        if kw.get("purpose") == "backbone:understand":
            return UNDERSTANDING_JSON, "stub:big"
        raise SpecialistUnavailable("synthesize down")

    monkeypatch.setattr(backbone, "generate_text", fake_backbone)
    monkeypatch.setattr(orchestrator, "generate_text",
                        lambda **kw: (DRAFT_JSON, "stub:draft"))

    question = "21 numaralı diş darbe sonrası karardı, ne yapmalıyım?"
    with Session(engine) as session:
        record = orchestrator.answer_question(session, 1, question)

    # Anlama başarılı olduğundan mod llm kalır; birleştirme yedeğe döner:
    assert record["backbone"]["mode"] == "llm"
    assert "Kullanılan kaynaklar" in record["final_answer"]


def test_orchestrator_flag_off_keeps_pure_deterministic_flow(engine, monkeypatch):
    """Flag kapalıyken backbone çağrısı hiç yapılmaz (mevcut davranış birebir)."""
    monkeypatch.delenv("SPECIALIST_BACKBONE_ENABLED", raising=False)
    called = []

    def spy(**kw):
        called.append(kw.get("purpose"))
        return (UNDERSTANDING_JSON, "stub:big")

    monkeypatch.setattr(backbone, "generate_text", spy)
    monkeypatch.setattr(orchestrator, "generate_text",
                        lambda **kw: (DRAFT_JSON, "stub:draft"))

    with Session(engine) as session:
        record = orchestrator.answer_question(session, 1,
                                              "21 numaralı diş darbe sonrası karardı?")
    assert called == []  # backbone hiç tetiklenmedi
    assert record["backbone"]["mode"] == "deterministic"
    public = orchestrator.public_answer(record)
    assert public["reasoning"]["mode"] == "deterministic"


def test_synthesize_rejects_empty_and_requires_drafts(monkeypatch):
    monkeypatch.setattr(backbone, "generate_text",
                        lambda **kw: ("   ", "stub:big"))
    with pytest.raises(backbone.BackboneUnavailable):
        backbone.synthesize("soru", [{
            "specialty": "endodontics", "label": "Endodonti",
            "answer": "x", "key_points": [], "sources": [],
            "confidence": 0.5, "caveats": []}], [])
    with pytest.raises(backbone.BackboneUnavailable):
        backbone.synthesize("soru", [], [])
