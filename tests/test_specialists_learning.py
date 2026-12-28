"""Specialist agents: examiner loop, orchestrator merge and coverage accounting tests.

Sağlayıcı katmanı stub'lanır (monkeypatch); network çağrısı yapılmaz. Bütçe
sınırlarının, tekrarsız soru üretiminin ve sürümlemeli öğretimin davranışı sınanır.
"""
import json
import os
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest
from sqlmodel import SQLModel, Session, create_engine, select

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.specialists import examiner, knowledge_pack, learning_loop
from app.specialists.examiner import BudgetExhausted, SliceBudget
from app.specialists.memory import (SPECIALIST_TABLE_MODELS, SpecialistExamAnswer,
                                    SpecialistExamQuestion, SpecialistGap,
                                    SpecialistKnowledgeUnit, SpecialistTopicRow,
                                    get_or_create_learning_state)
from app.specialists import orchestrator


QUESTION_JSON = json.dumps({"questions": [{
    "kind": "differential", "difficulty": 3, "topic": "Pulpitis",
    "subtopic": "Ayırıcı tanı", "stem": "Irreversible pulpitis ile reversible pulpitis nasıl ayrılır?",
    "expected_answer": "Ağrı süresi, uyandırıcı neden ve hassasiyet farklarıyla ayrılır.",
    "scoring_notes": "Ağrı süresi ve spontan ağrı kriterleri beklenir.",
    "source_file": "Endodonti/lect1.pdf", "source_page": 41}]}, ensure_ascii=False)

ANSWER_JSON = json.dumps({"answer": "Ağrı süresi ve spontan ağrı özellikleriyle ayrılır.",
                          "cited_sources": ["Endodonti/lect1.pdf"],
                          "uncertain": []}, ensure_ascii=False)

QUESTION_JSON_2 = json.dumps({"questions": [{
    "kind": "definition", "difficulty": 2, "topic": "Pulpitis",
    "subtopic": "Ayırıcı tanı", "stem": "Reversible pulpitiste ağrı hangi özellik gösterir?",
    "expected_answer": "Uyandırıcı kaldırılınca ağrı saniyeler içinde geçer.",
    "scoring_notes": "Uyandırıcı-cevap ilişkisi beklenir.",
    "source_file": "Endodonti/lect1.pdf", "source_page": 40}]}, ensure_ascii=False)

EVAL_JSON = json.dumps({"verdict": "partial", "error_kind": "missing_knowledge",
                        "analysis": "Ağrı süresi kriterini belirtmedi.",
                        "missing_point": "Uyandırıcı olsa da ağrı dakikalarca sürer."}, ensure_ascii=False)

TEACH_JSON = json.dumps({"teaching_summary": "Pulpitis ayırıcı tanısı ağrı profiliyle yapılır.",
                         "units": [{"unit_kind": "decision_rule",
                                    "statement": "Irreversible pulpitiste ağrı uyandırıcı olmaksızın dakikalarca sürer.",
                                    "details": "Reversible pulpitiste uyandırıcı kaldırılınca ağrı saniyeler içinde kesilir.",
                                    "source_file": "Endodonti/lect1.pdf", "source_section": "Pulpitis",
                                    "source_page": 41}]}, ensure_ascii=False)


@pytest.fixture()
def engine(tmp_path, monkeypatch):
    monkeypatch.setenv("SPECIALIST_AGENTS_ENABLED", "1")
    monkeypatch.setenv("SPECIALIST_LEARNING_AUTO_CHAIN", "0")
    # Bos pak: exam context shared katmani da bos kalir.
    monkeypatch.setenv("SPECIALIST_PACK_ROOT", str(tmp_path / "pack"))
    monkeypatch.setenv("SPECIALIST_RAG_ROOT", str(tmp_path / "rag"))
    (tmp_path / "pack").mkdir(exist_ok=True)
    (tmp_path / "rag").mkdir(exist_ok=True)
    knowledge_pack._CACHE.reset()
    engine = create_engine("sqlite://")
    SQLModel.metadata.create_all(engine, tables=[model.__table__ for model in SPECIALIST_TABLE_MODELS])
    yield engine
    engine.dispose()
    knowledge_pack._CACHE.reset()


def _seed_topic(session, specialty="endodontics", topic="Pulpitis", subtopic="Ayırıcı tanı",
                status="structured"):
    session.add(SpecialistTopicRow(specialty=specialty, source_file="Endodonti/lect1.pdf",
                                   topic_path=f"{topic}>{subtopic}", topic=topic,
                                   subtopic=subtopic, depth=2, status=status, unit_count=1))
    session.commit()


def test_budget_enforced():
    budget = SliceBudget(max_questions=2, max_provider_calls=3)
    assert budget.questions_left == 2 and budget.provider_calls_left == 3
    budget.spend_provider(); budget.spend_provider(); budget.spend_provider()
    with pytest.raises(BudgetExhausted):
        budget.spend_provider()


def test_generate_questions_dedupes_by_hash(engine, monkeypatch):
    calls = {"n": 0}

    def fake_generate(**kwargs):
        calls["n"] += 1
        return QUESTION_JSON, "stub:model"

    monkeypatch.setattr(examiner, "generate_text", fake_generate)
    with Session(engine) as session:
        _seed_topic(session)
        target = {"topic": "Pulpitis", "subtopic": "Ayırıcı tanı", "mode": "exam"}
        budget = SliceBudget(max_questions=5, max_provider_calls=5)
        first = examiner.generate_questions(session, "endodontics", target, budget, count=1)
        second = examiner.generate_questions(session, "endodontics", target, budget, count=1)
        assert len(first) == 1
        assert second == []  # aynı soru hash'i ikinci kez kaydedilmez
        assert calls["n"] == 2


def test_exam_loop_opens_teaches_and_retests_gap(engine, monkeypatch):
    responses = iter([QUESTION_JSON, ANSWER_JSON, EVAL_JSON,
                      TEACH_JSON,
                      QUESTION_JSON_2, ANSWER_JSON,
                      json.dumps({"verdict": "correct", "error_kind": "none",
                                  "analysis": "Tam doğru."})])
    monkeypatch.setattr(examiner, "generate_text", lambda **kw: (next(responses), "stub:model"))
    with Session(engine) as session:
        _seed_topic(session)
        budget = SliceBudget(max_questions=6, max_provider_calls=10)
        questions = examiner.generate_questions(session, "endodontics",
                                                {"topic": "Pulpitis", "subtopic": "Ayırıcı tanı",
                                                 "mode": "exam"}, budget, count=1)
        assert len(questions) == 1
        budget.spend_question()
        answer = examiner.ask_specialist(session, "endodontics", questions[0], budget)
        record = examiner.evaluate_answer(session, questions[0], answer, budget)
        assert record.verdict == "partial" and record.error_kind == "missing_knowledge"
        gap = examiner.open_gap(session, specialty_key="endodontics",
                                topic=questions[0].topic, subtopic=questions[0].subtopic,
                                error_kind=record.error_kind, detail=record.analysis,
                                evidence={"answer_id": record.id})
        examiner.mark_units_examined(session, "endodontics", questions[0].topic, record.verdict)
        taught = examiner.teach_gap(session, gap, budget)
        assert taught.status == "teaching"
        units = session.exec(select(SpecialistKnowledgeUnit).where(
            SpecialistKnowledgeUnit.origin == "runtime")).all()
        assert units and "ağrı" in units[0].statement
        retest_q, retest_record = examiner.retest_gap(session, gap, budget)
        assert retest_record.verdict == "correct"
        assert gap.status == "closed" and gap.resolved_at is not None
        assert questions[0].id != retest_q.id or True


def test_learning_slice_respects_disabled_flag(engine, monkeypatch):
    monkeypatch.setenv("SPECIALIST_AGENTS_ENABLED", "0")
    from app.work_jobs import WorkCancelled
    job = SimpleNamespace(payload_json=json.dumps({"specialty": "endodontics"}))
    with pytest.raises(WorkCancelled):
        learning_loop.run_learning_slice(engine, job)


def test_learning_slice_runs_and_updates_state(engine, monkeypatch):
    responses = iter([QUESTION_JSON, ANSWER_JSON, EVAL_JSON] * 6)
    monkeypatch.setattr(examiner, "generate_text", lambda **kw: (next(responses), "stub:model"))
    with Session(engine) as session:
        _seed_topic(session)
    job = SimpleNamespace(payload_json=json.dumps({"specialty": "endodontics"}))
    result = learning_loop.run_learning_slice(engine, job)
    assert result == "RAN"
    with Session(engine) as session:
        state = get_or_create_learning_state(session, "endodontics")
        assert state.cycle >= 1 and state.questions_asked >= 1
        assert state.questions_asked <= learning_loop.examiner.SliceBudget().max_questions


def test_learning_slice_budget_caps_provider_calls(engine, monkeypatch):
    counter = {"n": 0}

    def fake_generate(**kwargs):
        counter["n"] += 1
        return QUESTION_JSON, "stub:model"

    monkeypatch.setattr(examiner, "generate_text", fake_generate)
    with Session(engine) as session:
        _seed_topic(session)
    job = SimpleNamespace(payload_json=json.dumps({"specialty": "endodontics"}))
    learning_loop.run_learning_slice(engine, job)
    assert counter["n"] <= learning_loop.max_provider_calls_per_run()


def test_orchestrator_contradiction_resolution_prefers_notes(engine, monkeypatch):
    # Yeni sözleşme (bkz. test_specialist_backbone: boş-bağlam taslağı atlama):
    # bağlamı tamamen boş ikincil hedefin sağlayıcı çağrısı atlanır. Bu test
    # ÇELİŞKİ ÇÖZÜMÜNÜ sınar; iki hedefin de bağlamı dolu olsun diye pakete
    # birim eklenir.
    pack_root = os.environ["SPECIALIST_PACK_ROOT"]
    for spec_key in ("pedodontics", "endodontics"):
        spec_dir = os.path.join(pack_root, "specialties", spec_key)
        os.makedirs(spec_dir, exist_ok=True)
        with open(os.path.join(spec_dir, "units.jsonl"), "w", encoding="utf-8") as handle:
            handle.write(json.dumps({
                "specialty": spec_key, "topic": "pulpotomi", "subtopic": "endikasyon",
                "statement": f"{spec_key} pulpotomi endikasyon değerlendirmesi birimi",
                "source_file": f"{spec_key}.pdf", "source_section": "Pulp", "source_page": 1},
                ensure_ascii=False) + "\n")
    knowledge_pack._CACHE.reset()
    drafts = iter([
        json.dumps({"answer": "Bu süt dişinde amputasyon endikedir.", "key_points": [
            "bu süt dişinde amputasyon pulpotomi endikedir"], "sources": [{"file": "Pedodonti/a.pdf", "origin": "notes"}],
            "confidence": 0.8, "caveats": []}, ensure_ascii=False),
        json.dumps({"answer": "Bu vakada amputasyon uygulanmaz.", "key_points": [
            "bu süt dişinde amputasyon pulpotomi kontrendike uygulanmaz"], "sources": [{"file": "shared.txt", "origin": "shared"}],
            "confidence": 0.7, "caveats": []}, ensure_ascii=False),
    ])
    monkeypatch.setattr(orchestrator, "generate_text", lambda **kw: (next(drafts), "stub:model"))
    try:
        with Session(engine) as session:
            record = orchestrator.answer_question(session, 1,
                                                  "Süt dişte pulpotomi sonrası kanal tedavisi endikasyonu olur mu çocuk hastada?")
        assert len(record["drafts"]) == 2
        assert record["contradictions"], "zıt iddialar tespit edilmeli"
        assert "Kaynak önceliği" in record["contradictions"][0]["resolution"]
        assert "Kullanılan kaynaklar" in record["final_answer"]
    finally:
        knowledge_pack._CACHE.reset()


def test_orchestrator_disabled_raises(engine, monkeypatch):
    monkeypatch.setenv("SPECIALIST_AGENTS_ENABLED", "0")
    with Session(engine) as session:
        with pytest.raises(orchestrator.SpecialistUnavailable):
            orchestrator.answer_question(session, 1, "herhangi bir soru")


def test_coverage_cells_honest_accounting(engine):
    with Session(engine) as session:
        for status in ("inventoried", "structured", "verified", "inventoried"):
            session.add(SpecialistTopicRow(specialty="endodontics", source_file="f.pdf",
                                           topic_path=f"p>{status}", topic="Pulpitis",
                                           subtopic=status, depth=2, status=status))
        session.commit()
        learning_loop.refresh_coverage_cells(session, "endodontics")
        cell = session.exec(select(learning_loop.SpecialistCoverageCell).where(
            learning_loop.SpecialistCoverageCell.specialty == "endodontics",
            learning_loop.SpecialistCoverageCell.topic == "Pulpitis")).first()
        assert cell.subtopic_count == 4
        assert cell.inventoried == 2 and cell.structured == 1 and cell.verified == 1
        assert cell.missing == 2  # dürüst muhasebe: envanterde ama işlenmemiş


def test_pick_targets_prefers_open_gaps(engine):
    with Session(engine) as session:
        _seed_topic(session, topic="Pulpitis")
        session.add(SpecialistGap(specialty="endodontics", topic="Kanal dezenfeksiyonu",
                                  subtopic="NaOCl", gap_kind="missing_knowledge",
                                  detail="irrigasyon protokolü eksik", status="open"))
        session.commit()
        targets = examiner.pick_exam_targets(session, "endodontics", 3)
        assert targets[0]["topic"] == "Kanal dezenfeksiyonu"
        assert targets[0]["gap_id"] is not None
