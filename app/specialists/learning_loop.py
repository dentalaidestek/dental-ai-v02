"""Bounded continuous learning loop for specialist agents.

WorkJob kuyruğu üzerinden çalışır (kind=SPECIALIST_LEARNING_SLICE). Kontrolsüz
polling/sürekli API çağrısı YOKTUR: her dilim, kuyruğa atılmış bir iş kadar çalışır
ve dilim başına soru/provider üst sınırlarını (env) aşamaz. auto-chain yalnız açık
eksik kaldıysa ve SPECIALIST_LEARNING_AUTO_CHAIN=1 ise bir sonraki dilimi kuyruğa atar.

Döngü adımı (examiner ile):
hedef seçimi -> (gerekirse öğretim) -> soru üretimi -> uzmanı sına -> değerlendir
-> hata sınıflandır -> eksikse öğret -> tekrar sınav -> durum güncelle.
Her adım kalıcıdır; süreç yeniden başlatıldığında kaldığı yerden devam eder.
"""
from __future__ import annotations

import json
import logging

from sqlmodel import Session

from app.specialists import examiner
from app.specialists.memory import (SpecialistCoverageCell, SpecialistGap, SpecialistLearningState,
                                    get_or_create_learning_state)
from app.specialists.provider import (SpecialistUnavailable, auto_chain_enabled, agents_enabled,
                                      max_provider_calls_per_run, max_questions_per_run)
from app.specialists.registry import SPECIALTIES

logger = logging.getLogger(__name__)

LEARNING_JOB_KIND = "SPECIALIST_LEARNING_SLICE"
PACK_IMPORT_JOB_KIND = "SPECIALIST_PACK_IMPORT"


def enqueue_learning_slice(session, *, specialty: str | None = None,
                           requested_by_user_id: int | None = None) -> int:
    """Bir öğrenme dilimi kuyruğa atılır (admin tetiklemeli)."""
    from app.work_jobs import enqueue
    return enqueue(session, kind=LEARNING_JOB_KIND, resource_type="SPECIALIST",
                   resource_id=0,
                   payload={"specialty": specialty, "requested_by": requested_by_user_id})


def enqueue_pack_import(session) -> int:
    """specialists_knowledge paketini veritabanına aktaran kalıcı iş."""
    from app.work_jobs import enqueue
    return enqueue(session, kind=PACK_IMPORT_JOB_KIND, resource_type="SPECIALIST",
                   resource_id=0, payload={})


def _next_specialty(session) -> str:
    """En az çalıştırılmış uzmanlığı seç (round-robin değil; iş yüküne göre)."""
    from sqlmodel import select
    states = {state.specialty: state for state in session.exec(
        select(SpecialistLearningState)).all()}
    best, best_key = None, None
    for key in SPECIALTIES:
        state = states.get(key)
        runs = (state.questions_asked or 0) if state else 0
        if best is None or runs < best:
            best, best_key = runs, key
    return best_key or "general_dentistry"


def run_learning_slice(engine, job) -> str:
    """WorkJob işleyicisi: bir uzmanlık için tek bir bütçeli öğrenme dilimi."""
    if not agents_enabled():
        from app.work_jobs import WorkCancelled
        raise WorkCancelled("SPECIALIST_AGENTS_DISABLED")
    try:
        payload = json.loads(job.payload_json or "{}")
    except (ValueError, TypeError):
        payload = {}
    specialty_key = payload.get("specialty") or None
    budget = examiner.SliceBudget(
        max_questions=max_questions_per_run(),
        max_provider_calls=max_provider_calls_per_run())

    with Session(engine, expire_on_commit=False) as session:
        if not specialty_key:
            specialty_key = _next_specialty(session)
        if specialty_key not in SPECIALTIES:
            specialty_key = "general_dentistry"
        state = get_or_create_learning_state(session, specialty_key)
        state.cycle += 1
        targets = examiner.pick_exam_targets(session, specialty_key,
                                             count=min(budget.questions_left, 4))
        summary = {"specialty": specialty_key, "cycle": state.cycle, "targets": [],
                   "generated": 0, "asked": 0, "correct": 0, "partial": 0, "wrong": 0,
                   "gaps_opened": 0, "gaps_closed": 0, "budget_left": budget.provider_calls_left}
        session.add(state)
        session.commit()

        for target in targets:
            if budget.questions_left <= 0 or budget.provider_calls_left < 3:
                break
            try:
                mode = target.get("mode", "exam")
                if mode == "teach_first" and target.get("gap_id"):
                    gap = session.get(SpecialistGap, target["gap_id"])
                    if gap is not None and gap.status == "open":
                        examiner.teach_gap(session, gap, budget)
                        session.commit()
                questions = examiner.generate_questions(
                    session, specialty_key, target, budget,
                    count=1 if mode in {"retest", "teach_first"} else 2)
                summary["generated"] += len(questions)
                session.commit()
                for question_row in questions:
                    if budget.questions_left <= 0 or budget.provider_calls_left < 2:
                        break
                    budget.spend_question()
                    summary["asked"] += 1
                    answer_text = examiner.ask_specialist(session, specialty_key,
                                                          question_row, budget)
                    record = examiner.evaluate_answer(session, question_row,
                                                      answer_text, budget)
                    summary[record.verdict if record.verdict in summary else "wrong"] += 1
                    examiner.mark_units_examined(session, specialty_key,
                                                 question_row.topic, record.verdict)
                    if record.verdict in {"wrong", "partial"}:
                        gap = examiner.open_gap(
                            session, specialty_key=specialty_key, topic=question_row.topic,
                            subtopic=question_row.subtopic, error_kind=record.error_kind,
                            detail=record.analysis or "eksik/yanlış cevap",
                            evidence={"question_id": question_row.id,
                                      "answer_id": record.id,
                                      "missing_point": record.analysis})
                        summary["gaps_opened"] += 1
                        if budget.provider_calls_left >= 2 and budget.questions_left >= 1:
                            budget.spend_question()
                            examiner.retest_gap(session, gap, budget)
                            if gap.status == "closed":
                                summary["gaps_closed"] += 1
                    session.commit()
                summary["targets"].append({"topic": target["topic"], "mode": mode})
            except (SpecialistUnavailable, examiner.BudgetExhausted) as exc:
                logger.info("learning slice step skipped specialty=%s topic=%s reason=%s",
                            specialty_key, target.get("topic"), type(exc).__name__)
                session.rollback()
                continue

        state.questions_generated += summary["generated"]
        state.questions_asked += summary["asked"]
        state.correct += summary["correct"]
        state.partial += summary["partial"]
        state.wrong += summary["wrong"]
        state.provider_calls += (budget.max_provider_calls - budget.provider_calls_left)
        state.gaps_open += summary["gaps_opened"]
        state.gaps_closed += summary["gaps_closed"]
        from app.specialists.memory import now
        state.last_run_at = now()
        session.add(state)
        refresh_coverage_cells(session, specialty_key)
        session.commit()

    remaining_gaps = _open_gap_count(engine, specialty_key)
    if auto_chain_enabled() and remaining_gaps > 0:
        with Session(engine) as session:
            enqueue_learning_slice(session, specialty=specialty_key)
            session.commit()
    return "RAN" if summary["asked"] else "IDLE"


def _open_gap_count(engine, specialty_key: str) -> int:
    from sqlmodel import select, func
    with Session(engine) as session:
        return int(session.exec(select(func.count(SpecialistGap.id)).where(
            SpecialistGap.specialty == specialty_key,
            SpecialistGap.status.in_(("open", "teaching", "retest")))).one() or 0)


def run_pack_import(engine, job) -> str:
    """specialists_knowledge paketini DB'ye aktarır (idempotent): konu satırları + bilgi birimleri."""
    if not agents_enabled():
        from app.work_jobs import WorkCancelled
        raise WorkCancelled("SPECIALIST_AGENTS_DISABLED")
    import json as _json
    import os
    from sqlmodel import select
    from app.specialists import knowledge_pack
    from app.specialists.memory import SpecialistTopicRow, SpecialistKnowledgeUnit, now
    pack_root = knowledge_pack.pack_root()
    imported_topics = imported_units = 0
    with Session(engine, expire_on_commit=False) as session:
        inventory_path = os.path.join(pack_root, "topic_inventory.json")
        if os.path.isfile(inventory_path):
            try:
                with open(inventory_path, encoding="utf-8") as handle:
                    inventory = _json.load(handle)
            except (OSError, ValueError):
                inventory = []
            for entry in inventory:
                existing = session.exec(select(SpecialistTopicRow).where(
                    SpecialistTopicRow.specialty == entry.get("specialty", ""),
                    SpecialistTopicRow.source_file == entry.get("source_file", ""),
                    SpecialistTopicRow.topic_path == entry.get("topic_path", "")).limit(1)).first()
                if existing is None:
                    session.add(SpecialistTopicRow(
                        specialty=entry.get("specialty", ""),
                        source_file=entry.get("source_file", ""),
                        topic_path=entry.get("topic_path", ""),
                        topic=entry.get("topic", ""),
                        subtopic=entry.get("subtopic", ""),
                        depth=int(entry.get("depth") or 1),
                        status=entry.get("status", "inventoried"),
                        note=entry.get("note", "")))
                    imported_topics += 1
        for specialty_key in knowledge_pack.pack_stats():
            from app.specialists.memory import unit_key
            for item in knowledge_pack.notes_units(specialty_key):
                key = unit_key(item.specialty, item.topic, item.subtopic,
                               item.unit_kind, item.statement)
                existing = session.exec(select(SpecialistKnowledgeUnit).where(
                    SpecialistKnowledgeUnit.knowledge_key == key).limit(1)).first()
                if existing is None:
                    session.add(SpecialistKnowledgeUnit(
                        specialty=item.specialty, knowledge_key=key, topic=item.topic,
                        subtopic=item.subtopic, unit_kind=item.unit_kind,
                        statement=item.statement, details=item.details,
                        source_file=item.source_file, source_section=item.source_section,
                        source_page=item.source_page, origin="notes", status="draft"))
                    imported_units += 1
        for specialty_key in SPECIALTIES:
            refresh_coverage_cells(session, specialty_key)
        session.commit()
    logger.info("specialist pack import topics=%s units=%s", imported_topics, imported_units)
    return f"IMPORTED topics={imported_topics} units={imported_units}"


def refresh_coverage_cells(session, specialty_key: str) -> None:
    """Kapsam matrisi hücrelerini gerçek sayaçlardan yeniden hesaplar (dürüst muhasebe)."""
    from sqlmodel import select
    from app.specialists.memory import SpecialistTopicRow, now
    spec = SPECIALTIES.get(specialty_key)
    if spec is None:
        return
    topics = session.exec(select(SpecialistTopicRow).where(
        SpecialistTopicRow.specialty == specialty_key).order_by(
        SpecialistTopicRow.source_file, SpecialistTopicRow.topic_path).limit(5000)).all()
    by_topic: dict[str, dict[str, int]] = {}
    for row in topics:
        cell = by_topic.setdefault(row.topic, {"subtopic_count": 0, "inventoried": 0,
                                               "extracted": 0, "structured": 0, "verified": 0,
                                               "missing": 0})
        cell["subtopic_count"] += 1
        if row.status == "inventoried":
            cell["inventoried"] += 1
            cell["missing"] += 1
        elif row.status == "extracted":
            cell["extracted"] += 1
        elif row.status == "structured":
            cell["structured"] += 1
        elif row.status == "verified":
            cell["verified"] += 1
        elif row.status == "failed":
            cell["missing"] += 1
    for topic, counts in by_topic.items():
        existing = session.exec(select(SpecialistCoverageCell).where(
            SpecialistCoverageCell.specialty == specialty_key,
            SpecialistCoverageCell.topic == topic).limit(1)).first()
        if existing is None:
            existing = SpecialistCoverageCell(specialty=specialty_key, topic=topic)
            session.add(existing)
        existing.subtopic_count = counts["subtopic_count"]
        existing.inventoried = counts["inventoried"]
        existing.extracted = counts["extracted"]
        existing.structured = counts["structured"]
        existing.verified = counts["verified"]
        existing.missing = counts["missing"]
        existing.updated_at = now()
        session.add(existing)
    session.flush()
