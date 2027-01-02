"""Klinik Arkadaşım — motorla saf soru-cevap ekranı (tur 6, 2027-01-02).

Sahibin emri: "bu motor için web sitesi kısmı ... klinik arkadaşım görünüm
ekranını yani mesaj kutusu görünüm ekranını kodla; senin sorduğun sorular,
motorun verdiği cevaplar gözüksün; başka da bir şey gözükmesin KAYNAK
DAHİL; o uzantıdan ben de manuel test edeceğim."

Sözleşme:
- GET /klinik-arkadas  → SADECE mesaj kutusu görünümü (giriş zorunlu).
- POST /api/klinik-arkadas/ask {question, history} → motorun tam hattı:
  yönlendirme + hasta dili + devam sorusu çözümleme (dialogue) + retrieval
  (tur-4 kalite filtreleri) + taslak + sentez. Yanıtta YALNIZ metin ve
  netleştirme bayrağı döner — kaynak listesi sunucuda kayıtta kalır,
  ekrana ASLA girmez (kaynak dahil başka bir şey gözükmez).
- Devam sorusu anlama (turkish_followup): geçmiş konuşma 'Kullanıcı/Asistan'
  biçiminde motora verilir; 'bunu özetle' gibi göndermeler önceki konuya
  çözümlenir; bağlamsız göndermede motor netleştirme sorusu sorar —
  bu soru DA motorun mesajı olarak görünür.
- Günlük kota: /specialists/ask ile AYNI havuz (SpecialistConsultation).
"""
from __future__ import annotations

import logging
import re

from fastapi import APIRouter, Body, HTTPException, Request
from fastapi.responses import JSONResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from pathlib import Path

logger = logging.getLogger(__name__)

router = APIRouter()

# Template dizini app.main ile AYNI kökten gelir (app/templates). Denetim
# 2027-01-02: parents[1] (repo kökü) kullanılıyordu, klinik_arkadas.html ise
# app/templates/ içinde yaşıyor → GET /klinik-arkadas TemplateNotFoundError
# (500) veriyordu; e2e yalnız POST /ask'ı sınadığı için kaçtı.
_templates = Jinja2Templates(
    directory=Path(__file__).resolve().parents[0] / "templates")

# Sohbet geçmişinin motora taşınacak en büyük kısmı (bant genişliği disiplini).
_MAX_HISTORY_TURNS = 6
_MAX_QUESTION_CHARS = 4000

_SOURCES_SECTION_RE = re.compile(
    r"\n*Kullanılan kaynaklar:\s*\n?.*$", re.DOTALL)
_BIBLIOGRAPHY_NOTE_RE = re.compile(r"\n*BİBLİYOGRAFİK KAYIT ONLY.*$", re.DOTALL)


def _strip_sources(answer: str) -> str:
    """Kaynak listesini ekrandan kaldırır (sunucuda kayıtta KALIR)."""
    text = _SOURCES_SECTION_RE.sub("", answer or "")
    text = _BIBLIOGRAPHY_NOTE_RE.sub("", text)
    return text.strip()


def _dialogue_from_history(history) -> str:
    """İstemci geçmişini motorun anlayacağı 'Kullanıcı/Asistan' metnine çevirir.

    turkish_followup çözümlemesi bu biçimi bekler (devam_sorusu_testleri
    senaryolarıyla birebir). Yalnız son N tur taşınır.
    """
    if not isinstance(history, list):
        return ""
    lines: list[str] = []
    for item in history[-_MAX_HISTORY_TURNS:]:
        if not isinstance(item, dict):
            continue
        content = str(item.get("content") or "").strip()
        if not content:
            continue
        role = str(item.get("role") or "user")
        speaker = "Kullanıcı" if role == "user" else "Asistan"
        lines.append(f"{speaker}: {content[:1200]}")
    return "\n".join(lines)


def _daily_ask_limit() -> int:
    from app.specialists_api import _daily_ask_limit as _limit
    return _limit()


@router.get("/klinik-arkadas")
def klinik_arkadas_page(request: Request):
    from app.main import get_current_user
    user = get_current_user(request)
    if not user:
        return RedirectResponse("/login", status_code=303)
    return _templates.TemplateResponse(
        request=request, name="klinik_arkadas.html", context={"user": user})


@router.post("/api/klinik-arkadas/ask")
def klinik_arkadas_ask(request: Request, body: dict = Body(...)):
    from app.main import get_current_user
    user = get_current_user(request)
    if not user:
        return JSONResponse({"ok": False, "error": "oturum"}, status_code=401)
    from app.specialists.orchestrator import (
        answer_question, agents_enabled)
    if not agents_enabled():
        raise HTTPException(status_code=503,
                            detail="Motor bu dağıtımda kapalı.")
    question = str(body.get("question") or "").strip()
    if not question or len(question) > _MAX_QUESTION_CHARS:
        raise HTTPException(status_code=422,
                            detail="Soru 1-4000 karakter olmalı.")
    dialogue = _dialogue_from_history(body.get("history"))

    # Oturum sürekliliği (denetim turu, madde 5): istemci geçmişi yoksa
    # sunucudaki son danışma kayıtlarından dialogue kurulur — sayfa yenilense
    # bile 'bunu özetle' göndermeleri bağlamsız netleştirmeye düşmez.
    if not dialogue.strip():
        from app.main import Session, engine as _engine
        from app.specialists.session_context import server_dialogue_fallback
        try:
            with Session(_engine) as _ctx_session:
                dialogue = server_dialogue_fallback(_ctx_session, user.id)
        except Exception:
            logger.exception("server dialogue fallback failed")
            dialogue = ""

    # Günlük kota: /specialists/ask ile aynı havuz (tek motor, tek hesap).
    from app.specialists.memory import SpecialistConsultation, now
    from sqlmodel import select, func
    from app.main import Session, engine
    with Session(engine) as session:
        day_start = now().replace(hour=0, minute=0, second=0, microsecond=0)
        used = session.exec(select(func.count(SpecialistConsultation.id)).where(
            SpecialistConsultation.owner_user_id == user.id,
            SpecialistConsultation.created_at >= day_start)).one()
        if int(used or 0) >= _daily_ask_limit():
            raise HTTPException(status_code=429,
                                detail="Günlük soru limitine ulaşıldı.")

    from app.specialists.provider import SpecialistUnavailable
    # Görsel kanıt (madde 8): istemci isteğe bağlı hekim-onaylı röntgen
    # bulgusu taşıyabilir; doğrulama orchestrator'da (vision_context) yapılır.
    vision_evidence = body.get("vision") or None
    if vision_evidence is not None and not isinstance(vision_evidence, list):
        vision_evidence = None
    try:
        with SessionLocal() as session:
            record = answer_question(session, user.id, question,
                                     dialogue=dialogue,
                                     vision_evidence=vision_evidence)
    except SpecialistUnavailable as exc:
        raise HTTPException(status_code=503, detail=str(exc))
    answer = _strip_sources(record.get("final_answer") or "")
    return {
        "ok": True,
        "answer": answer,
        "clarification": bool(record.get("clarification")),
    }


def SessionLocal():
    """answer_question çağrısı için kısa ömürlü oturum üretir."""
    from app.main import Session, engine
    return Session(engine)
