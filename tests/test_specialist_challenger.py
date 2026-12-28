"""Sorgulama Katmanı (Challenger + Arbiter) testleri.

Sağlayıcı katmanı stub'lanır (monkeypatch); network çağrısı yapılmaz.
Sınanan davranış:
- dürüstlük sözleşmesi: kanıtsız 'supported' hükmü cevabı değiştiremez,
  'refuted' itirazlar yanıt metnine girmez, tartışma iddiaları yalnızca niteyler,
- bütçe: soru başına en fazla 2 tartışma çağrısı (sorgulayıcı + hakem),
  itiraz yoksa hakem çağrılmaz, anahtar iddia yoksa sorgulayıcı da çağrılmaz,
- flag kapalıyken davranış öncekiyle birebir aynı kalır (hiç çağrı yapılmaz),
- hata durumunda tartışmasız akışa sorunsuz dönülür (soru sahipsiz kalmaz).
"""
import json
import sys
from pathlib import Path

import pytest
from sqlmodel import SQLModel, Session, create_engine, select

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.specialists import backbone, challenger, knowledge_pack, orchestrator
from app.specialists.memory import SPECIALIST_TABLE_MODELS, SpecialistConsultation
from app.specialists.provider import SpecialistUnavailable
from app.specialists.routing import route_question

QUESTION = "21 numaralı diş darbe sonrası karardı, ne yapmalıyım?"

DRAFT_JSON = json.dumps({
    "answer": "Travmatik nekroz şüphesinde vitalite testleri teyit edilir.",
    "key_points": ["travmatik nekrozda vitalite testleri teyit edilir",
                   "kron kararması tek başına nekroz göstergesi değildir"],
    "sources": [{"file": "Endodonti/a.pdf", "origin": "notes"}],
    "confidence": 0.8, "caveats": []}, ensure_ascii=False)

DRAFT_NO_CLAIMS_JSON = json.dumps({
    "answer": "Cevap metni var ama anahtar iddia listesi boş.",
    "key_points": [], "sources": [], "confidence": 0.5, "caveats": []},
    ensure_ascii=False)

CHALLENGES_JSON = json.dumps({
    "challenges": [
        {"claim": "kron kararması tek başına nekroz göstergesi değildir",
         "challenge": "dur bir dakika: kararma intrapulpal kanama sonrası geçici de olabilir",
         "alternative": "kararma canlılık testiyle doğrulanmadan devital sayılmaz",
         "evidence_hint": "vitalite testi", "severity": "high"},
        {"claim": "travmatik nekrozda vitalite testleri teyit edilir",
         "challenge": "vitalite testleri genç hastalarda yanlış negatif verebilir",
         "alternative": "test bataryası radyograf ile birlikte okunmalı",
         "evidence_hint": "test bataryası", "severity": "BOZUK"},
        {"claim": "   ", "challenge": "boş iddia düşürülmeli", "severity": "low"},
        {"claim": "c4", "challenge": "k4", "severity": "low"},
        {"claim": "c5", "challenge": "k5", "severity": "low"},
    ]}, ensure_ascii=False)

RULINGS_JSON = json.dumps({"rulings": [
    {"index": 0, "verdict": "supported",
     "evidence": "Endodonti > Travma, s.12", "rationale": "kanıt bağlıyor"},
    {"index": 1, "verdict": "supported", "evidence": "",
     "rationale": "kanıt gösterilmedi"},
    {"index": 2, "verdict": "BOZUK_HÜKÜM", "evidence": "", "rationale": "x"},
    {"index": 99, "verdict": "refuted", "evidence": "", "rationale": "aralık dışı"},
    {"index": 3, "verdict": "refuted", "evidence": "", "rationale": "kanıt karşı"},
]}, ensure_ascii=False)

SYNTHESIS_WITH_DEBATE = ("Kron kararması canlılık testiyle doğrulanmadan devital "
                         "sayılmaz; test bataryası radyografla birlikte okunur.\n\n"
                         "Kullanılan kaynaklar:\n- Endodonti > Travma, s.12 (ders notu)")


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


# ---------------------------------------------------------------------------
# Modül sözleşmesi
# ---------------------------------------------------------------------------

def test_challenger_flag_defaults_off(monkeypatch):
    monkeypatch.delenv("SPECIALIST_CHALLENGER_ENABLED", raising=False)
    assert challenger.challenger_enabled() is False


def test_challenge_parsing_contract(monkeypatch):
    """Boş iddia düşer, sayı sınırı uygulanır, severity sözleşmeye oturur."""
    monkeypatch.setattr(challenger, "generate_text",
                        lambda **kw: (CHALLENGES_JSON, "stub:big"))
    challenges, model = challenger.challenge_claims(
        "endodontics", "soru",
        {"key_points": ["k1"], "label": "Endodonti"}, "kanıt bağlamı")
    assert model == "stub:big"
    assert len(challenges) == challenger.MAX_CHALLENGES      # 4: boş iddia düşer, fazlası kesilir
    assert all(c.claim.strip() for c in challenges)
    assert challenges[1].severity == "medium"            # BOZUK → medium
    assert challenges[0].alternative.startswith("kararma")


def test_challenge_skipped_without_key_points(monkeypatch):
    """Anahtar iddiası olmayan taslak sorgulanmaz: sağlayıcı çağrısı yapılmaz."""
    calls = []

    def spy(**kw):
        calls.append(kw.get("purpose"))
        raise AssertionError("çağrılmamalıydı")

    monkeypatch.setattr(challenger, "generate_text", spy)
    challenges, model = challenger.challenge_claims(
        "endodontics", "soru", {"key_points": [], "label": "E"}, "bağlam")
    assert challenges == [] and model == ""
    assert calls == []


def test_arbiter_rulings_and_honesty_pass(monkeypatch):
    """Geçersiz hüküm unresolved olur; kanıtsız supported unresolved'a düşer."""
    monkeypatch.setattr(challenger, "generate_text",
                        lambda **kw: (CHALLENGES_JSON, "stub:big"))
    challenges, _ = challenger.challenge_claims(
        "endodontics", "soru", {"key_points": ["k1"], "label": "E"}, "bağlam")
    monkeypatch.setattr(challenger, "generate_text",
                        lambda **kw: (RULINGS_JSON, "stub:arb"))
    challenges, model = challenger.adjudicate("endodontics", "soru", challenges, "bağlam")
    assert model == "stub:arb"
    verdicts = [c.verdict for c in challenges]
    # [0] kanıtlı supported kalır; [1] kanıtsız supported → unresolved (dürüstlük);
    # [2] geçersiz hüküm → unresolved; [3] kanıtlı refuted kalır.
    assert verdicts[0] == "supported"
    assert verdicts[1] == "unresolved"
    assert verdicts[2] == "unresolved"
    assert verdicts[3] == "refuted"
    assert challenges[0].evidence == "Endodonti > Travma, s.12"


def test_run_challenger_budget_at_most_two_calls(monkeypatch):
    """İtiraz varsa sorgulayıcı+hakem = 2 çağrı; itiraz yoksa yalnızca 1."""
    calls = []

    def fake(**kw):
        calls.append(kw.get("purpose"))
        if kw.get("purpose") == "challenger:endodontics":
            return CHALLENGES_JSON, "stub:challenger"
        return RULINGS_JSON, "stub:arbiter"

    monkeypatch.setattr(challenger, "generate_text", fake)
    outcome = challenger.run_challenger(
        "endodontics", "soru", {"key_points": ["k1"], "label": "E"}, "bağlam")
    assert calls == ["challenger:endodontics", "arbiter:endodontics"]
    assert outcome.model == "stub:arbiter"
    assert len(outcome.challenges) == 4

    # Sorgulayıcı itiraz bulamazsa hakem çağrılmaz (1 çağrı):
    calls.clear()

    def no_challenges(**kw):
        calls.append(kw.get("purpose"))
        return (json.dumps({"challenges": []}), "stub:c")

    monkeypatch.setattr(challenger, "generate_text", no_challenges)
    empty = challenger.run_challenger(
        "endodontics", "soru", {"key_points": ["k1"], "label": "E"}, "bağlam")
    assert calls == ["challenger:endodontics"]
    assert empty.challenges == []


def test_answer_notes_qualify_but_never_invent(monkeypatch):
    """Metne yalnızca niteleme + alternatif + uyarı girer; refuted girmez."""
    monkeypatch.setattr(challenger, "generate_text",
                        lambda **kw: (CHALLENGES_JSON, "stub:c"))
    challenges, _ = challenger.challenge_claims(
        "endodontics", "soru", {"key_points": ["k1"], "label": "E"}, "bağlam")
    monkeypatch.setattr(challenger, "generate_text",
                        lambda **kw: (RULINGS_JSON, "stub:a"))
    challenges, _ = challenger.adjudicate("endodontics", "soru", challenges, "bağlam")
    outcome = challenger.ChallengerOutcome(specialty="endodontics", model="stub:a",
                                   challenges=challenges)
    notes = challenger.answer_notes(outcome)
    assert "Sorgulama ve alternatifler" in notes          # supported bölümü
    assert "Endodonti > Travma, s.12" in notes            # kanıt etiketi taşınır
    assert "Karar verilemeyen itirazlar" in notes        # unresolved → uyarı
    assert "yanlış negatif" in notes                      # kanıtsız supported'ın uyarısı
    assert "k4" in notes                                 # hükümsüzlük → belirsizlik (sessiz düşüş yok)
    assert "k5" not in notes                              # refuted metne girmez
    assert challenger.answer_notes(None) == ""
    assert challenger.warn_caveats(outcome)                  # unresolved uyarı listesi


# ---------------------------------------------------------------------------
# Orkestratör entegrasyonu
# ---------------------------------------------------------------------------

def _draft_provider(calls):
    def fake(**kw):
        calls.append(kw.get("purpose"))
        return (DRAFT_JSON, "stub:draft")
    return fake


def _debate_provider(calls):
    def fake(**kw):
        purpose = kw.get("purpose") or ""
        calls.append(purpose)
        if purpose.startswith("challenger:"):
            return (CHALLENGES_JSON, "stub:challenger")
        if purpose.startswith("arbiter:"):
            return (RULINGS_JSON, "stub:arbiter")
        return (DRAFT_JSON, "stub:draft")
    return fake


def test_orchestrator_challenger_off_behavior_unchanged(engine, monkeypatch):
    """Flag kapalıyken tartışma katmanı hiç tetiklenmez (mevcut davranış birebir)."""
    monkeypatch.delenv("SPECIALIST_CHALLENGER_ENABLED", raising=False)
    monkeypatch.delenv("SPECIALIST_BACKBONE_ENABLED", raising=False)
    calls = []
    monkeypatch.setattr(orchestrator, "generate_text", _draft_provider(calls))

    primary = route_question(QUESTION).primary
    with Session(engine) as session:
        record = orchestrator.answer_question(session, 1, QUESTION)

    assert record["challenger"] is None
    assert "Sorgulama" not in record["final_answer"]
    assert calls == [f"draft:{primary}"]
    public = orchestrator.public_answer(record)
    assert public["challenger"]["enabled"] is False
    assert public["challenger"]["considered"] == 0


def test_orchestrator_challenger_on_legacy_merge(engine, monkeypatch):
    """Tartışma açık + backbone kapalı: dikiş birleştirmede niteleme ve uyarı görünür.

    Dürüstlük: orijinal ana iddia cevaptan SİLİNMEZ — nitelenir.
    """
    monkeypatch.setenv("SPECIALIST_CHALLENGER_ENABLED", "1")
    monkeypatch.delenv("SPECIALIST_BACKBONE_ENABLED", raising=False)
    calls = []
    monkeypatch.setattr(orchestrator, "generate_text", _debate_provider(calls))
    monkeypatch.setattr(challenger, "generate_text", _debate_provider(calls))

    primary = route_question(QUESTION).primary
    with Session(engine) as session:
        record = orchestrator.answer_question(session, 1, QUESTION)

    # Bütçe: taslak + sorgulayıcı + hakem; retrieval yerel (çağrısız):
    assert calls == [f"draft:{primary}", f"challenger:{primary}",
                     f"arbiter:{primary}"]
    assert record["challenger"]["considered"] == 4
    assert len(record["challenger"]["upheld"]) == 1
    assert len(record["challenger"]["unresolved"]) == 2
    assert len(record["challenger"]["refuted"]) == 1
    # Final yanıt orijinal iddiayı korur + sorgulama bölümü ekler:
    assert "vitalite testleri" in record["final_answer"]
    assert "Sorgulama ve alternatifler" in record["final_answer"]
    assert "Karar verilemeyen itirazlar" in record["final_answer"]
    # Denetim kaydı kalıcıdır:
    with Session(engine) as session:
        row = session.exec(select(SpecialistConsultation)).first()
    assert row is not None
    assert "upheld" in (row.challenger_json or "{}")


def test_orchestrator_challenger_failure_falls_back_cleanly(engine, monkeypatch):
    """Tartışma zinciri çökerse soru sahipsiz kalmaz: tartışmasız yanıt verilir."""
    monkeypatch.setenv("SPECIALIST_CHALLENGER_ENABLED", "1")
    monkeypatch.delenv("SPECIALIST_BACKBONE_ENABLED", raising=False)
    calls = []

    def boom(**kw):
        purpose = kw.get("purpose") or ""
        calls.append(purpose)
        if purpose.startswith("challenger:"):
            raise SpecialistUnavailable("chain down")
        return (DRAFT_JSON, "stub:draft")

    monkeypatch.setattr(orchestrator, "generate_text", boom)
    monkeypatch.setattr(challenger, "generate_text", boom)

    primary = route_question(QUESTION).primary
    with Session(engine) as session:
        record = orchestrator.answer_question(session, 1, QUESTION)

    assert record["challenger"] is None
    assert "vitalite testleri" in record["final_answer"]
    assert "Sorgulama" not in record["final_answer"]
    assert f"draft:{primary}" in calls


def test_orchestrator_backbone_synthesize_receives_challenger(engine, monkeypatch):
    """Backbone açık + tartışma açık: sentez payload'ı tartışmayı taşır."""
    monkeypatch.setenv("SPECIALIST_CHALLENGER_ENABLED", "1")
    monkeypatch.setenv("SPECIALIST_BACKBONE_ENABLED", "1")
    seen_prompts = []

    def fake_backbone(**kw):
        seen_prompts.append(kw.get("prompt", ""))
        purpose = kw.get("purpose")
        if purpose == "backbone:understand":
            return (json.dumps({
                "intent": "clinical_answer",
                "specialties": [{"key": "endodontics", "reason": "kron kararması",
                                 "confidence": 0.9}],
                "retrieval_queries": [], "clarification": "", "language": "tr"},
                ensure_ascii=False), "stub:big")
        if purpose == "backbone:synthesize":
            return (SYNTHESIS_WITH_DEBATE, "stub:big")
        raise AssertionError(f"beklenmeyen amaç: {purpose}")

    monkeypatch.setattr(backbone, "generate_text", fake_backbone)
    calls = []
    monkeypatch.setattr(orchestrator, "generate_text", _debate_provider(calls))
    monkeypatch.setattr(challenger, "generate_text", _debate_provider(calls))

    with Session(engine) as session:
        record = orchestrator.answer_question(session, 1, QUESTION)

    assert record["backbone"]["mode"] == "llm"
    assert record["challenger"]["considered"] == 4
    # Sentez promptu tartışma payload'ını içerir (upheld + unresolved, refuted hariç):
    synth_prompt = seen_prompts[-1]
    payload = json.loads(synth_prompt[synth_prompt.find("{"):synth_prompt.rfind("}") + 1])
    assert "challenger" in payload
    assert payload["challenger"]["upheld"]
    assert all("rationale" not in c for c in payload["challenger"]["upheld"])
    assert "refuted" not in payload["challenger"]
    # API görünümü sayı ve hükümleri taşır:
    public = orchestrator.public_answer(record)
    assert public["challenger"]["enabled"] is True
    assert public["challenger"]["considered"] == 4
    assert public["challenger"]["refuted"] == 1
    assert public["challenger"]["upheld"][0]["evidence"] == "Endodonti > Travma, s.12"


def test_synthesize_without_debate_unchanged(monkeypatch):
    """challenger parametresi verilmezse sentez payload'ı öncekiyle birebir aynıdır."""
    seen = []
    monkeypatch.setattr(backbone, "generate_text",
                        lambda **kw: (seen.append(kw.get("prompt")) or
                                      (SYNTHESIS_WITH_DEBATE, "stub:big")))
    drafts = [{"specialty": "endodontics", "label": "Endodonti", "answer": "x",
               "key_points": [], "sources": [], "confidence": 0.5, "caveats": []}]
    backbone.synthesize("soru", drafts, [])
    payload = json.loads(seen[0][seen[0].find("{"):seen[0].rfind("}") + 1])
    assert "challenger" not in payload



def test_orchestrator_uses_one_review_layer_for_multiple_specialists(engine, monkeypatch):
    """Peer-debate wins when enabled; otherwise enabled challenger still reviews once."""
    from app.specialists.routing import RouteDecision, RouteTarget
    from app.specialists.challenger import ChallengerOutcome

    monkeypatch.setattr(orchestrator, "challenger_enabled", lambda: True)
    monkeypatch.setattr(
        orchestrator, "route_question",
        lambda question, max_targets=3: RouteDecision(
            primary="endodontics",
            targets=(
                RouteTarget("endodontics", "Endodonti", 1.0, ["endo"]),
                RouteTarget("restorative", "Restoratif", 0.9, ["restoratif"]),
            ),
            multi=True,
        ),
    )
    monkeypatch.setattr(
        orchestrator, "_build_context",
        lambda specialty_key, queries, runtime_session, **kwargs: (
            "kaynaklı klinik bağlam",
            [{"file": f"{specialty_key}.pdf", "section": "test", "page": 1,
              "origin": "notes", "source_quote": "kaynaklı klinik bağlam"}],
            [],
        ),
    )
    calls = []

    def draft(specialty_key, question, context, citations):
        calls.append(f"draft:{specialty_key}")
        return {
            "specialty": specialty_key,
            "label": specialty_key,
            "answer": f"{specialty_key} değerlendirmesi",
            "key_points": [f"{specialty_key} ana bulgusu"],
            "sources": citations,
            "confidence": 0.8,
            "caveats": [],
            "model": "stub",
        }

    monkeypatch.setattr(orchestrator, "_draft_from_context", draft)
    monkeypatch.setattr(orchestrator, "_legacy_merge", lambda *args, **kwargs: "birleşik cevap")
    monkeypatch.setattr(orchestrator, "_append_sources_section", lambda answer, sources: answer)

    # Multi-specialist peer debate enabled: do not pay for a second challenger chain.
    monkeypatch.setattr(orchestrator.debate_module, "debate_enabled", lambda: True)
    monkeypatch.setattr(
        orchestrator.debate_module, "run_challenge_round",
        lambda *args, **kwargs: calls.append("peer-debate") or [],
    )
    monkeypatch.setattr(
        orchestrator.debate_module, "run_response_round",
        lambda *args, **kwargs: [],
    )

    def unexpected_challenger(*args, **kwargs):
        calls.append("challenger")
        raise AssertionError("peer-debate and challenger must not both run")

    monkeypatch.setattr(
        "app.specialists.challenger.run_challenger", unexpected_challenger
    )
    with Session(engine) as session:
        debate_record = orchestrator.answer_question(session, 1, QUESTION)

    assert calls == ["draft:endodontics", "draft:restorative", "peer-debate"]
    assert debate_record["challenger"] is None
    assert debate_record["debate"]["mode"] == "on_no_objections"

    # With peer-debate disabled, challenger remains available even for multiple drafts.
    calls.clear()
    monkeypatch.setattr(orchestrator.debate_module, "debate_enabled", lambda: False)
    monkeypatch.setattr(
        "app.specialists.challenger.run_challenger",
        lambda *args, **kwargs: calls.append("challenger") or ChallengerOutcome(
            specialty="endodontics", model="stub:challenger", challenges=[]
        ),
    )
    with Session(engine) as session:
        challenger_record = orchestrator.answer_question(session, 1, QUESTION)

    assert calls == ["draft:endodontics", "draft:restorative", "challenger"]
    assert challenger_record["challenger"]["model"] == "stub:challenger"
    assert challenger_record["debate"]["mode"] == "off"
    assert challenger_record["specialties"] == ["endodontics", "restorative"]
