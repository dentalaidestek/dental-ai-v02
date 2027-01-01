"""Hekim Web Sitesi: sihirbaz, yönetim paneli, blog, alan adı ve yönetici aksiyonları.

Akış: hekim şablon seçer -> içerik profilden prefilled olur -> AI anlatı
metinlerini yazar (AI yoksa güvenli varsayılanlar) -> düzenler -> yayınlar
(/s/slug anında yayında) -> dilersen .com siparişi verir -> dekont yükler ->
yönetici onayı -> domain kaydı -> site kendi alan adında servis edilir.

Olgusal alanlar (telefon/adres/unvan) profilden kelimesi kelimesine kopyalanır
ve kullanıcı tarafından düzeltilebilir; LLM yalnızca serbest metin üretir.
Mobil V60 (NativeWebSitem) üç uç bekler: /site/overview, /site/appointments,
/site/appointments/{id}/status — bu modül onları sağlar.
"""

from __future__ import annotations

import json
import os
import re
import secrets
import threading
from functools import partial
from typing import Optional

from anyio import to_thread

from fastapi import APIRouter, Depends, File, Form, Request, UploadFile
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse, Response
from sqlmodel import Session, select

from app import object_storage, site_builder, site_host
from app.ai_provider import ask_ai
from app.clinic_network_models import ClinicProfile
from app.execution import on_loop
from app.site_builder import _utcnow_naive as _utcnow
from app.site_web_models import DomainOrder, SiteAppointment, SiteEvent, SitePost, SiteProject, SiteViewDaily

router = APIRouter()

engine = None          # register() içinde main modülünden set edilir
templates = None
_main = None           # app.main modülü (dairesel içe aktarma yerine referans)

RECEIPT_MAX_BYTES = 8 * 1024 * 1024
RECEIPT_ALLOWED_MIME = {"image/jpeg": ".jpg", "image/png": ".png", "image/webp": ".webp", "application/pdf": ".pdf"}

STATUS_TR = {
    "DRAFT": "Taslak", "PUBLISHED": "Yayında", "SUSPENDED": "Askıya alındı",
    "NONE": "Yok", "ORDERED": "Sipariş verildi", "PAYMENT_SUBMITTED": "Ödeme bildirildi",
    "APPROVED": "Ödeme onaylandı", "ACTIVE": "Alan adı yayında", "REJECTED": "Reddedildi",
    "PENDING_PAYMENT": "Ödeme bekleniyor", "REGISTERED": "Kayıt tamamlandı",
}


def domain_price_try() -> int:
    try:
        return max(0, int(os.getenv("SITE_DOMAIN_PRICE_TRY", "1450")))
    except ValueError:
        return 1450


def dns_target() -> str:
    return (os.getenv("SITE_DNS_TARGET", "") or "").strip().lower()


def _same_origin(request: Request) -> bool:
    if request.headers.get("sec-fetch-site") == "cross-site":
        return False
    origin = (request.headers.get("origin") or "").strip()
    if not origin:
        return True
    from urllib.parse import urlparse

    try:
        return urlparse(origin).netloc.lower() == (request.headers.get("host") or "").lower()
    except Exception:
        return False


def _user_or_redirect(request: Request):
    user = _main.get_current_user(request)
    if not user:
        return None, RedirectResponse("/login", status_code=303)
    return user, None


def _owned_site(session: Session, user) -> Optional[SiteProject]:
    return session.exec(select(SiteProject).where(SiteProject.user_id == user.id)).first()


def _has_active_clinic(session: Session, user) -> bool:
    """V74: kullanıcının AKTİF ClinicProfile kaydı var mı?"""
    if user is None:
        return False
    row = session.exec(
        select(ClinicProfile).where(
            ClinicProfile.owner_user_id == user.id,
            ClinicProfile.is_active == True,  # noqa: E712
        )
    ).first()
    return row is not None


def _content_with_live_clinic(session: Session, site: SiteProject, user) -> dict:
    """V74: içeriği okurken has_clinic'i ClinicProfile'dan tazele.

    V73 bayrağı yalnız kurulumda yazılıyordu; eski sitelerde alan yoktu ve
    kullanıcı klinik kaydı açsa bile editör 'Görsellerim'i gizliyordu.
    Contentteki değer asla kalıcı yazılmaz (okuma anında tazelenir).
    """
    content = json.loads(site.content_json or "{}")
    return site_builder.refresh_has_clinic(content, _has_active_clinic(session, user))


def _clip(value, max_len: int) -> str:
    return re.sub(r"\s+", " ", str(value or "").strip())[:max_len]


def _audit(session, site: SiteProject, user, action: str, detail: Optional[dict] = None) -> None:
    role = "ADMIN" if (user is not None and getattr(user, "role", "") == "ADMIN") else "USER"
    session.add(SiteEvent(
        site_project_id=site.id,
        actor_user_id=getattr(user, "id", None),
        actor_role=role,
        action=action,
        detail_json=json.dumps(detail or {}, ensure_ascii=False)[:2000],
    ))


def _record_site_updated(session: Session, site: SiteProject, action: str):
    """V93: site içeriği değişti realtime işaretleyicisi (SITE_UPDATED).

    Mobil 'Web Sitem' ekranı odak-yenilemesi yerine bu olayla tazelenir;
    web panelinden veya başka bir cihazdan yapılan kayıt/yayın/yazı
    değişiklikleri anında yansır. Kayıt commit'e kadar flush edilir; yayını
    çağıran uç (commit sonrası) yapar.
    """
    return _main._record_realtime_event(
        session, site.user_id, "SITE_UPDATED", "site", site.id,
        {"site_id": site.id, "action": action},
    )


def _publish_site_event(event) -> None:
    """Committed olayı realtime hattına ver (sync/threadpool uçları için)."""
    if event is not None:
        on_loop(_main._publish_realtime_event, event)


async def _publish_site_event_async(event) -> None:
    """async def uçları için: on_loop (anyio.from_thread.run) YALNIZCA worker
    thread içinden çağrılabilir — ASGI event loop üzerindeki async uçlarda
    yayın bir worker thread'e taşınır (AnyIO kısıtı; doğrudan çağrı
    RuntimeError verir). Commit'ten sonra çağrılır, gecikme yaratmaz."""
    if event is not None:
        await to_thread.run_sync(partial(on_loop, _main._publish_realtime_event, event))


def _render_page(request: Request, name: str, status_code: int = 200, **context):
    context.setdefault("user", _main.get_current_user(request))
    return templates.TemplateResponse(request=request, name=name, context=context, status_code=status_code)


def _publish_site(session: Session, site: SiteProject, user) -> SiteProject:
    """İçerikten statik paket üret, DB'ye yaz ve önbelleği düşür."""
    content = json.loads(site.content_json or "{}")
    content["template_id"] = site.template_id
    if getattr(user, "profile_photo_path", None):
        content["photo_url"] = f"/s/{site.slug}/foto"
    else:
        content.pop("photo_url", None)
    posts = session.exec(
        select(SitePost).where(SitePost.site_project_id == site.id).order_by(SitePost.id.desc())
    ).all()
    bundle = site_builder.render_bundle(site, content, posts)
    site.content_json = json.dumps(content, ensure_ascii=False)
    site.bundle_json = json.dumps(bundle, ensure_ascii=False)
    site.bundle_version = (site.bundle_version or 1) + 1
    if site.status != "PUBLISHED":
        site.published_at = _utcnow()
    site.status = "PUBLISHED"
    site.updated_at = _utcnow()
    session.add(site)
    session.commit()
    session.refresh(site)
    site_host.invalidate_bundle_cache(site.id)
    return site


def _preview_response(session: Session, site: SiteProject, path: str = "") -> Response:
    """Sahibine güncel içeriği anında göster (yayın durumu aranmaz)."""
    content = json.loads(site.content_json or "{}")
    content["template_id"] = site.template_id
    posts = session.exec(
        select(SitePost).where(SitePost.site_project_id == site.id).order_by(SitePost.id.desc())
    ).all()
    bundle = site_builder.render_bundle(site, content, posts)
    headers = dict(site_host._HEADERS_BASE)
    return site_host._serve_file(bundle, path, headers={**headers, "Cache-Control": "no-store"})


def _seo_score(content: dict, site: SiteProject, posts_published: int) -> tuple[int, str]:
    """İçerik dolgunluğuna dayalı 0-100 SEO sağlığı skoru ve A-D harf notu."""
    score = 0
    if (content.get("site_name") or "").strip():
        score += 5
    hero = content.get("hero") or {}
    if len((hero.get("title") or "").strip()) >= 3:
        score += 10
    if len((hero.get("subtitle") or "").strip()) >= 30:
        score += 10
    if len((content.get("about_text") or "").strip()) >= 120:
        score += 15
    services = content.get("services") or []
    score += min(len(services) * 4, 16)
    if content.get("hours"):
        score += 8
    contact = content.get("contact") or {}
    if (contact.get("phone") or "").strip():
        score += 10
    if (contact.get("address") or "").strip() or (contact.get("city") or "").strip():
        score += 8
    if ((content.get("seo") or {}).get("description") or "").strip():
        score += 8
    if posts_published:
        score += min(posts_published * 4, 8)
    if site.domain_status == "ACTIVE":
        score += 2
    score = max(0, min(score, 100))
    grade = "A" if score >= 85 else "B" if score >= 70 else "C" if score >= 55 else "D"
    return score, grade


# ---------------------------------------------------------------------------
# Herkese açık: yol tabanlı site sunumu (/s/{slug}).
# ---------------------------------------------------------------------------

@router.get("/s/{slug}")
def site_preview_home(slug: str):
    with Session(engine) as s:
        site = site_host._get_site_by_slug(s, slug)
        if not site:
            return HTMLResponse("Site bulunamadı.", status_code=404, headers={"Cache-Control": "no-store"})
        return site_host.serve_site_response(s, site, "", preview_mode=True)


@router.get("/s/{slug}/{file_path:path}")
def site_preview_file(slug: str, file_path: str):
    with Session(engine) as s:
        site = site_host._get_site_by_slug(s, slug)
        if not site:
            return HTMLResponse("Site bulunamadı.", status_code=404, headers={"Cache-Control": "no-store"})
        if file_path == "foto":
            return site_host._serve_profile_photo(s, site)
        # Site görselleri: /s/{slug}/g/{anahtar} — taslakken de servis edilir;
        # mobil blok editörü ve ön izleme yayın öncesi de görsel gösterir.
        if file_path.startswith("g/") and "/" not in file_path[2:]:
            return site_host.serve_site_asset(site, file_path[2:])
        return site_host.serve_site_response(s, site, file_path, preview_mode=True)


# ---------------------------------------------------------------------------
# Herkese açık: siteden gelen randevu talebi (yol önizleme + özel domain).
# ---------------------------------------------------------------------------

_APPOINT_RATE_MAX = 5
_APPOINT_RATE_WINDOW = 60.0
_appoint_lock = threading.Lock()
_appoint_seen: dict[str, list] = {}


def _appointment_rate_ok(key: str) -> bool:
    import time

    now = time.monotonic()
    with _appoint_lock:
        hits = [t for t in _appoint_seen.get(key, []) if now - t < _APPOINT_RATE_WINDOW]
        if len(hits) >= _APPOINT_RATE_MAX:
            _appoint_seen[key] = hits
            return False
        hits.append(now)
        _appoint_seen[key] = hits
        if len(_appoint_seen) > 4096:
            _appoint_seen.pop(next(iter(_appoint_seen)))
    return True


def _save_appointment(session: Session, site: SiteProject, payload: dict, client_key: str) -> JSONResponse:
    if site.status != "PUBLISHED":
        return JSONResponse({"ok": False, "error": "Randevu formu şu an açık değil."}, status_code=404)
    if not _appointment_rate_ok(client_key):
        return JSONResponse({"ok": False, "error": "Çok fazla deneme; lütfen bir süre sonra tekrar deneyin."}, status_code=429)
    name = _clip(payload.get("name"), 120)
    phone = _clip(payload.get("phone"), 32)
    if len(name) < 2:
        return JSONResponse({"ok": False, "error": "Adınızı yazın."}, status_code=400)
    if not re.search(r"[0-9]{6,}", phone.replace(" ", "")):
        return JSONResponse({"ok": False, "error": "Geçerli bir telefon yazın."}, status_code=400)
    appointment = SiteAppointment(
        site_project_id=site.id,
        name=name,
        phone=phone,
        topic=_clip(payload.get("topic"), 120),
        note=_clip(payload.get("note"), 1000) or None,
        status="NEW",
    )
    session.add(appointment)
    _audit(session, site, None, "APPOINTMENT_RECEIVED", {"name": name})
    session.commit()
    return JSONResponse({"ok": True})


@router.post("/s/{slug}/randevu")
async def site_appointment_submit(slug: str, request: Request):
    try:
        payload = json.loads((await request.body()).decode("utf-8"))
        if not isinstance(payload, dict):
            raise ValueError
    except Exception:
        return JSONResponse({"ok": False, "error": "Form okunamadı."}, status_code=400)
    with Session(engine) as s:
        site = site_host._get_site_by_slug(s, slug)
        if not site:
            return JSONResponse({"ok": False, "error": "Site bulunamadı."}, status_code=404)
        client = (request.client.host if request.client else "unknown") + "|" + slug
        return _save_appointment(s, site, payload, client)


# ---------------------------------------------------------------------------
# Sihirbaz ve panel.
# ---------------------------------------------------------------------------

@router.get("/web-sitem", response_class=HTMLResponse)
def site_panel_page(request: Request):
    user, redirect = _user_or_redirect(request)
    if redirect:
        return redirect
    with Session(engine) as s:
        site = _owned_site(s, user)
        if site is None:
            expert = s.exec(select(_main.ExpertProfile).where(_main.ExpertProfile.user_id == user.id)).first()
            meta = s.exec(select(_main.UserAccountMeta).where(_main.UserAccountMeta.user_id == user.id)).first()
            return _render_page(
                request, "site_wizard.html",
                templates_by_id=site_builder.TEMPLATES,
                services=site_builder.SERVICE_CATALOG,
                profile_ready=bool(expert),
                suggested_name=(expert.institution if expert and expert.institution else None),
                professional_title=(meta.professional_title if meta else None),
            )
        order = s.exec(
            select(DomainOrder).where(DomainOrder.site_project_id == site.id).order_by(DomainOrder.id.desc())
        ).first()
        posts = s.exec(
            select(SitePost).where(SitePost.site_project_id == site.id).order_by(SitePost.id.desc())
        ).all()
        events = s.exec(
            select(SiteEvent).where(SiteEvent.site_project_id == site.id).order_by(SiteEvent.id.desc()).limit(12)
        ).all()
        views_7d, views_total = site_host.site_view_totals(engine, site.id)
        return _render_page(
            request, "site_panel.html",
            site=site, order=order, posts=posts, events=events,
            status_tr=STATUS_TR, price_try=domain_price_try(),
            views_7d=views_7d, views_total=views_total,
        )


@router.post("/web-sitem/olustur")
def site_create(request: Request, template_id: str = Form("klinik"), service_keys: str = Form("")):
    user, redirect = _user_or_redirect(request)
    if redirect:
        return redirect
    if not _same_origin(request):
        return HTMLResponse("İstek kaynağı doğrulanamadı.", status_code=403)
    template_id = (template_id or "klinik").strip()
    if template_id not in site_builder.TEMPLATES:
        template_id = "klinik"
    chosen_keys = [k.strip() for k in (service_keys or "").split(",") if k.strip()]
    with Session(engine) as s:
        if _owned_site(s, user) is not None:
            return RedirectResponse("/web-sitem", status_code=303)
        expert = s.exec(select(_main.ExpertProfile).where(_main.ExpertProfile.user_id == user.id)).first()
        meta = s.exec(select(_main.UserAccountMeta).where(_main.UserAccountMeta.user_id == user.id)).first()
        clinic = s.exec(
            select(ClinicProfile).where(
                ClinicProfile.owner_user_id == user.id,
                ClinicProfile.is_active == True,  # noqa: E712
            )
        ).first()
        content = site_builder.prefill_content(
            user=user,
            expert_profile=expert,
            clinic_profile=clinic,
            professional_title=(meta.professional_title if meta else None),
            template_id=template_id,
            service_keys=chosen_keys or None,
        )
        # AI anlatı metinleri; erişilemezse güvenli varsayılanlarla devam edilir.
        content, ai_ok = site_builder.ai_enhance_content(_ask, content)
        slug = site_builder.unique_site_slug(s, user.display_name or user.username)
        site = SiteProject(
            user_id=user.id,
            slug=slug,
            template_id=template_id,
            content_json=json.dumps(content, ensure_ascii=False),
            ai_text_ok=ai_ok,
            status="DRAFT",
        )
        s.add(site)
        s.commit()
        s.refresh(site)
        _audit(s, site, user, "SITE_CREATED", {"template": template_id, "ai_texts": ai_ok})
        s.commit()
    return RedirectResponse("/web-sitem", status_code=303)


def _ask(prompt, response_schema=None):
    """Gemini anlatı metinleri; anahtar yoksa hemen hata verir (çağıran yakalar)."""
    return ask_ai(prompt, response_schema=response_schema)


@router.post("/web-sitem/ai-yenile")
async def site_ai_regenerate(request: Request):
    user = _main.get_current_user(request)
    if not user:
        return JSONResponse({"error": "oturum"}, status_code=401)
    if not _same_origin(request):
        return JSONResponse({"error": "kaynak"}, status_code=403)
    if not os.getenv("GEMINI_API_KEY"):
        return JSONResponse({"error": "AI metinleri şu an kullanılamıyor (sunucu anahtarı tanımlı değil)."}, status_code=503)
    with Session(engine, expire_on_commit=False) as s:
        site = _owned_site(s, user)
        if not site:
            return JSONResponse({"error": "site"}, status_code=404)
        content = json.loads(site.content_json or "{}")
        content, ai_ok = site_builder.ai_enhance_content(_ask, content)
        site.content_json = json.dumps(content, ensure_ascii=False)
        site.ai_text_ok = ai_ok
        site.updated_at = _utcnow()
        s.add(site)
        _audit(s, site, user, "AI_TEXTS_REGENERATED", {"ai_texts": ai_ok})
        site_event = _record_site_updated(s, site, "AI_REGENERATED")
        s.commit()
    await _publish_site_event_async(site_event)
    return JSONResponse({"ok": True, "ai_texts": ai_ok})


# ---------------------------------------------------------------------------
# İçerik düzenleme (panel JS'i JSON gönderir).
# ---------------------------------------------------------------------------

@router.get("/web-sitem/duzenle", response_class=HTMLResponse)
def site_edit_page(request: Request):
    user, redirect = _user_or_redirect(request)
    if redirect:
        return redirect
    with Session(engine) as s:
        site = _owned_site(s, user)
        if not site:
            return RedirectResponse("/web-sitem", status_code=303)
        content = json.loads(site.content_json or "{}")
        return _render_page(
            request, "site_edit.html",
            site=site, content=content,
            templates_by_id=site_builder.TEMPLATES,
            services=site_builder.SERVICE_CATALOG,
            ai_available=bool(os.getenv("GEMINI_API_KEY")),
            notice=request.query_params.get("ai"),
        )


def _apply_content_update(site: SiteProject, payload: dict) -> dict:
    """Panel/mobil içerik güncellemesini uygular ve güncel content sözlüğünü döner.

    Web formu ve mobil editör aynı alanları gönderir; tek yerde doğrulanır:
    olgusal alanlar kırpılır, hizmetler katalogdan bilinen anahtarlarla
    eşleşir, saat/soru-cevap satırları temizlenir.
    """
    content = json.loads(site.content_json or "{}")
    contact = content.setdefault("contact", {})
    social = content.setdefault("social", {})
    seo = content.setdefault("seo", {})
    hero = content.setdefault("hero", {})

    site_name = _clip(payload.get("site_name"), 80) or content.get("site_name", "")
    if site_name:
        content["site_name"] = site_name
    hero["title"] = _clip(payload.get("hero_title"), 120) or hero.get("title", site_name)
    hero["subtitle"] = _clip(payload.get("hero_subtitle"), 300) or hero.get("subtitle", "")
    hero["cta_label"] = _clip(payload.get("cta_label"), 40) or hero.get("cta_label", "Randevu Al")
    content["about_title"] = _clip(payload.get("about_title"), 80) or "Hakkımızda"
    content["about_text"] = _clip(payload.get("about_text"), 4000) or content.get("about_text", "")
    contact["phone"] = _clip(payload.get("phone"), 32)
    contact["email"] = _clip(payload.get("email"), 120)
    contact["address"] = _clip(payload.get("address"), 300)
    contact["city"] = _clip(payload.get("city"), 60)
    contact["district"] = _clip(payload.get("district"), 60)
    social["instagram"] = _clip(payload.get("instagram"), 200)
    social["whatsapp"] = _clip(payload.get("whatsapp"), 200)
    seo["title"] = _clip(payload.get("seo_title"), 120) or seo.get("title", site_name)
    seo["description"] = _clip(payload.get("seo_description"), 300) or seo.get("description", "")
    content["analytics_id"] = _clip(payload.get("analytics_id"), 30)

    hours = []
    for row in payload.get("hours") or []:
        if isinstance(row, dict):
            days, time = _clip(row.get("days"), 60), _clip(row.get("time"), 40)
            if days and time:
                hours.append({"days": days, "time": time})
    content["hours"] = hours[:7]
    reviews = []
    for row in payload.get("reviews") or []:
        if isinstance(row, dict):
            author, text = _clip(row.get("author"), 80), _clip(row.get("text"), 600)
            if author and text:
                reviews.append({"author": author, "text": text})
    content["reviews"] = reviews[:3]

    template_id = (payload.get("template_id") or site.template_id or "").strip()
    if template_id in site_builder.TEMPLATES:
        site.template_id = template_id
    known = {item["key"]: item for item in site_builder.SERVICE_CATALOG}
    cleaned_services = []
    for row in payload.get("services") or []:
        if not isinstance(row, dict):
            continue
        base = known.get((row.get("key") or "").strip())
        if not base:
            continue
        desc = _clip(row.get("description"), 800) or base["default"]
        cleaned_services.append({"key": base["key"], "title": base["title"], "description": desc})
    if cleaned_services:
        content["services"] = cleaned_services
    # V69: blog bölümü kaldırma/geri ekleme anahtarı. Yazılar SILINMEZ; yalnızca
    # sitede bölüm görünür/lüğü değişir. Eksik alan = dokunma (geriye uyumluluk);
    # true/false dışındaki değerler yok sayılır. Paket bu anahtara göre render edilir.
    if "show_blog" in payload:
        content["show_blog"] = bool(payload.get("show_blog"))
    # V73: klinik görselleri — en fazla 10 adet; her biri /s/{slug}/g/{anahtar}
    # biçiminde gelmelidir (mobil yükleyici aynen bu adresi döndürür). Klinik
    # işareti olmayan sitelerde alan yok sayılır; sıra korunur.
    if "gallery" in payload:
        raw_gallery = payload.get("gallery")
        if not isinstance(raw_gallery, list):
            raw_gallery = []
        slug = site.slug
        keys: list[str] = []
        for row in raw_gallery[:10]:
            key = site_builder.asset_key_from_url(str(row or ""))
            if key and key not in keys:
                keys.append(key)
        content["gallery"] = keys
    # V74: blog'daki show_blog tarzı anahtar — eksik alan = dokunma (geriye
    # uyumluluk), true/false dışı yok sayılır. Fotoğraflar silinmez.
    if "show_gallery" in payload:
        content["show_gallery"] = bool(payload.get("show_gallery"))
    return content


@router.post("/web-sitem/duzenle-kaydet")
async def site_edit_save(request: Request):
    user = _main.get_current_user(request)
    if not user:
        return JSONResponse({"error": "oturum"}, status_code=401)
    if not _same_origin(request):
        return JSONResponse({"error": "kaynak"}, status_code=403)
    try:
        payload = json.loads((await request.body()).decode("utf-8"))
        if not isinstance(payload, dict):
            raise ValueError
    except Exception:
        return JSONResponse({"error": "form"}, status_code=400)
    with Session(engine, expire_on_commit=False) as s:
        site = _owned_site(s, user)
        if not site:
            return JSONResponse({"error": "site"}, status_code=404)
        content = _apply_content_update(site, payload)
        site.content_json = json.dumps(content, ensure_ascii=False)
        site.updated_at = _utcnow()
        s.add(site)
        _audit(s, site, user, "CONTENT_UPDATED", {"template": site.template_id})
        site_event = _record_site_updated(s, site, "CONTENT_SAVED")
        s.commit()
    await _publish_site_event_async(site_event)
    return JSONResponse({"ok": True})


@router.post("/web-sitem/yayinla")
async def site_publish(request: Request):
    user = _main.get_current_user(request)
    if not user:
        return JSONResponse({"error": "oturum"}, status_code=401)
    if not _same_origin(request):
        return JSONResponse({"error": "kaynak"}, status_code=403)
    with Session(engine, expire_on_commit=False) as s:
        site = _owned_site(s, user)
        if not site:
            return JSONResponse({"error": "site"}, status_code=404)
        _publish_site(s, site, user)
        slug = site.slug
        _audit(s, site, user, "SITE_PUBLISHED", {"bundle_version": site.bundle_version})
        site_event = _record_site_updated(s, site, "PUBLISHED")
        s.commit()
    await _publish_site_event_async(site_event)
    return JSONResponse({"ok": True, "preview_url": f"/s/{slug}"})


@router.get("/web-sitem/onizleme", response_class=HTMLResponse)
def site_owner_preview(request: Request):
    user, redirect = _user_or_redirect(request)
    if redirect:
        return redirect
    with Session(engine) as s:
        site = _owned_site(s, user)
        if not site:
            return HTMLResponse("Site bulunamadı.", status_code=404)
        return _preview_response(s, site)


@router.get("/web-sitem/onizleme/{file_path:path}", response_class=HTMLResponse)
def site_owner_preview_file(request: Request, file_path: str):
    user, redirect = _user_or_redirect(request)
    if redirect:
        return redirect
    with Session(engine) as s:
        site = _owned_site(s, user)
        if not site:
            return HTMLResponse("Site bulunamadı.", status_code=404)
        return _preview_response(s, site, file_path)


# ---------------------------------------------------------------------------
# Blog.
# ---------------------------------------------------------------------------

def _owned_post(session: Session, site: SiteProject, post_id: int) -> Optional[SitePost]:
    post = session.get(SitePost, post_id)
    if not post or post.site_project_id != site.id:
        return None
    return post


def _unique_post_slug(session: Session, site_id: int, base_title: str, exclude_id: Optional[int] = None) -> str:
    base = site_builder.slugify(base_title, max_len=60)
    candidate = base
    for attempt in range(2, 60):
        query = select(SitePost).where(SitePost.site_project_id == site_id, SitePost.slug == candidate)
        found = session.exec(query).first()
        if not found or (exclude_id is not None and found.id == exclude_id):
            return candidate
        candidate = f"{base}-{attempt}"
    return f"{base}-{_utcnow().strftime('%H%M%S')}"


@router.get("/web-sitem/blog", response_class=HTMLResponse)
def site_blog_list(request: Request):
    user, redirect = _user_or_redirect(request)
    if redirect:
        return redirect
    with Session(engine) as s:
        site = _owned_site(s, user)
        if not site:
            return RedirectResponse("/web-sitem", status_code=303)
        posts = s.exec(select(SitePost).where(SitePost.site_project_id == site.id).order_by(SitePost.id.desc())).all()
        return _render_page(request, "site_blog_list.html", site=site, posts=posts, status_tr=STATUS_TR)


@router.get("/web-sitem/blog/yeni", response_class=HTMLResponse)
def site_blog_new_page(request: Request):
    user, redirect = _user_or_redirect(request)
    if redirect:
        return redirect
    with Session(engine) as s:
        site = _owned_site(s, user)
        if not site:
            return RedirectResponse("/web-sitem", status_code=303)
        return _render_page(
            request, "site_blog_edit.html", site=site, post=None,
            ai_available=bool(os.getenv("GEMINI_API_KEY")),
        )


@router.get("/web-sitem/blog/{post_id}", response_class=HTMLResponse)
def site_blog_edit_page(request: Request, post_id: int):
    user, redirect = _user_or_redirect(request)
    if redirect:
        return redirect
    with Session(engine) as s:
        site = _owned_site(s, user)
        if not site:
            return RedirectResponse("/web-sitem", status_code=303)
        post = _owned_post(s, site, post_id)
        if not post:
            return HTMLResponse("Yazı bulunamadı.", status_code=404)
        return _render_page(
            request, "site_blog_edit.html", site=site, post=post,
            ai_available=bool(os.getenv("GEMINI_API_KEY")),
        )


@router.post("/web-sitem/blog/kaydet")
async def site_blog_save(request: Request):
    user = _main.get_current_user(request)
    if not user:
        return JSONResponse({"error": "oturum"}, status_code=401)
    if not _same_origin(request):
        return JSONResponse({"error": "kaynak"}, status_code=403)
    try:
        payload = json.loads((await request.body()).decode("utf-8"))
        if not isinstance(payload, dict):
            raise ValueError
    except Exception:
        return JSONResponse({"error": "form"}, status_code=400)
    title = _clip(payload.get("title"), 180)
    if not title:
        return JSONResponse({"error": "Başlık gerekli."}, status_code=400)
    body = str(payload.get("body_text") or "").strip()[:20000]
    excerpt = _clip(payload.get("excerpt"), 300)
    if not excerpt:
        excerpt = (body[:200] + "…") if len(body) > 200 else body
    post_id = payload.get("id")
    with Session(engine, expire_on_commit=False) as s:
        site = _owned_site(s, user)
        if not site:
            return JSONResponse({"error": "site"}, status_code=404)
        existing = None
        if post_id:
            existing = _owned_post(s, site, int(post_id))
            if not existing:
                return JSONResponse({"error": "yazi"}, status_code=404)
        if existing is None:
            post = SitePost(
                site_project_id=site.id,
                slug=_unique_post_slug(s, site.id, title),
                title=title,
                body_text=body,
                excerpt=excerpt or None,
                status="DRAFT",
            )
            s.add(post)
            s.commit()
            s.refresh(post)
            _audit(s, site, user, "POST_CREATED", {"post_id": post.id, "slug": post.slug})
            site_event = _record_site_updated(s, site, "POST_SAVED")
            s.commit()
        else:
            existing.title = title
            existing.body_text = body
            existing.excerpt = excerpt or None
            existing.updated_at = _utcnow()
            s.add(existing)
            _audit(s, site, user, "POST_UPDATED", {"post_id": existing.id})
            site_event = _record_site_updated(s, site, "POST_SAVED")
            s.commit()
            post = existing
        result_id, result_status = post.id, post.status
    await _publish_site_event_async(site_event)
    return JSONResponse({"ok": True, "id": result_id, "status": result_status})


@router.post("/web-sitem/blog/{post_id}/durum")
async def site_blog_set_status(request: Request, post_id: int):
    user = _main.get_current_user(request)
    if not user:
        return JSONResponse({"error": "oturum"}, status_code=401)
    if not _same_origin(request):
        return JSONResponse({"error": "kaynak"}, status_code=403)
    try:
        payload = json.loads((await request.body()).decode("utf-8"))
        action = str(payload.get("action") or "")
    except Exception:
        return JSONResponse({"error": "form"}, status_code=400)
    if action not in ("yayinla", "geri-al", "sil"):
        return JSONResponse({"error": "Geçersiz işlem."}, status_code=400)
    with Session(engine, expire_on_commit=False) as s:
        site = _owned_site(s, user)
        if not site:
            return JSONResponse({"error": "site"}, status_code=404)
        post = _owned_post(s, site, post_id)
        if not post:
            return JSONResponse({"error": "yazi"}, status_code=404)
        result_status = post.status
        if action == "sil":
            _audit(s, site, user, "POST_DELETED", {"post_id": post.id, "slug": post.slug})
            s.delete(post)
            s.commit()
            result_status = "SILINDI"
        else:
            if action == "yayinla" and post.status != "PUBLISHED":
                post.status = "PUBLISHED"
                post.published_at = _utcnow()
                _audit(s, site, user, "POST_PUBLISHED", {"post_id": post.id, "slug": post.slug})
            elif action == "geri-al" and post.status == "PUBLISHED":
                post.status = "DRAFT"
                post.published_at = None
                _audit(s, site, user, "POST_UNPUBLISHED", {"post_id": post.id, "slug": post.slug})
            s.add(post)
            s.commit()
            result_status = post.status
        # Blog listesi pakette olduğundan paketi tazele (site yayında ise).
        if site.status == "PUBLISHED":
            _publish_site(s, site, user)
        site_event = _record_site_updated(s, site, "POST_STATUS")
        s.commit()
    await _publish_site_event_async(site_event)
    return JSONResponse({"ok": True, "status": result_status})


@router.post("/web-sitem/blog/ai-taslak")
async def site_blog_ai_draft(request: Request):
    user = _main.get_current_user(request)
    if not user:
        return JSONResponse({"error": "oturum"}, status_code=401)
    if not _same_origin(request):
        return JSONResponse({"error": "kaynak"}, status_code=403)
    if not os.getenv("GEMINI_API_KEY"):
        # MOTOR YEDEĞİ (2027-01-01): Gemini anahtarı yoksa 503 yerine motor
        # taslağı — TEK BİLGİ DEPOSU'ndan (knowledge_unified) kaynaklı, ağsız.
        topic_pre = None
        try:
            payload_pre = json.loads((await request.body()).decode("utf-8"))
            topic_pre = _clip(payload_pre.get("topic"), 300)
        except Exception:
            topic_pre = None
        site_name_pre = ""
        if topic_pre:
            with Session(engine) as s:
                site = _owned_site(s, user)
                if site:
                    site_name_pre = json.loads(site.content_json or "{}").get("site_name", "")
                    _audit(s, site, user, "AI_POST_DRAFT_REQUESTED", {"topic": topic_pre, "motor": True})
                    s.commit()
        text = site_builder.motor_draft_post(topic_pre or "", site_name_pre)
        if text:
            return JSONResponse({"ok": True, "text": text, "motor": True})
        return JSONResponse({"error": "AI şu an kullanılamıyor; kendiniz de yazabilirsiniz."}, status_code=503)
    try:
        payload = json.loads((await request.body()).decode("utf-8"))
    except Exception:
        return JSONResponse({"error": "form"}, status_code=400)
    topic = _clip(payload.get("topic"), 300)
    if not topic:
        return JSONResponse({"error": "Konu gerekli."}, status_code=400)
    site_name = ""
    with Session(engine) as s:
        site = _owned_site(s, user)
        if not site:
            return JSONResponse({"error": "site"}, status_code=404)
        site_name = json.loads(site.content_json or "{}").get("site_name", "")
        _audit(s, site, user, "AI_POST_DRAFT_REQUESTED", {"topic": topic})
        s.commit()
    # HİBRİT (tur 5, 2027-01-02): sağlayıcı VARKEN de beyin devrede — motor
    # kanıt birimleri LLM'in yazı temeli olur; depo yoksa sessizce salt-LLM.
    _evidence = site_builder.motor_evidence_units(topic)
    try:
        text = site_builder.ai_draft_post(lambda p: ask_ai(p), topic, site_name,
                                          evidence=_evidence)
    except Exception:
        text = None
    if not text:
        # MOTOR YEDEĞİ: sağlayıcı başarısızsa motor taslağı denenir.
        text = site_builder.motor_draft_post(topic, site_name)
        if text:
            return JSONResponse({"ok": True, "text": text, "motor": True})
        return JSONResponse({"error": "AI taslağı üretilemedi; lütfen tekrar deneyin."}, status_code=502)
    return JSONResponse({"ok": True, "text": text, "motor_evidence": bool(_evidence)})


# ---------------------------------------------------------------------------
# Alan adı: müsaitlik, sipariş, ödeme bildirimi.
# ---------------------------------------------------------------------------

@router.get("/web-sitem/alan-adi", response_class=HTMLResponse)
def site_domain_page(request: Request):
    user, redirect = _user_or_redirect(request)
    if redirect:
        return redirect
    with Session(engine) as s:
        site = _owned_site(s, user)
        if not site:
            return RedirectResponse("/web-sitem", status_code=303)
        order = s.exec(
            select(DomainOrder).where(DomainOrder.site_project_id == site.id).order_by(DomainOrder.id.desc())
        ).first()
        return _render_page(
            request, "site_domain.html", site=site, order=order,
            price_try=domain_price_try(), dns_target=dns_target(), status_tr=STATUS_TR,
        )


@router.post("/web-sitem/alan-adi/musaitlik")
async def site_domain_check(request: Request):
    user = _main.get_current_user(request)
    if not user:
        return JSONResponse({"error": "oturum"}, status_code=401)
    if not _same_origin(request):
        return JSONResponse({"error": "kaynak"}, status_code=403)
    try:
        payload = json.loads((await request.body()).decode("utf-8"))
    except Exception:
        return JSONResponse({"error": "form"}, status_code=400)
    name, error = site_builder.validate_domain_name(str(payload.get("domain") or ""))
    if error:
        return JSONResponse({"error": error}, status_code=400)
    status, message = site_builder.check_domain_availability(name)
    return JSONResponse({"domain": name, "status": status, "message": message})


@router.post("/web-sitem/alan-adi/siparis")
async def site_domain_order(request: Request):
    user = _main.get_current_user(request)
    if not user:
        return JSONResponse({"error": "oturum"}, status_code=401)
    if not _same_origin(request):
        return JSONResponse({"error": "kaynak"}, status_code=403)
    try:
        payload = json.loads((await request.body()).decode("utf-8"))
    except Exception:
        return JSONResponse({"error": "form"}, status_code=400)
    name, error = site_builder.validate_domain_name(str(payload.get("domain") or ""))
    if error:
        return JSONResponse({"error": error}, status_code=400)
    try:
        years = max(1, min(5, int(payload.get("years", 1))))
    except (TypeError, ValueError):
        years = 1
    with Session(engine) as s:
        site = _owned_site(s, user)
        if not site:
            return JSONResponse({"error": "site"}, status_code=404)
        active = s.exec(
            select(DomainOrder).where(
                DomainOrder.site_project_id == site.id,
                DomainOrder.status.in_(("PENDING_PAYMENT", "PAYMENT_SUBMITTED", "APPROVED", "REGISTERED")),
            )
        ).first()
        if active:
            return JSONResponse({"error": "Zaten devam eden bir alan adı siparişiniz var."}, status_code=409)
        if site.custom_domain and site.domain_status == "ACTIVE":
            return JSONResponse({"error": "Sitenizin aktif bir alan adı zaten var."}, status_code=409)
        order = DomainOrder(
            site_project_id=site.id,
            user_id=user.id,
            domain_name=name,
            years=years,
            quoted_price_try=domain_price_try() * years,
            status="PENDING_PAYMENT",
        )
        s.add(order)
        site.domain_status = "ORDERED"
        site.custom_domain = name
        s.add(site)
        s.commit()
        s.refresh(order)
        order_id, price_try = order.id, order.quoted_price_try
        _audit(s, site, user, "DOMAIN_ORDERED", {"domain": name, "years": years, "order_id": order.id})
        s.commit()
    return JSONResponse({"ok": True, "order_id": order_id, "price_try": price_try})


@router.post("/web-sitem/alan-adi/odeme")
async def site_domain_payment(request: Request, receipt: UploadFile = File(None), note: str = Form("")):
    user = _main.get_current_user(request)
    if not user:
        return JSONResponse({"error": "oturum"}, status_code=401)
    if not _same_origin(request):
        return JSONResponse({"error": "kaynak"}, status_code=403)
    with Session(engine) as s:
        site = _owned_site(s, user)
        if not site:
            return JSONResponse({"error": "site"}, status_code=404)
        order = s.exec(
            select(DomainOrder).where(
                DomainOrder.site_project_id == site.id, DomainOrder.status == "PENDING_PAYMENT"
            ).order_by(DomainOrder.id.desc())
        ).first()
        if not order:
            return JSONResponse({"error": "Bekleyen sipariş bulunamadı."}, status_code=404)
        receipt_path = order.receipt_path
        if receipt is not None and receipt.filename:
            data = await receipt.read()
            if len(data) > RECEIPT_MAX_BYTES:
                return JSONResponse({"error": "Dekont 8MB sınırını aşıyor."}, status_code=413)
            ext = RECEIPT_ALLOWED_MIME.get((receipt.content_type or "").lower())
            if not ext:
                return JSONResponse({"error": "Yalnızca JPG, PNG, WebP veya PDF yükleyebilirsiniz."}, status_code=415)
            receipt_path = object_storage.write_bytes(
                f"uploads/site-receipts/{secrets.token_hex(12)}{ext}", data, content_type=receipt.content_type
            )
        order.payment_note = _clip(note, 500) or None
        order.receipt_path = receipt_path
        order.status = "PAYMENT_SUBMITTED"
        order.updated_at = _utcnow()
        s.add(order)
        site.domain_status = "PAYMENT_SUBMITTED"
        s.add(site)
        _audit(s, site, user, "PAYMENT_SUBMITTED", {"order_id": order.id, "receipt": bool(receipt_path)})
        s.commit()
    return JSONResponse({"ok": True})


# ---------------------------------------------------------------------------
# register: main.py sonunda çağrılır. Yönetici rotaları burada tanımlanır
# (ADMIN_CENTER_PATH ancak çalışma anında main modülünden alınabilir).
# ---------------------------------------------------------------------------

def register(app, main_mod):
    global engine, templates, _main
    engine = getattr(main_mod, "engine")
    templates = getattr(main_mod, "templates")
    _main = main_mod
    site_host.set_main_module(main_mod)

    app.include_router(router)
    # En son eklenen middleware en dışta çalışır: özel alan adı isteklerini
    # app rotalarına düşmeden yakalar. Engine referansı istek anında çözülür.
    app.add_middleware(site_host.SiteHostMiddleware, engine_provider=lambda: engine)

    admin_path = getattr(main_mod, "ADMIN_CENTER_PATH", "/admin")

    # --- Mobil istemci uçları (V60 NativeWebSitem beklenen şema) ---
    # Bearer doğrulaması mevcut mobil bağımlılığıyla yapılır; main import zincirinde
    # mobile_api bu satırdan önce yüklendiğinden çalışma zamanı import'u güvenlidir.
    from app.mobile_api import _mobile_user

    def _iso_or_none(value):
        return value.isoformat() if value else None

    def _mobile_overview_payload(session: Session, user):
        site = _owned_site(session, user)
        # V73: kurulum galerisi "kliniği var mı?" sorusunu bu bayrakla sorar;
        # ClinicProfile kaydı aktif olan kullanıcıda görülür.
        has_clinic = session.exec(
            select(ClinicProfile).where(
                ClinicProfile.owner_user_id == user.id,
                ClinicProfile.is_active == True,  # noqa: E712
            )
        ).first() is not None
        if site is None:
            return {"has_site": False, "has_clinic": has_clinic}
        content = json.loads(site.content_json or "{}")
        posts_published = session.exec(
            select(SitePost).where(
                SitePost.site_project_id == site.id, SitePost.status == "PUBLISHED"
            )
        ).all()
        new_count = session.exec(
            select(SiteAppointment).where(
                SiteAppointment.site_project_id == site.id, SiteAppointment.status == "NEW"
            )
        ).all()
        total = session.exec(
            select(SiteAppointment).where(SiteAppointment.site_project_id == site.id)
        ).all()
        score, grade = _seo_score(content, site, len(posts_published))
        template_name = site_builder.TEMPLATES.get(site.template_id, {}).get("name", site.template_id)
        views_7d, views_total = site_host.site_view_totals(engine, site.id)
        return {
            "has_site": True,
            "has_clinic": has_clinic or bool(content.get("has_clinic")),
            "site": {
                "slug": site.slug,
                "template_id": site.template_id,
                "template_name": template_name,
                "status": site.status,
                "domain_status": site.domain_status,
                "custom_domain": site.custom_domain,
                "published_at": _iso_or_none(site.published_at),
                "updated_at": _iso_or_none(site.updated_at),
                "site_path": f"/s/{site.slug}",
                "editor_path": "/web-sitem",
                "seo_score": score,
                "seo_grade": grade,
                "service_count": len(content.get("services") or []),
                "appointment_form_enabled": site.status == "PUBLISHED",
                "new_appointments": len(new_count),
                "appointments_total": len(total),
                "posts_published": len(posts_published),
                "views_7d": views_7d,
                "views_total": views_total,
            },
        }

    @app.get("/api/mobile/v1/site/overview")
    def mobile_site_overview(user=Depends(_mobile_user)):
        with Session(engine) as s:
            return JSONResponse(_mobile_overview_payload(s, user))

    @app.get("/api/mobile/v1/site/appointments")
    def mobile_site_appointments(user=Depends(_mobile_user)):
        with Session(engine) as s:
            site = _owned_site(s, user)
            if site is None:
                return JSONResponse({"items": [], "new_count": 0})
            rows = s.exec(
                select(SiteAppointment).where(SiteAppointment.site_project_id == site.id)
                .order_by(SiteAppointment.id.desc()).limit(100)
            ).all()
            items = [{
                "id": row.id,
                "name": row.name,
                "phone": row.phone,
                "topic": row.topic or "",
                "note": row.note,
                "status": row.status,
                "created_at": _iso_or_none(row.created_at),
            } for row in rows]
            return JSONResponse({"items": items, "new_count": sum(1 for r in rows if r.status == "NEW")})

    @app.post("/api/mobile/v1/site/appointments/{appointment_id}/status")
    async def mobile_site_appointment_status(appointment_id: int, request: Request, user=Depends(_mobile_user)):
        try:
            payload = json.loads((await request.body()).decode("utf-8"))
            action = str(payload.get("action") or "")
        except Exception:
            return JSONResponse({"ok": False, "error": "form"}, status_code=400)
        if action not in ("okundu", "sil"):
            return JSONResponse({"ok": False, "error": "Geçersiz işlem."}, status_code=400)
        with Session(engine) as s:
            site = _owned_site(s, user)
            if site is None:
                return JSONResponse({"ok": False, "error": "site yok"}, status_code=404)
            row = s.get(SiteAppointment, appointment_id)
            if not row or row.site_project_id != site.id:
                return JSONResponse({"ok": False, "error": "Randevu bulunamadı."}, status_code=404)
            if action == "sil":
                s.delete(row)
                s.commit()
                return JSONResponse({"ok": True, "status": "SILINDI"})
            row.status = "READ"
            s.add(row)
            s.commit()
            return JSONResponse({"ok": True, "status": "READ"})

    # --- Mobil site akışı (V62): şablon galerisi, uygulama içi site kurulumu,
    # içerik editörü, blok tabanlı blog, ön izleme verisi, yayın. Akışın tamamı
    # telefondan yürür; web paneli ikincil kalır. Taslakken her şey düzenlenebilir
    # (blog dahil); yayın butonu siteyi canlıya alır. ---

    @app.get("/api/mobile/v1/site/templates")
    def mobile_site_templates(user=Depends(_mobile_user)):
        templates = [
            {"id": key, "name": defn["name"], "description": defn["description"],
             "palette": defn["palette"], "hero_style": defn["hero_style"]}
            for key, defn in site_builder.TEMPLATES.items()
        ]
        return JSONResponse({"templates": templates, "services": site_builder.SERVICE_CATALOG})

    def _content_payload_response(session: Session, site: SiteProject, user=None) -> dict:
        # V74: has_clinic okuma anında ClinicProfile'dan tazelenir — eski
        # sitelerde ve sonradan açılan kliniklerde editör doğru görünür.
        content = _content_with_live_clinic(session, site, user)
        return {
            "content": content,
            "template": site_builder.TEMPLATES.get(site.template_id, site_builder.TEMPLATES["klinik"]),
            "ai_text_ok": bool(site.ai_text_ok),
            "ai_available": bool(os.getenv("GEMINI_API_KEY")),
        }

    @app.post("/api/mobile/v1/site/create")
    async def mobile_site_create(request: Request, user=Depends(_mobile_user)):
        try:
            payload = json.loads((await request.body()).decode("utf-8"))
            if not isinstance(payload, dict):
                raise ValueError
        except Exception:
            return JSONResponse({"ok": False, "error": "form"}, status_code=400)
        template_id = str(payload.get("template_id") or "klinik").strip()
        if template_id not in site_builder.TEMPLATES:
            template_id = "klinik"
        raw_keys = payload.get("service_keys") or []
        if not isinstance(raw_keys, list):
            raw_keys = []
        chosen_keys = [str(k).strip() for k in raw_keys if str(k).strip()][:10]
        with Session(engine) as s:
            if _owned_site(s, user) is not None:
                return JSONResponse({"ok": False, "error": "Zaten bir siteniz var."}, status_code=409)
            expert = s.exec(select(_main.ExpertProfile).where(_main.ExpertProfile.user_id == user.id)).first()
            meta = s.exec(select(_main.UserAccountMeta).where(_main.UserAccountMeta.user_id == user.id)).first()
            clinic = s.exec(
                select(ClinicProfile).where(
                    ClinicProfile.owner_user_id == user.id,
                    ClinicProfile.is_active == True,  # noqa: E712
                )
            ).first()
            content = site_builder.prefill_content(
                user=user,
                expert_profile=expert,
                clinic_profile=clinic,
                professional_title=(meta.professional_title if meta else None),
                template_id=template_id,
                service_keys=chosen_keys or None,
                # V73: kurulum sırasında seçilen klinik görselleri (en fazla 10).
                # Görsellerın görüntüleme adresi gelmez; asset anahtarlarıdır ve
                # slug bilinmediği için /s/... öneki paketlenirken eklenir.
                gallery=site_builder.gallery_keys_from_urls(payload.get("clinic_images")) if clinic else [],
            )
            # AI anlatı metinleri; erişilemezse güvenli varsayılanlarla kurulur.
            content, ai_ok = site_builder.ai_enhance_content(_ask, content)
            slug = site_builder.unique_site_slug(s, user.display_name or user.username)
            site = SiteProject(
                user_id=user.id,
                slug=slug,
                template_id=template_id,
                content_json=json.dumps(content, ensure_ascii=False),
                ai_text_ok=ai_ok,
                status="DRAFT",
            )
            s.add(site)
            s.commit()
            s.refresh(site)
            _audit(s, site, user, "SITE_CREATED", {"template": template_id, "ai_texts": ai_ok, "via": "mobile"})
            s.commit()
            result = _content_payload_response(s, site, user)
        result["ok"] = True
        result["slug"] = slug
        return JSONResponse(result)

    @app.get("/api/mobile/v1/site/content")
    def mobile_site_content(user=Depends(_mobile_user)):
        with Session(engine) as s:
            site = _owned_site(s, user)
            if site is None:
                return JSONResponse({"ok": False, "error": "site yok"}, status_code=404)
            return JSONResponse(_content_payload_response(s, site, user))

    @app.post("/api/mobile/v1/site/content")
    async def mobile_site_content_save(request: Request, user=Depends(_mobile_user)):
        try:
            payload = json.loads((await request.body()).decode("utf-8"))
            if not isinstance(payload, dict):
                raise ValueError
        except Exception:
            return JSONResponse({"ok": False, "error": "form"}, status_code=400)
        with Session(engine) as s:
            site = _owned_site(s, user)
            if site is None:
                return JSONResponse({"ok": False, "error": "site yok"}, status_code=404)
            content = _apply_content_update(site, payload)
            site.content_json = json.dumps(content, ensure_ascii=False)
            site.updated_at = _utcnow()
            s.add(site)
            _audit(s, site, user, "CONTENT_UPDATED", {"template": site.template_id, "via": "mobile"})
            s.commit()
            s.refresh(site)
            # Yayında olan sitede düzenleme anında canlıya iner (paket tazelenir).
            if site.status == "PUBLISHED":
                _publish_site(s, site, user)
                s.commit()
                s.refresh(site)
            posts_published = len(s.exec(
                select(SitePost).where(SitePost.site_project_id == site.id, SitePost.status == "PUBLISHED")
            ).all())
            score, grade = _seo_score(content, site, posts_published)
            # V74: kayıt yanıtındaki content de canlı klinik bayrağı taşır.
            content = site_builder.refresh_has_clinic(content, _has_active_clinic(s, user))
            return JSONResponse({"ok": True, "seo_score": score, "seo_grade": grade,
                                 "content": content, "template": site_builder.TEMPLATES.get(site.template_id)})

    def _post_payload(session: Session, site: SiteProject, post: SitePost) -> dict:
        return {
            "id": post.id,
            "slug": post.slug,
            "title": post.title,
            "excerpt": post.excerpt or "",
            "status": post.status,
            "published_at": _iso_or_none(post.published_at),
            "updated_at": _iso_or_none(post.updated_at),
            "ai_generated": bool(post.ai_generated),
            "cover_url": (f"/s/{site.slug}/g/{post.cover_asset}" if post.cover_asset else ""),
            "blocks": site_builder.parse_body_blocks(post.body_text, site.slug),
        }

    @app.get("/api/mobile/v1/site/posts")
    def mobile_site_posts(user=Depends(_mobile_user)):
        with Session(engine) as s:
            site = _owned_site(s, user)
            if site is None:
                return JSONResponse({"items": []})
            rows = s.exec(
                select(SitePost).where(SitePost.site_project_id == site.id).order_by(SitePost.id.desc()).limit(100)
            ).all()
            return JSONResponse({"items": [_post_payload(s, site, row) for row in rows]})

    def _validated_post_fields(payload: dict):
        title = _clip(payload.get("title"), 180)
        if not title:
            return None, "Başlık gerekli."
        body = site_builder.blocks_to_body_text(payload.get("blocks"))
        if not body.strip():
            return None, "Yazıya en az bir blok ekleyin."
        excerpt = _clip(payload.get("excerpt"), 300)
        if not excerpt:
            first_para = next((b["text"] for b in (payload.get("blocks") or [])
                               if isinstance(b, dict) and b.get("type") == "paragraph" and (b.get("text") or "").strip()), "")
            excerpt = (_clip(first_para, 300) or (body[:200] + "…") if len(body) > 200 else body)
        cover = _validated_cover(payload.get("cover"))
        return {"title": title, "body_text": body, "excerpt": excerpt, "cover_asset": cover}, None

    def _validated_cover(raw) -> Optional[str]:
        """Kapağı /s/{slug}/g/{anahtar} veya asset:{anahtar} biçiminden anahtara çevirir."""
        if raw is None:
            return None
        text = str(raw).strip()
        if not text:
            return None
        if text.startswith("asset:"):
            text = text[6:]
        else:
            text = site_builder.asset_key_from_url(text)
        return text if re.fullmatch(r"[A-Za-z0-9._-]{1,140}", text or "") else None

    @app.post("/api/mobile/v1/site/posts")
    async def mobile_site_post_create(request: Request, user=Depends(_mobile_user)):
        try:
            payload = json.loads((await request.body()).decode("utf-8"))
            if not isinstance(payload, dict):
                raise ValueError
        except Exception:
            return JSONResponse({"ok": False, "error": "form"}, status_code=400)
        with Session(engine) as s:
            site = _owned_site(s, user)
            if site is None:
                return JSONResponse({"ok": False, "error": "site yok"}, status_code=404)
            fields, error = _validated_post_fields(payload)
            if error:
                return JSONResponse({"ok": False, "error": error}, status_code=400)
            post = SitePost(
                site_project_id=site.id,
                slug=_unique_post_slug(s, site.id, fields["title"]),
                title=fields["title"],
                body_text=fields["body_text"],
                cover_asset=fields["cover_asset"],
                excerpt=fields["excerpt"] or None,
                status="DRAFT",
                ai_generated=bool(payload.get("ai_generated")),
            )
            s.add(post)
            s.commit()
            s.refresh(post)
            _audit(s, site, user, "POST_CREATED", {"post_id": post.id, "slug": post.slug, "via": "mobile"})
            s.commit()
            return JSONResponse({"ok": True, **_post_payload(s, site, post)})

    @app.get("/api/mobile/v1/site/posts/{post_id}")
    def mobile_site_post_get(post_id: int, user=Depends(_mobile_user)):
        with Session(engine) as s:
            site = _owned_site(s, user)
            if site is None:
                return JSONResponse({"ok": False, "error": "site yok"}, status_code=404)
            post = _owned_post(s, site, post_id)
            if not post:
                return JSONResponse({"ok": False, "error": "yazi"}, status_code=404)
            return JSONResponse({"ok": True, **_post_payload(s, site, post)})

    @app.post("/api/mobile/v1/site/posts/{post_id}")
    async def mobile_site_post_update(post_id: int, request: Request, user=Depends(_mobile_user)):
        try:
            payload = json.loads((await request.body()).decode("utf-8"))
            if not isinstance(payload, dict):
                raise ValueError
        except Exception:
            return JSONResponse({"ok": False, "error": "form"}, status_code=400)
        with Session(engine) as s:
            site = _owned_site(s, user)
            if site is None:
                return JSONResponse({"ok": False, "error": "site yok"}, status_code=404)
            post = _owned_post(s, site, post_id)
            if not post:
                return JSONResponse({"ok": False, "error": "yazi"}, status_code=404)
            fields, error = _validated_post_fields(payload)
            if error:
                return JSONResponse({"ok": False, "error": error}, status_code=400)
            post.title = fields["title"]
            post.body_text = fields["body_text"]
            post.cover_asset = fields["cover_asset"]
            post.excerpt = fields["excerpt"] or None
            if payload.get("ai_generated") is not None:
                post.ai_generated = bool(payload.get("ai_generated"))
            post.updated_at = _utcnow()
            s.add(post)
            _audit(s, site, user, "POST_UPDATED", {"post_id": post.id, "via": "mobile"})
            s.commit()
            s.refresh(post)
            if site.status == "PUBLISHED" and post.status == "PUBLISHED":
                _publish_site(s, site, user)
                s.commit()
            return JSONResponse({"ok": True, **_post_payload(s, site, post)})

    @app.post("/api/mobile/v1/site/posts/{post_id}/status")
    async def mobile_site_post_status(post_id: int, request: Request, user=Depends(_mobile_user)):
        try:
            payload = json.loads((await request.body()).decode("utf-8"))
            action = str(payload.get("action") or "")
        except Exception:
            return JSONResponse({"ok": False, "error": "form"}, status_code=400)
        if action not in ("yayinla", "geri-al", "sil"):
            return JSONResponse({"ok": False, "error": "Geçersiz işlem."}, status_code=400)
        with Session(engine) as s:
            site = _owned_site(s, user)
            if site is None:
                return JSONResponse({"ok": False, "error": "site yok"}, status_code=404)
            post = _owned_post(s, site, post_id)
            if not post:
                return JSONResponse({"ok": False, "error": "yazi"}, status_code=404)
            result_status = post.status
            if action == "sil":
                _audit(s, site, user, "POST_DELETED", {"post_id": post.id, "via": "mobile"})
                s.delete(post)
                s.commit()
                result_status = "SILINDI"
            else:
                if action == "yayinla" and post.status != "PUBLISHED":
                    if not post.cover_asset:
                        return JSONResponse(
                            {"ok": False, "error": "Yayın için kapak görseli gerekli. Yazıyı düzenleyip bir kapak görseli ekleyin."},
                            status_code=400,
                        )
                    post.status = "PUBLISHED"
                    post.published_at = _utcnow()
                    _audit(s, site, user, "POST_PUBLISHED", {"post_id": post.id, "via": "mobile"})
                elif action == "geri-al" and post.status == "PUBLISHED":
                    post.status = "DRAFT"
                    post.published_at = None
                    _audit(s, site, user, "POST_UNPUBLISHED", {"post_id": post.id, "via": "mobile"})
                s.add(post)
                s.commit()
                result_status = post.status
            if site.status == "PUBLISHED":
                _publish_site(s, site, user)
                s.commit()
            return JSONResponse({"ok": True, "status": result_status})

    @app.post("/api/mobile/v1/site/publish")
    async def mobile_site_publish(user=Depends(_mobile_user)):
        with Session(engine) as s:
            site = _owned_site(s, user)
            if site is None:
                return JSONResponse({"ok": False, "error": "site yok"}, status_code=404)
            _publish_site(s, site, user)
            _audit(s, site, user, "SITE_PUBLISHED", {"bundle_version": site.bundle_version, "via": "mobile"})
            s.commit()
            return JSONResponse({"ok": True, "site_path": f"/s/{site.slug}", "status": "PUBLISHED"})

    @app.post("/api/mobile/v1/site/ai-text")
    async def mobile_site_ai_text(request: Request, user=Depends(_mobile_user)):
        if not os.getenv("GEMINI_API_KEY"):
            return JSONResponse({"ok": False, "error": "AI metinleri şu an kullanılamıyor (sunucu anahtarı tanımlı değil)."}, status_code=503)
        with Session(engine) as s:
            site = _owned_site(s, user)
            if not site:
                return JSONResponse({"ok": False, "error": "site yok"}, status_code=404)
            content = json.loads(site.content_json or "{}")
            content, ai_ok = site_builder.ai_enhance_content(_ask, content)
            site.content_json = json.dumps(content, ensure_ascii=False)
            site.ai_text_ok = ai_ok
            site.updated_at = _utcnow()
            s.add(site)
            _audit(s, site, user, "AI_TEXTS_REGENERATED", {"ai_texts": ai_ok, "via": "mobile"})
            s.commit()
            s.refresh(site)
            return JSONResponse({"ok": True, "ai_texts": ai_ok, **_content_payload_response(s, site, user)})

    @app.post("/api/mobile/v1/site/ai-post-draft")
    async def mobile_site_ai_post_draft(request: Request, user=Depends(_mobile_user)):
        if not os.getenv("GEMINI_API_KEY"):
            return JSONResponse({"ok": False, "error": "AI şu an kullanılamıyor; kendiniz de yazabilirsiniz."}, status_code=503)
        try:
            payload = json.loads((await request.body()).decode("utf-8"))
        except Exception:
            return JSONResponse({"ok": False, "error": "form"}, status_code=400)
        topic = _clip(payload.get("topic"), 300)
        if not topic:
            return JSONResponse({"ok": False, "error": "Konu gerekli."}, status_code=400)
        with Session(engine) as s:
            site = _owned_site(s, user)
            if not site:
                return JSONResponse({"ok": False, "error": "site yok"}, status_code=404)
            site_name = json.loads(site.content_json or "{}").get("site_name", "")
            slug = site.slug
            _audit(s, site, user, "AI_POST_DRAFT_REQUESTED", {"topic": topic, "via": "mobile"})
            s.commit()
        try:
            text = site_builder.ai_draft_post(lambda p: ask_ai(p), topic, site_name,
                                              evidence=site_builder.motor_evidence_units(topic))
        except Exception:
            return JSONResponse({"ok": False, "error": "AI taslağı üretilemedi; lütfen tekrar deneyin."}, status_code=502)
        if not text:
            return JSONResponse({"ok": False, "error": "AI taslağı üretilemedi; lütfen tekrar deneyin."}, status_code=502)
        return JSONResponse({"ok": True, "blocks": site_builder.parse_body_blocks(text, slug), "ai_generated": True})

    @app.post("/api/mobile/v1/site/sil")
    async def mobile_site_delete(request: Request, user=Depends(_mobile_user)):
        """Siteyi geri dönülmez siler: yazılar, görseller, randevular, istatistikler.

        İki aşamalı güvenlik: (1) istemci onay ister, (2) uç nokta yalnız
        {"confirm": true} gövdesini kabul eder. Silinen slug yeniden alınabilir.
        """
        try:
            payload = json.loads((await request.body()).decode("utf-8"))
            if not isinstance(payload, dict) or payload.get("confirm") is not True:
                raise ValueError
        except Exception:
            return JSONResponse({"ok": False, "error": "Silme onayı gerekli."}, status_code=400)
        with Session(engine) as s:
            site = _owned_site(s, user)
            if site is None:
                return JSONResponse({"ok": False, "error": "site yok"}, status_code=404)
            # 1) Nesne deposundaki görseller: yazı gövdeleri, kapaklar ve site fotoğrafı.
            asset_keys = set()
            posts = s.exec(select(SitePost).where(SitePost.site_project_id == site.id)).all()
            for row in posts:
                for key in re.findall(r"\(asset:([A-Za-z0-9._-]{1,140})\)", row.body_text or ""):
                    asset_keys.add(key)
                if row.cover_asset:
                    asset_keys.add(row.cover_asset)
            content = json.loads(site.content_json or "{}")
            if content.get("photo_url"):
                photo_key = site_builder.asset_key_from_url(str(content.get("photo_url") or ""))
                if photo_key:
                    asset_keys.add(photo_key)
            # V73: klinik görselleri de siteyle birlikte silinir.
            for key in site_builder.gallery_keys_from_urls(content.get("gallery")):
                asset_keys.add(key)
            for key in sorted(asset_keys):
                try:
                    object_storage.delete(f"site-assets/{site.slug}/{key}")
                except Exception:  # noqa: BLE001 - tek dosya hatası silmeyi durduramaz
                    continue
            # 2) Siteye bağlı tüm satırlar: yazılar, randevular, istatistik,
            #    alan adı siparişleri ve denetim kayıtları.
            for model in (SitePost, SiteViewDaily, SiteAppointment, DomainOrder, SiteEvent):
                for row in s.exec(select(model).where(model.site_project_id == site.id)).all():
                    s.delete(row)
            s.delete(site)
            s.commit()
            site_host.invalidate_bundle_cache(site.id)
            return JSONResponse({"ok": True, "deleted": True})

    SITE_IMAGE_MAX_BYTES = 8 * 1024 * 1024
    SITE_IMAGE_ALLOWED_MIME = {"image/jpeg": ".jpg", "image/png": ".png", "image/webp": ".webp"}

    @app.post("/api/mobile/v1/site/upload-image")
    async def mobile_site_upload_image(file: UploadFile = File(...), user=Depends(_mobile_user)):
        with Session(engine) as s:
            site = _owned_site(s, user)
            if site is None:
                return JSONResponse({"ok": False, "error": "site yok"}, status_code=404)
            slug = site.slug
        data = await file.read()
        if len(data) > SITE_IMAGE_MAX_BYTES:
            return JSONResponse({"ok": False, "error": "Görsel 8MB sınırını aşıyor."}, status_code=413)
        ext = SITE_IMAGE_ALLOWED_MIME.get((file.content_type or "").lower())
        if not ext:
            return JSONResponse({"ok": False, "error": "Yalnızca JPG, PNG veya WebP yükleyebilirsiniz."}, status_code=415)
        name = secrets.token_hex(10) + ext
        object_storage.write_bytes(
            f"site-assets/{slug}/{name}", data, content_type=(file.content_type or "").lower()
        )
        return JSONResponse({"ok": True, "url": f"/s/{slug}/g/{name}"})

    # --- Özel alan adından gelen randevu talebi: Host başlığından site çözülür ---
    @app.post("/randevu")
    async def custom_domain_appointment_submit(request: Request):
        try:
            payload = json.loads((await request.body()).decode("utf-8"))
            if not isinstance(payload, dict):
                raise ValueError
        except Exception:
            return JSONResponse({"ok": False, "error": "Form okunamadı."}, status_code=400)
        host = (request.url.hostname or "").lower()
        with Session(engine) as s:
            site = site_host._get_site_by_domain(s, host)
            if site is None:
                return JSONResponse({"ok": False, "error": "Site bulunamadı."}, status_code=404)
            client = (request.client.host if request.client else "unknown") + "|" + str(site.id)
            return _save_appointment(s, site, payload, client)

    def _admin(request: Request):
        return main_mod._admin_only(request)
    @app.get(admin_path + "/web-siteleri", response_class=HTMLResponse)
    def admin_sites_page(request: Request):
        admin = _admin(request)
        if not admin:
            return HTMLResponse("Yetkisiz işlem.", status_code=403)
        with Session(engine) as s:
            sites = s.exec(select(SiteProject).order_by(SiteProject.id.desc())).all()
            orders = s.exec(select(DomainOrder).order_by(DomainOrder.id.desc())).all()
            user_ids = [site.user_id for site in sites] or [0]
            site_users = {u.id: u for u in s.exec(select(main_mod.User).where(main_mod.User.id.in_(user_ids))).all()}
            site_views = {
                site.id: site_host.site_view_totals(engine, site.id)
                for site in sites if site.status == "PUBLISHED"
            }
            return main_mod.templates.TemplateResponse(
                request=request, name="admin_sites.html", context={
                    "user": admin, "admin_path": admin_path, "sites": sites, "orders": orders,
                    "site_users": site_users, "status_tr": STATUS_TR, "dns_target": dns_target(),
                    "site_views": site_views,
                    "render_api_ready": bool(os.getenv("RENDER_API_KEY") and os.getenv("RENDER_SERVICE_ID")),
                })

    @app.get(admin_path + "/web-siteleri/siparis/{order_id}/dekont")
    def admin_order_receipt(request: Request, order_id: int):
        admin = _admin(request)
        if not admin:
            return HTMLResponse("Yetkisiz işlem.", status_code=403)
        with Session(engine) as s:
            order = s.get(DomainOrder, order_id)
            if not order or not order.receipt_path:
                return HTMLResponse("Dekont bulunamadı.", status_code=404)
            try:
                local = object_storage.ensure_local(order.receipt_path)
                data = local.read_bytes()
            except Exception:
                return HTMLResponse("Dekont dosyası okunamadı.", status_code=404)
            lower = order.receipt_path.lower()
            media = "image/png" if lower.endswith(".png") else "image/webp" if lower.endswith(".webp") else \
                "application/pdf" if lower.endswith(".pdf") else "image/jpeg"
            return Response(
                content=data, media_type=media,
                headers={"Content-Disposition": "inline; filename=dekont-" + str(order.id),
                         "Cache-Control": "private, no-store"},
            )

    @app.post(admin_path + "/web-siteleri/siparis/{order_id}/onayla")
    def admin_order_approve(request: Request, order_id: int):
        admin = _admin(request)
        if not admin:
            return HTMLResponse("Yetkisiz işlem.", status_code=403)
        if not _same_origin(request):
            return HTMLResponse("İstek kaynağı doğrulanamadı.", status_code=403)
        with Session(engine) as s:
            order = s.get(DomainOrder, order_id)
            if not order or order.status != "PAYMENT_SUBMITTED":
                return HTMLResponse("Sipariş bulunamadı veya onaylanabilir durumda değil.", status_code=404)
            site = s.get(SiteProject, order.site_project_id)
            order.status = "APPROVED"
            order.reviewed_by_user_id = admin.id
            order.reviewed_at = _utcnow()
            order.updated_at = _utcnow()
            s.add(order)
            if site:
                site.domain_status = "APPROVED"
                s.add(site)
                _audit(s, site, admin, "PAYMENT_APPROVED", {"order_id": order.id, "domain": order.domain_name})
            s.commit()
        return RedirectResponse(admin_path + "/web-siteleri", status_code=303)

    @app.post(admin_path + "/web-siteleri/siparis/{order_id}/reddet")
    def admin_order_reject(request: Request, order_id: int, reason: str = Form("")):
        admin = _admin(request)
        if not admin:
            return HTMLResponse("Yetkisiz işlem.", status_code=403)
        if not _same_origin(request):
            return HTMLResponse("İstek kaynağı doğrulanamadı.", status_code=403)
        with Session(engine) as s:
            order = s.get(DomainOrder, order_id)
            if not order or order.status not in ("PAYMENT_SUBMITTED", "APPROVED"):
                return HTMLResponse("Sipariş bulunamadı.", status_code=404)
            site = s.get(SiteProject, order.site_project_id)
            order.status = "REJECTED"
            order.admin_note = _clip(reason, 500) or None
            order.reviewed_by_user_id = admin.id
            order.reviewed_at = _utcnow()
            order.updated_at = _utcnow()
            s.add(order)
            if site:
                site.domain_status = "REJECTED"
                site.custom_domain = None
                s.add(site)
                _audit(s, site, admin, "PAYMENT_REJECTED", {"order_id": order.id, "domain": order.domain_name,
                                                           "reason": order.admin_note})
            s.commit()
        return RedirectResponse(admin_path + "/web-siteleri", status_code=303)

    @app.post(admin_path + "/web-siteleri/siparis/{order_id}/kayit-tamamlandi")
    def admin_order_registered(request: Request, order_id: int):
        """Domain kaydedildi: özel alan adı sunuma bağlanır.

        RENDER_API_KEY + RENDER_SERVICE_ID tanımlıysa Render'a özel alan adı
        otomatik eklenir; değilse yönetici panelde manuel adımları görür.
        """
        admin = _admin(request)
        if not admin:
            return HTMLResponse("Yetkisiz işlem.", status_code=403)
        if not _same_origin(request):
            return HTMLResponse("İstek kaynağı doğrulanamadı.", status_code=403)
        with Session(engine) as s:
            order = s.get(DomainOrder, order_id)
            if not order or order.status != "APPROVED":
                return HTMLResponse("Sipariş bulunamadı veya kayıt için ödeme onayı bekleniyor.", status_code=404)
            site = s.get(SiteProject, order.site_project_id)
            if not site or site.status != "PUBLISHED":
                return HTMLResponse("Site yayına alınmadan alan adı bağlanamaz.", status_code=400)
            order.status = "REGISTERED"
            order.updated_at = _utcnow()
            s.add(order)
            site.custom_domain = order.domain_name
            site.domain_status = "ACTIVE"
            site.domain_dns_target = dns_target() or None
            site.updated_at = _utcnow()
            s.add(site)
            _audit(s, site, admin, "DOMAIN_ACTIVATED", {"order_id": order.id, "domain": order.domain_name})
            s.commit()
            site_id = site.id
            site_host.invalidate_bundle_cache(site_id)
            render_note = _try_add_render_custom_domain(order.domain_name)
            if render_note:
                _audit(s, site, admin, "RENDER_CUSTOM_DOMAIN", {"domain": order.domain_name, "result": render_note})
                s.commit()
        return RedirectResponse(admin_path + "/web-siteleri", status_code=303)

    @app.post(admin_path + "/web-siteleri/site/{site_id}/askiya-al")
    def admin_site_suspend(request: Request, site_id: int):
        admin = _admin(request)
        if not admin:
            return HTMLResponse("Yetkisiz işlem.", status_code=403)
        if not _same_origin(request):
            return HTMLResponse("İstek kaynağı doğrulanamadı.", status_code=403)
        with Session(engine) as s:
            site = s.get(SiteProject, site_id)
            if not site:
                return HTMLResponse("Site bulunamadı.", status_code=404)
            new_status = "SUSPENDED" if site.status == "PUBLISHED" else "PUBLISHED"
            site.status = new_status
            site.updated_at = _utcnow()
            s.add(site)
            _audit(s, site, admin, "SITE_SUSPENDED" if new_status == "SUSPENDED" else "SITE_RESUMED", {})
            s.commit()
            site_host.invalidate_bundle_cache(site.id)
        return RedirectResponse(admin_path + "/web-siteleri", status_code=303)

    # Yeni şablon sürümü (blog bölümü, renk şemaları vb.) eski yayınlı
    # paketlere geçirilir: pakette sürüm işareti VEYA V68 blog penceresi
    # imzası (--blog-card-h) yoksa içerikten yeniden inşa edilir. Sağlık
    # denetimlerini bloklamamak için arka planda çalışır.
    def _refresh_stale_bundles_later(engine_provider):
        def _run():
            import time as _time

            _time.sleep(2.0)
            _refresh_stale_published_bundles(engine_provider())

        threading.Thread(target=_run, name="site-bundle-refresh", daemon=True).start()

    _refresh_stale_bundles_later(lambda: getattr(main_mod, "engine", None))
    return app


def _refresh_stale_published_bundles(engine) -> None:
    """Sürüm işareti VEYA V68 blog penceresi imzası eksik paketleri yeniden inşa eder.

    Canlı V67 paketleri dentalai-site-v4 işaretini taşır ama eski blog
    çerçevesiyle (koyu "Blog Yazıları" şeridi + köşe okları) üretilmiştir;
    ayrım İÇERİK İMZASIYLA yapılır: --blog-card-h taşımayan paket bayattır.
    Render'da pre-deploy komutu garanti değildir — bu yüzden yenileme
    startup'ta da çalışır ve pre-deploy modülüyle aynı imza sabitini paylaşır
    (app.site_bundle_refresh_v68.BLOG_WINDOW_SIGNATURE); iki mekanizma
    birbirini bozmaz, ikisi de idempotenttir.

    Her hatada sessizce atlanır: başlangıç bakımı asla servisi düşürmez.
    """
    try:
        if engine is None:
            return
        from app.site_bundle_refresh_v68 import BLOG_WINDOW_SIGNATURE
        with Session(engine) as s:
            sites = s.exec(select(SiteProject).where(SiteProject.status == "PUBLISHED")).all()
            for site in sites:
                try:
                    index_html = (json.loads(site.bundle_json or "{}").get("index.html") or "")
                    stale_reason = None
                    if "dentalai-site-v4" not in index_html:
                        stale_reason = "dentalai-site-v4"
                    elif BLOG_WINDOW_SIGNATURE not in index_html:
                        stale_reason = "v68-blog-window"
                    if stale_reason is None:
                        continue
                    content = json.loads(site.content_json or "{}")
                    content["template_id"] = site.template_id
                    posts = s.exec(
                        select(SitePost).where(SitePost.site_project_id == site.id).order_by(SitePost.id.desc())
                    ).all()
                    site.bundle_json = json.dumps(
                        site_builder.render_bundle(site, content, posts), ensure_ascii=False
                    )
                    site.bundle_version += 1
                    s.add(site)
                    _audit(s, site, None, "BUNDLE_REFRESHED", {"reason": stale_reason})
                except Exception:  # noqa: BLE001 - tek site hatası diğerlerini durdurmaz
                    continue
            s.commit()
    except Exception:  # noqa: BLE001 - başlangıç bakımı isteği bloklamaz
        pass


def _try_add_render_custom_domain(domain: str) -> str:
    """RENDER_API_KEY varsa Render servisine özel alan adı eklemeyi dener."""
    api_key = (os.getenv("RENDER_API_KEY") or "").strip()
    service_id = (os.getenv("RENDER_SERVICE_ID") or "").strip()
    if not api_key or not service_id:
        return "render-manuel"
    import urllib.error
    import urllib.request

    body = json.dumps({"name": domain}).encode()
    request = urllib.request.Request(
        f"https://api.render.com/v1/services/{service_id}/custom-domains",
        data=body,
        headers={"Content-Type": "application/json", "Authorization": f"Bearer {api_key}", "Accept": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=15) as response:
            return "render-ok" if response.status in (200, 201) else f"render-{response.status}"
    except urllib.error.HTTPError as exc:
        return f"render-{exc.code}"
    except Exception:
        return "render-hata"
