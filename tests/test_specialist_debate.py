"""Uzmanlar arası itiraz turu (debate/challenge round) testleri.

Sağlayıcı katmanı stub'lanır (monkeypatch); network çağrısı yapılmaz.
Sınanan davranış:
- bayrak varsayılan kapalı; açık olsa bile <2 taslakta tur çalışmaz,
- itiraz üretimi: geçerli hedef/kaynak filtresi (allowlist dışı itiraz taşınmaz),
- savunma turu: kabul/ret/revize ayrışması ve itiraz eşleştirmesi,
- orkestrasyon: tartışma bölümü final cevaba eklenir, kalıcı kayıt düşer,
- sağlayıcı çöküşünde tartışma sessizce düşer; cevap üretilmeye devam eder.
"""
import json
import sys
from pathlib import Path

import pytest
from sqlmodel import SQLModel, Session, create_engine, select

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.specialists import debate as debate_module
from app.specialists import knowledge_pack, orchestrator
from app.specialists.memory import SPECIALIST_TABLE_MODELS, SpecialistConsultationDebate
from app.specialists.routing import RouteDecision, RouteTarget


class _StubItem:
    """knowledge_pack.KnowledgeItem yerine: bağlam satırı + kaynak üçlüsü."""

    def __init__(self, specialty="endodontics", topic="Travma", statement="",
                 file="Endodonti/a.pdf", section="Travma", page=12,
                 clinical_use=True):
        self.specialty = specialty
        self.topic = topic
        self.subtopic = ""
        self.unit_kind = "definition"
        self.statement = statement or "travmatik nekrozda vitalite testleri teyit edilir"
        self.details = ""
        self.source_file = file
        self.source_section = section
        self.source_page = page
        self.origin = "notes"
        self.clinical_use = clinical_use
        self.is_bibliographic_only = not clinical_use

    def as_context_line(self) -> str:
        return f"{self.source_file} > {self.source_section}, s.{self.source_page}: {self.statement}"

    def citation(self) -> dict:
        return {"file": self.source_file, "section": self.source_section,
                "page": self.source_page, "origin": self.origin}


ENDO_ITEM = _StubItem(specialty="endodontics", file="Endodonti/a.pdf",
                      section="Travma", page=12)
SURGERY_ITEM = _StubItem(specialty="oral_surgery", file="Cerrahi/b.pdf",
                         section="Travma", page=30)

ENDO_DRAFT = {"specialty": "endodontics", "label": "Endodonti",
              "answer": "Travmatik nekrozda vitalite testleri teyit edilir.",
              "key_points": ["travmatik nekrozda vitalite testleri teyit edilir",
                             "devital pulpa kanal tedavisi gerektirir"],
              "sources": [ENDO_ITEM.citation()], "confidence": 0.8, "caveats": [],
              "model": "stub:draft"}
SURGERY_DRAFT = {"specialty": "oral_surgery", "label": "Oral Cerrahi",
                 "answer": "Dentoalveolar travmada mobilite ve perküsyon değerlendirilir.",
                 "key_points": ["dentoalveolar travmada mobilite değerlendirilir"],
                 "sources": [SURGERY_ITEM.citation()], "confidence": 0.7,
                 "caveats": [], "model": "stub:draft"}

OBJECTIONS_JSON = json.dumps({"objections": [
    # Geçerli itiraz: hedef oral_surgery değil ama... (aşağıda hedefler ikinci taslakta)
    {"target": "oral_surgery", "kind": "alternative", "point":
     "kök kırığı da düşünülebilir", "reason": "darbe hikayesi kırık riski taşır",
     "source": {"file": "Endodonti/a.pdf", "section": "Travma", "page": 12}},
    # Geçersiz hedef: böyle uzmanlık bu danışmada yok → atılmalı
    {"target": "orthodontics", "kind": "risk", "point": "geçersiz hedef",
     "reason": "x", "source": {"file": "Endodonti/a.pdf", "section": "Travma", "page": 12}},
    # Allowlist dışı kaynak: uydurma itiraz → atılmalı
    {"target": "oral_surgery", "kind": "missing", "point": "kaynaksız itiraz",
     "reason": "x", "source": {"file": "UYDURMA.pdf", "section": "y", "page": 1}},
    # Geçersiz kind → alternative'e iner
    {"target": "oral_surgery", "kind": "bos_inan", "point":
     "kron kırığı riski var", "reason": "darbe",
     "source": {"file": "Endodonti/a.pdf", "section": "Travma", "page": 12}},
]}, ensure_ascii=False)

CHALLENGE_OBJECTION_POINT = "kök kırığı da düşünülebilir"
RESPONSES_JSON = json.dumps({"responses": [
    {"objection_point": CHALLENGE_OBJECTION_POINT, "verdict": "accepted",
     "reason": "kaynağım riski doğruluyor", "revised_point": ""},
    # Var olmayan itiraza yanıt → atılmalı
    {"objection_point": "hiç sorulmamış itiraz", "verdict": "rejected",
     "reason": "x", "revised_point": ""},
    # Geçersiz verdict → rejected'e iner
    {"objection_point": "kron kırığı riski var", "verdict": "belki",
     "reason": "kısmen", "revised_point": "revize iddia"},
]}, ensure_ascii=False)

DRAFT_JSON = json.dumps({
    "answer": "Travmatik nekrozda vitalite testleri teyit edilir.",
    "key_points": ["travmatik nekrozda vitalite testleri teyit edilir"],
    "sources": [{"file": "Endodonti/a.pdf", "section": "Travma", "page": 12,
                 "origin": "notes"}],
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
    SQLModel.metadata.create_all(engine, tables=[
        model.__table__ for model in SPECIALIST_TABLE_MODELS])
    yield engine
    engine.dispose()
    knowledge_pack._CACHE.reset()


def _two_target_decision() -> RouteDecision:
    return RouteDecision("endodontics", (
        RouteTarget("endodontics", "Endodonti", 2.0, ["test stub"]),
        RouteTarget("oral_surgery", "Oral Cerrahi", 1.0, ["test stub"]),
    ), True)


# ---------------------------------------------------------------------------
# Bayrak ve eşikler
# ---------------------------------------------------------------------------

def test_debate_flag_defaults_off(monkeypatch):
    monkeypatch.delenv("SPECIALIST_DEBATE_ENABLED", raising=False)
    assert debate_module.debate_enabled() is False


def test_challenge_round_requires_at_least_two_drafts(engine, monkeypatch):
    monkeypatch.setenv("SPECIALIST_DEBATE_ENABLED", "1")
    called = {"n": 0}

    def boom(**kw):
        called["n"] += 1
        raise AssertionError("tek taslakla sağlayıcı çağrılmamalı")

    monkeypatch.setattr(debate_module, "generate_text", boom)
    with Session(engine) as session:
        assert debate_module.run_challenge_round(session, "soru", [ENDO_DRAFT]) == []
    assert called["n"] == 0


# ---------------------------------------------------------------------------
# İtiraz turu ayrıştırma ve filtreleme
# ---------------------------------------------------------------------------

def test_challenge_round_filters_targets_sources_and_kinds(engine, monkeypatch):
    monkeypatch.setenv("SPECIALIST_DEBATE_MAX_OBJECTIONS", "6")
    monkeypatch.setattr(debate_module, "generate_text",
                        lambda **kw: (OBJECTIONS_JSON, "stub:debate"))
    monkeypatch.setattr(debate_module, "retrieve_units",
                        lambda *a, **kw: [ENDO_ITEM])
    with Session(engine) as session:
        challenges = debate_module.run_challenge_round(
            session, "21 numaralı diş darbe sonrası karardı",
            [ENDO_DRAFT, SURGERY_DRAFT])
    points = [c["point"] for c in challenges]
    # Geçerli 2 itiraz kalır; geçersiz hedef ve allowlist dışı kaynak atılır:
    assert "kök kırığı da düşünülebilir" in points
    assert "kron kırığı riski var" in points
    assert "geçersiz hedef" not in points
    assert "kaynaksız itiraz" not in points
    # Geçersiz kind alternative'e iner:
    assert next(c for c in challenges if c["point"] == "kron kırığı riski var")["kind"] == "alternative"
    # İtiraz eden ve hedef etiketleri doğru:
    first = challenges[0]
    assert first["challenger"] == "endodontics"
    assert first["target"] == "oral_surgery"
    assert first["source"]["file"] == "Endodonti/a.pdf"


def test_challenge_round_swallows_provider_failure(engine, monkeypatch):
    def boom(**kw):
        from app.specialists.provider import SpecialistUnavailable
        raise SpecialistUnavailable("chain down")
    monkeypatch.setattr(debate_module, "generate_text", boom)
    monkeypatch.setattr(debate_module, "retrieve_units", lambda *a, **kw: [ENDO_ITEM])
    with Session(engine) as session:
        challenges = debate_module.run_challenge_round(
            session, "soru", [ENDO_DRAFT, SURGERY_DRAFT])
    assert challenges == []


# ---------------------------------------------------------------------------
# Savunma turu ayrıştırma ve eşleştirme
# ---------------------------------------------------------------------------

def _sample_challenges() -> list[dict]:
    return [
        {"challenger": "endodontics", "challenger_label": "Endodonti",
         "target": "oral_surgery", "target_label": "Oral Cerrahi",
         "kind": "alternative", "kind_label": "alternatif öneri",
         "point": CHALLENGE_OBJECTION_POINT, "reason": "darbe hikayesi",
         "source": {"file": "Endodonti/a.pdf", "section": "Travma", "page": 12,
                    "origin": "challenger_retrieval"}},
        {"challenger": "endodontics", "challenger_label": "Endodonti",
         "target": "oral_surgery", "target_label": "Oral Cerrahi",
         "kind": "risk", "kind_label": "risk uyarısı",
         "point": "kron kırığı riski var", "reason": "darbe",
         "source": {"file": "Endodonti/a.pdf", "section": "Travma", "page": 12,
                    "origin": "challenger_retrieval"}},
    ]


def test_response_round_parses_verdicts_and_matches_objections(engine, monkeypatch):
    monkeypatch.setattr(debate_module, "generate_text",
                        lambda **kw: (RESPONSES_JSON, "stub:debate"))
    monkeypatch.setattr(debate_module, "retrieve_units", lambda *a, **kw: [SURGERY_ITEM])
    with Session(engine) as session:
        responses = debate_module.run_response_round(
            session, "soru", [ENDO_DRAFT, SURGERY_DRAFT], _sample_challenges())
    by_point = {r["objection_point"]: r for r in responses}
    # Kabul edilen yanıt gerçek itiraza eşleşir:
    assert CHALLENGE_OBJECTION_POINT in by_point
    assert by_point[CHALLENGE_OBJECTION_POINT]["verdict"] == "accepted"
    assert by_point[CHALLENGE_OBJECTION_POINT]["verdict_label"] == "KABUL"
    # Geçersiz verdict rejected'e iner; revize iddia taşınır:
    refined = by_point["kron kırığı riski var"]
    assert refined["verdict"] == "rejected"
    assert refined["revised_point"] == "revize iddia"
    # Var olmayan itiraza yanıt taşınmaz:
    assert "hiç sorulmamış itiraz" not in by_point
    # Yanıt yalnızca itiraz edilen uzmandan gelir:
    assert all(r["specialty"] == "oral_surgery" for r in responses)


def test_response_round_prefix_matching(engine, monkeypatch):
    """Model itirazı kısaltarak aktarırsa en yakın gerçek itiraza eşlenir."""
    short = json.dumps({"responses": [
        {"objection_point": "kök kırığı da", "verdict": "rejected",
         "reason": "kaynak", "revised_point": ""}]}, ensure_ascii=False)
    monkeypatch.setattr(debate_module, "generate_text",
                        lambda **kw: (short, "stub:debate"))
    monkeypatch.setattr(debate_module, "retrieve_units", lambda *a, **kw: [SURGERY_ITEM])
    with Session(engine) as session:
        responses = debate_module.run_response_round(
            session, "soru", [ENDO_DRAFT, SURGERY_DRAFT], _sample_challenges())
    assert responses and responses[0]["objection_point"] == CHALLENGE_OBJECTION_POINT


# ---------------------------------------------------------------------------
# Özet ve final cevaba ekleme
# ---------------------------------------------------------------------------

def test_debate_summary_lines_and_section():
    challenges = _sample_challenges()
    responses = [
        {"specialty": "oral_surgery", "label": "Oral Cerrahi",
         "objection_point": CHALLENGE_OBJECTION_POINT, "verdict": "accepted",
         "verdict_label": "KABUL", "reason": "kaynağım riski doğruluyor",
         "revised_point": ""},
        {"specialty": "oral_surgery", "label": "Oral Cerrahi",
         "objection_point": "kron kırığı riski var", "verdict": "refined",
         "verdict_label": "REVİZE", "reason": "kısmen",
         "revised_point": "revize iddia"},
    ]
    text = debate_module.append_debate_section("Temel cevap.", challenges, responses)
    assert "Uzmanlar arası itiraz turu" in text
    assert "Temel cevap." in text
    assert "Endodonti → Oral Cerrahi" in text
    assert "KABUL" in text and "REVİZE" in text
    assert "revize: revize iddia" in text
    assert "dayanak: Endodonti/a.pdf > Travma, s.12" in text
    # İkinci ekleme bölümü çoğaltmaz:
    assert debate_module.append_debate_section(text, challenges, responses) == text
    # İtiraz yoksa metin değişmez:
    assert debate_module.append_debate_section("Temel cevap.", [], []) == "Temel cevap."


def test_public_debate_view_is_simplified():
    view = debate_module.public_debate_view(_sample_challenges(), [
        {"specialty": "oral_surgery", "label": "Oral Cerrahi",
         "objection_point": CHALLENGE_OBJECTION_POINT, "verdict": "accepted",
         "verdict_label": "KABUL", "reason": "kaynak", "revised_point": ""}])
    assert view[0]["challenger"] == "Endodonti"
    assert view[0]["target"] == "Oral Cerrahi"
    assert view[0]["kind"] == "alternatif öneri"
    assert view[0]["responses"][0]["verdict"] == "KABUL"
    # Ham alan (challenger anahtarları, source dict) kamu görünümünde istenmez:
    assert "source" not in view[0]
    assert "challenger_label" not in view[0]


# ---------------------------------------------------------------------------
# Orkestrasyon entegrasyonu
# ---------------------------------------------------------------------------

def test_orchestrator_debate_off_by_default(engine, monkeypatch):
    monkeypatch.delenv("SPECIALIST_DEBATE_ENABLED", raising=False)
    calls = {"debate": 0}

    def guarded(**kw):
        if str(kw.get("purpose", "")).startswith("debate-"):
            calls["debate"] += 1
            raise AssertionError("bayrak kapalıyken tartışma çağrılmamalı")
        return (DRAFT_JSON, "stub:draft")

    monkeypatch.setattr(orchestrator, "route_question", lambda q, max_targets=3: _two_target_decision())
    monkeypatch.setattr(orchestrator, "generate_text", guarded)
    monkeypatch.setattr(knowledge_pack, "retrieve_multi",
                        lambda *a, **kw: [ENDO_ITEM, SURGERY_ITEM])
    with Session(engine) as session:
        record = orchestrator.answer_question(session, 1, "darbe sonrası kararma")
    assert record["debate"]["mode"] == "off"
    assert record["debate"]["challenges"] == []
    assert "itiraz turu" not in record["final_answer"].lower()
    assert calls["debate"] == 0


def test_orchestrator_debate_on_appends_section_and_persists(engine, monkeypatch):
    monkeypatch.setenv("SPECIALIST_DEBATE_ENABLED", "1")

    def fake_debate_provider(**kw):
        purpose = str(kw.get("purpose", ""))
        if "challenge" in purpose:
            return (OBJECTIONS_JSON, "stub:debate")
        return (RESPONSES_JSON, "stub:debate")

    monkeypatch.setattr(orchestrator, "route_question", lambda q, max_targets=3: _two_target_decision())
    monkeypatch.setattr(orchestrator, "generate_text",
                        lambda **kw: (DRAFT_JSON, "stub:draft"))
    monkeypatch.setattr(knowledge_pack, "retrieve_multi",
                        lambda *a, **kw: [ENDO_ITEM, SURGERY_ITEM])
    # Tartışma modülü kendi ad alanından sağlayıcıyı ve retrieval'ı çağırır:
    monkeypatch.setattr(debate_module, "generate_text", fake_debate_provider)
    monkeypatch.setattr(debate_module, "retrieve_units", lambda *a, **kw: [ENDO_ITEM])

    with Session(engine) as session:
        record = orchestrator.answer_question(session, 7, "21 numaralı diş darbe sonrası karardı")

    assert record["debate"]["mode"] == "on"
    assert record["debate"]["challenges"], "en az bir geçerli itiraz üretilmeli"
    assert record["debate"]["responses"], "savunma turu yanıtları üretilmeli"
    assert "Uzmanlar arası itiraz turu" in record["final_answer"]
    assert "KABUL" in record["final_answer"]
    # Kamu görünümü tartışmayı taşır:
    public = orchestrator.public_answer(record)
    assert public["debate"] and public["debate"][0]["challenger"] == "Endodonti"
    assert public["debate"][0]["responses"], "kabul yanıtı kamu görünümünde görünmeli"
    # Kalıcı tartışma kaydı düşer:
    with Session(engine) as session:
        rows = session.exec(select(SpecialistConsultationDebate)).all()
        assert len(rows) == 1
        assert rows[0].owner_user_id == 7
        saved = json.loads(rows[0].debate_json)
        assert saved["challenges"] and saved["responses"]


def test_orchestrator_debate_provider_failure_keeps_answer(engine, monkeypatch):
    """İtiraz turunda sağlayıcı çökerse: cevap üretilir, tartışma sessizce düşer."""
    monkeypatch.setenv("SPECIALIST_DEBATE_ENABLED", "1")

    def boom(**kw):
        from app.specialists.provider import SpecialistUnavailable
        raise SpecialistUnavailable("chain down")

    monkeypatch.setattr(orchestrator, "route_question", lambda q, max_targets=3: _two_target_decision())
    monkeypatch.setattr(orchestrator, "generate_text",
                        lambda **kw: (DRAFT_JSON, "stub:draft"))
    monkeypatch.setattr(knowledge_pack, "retrieve_multi",
                        lambda *a, **kw: [ENDO_ITEM, SURGERY_ITEM])
    monkeypatch.setattr(debate_module, "generate_text", boom)
    monkeypatch.setattr(debate_module, "retrieve_units", lambda *a, **kw: [ENDO_ITEM])

    with Session(engine) as session:
        # Tam cümle: 'darbe sonrası kararma' parçası takip-sorusu (bağlam
        # gerektiren devam) algılanıp netleştirmeye düşüyordu — bu test
        # sağlayıcı-çökme dayanıklılığını sınar, takip katmanını değil.
        record = orchestrator.answer_question(
            session, 1, "Darbe sonrası dişte kararma neden olur?")

    assert record["debate"]["mode"] == "on_no_objections"
    assert "vitalite testleri" in record["final_answer"]  # cevap sahipsiz kalmaz
