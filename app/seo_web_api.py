"""SEO denetim uçları: panel raporu + editörde canlı analiz.

Yönetim panelindeki 'SEO Uyumu' ekranını ve editör/sihirbazdaki anlık
denetim düğmelerini besler. Rapor seo_analyzer'ın yüzde puanlı kontrol
listesidir; site analizi her çağrıda güncel içerikten taze paket üretilerek
yapılır (yayın gerekmez).

Kimlik/sahiplik ve CSRF kuralları site_web_api ile aynıdır; ortak
yardımcılar oradan yeniden kullanılır.
"""

from __future__ import annotations

import json
from typing import Optional

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from sqlmodel import Session, select

from app import seo_analyzer, site_builder, site_web_api
from app.site_web_models import SitePost, SiteProject

router = APIRouter()

engine = None      # bind() içinde main modülünden set edilir
templates = None
_main = None       # app.main modülü (dairesel içe aktarma yerine referans)


def bind(main_mod) -> None:
    """main modülünden motor/şablon referanslarını al (kayıt deseni)."""
    global engine, templates, _main
    engine = getattr(main_mod, "engine")
    templates = getattr(main_mod, "templates")
    _main = main_mod


def _user_or_redirect(request: Request):
    user = _main.get_current_user(request)
    if not user:
        return None, RedirectResponse("/login", status_code=303)
    return user, None


def _render_page(request: Request, name: str, status_code: int = 200, **context):
    context.setdefault("user", _main.get_current_user(request))
    return templates.TemplateResponse(request=request, name=name, context=context, status_code=status_code)


def _site_with_content(session: Session, user) -> Optional[tuple[SiteProject, dict]]:
    site = site_web_api._owned_site(session, user)
    if site is None:
        return None
    content = json.loads(site.content_json or "{}")
    content["template_id"] = site.template_id
    return site, content


def _site_posts(session: Session, site_id: int) -> list[SitePost]:
    return session.exec(
        select(SitePost).where(SitePost.site_project_id == site_id).order_by(SitePost.id.desc())
    ).all()


def _fresh_report(session: Session, site: SiteProject, content: dict) -> dict:
    """İçerikten taze paket üretip site raporunu döndürür (yazma yok)."""
    posts = _site_posts(session, site.id)
    bundle = site_builder.render_bundle(site, content, posts)
    return seo_analyzer.analyze_site(content, bundle)


# ---------------------------------------------------------------------------
# Panel raporu.
# ---------------------------------------------------------------------------

@router.get("/web-sitem/seo", response_class=HTMLResponse)
def seo_report_page(request: Request):
    user, redirect = _user_or_redirect(request)
    if redirect:
        return redirect
    with Session(engine) as s:
        found = _site_with_content(s, user)
        if not found:
            return RedirectResponse("/web-sitem", status_code=303)
        site, content = found
        report = _fresh_report(s, site, content)
        post_reports = [
            (post, seo_analyzer.analyze_post(post.title, post.body_text, post.excerpt or ""))
            for post in _site_posts(s, site.id)
        ]
        return _render_page(
            request, "seo_report.html",
            site=site, report=report, post_reports=post_reports,
        )


@router.get("/web-sitem/seo/puan")
def seo_score_json(request: Request):
    """Panel kartı için hafif JSON: sadece puan ve özet."""
    user = _main.get_current_user(request)
    if not user:
        return JSONResponse({"error": "oturum"}, status_code=401)
    with Session(engine) as s:
        found = _site_with_content(s, user)
        if not found:
            return JSONResponse({"error": "site"}, status_code=404)
        site, content = found
        report = _fresh_report(s, site, content)
        return JSONResponse({
            "ok": True,
            "score": report["score"],
            "grade": report["grade"],
            "level": report["level"],
            "counts": report["counts"],
        })


# ---------------------------------------------------------------------------
# Editörde canlı analiz (kaydetmeden).
# ---------------------------------------------------------------------------

@router.post("/web-sitem/seo/analiz")
async def seo_live_site_analysis(request: Request):
    """İçerik düzenleme formunun anlık değerleri -> site SEO raporu."""
    user = _main.get_current_user(request)
    if not user:
        return JSONResponse({"error": "oturum"}, status_code=401)
    if not site_web_api._same_origin(request):
        return JSONResponse({"error": "kaynak"}, status_code=403)
    try:
        payload = json.loads((await request.body()).decode("utf-8"))
        if not isinstance(payload, dict):
            raise ValueError
    except Exception:
        return JSONResponse({"error": "form"}, status_code=400)
    with Session(engine) as s:
        found = _site_with_content(s, user)
        if not found:
            return JSONResponse({"error": "site"}, status_code=404)
        site, content = found

        # Formdaki anlık değerleri mevcut içeriğin üzerine bindir (kaydetme).
        clip = site_web_api._clip
        if clip(payload.get("site_name"), 80):
            content["site_name"] = clip(payload.get("site_name"), 80)
        hero = content.setdefault("hero", {})
        if clip(payload.get("hero_title"), 120):
            hero["title"] = clip(payload.get("hero_title"), 120)
        content["about_text"] = clip(payload.get("about_text"), 4000) or content.get("about_text", "")
        contact = content.setdefault("contact", {})
        for field in ("phone", "email", "address", "city", "district"):
            if field in payload:
                contact[field] = clip(payload.get(field), 200)
        seo = content.setdefault("seo", {})
        if clip(payload.get("seo_title"), 120):
            seo["title"] = clip(payload.get("seo_title"), 120)
        if clip(payload.get("seo_description"), 300):
            seo["description"] = clip(payload.get("seo_description"), 300)
        hours = [
            {"days": clip(row.get("days"), 60), "time": clip(row.get("time"), 40)}
            for row in (payload.get("hours") or [])
            if isinstance(row, dict) and clip(row.get("days"), 60) and clip(row.get("time"), 40)
        ]
        if hours:
            content["hours"] = hours[:7]
        reviews = [
            {"author": clip(row.get("author"), 80), "text": clip(row.get("text"), 600)}
            for row in (payload.get("reviews") or [])
            if isinstance(row, dict) and clip(row.get("author"), 80) and clip(row.get("text"), 600)
        ]
        if reviews:
            content["reviews"] = reviews[:3]
        known = {item["key"]: item for item in site_builder.SERVICE_CATALOG}
        services = []
        for row in payload.get("services") or []:
            if isinstance(row, dict) and known.get((row.get("key") or "").strip()):
                base = known[(row.get("key") or "").strip()]
                services.append({"key": base["key"], "title": base["title"],
                                 "description": clip(row.get("description"), 800) or base["default"]})
        if services:
            content["services"] = services

        report = _fresh_report(s, site, content)
        return JSONResponse({"ok": True, "report": report})


@router.post("/web-sitem/seo/yazi-analiz")
async def seo_live_post_analysis(request: Request):
    """Blog editörünün anlık değerleri -> yazı SEO raporu."""
    user = _main.get_current_user(request)
    if not user:
        return JSONResponse({"error": "oturum"}, status_code=401)
    if not site_web_api._same_origin(request):
        return JSONResponse({"error": "kaynak"}, status_code=403)
    try:
        payload = json.loads((await request.body()).decode("utf-8"))
        if not isinstance(payload, dict):
            raise ValueError
    except Exception:
        return JSONResponse({"error": "form"}, status_code=400)
    title = site_web_api._clip(payload.get("title"), 180)
    body = str(payload.get("body_text") or "")[:20000]
    excerpt = site_web_api._clip(payload.get("excerpt"), 300)
    keyword = site_web_api._clip(payload.get("keyword"), 120)
    if not title and not body:
        return JSONResponse({"error": "Başlık veya içerik gerekli."}, status_code=400)
    report = seo_analyzer.analyze_post(title, body, excerpt, keyword)
    return JSONResponse({"ok": True, "report": report})
