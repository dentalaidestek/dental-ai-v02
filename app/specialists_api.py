"""Specialist agents HTTP API (auth-gated; learning tetikleri admin-gated).

Montaj: app.main sonunda app.include_router(specialists_router) (tek satır).
Mevcut auth (get_current_user) ve istek limitleri yeniden kullanılır; /ws/sync ve
mevcut API sözleşmeleri etkilenmez. Tüm uçlar SPECIALIST_AGENTS_ENABLED=0 iken
503 döner (gizli maliyet/kapotansiyel riski yoktur).
"""
from __future__ import annotations

import json
import logging
import os

from fastapi import APIRouter, Body, HTTPException, Request
from fastapi.responses import JSONResponse
from sqlmodel import Session, func, select

logger = logging.getLogger(__name__)

router = APIRouter()


def _agents_enabled() -> bool:
    raw = (os.getenv("SPECIALIST_AGENTS_ENABLED") or "0").strip().lower()
    return raw in {"1", "true", "yes", "on"}


def _daily_ask_limit() -> int:
    try:
        return max(1, min(500, int(os.getenv("SPECIALIST_ASK_DAILY_LIMIT", "40"))))
    except ValueError:
        return 40


def _require_user(request: Request):
    from app.main import get_current_user
    user = get_current_user(request)
    if not user:
        raise HTTPException(status_code=401, detail="Oturum gerekli.")
    return user


def _require_admin(request: Request):
    user = _require_user(request)
    if getattr(user, "role", "") != "ADMIN":
        raise HTTPException(status_code=403, detail="Yönetici yetkisi gerekli.")
    return user


def _session() -> Session:
    from app.main import engine
    return Session(engine, expire_on_commit=False)


@router.post("/specialists/ask")
def ask_specialists(request: Request, body: dict = Body(...)):
    """Uzman ajanlara orkestre edilmiş soru. Auth zorunlu; günlük kullanıcı kotası işler."""
    if not _agents_enabled():
        raise HTTPException(status_code=503, detail="Uzmanlık ajanları bu dağıtımda kapalı.")
    user = _require_user(request)
    question = str(body.get("question") or "").strip()
    if not question or len(question) > 4000:
        raise HTTPException(status_code=422, detail="Soru 1-4000 karakter olmalı.")
    # Türkçe devam (takip) sorusu için yakın konuşma bağlamı (opsiyonel):
    # "Kullanıcı: ...\nAsistan: ..." satır biçimi; son 10 tur önerilir.
    dialogue = str(body.get("dialogue") or "").strip()
    if len(dialogue) > 6000:
        dialogue = dialogue[-6000:]
    from app.specialists.memory import SpecialistConsultation, now
    from datetime import timedelta
    with _session() as session:
        day_start = now().replace(hour=0, minute=0, second=0, microsecond=0)
        used = session.exec(select(func.count(SpecialistConsultation.id)).where(
            SpecialistConsultation.owner_user_id == user.id,
            SpecialistConsultation.created_at >= day_start)).one()
        if int(used or 0) >= _daily_ask_limit():
            raise HTTPException(status_code=429, detail="Günlük uzman soru limitine ulaşıldı.")
    from app.specialists.orchestrator import answer_question, public_answer
    from app.specialists.provider import SpecialistUnavailable
    with _session() as session:
        try:
            record = answer_question(session, user.id, question, dialogue=dialogue)
        except SpecialistUnavailable as exc:
            raise HTTPException(status_code=503, detail=str(exc))
    return public_answer(record)


@router.get("/specialists/status")
def specialists_status(request: Request):
    """Ajan envanteri, paket istatistikleri ve öğrenme durumları."""
    _require_user(request)
    if not _agents_enabled():
        raise HTTPException(status_code=503, detail="Uzmanlık ajanları bu dağıtımda kapalı.")
    from app.specialists import knowledge_pack
    from app.specialists.registry import SPECIALTIES
    from app.specialists.memory import SpecialistLearningState, SpecialistGap
    states: dict[str, object] = {}
    gaps: dict[str, int] = {}
    try:
        with _session() as session:
            for row in session.exec(select(SpecialistLearningState)).all():
                states[row.specialty] = {
                    "cycle": row.cycle, "questions_asked": row.questions_asked,
                    "correct": row.correct, "partial": row.partial, "wrong": row.wrong,
                    "gaps_open": row.gaps_open, "gaps_closed": row.gaps_closed,
                    "last_run_at": row.last_run_at.isoformat() if row.last_run_at else None}
            for row in session.exec(select(SpecialistGap)).all():
                if row.status in {"open", "teaching", "retest"}:
                    gaps[row.specialty] = gaps.get(row.specialty, 0) + 1
    except Exception:
        logger.info("specialists status db unavailable; pack-only response")
    stats = knowledge_pack.pack_stats()
    return {"agents": [
        {"key": key, "label": spec.label, "label_en": spec.label_en,
         "collaborators": list(spec.collaborators),
         "pack_units": stats.get(key, 0),
         "learning": states.get(key), "open_gaps": gaps.get(key, 0)}
        for key, spec in SPECIALTIES.items()]}


@router.get("/specialists/coverage")
def specialists_coverage(request: Request):
    """Bilgi Kapsam Matrisi: DB hücreleri (yoksa paket JSON'u)."""
    _require_user(request)
    if not _agents_enabled():
        raise HTTPException(status_code=503, detail="Uzmanlık ajanları bu dağıtımda kapalı.")
    from app.specialists.memory import SpecialistCoverageCell
    cells = []
    try:
        with _session() as session:
            rows = session.exec(select(SpecialistCoverageCell).order_by(
                SpecialistCoverageCell.specialty, SpecialistCoverageCell.topic).limit(5000)).all()
            cells = [{"specialty": row.specialty, "topic": row.topic,
                      "subtopic_count": row.subtopic_count, "inventoried": row.inventoried,
                      "extracted": row.extracted, "structured": row.structured,
                      "verified": row.verified, "missing": row.missing,
                      "updated_at": row.updated_at.isoformat()} for row in rows]
    except Exception:
        logger.info("coverage db unavailable; serving pack json")
    if cells:
        return {"source": "database", "cells": cells}
    from app.specialists import knowledge_pack
    import os as _os
    path = _os.path.join(knowledge_pack.pack_root(), "coverage_matrix.json")
    if _os.path.isfile(path):
        try:
            with open(path, encoding="utf-8") as handle:
                return {"source": "pack", **json.load(handle)}
        except (OSError, ValueError):
            pass
    return {"source": "empty", "cells": []}


@router.post("/specialists/learning/run")
def specialists_learning_run(request: Request, body: dict = Body(default=None)):
    """Bir öğrenme dilimini kuyruğa atar (admin). Kaynak: mevcut WorkJob kuyruğu."""
    _require_admin(request)
    if not _agents_enabled():
        raise HTTPException(status_code=503, detail="Uzmanlık ajanları bu dağıtımda kapalı.")
    payload = body or {}
    requested = payload.get("specialty")
    from app.specialists.learning_loop import enqueue_learning_slice
    with _session() as session:
        job_id = enqueue_learning_slice(session, specialty=requested,
                                        requested_by_user_id=None)
        session.commit()
    return {"queued": True, "job_id": job_id, "specialty": requested}


@router.post("/specialists/pack/import")
def specialists_pack_import(request: Request):
    """specialists_knowledge paketini kalıcı olarak DB'ye aktarır (admin, idempotent)."""
    _require_admin(request)
    if not _agents_enabled():
        raise HTTPException(status_code=503, detail="Uzmanlık ajanları bu dağıtımda kapalı.")
    from app.specialists.learning_loop import enqueue_pack_import
    with _session() as session:
        job_id = enqueue_pack_import(session)
        session.commit()
    return {"queued": True, "job_id": job_id}


@router.post("/specialists/units/approve")
def specialists_units_approve(request: Request, body: dict = Body(...)):
    """Hekim onayı: bilgi birimini kalıcılaştırır (admin; madde 3+9 kapısı).

    MADDE 3 sözleşmesi: model öğrettiği bilgiyi kendi sınavıyla 'verified'
    yapamaz; kalıcılaşma yalnız insan (hekim) onayıyla olur. Bu uç nokta o
    kapıdır. Gövde: {"unit_ids": [int], "note": "opsiyonel gerekçe"}.
    """
    _require_admin(request)
    if not _agents_enabled():
        raise HTTPException(status_code=503, detail="Uzmanlık ajanları bu dağıtımda kapalı.")
    unit_ids = body.get("unit_ids")
    if not isinstance(unit_ids, list) or not unit_ids:
        raise HTTPException(status_code=422, detail="unit_ids dolu bir liste olmalı.")
    if len(unit_ids) > 200:
        raise HTTPException(status_code=422, detail="Bir istekte en fazla 200 birim.")
    note = str(body.get("note") or "")[:200]
    approver = "admin"
    user = _require_user(request)
    if user is not None:
        approver = f"user:{getattr(user, 'id', '?')}"
    from app.specialists.memory import approve_unit
    approved, skipped = [], []
    with _session() as session:
        for raw_id in unit_ids:
            try:
                unit_id = int(raw_id)
            except (TypeError, ValueError):
                skipped.append({"unit_id": raw_id, "reason": "geçersiz id"})
                continue
            unit, ok = approve_unit(session, unit_id, approver=approver, note=note)
            if not ok:
                skipped.append({"unit_id": unit_id,
                                "reason": "birim yok ya da retired"})
                continue
            approved.append({"unit_id": unit_id, "version": unit.version,
                             "status": unit.status})
        session.commit()
    return {"approved": approved, "skipped": skipped,
            "approver": approver, "note": note}
