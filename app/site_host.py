"""Yayınlanmış hekim sitelerinin sunumu.

İki sunum yolu:
1. Yol tabanlı önizleme: https://app/s/{slug} — yayınlanmış siteler herkese açık.
2. Özel alan adı: Host başlığı aktif bir custom_domain'e eşleşirse statik
   paket o alan adından servis edilir (middleware, DNS tarafına dokunmaz).

Paket DB'de (SiteProject.bundle_json) tutulur; bellek içi kısa TTL'li
önbellek ile DB baskısı düşürülür.
"""

from __future__ import annotations

import json
import re
import threading
import time
from collections import OrderedDict
from typing import Optional

from fastapi.responses import HTMLResponse, Response

from app.site_web_models import SiteProject

_SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,79}$")
_DOMAIN_RE = re.compile(r"^[a-z0-9][a-z0-9.-]{0,188}[a-z0-9]$")

_CACHE_TTL_SECONDS = 60
_DOMAIN_CACHE_MAX_ENTRIES = 4096
_bundle_cache: dict[str, tuple[float, dict]] = {}
_cache_lock = threading.Lock()
_domain_cache: OrderedDict[str, tuple[float, Optional[int]]] = OrderedDict()
_domain_lock = threading.Lock()

# site_web_api.register() çağrısında doldurulur (dairesel içe aktarmayı önler).
_main_module = None


# ---------------------------------------------------------------------------
# Ziyaret istatistiği (hosting paneli benzeri): bellek içi toplam + arka plan
# yazma. Sunum yolu asla istatistik yüzünden yavaşlamaz veya kesilmez.
# ---------------------------------------------------------------------------

_view_lock = threading.Lock()
_view_buffer: dict[int, dict] = {}
_view_flusher_started = False
_VIEW_FLUSH_SECONDS = 15.0


def _utcnow():
    from datetime import datetime, timezone

    return datetime.now(timezone.utc)


def _today():
    return _utcnow().date()


def _record_view(site_id: int, path: str) -> None:
    """Bir HTML sayfa görüntülemesini sayar; her hatada sessizce atlanır."""
    global _view_flusher_started
    try:
        if not _view_flusher_started:
            with _view_lock:
                if not _view_flusher_started:
                    _start_view_flusher()
                    _view_flusher_started = True
        today = _today()
        with _view_lock:
            entry = _view_buffer.get(site_id)
            if entry is None or entry["day"] != today:
                entry = {"day": today, "views": 0, "blog_views": 0}
                _view_buffer[site_id] = entry
            entry["views"] += 1
            if path.startswith("blog/"):
                entry["blog_views"] += 1
    except Exception:  # noqa: BLE001 - istatistik sunumu asla bozmaz
        pass


def _start_view_flusher() -> None:
    def _run():
        while True:
            time.sleep(_VIEW_FLUSH_SECONDS)
            try:
                flush_site_views()
            except Exception:  # noqa: BLE001
                pass

    threading.Thread(target=_run, name="site-view-flusher", daemon=True).start()


def flush_site_views() -> None:
    """Birikmiş ziyaret sayaçlarını veritabanına yazar (testlerde de çağrılır)."""
    engine = getattr(_main_module, "engine", None) if _main_module is not None else None
    if engine is None:
        return
    with _view_lock:
        pending = [(site_id, dict(entry)) for site_id, entry in _view_buffer.items()]
        _view_buffer.clear()
    if not pending:
        return
    from sqlmodel import Session, select

    from app.site_web_models import SiteViewDaily

    for site_id, entry in pending:
        try:
            with Session(engine) as s:
                row = s.exec(
                    select(SiteViewDaily).where(
                        SiteViewDaily.site_project_id == site_id,
                        SiteViewDaily.day == entry["day"],
                    )
                ).first()
                if row is None:
                    s.add(SiteViewDaily(
                        site_project_id=site_id, day=entry["day"],
                        views=entry["views"], blog_views=entry["blog_views"],
                    ))
                else:
                    row.views += entry["views"]
                    row.blog_views += entry["blog_views"]
                    s.add(row)
                s.commit()
        except Exception:  # noqa: BLE001 - sayaç kaybı servis kesintisi değildir
            pass


def site_view_totals(engine, site_id: int, days: int = 7) -> tuple[int, int]:
    """(son N gün görüntüleme, toplam görüntüleme) döndürür."""
    from datetime import timedelta

    from sqlmodel import Session, func, select

    from app.site_web_models import SiteViewDaily

    try:
        with Session(engine) as s:
            cutoff = _today() - timedelta(days=days - 1)
            recent = s.exec(
                select(func.coalesce(func.sum(SiteViewDaily.views), 0)).where(
                    SiteViewDaily.site_project_id == site_id,
                    SiteViewDaily.day >= cutoff,
                )
            ).one()
            total = s.exec(
                select(func.coalesce(func.sum(SiteViewDaily.views), 0)).where(
                    SiteViewDaily.site_project_id == site_id,
                )
            ).one()
            return int(recent or 0), int(total or 0)
    except Exception:  # noqa: BLE001 - istatistik okunamazsa 0 gösterilir
        return 0, 0


def set_main_module(module) -> None:
    global _main_module
    _main_module = module

_HEADERS_BASE = {
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "strict-origin-when-cross-origin",
}
# Yol tabanlı önizleme Google'da app domain'i altında indekslenmesin.
_HEADERS_PREVIEW_NOINDEX = {**_HEADERS_BASE, "X-Robots-Tag": "noindex, nofollow"}


def _content_type_for(path: str) -> str:
    if path.endswith(".xml"):
        return "application/xml; charset=utf-8"
    if path.endswith(".txt"):
        return "text/plain; charset=utf-8"
    return "text/html; charset=utf-8"


def _get_site_by_slug(session, slug: str) -> Optional[SiteProject]:
    if not _SLUG_RE.match(slug or ""):
        return None
    from sqlmodel import select

    return session.exec(select(SiteProject).where(SiteProject.slug == slug)).first()


def _get_site_by_domain(session, host: str) -> Optional[SiteProject]:
    from sqlmodel import select

    host = (host or "").strip().lower()
    if not host or not _DOMAIN_RE.match(host):
        return None
    now = time.monotonic()
    with _domain_lock:
        cached = _domain_cache.get(host)
        if cached and now - cached[0] < _CACHE_TTL_SECONDS:
            site_id = cached[1]
        else:
            site_id = None
            if len(_domain_cache) < _DOMAIN_CACHE_MAX_ENTRIES:
                site = session.exec(
                    select(SiteProject).where(SiteProject.custom_domain == host, SiteProject.domain_status == "ACTIVE")
                ).first()
                if site:
                    site_id = site.id
                _domain_cache[host] = (now, site_id)
            else:
                # Önbellek dolu (host-sprey): bilinmeyen host'lar DB'ye inmez.
                _domain_cache[host] = (now, None)
                _domain_cache.move_to_end(host)
                _domain_cache.popitem(last=False)
    if site_id is None:
        return None
    return session.get(SiteProject, site_id)


def _load_bundle(site: SiteProject) -> dict:
    """Yayın paketini kısa TTL ile önbellekten ver; bozuksa boş sözlük."""
    now = time.monotonic()
    with _cache_lock:
        cached = _bundle_cache.get(str(site.id))
        if cached and now - cached[0] < _CACHE_TTL_SECONDS and cached[1].get("_v") == site.bundle_version:
            return cached[1]
    try:
        bundle = json.loads(site.bundle_json or "{}")
        if not isinstance(bundle, dict):
            bundle = {}
    except Exception:
        bundle = {}
    bundle["_v"] = site.bundle_version
    with _cache_lock:
        _bundle_cache[str(site.id)] = (now, bundle)
        if len(_bundle_cache) > 500:
            _bundle_cache.pop(next(iter(_bundle_cache)))
    return bundle


def _serve_file(bundle: dict, path: str, *, headers: dict, status_ok: int = 200) -> Response:
    path = (path or "").strip().strip("/")
    if path in ("", "index.html"):
        file_path = "index.html"
    elif path == "sitemap.xml" or path == "robots.txt":
        file_path = path
    elif path.startswith("blog/") and path.endswith(".html"):
        file_path = path
    else:
        file_path = path.rstrip("/") + ".html" if "/" in path else None

    if not file_path or file_path not in bundle:
        return HTMLResponse(
            "<!doctype html><meta charset='utf-8'><title>Sayfa bulunamadı</title>"
            "<p style='font-family:sans-serif;padding:3rem;text-align:center'>"
            "Aradığınız sayfa bulunamadı. <a href='./'>Ana sayfaya dönün</a>.</p>",
            status_code=404,
            headers={**headers, "Cache-Control": "no-store"},
        )
    body = bundle[file_path]
    if not isinstance(body, str):
        return HTMLResponse("Sayfa içerik hatası.", status_code=500, headers=headers)
    return Response(
        content=body,
        status_code=status_ok,
        media_type=_content_type_for(file_path),
        headers={**headers, "Cache-Control": "public, max-age=120"},
    )


def serve_site_response(session, site: SiteProject, path: str, *, preview_mode: bool) -> Response:
    """Paketen tek dosya servis et (path preview ve custom domain ortak kullanan)."""
    if site.status != "PUBLISHED":
        return HTMLResponse(
            "<!doctype html><meta charset='utf-8'><meta name='viewport' "
            "content='width=device-width,initial-scale=1'>"
            "<title>Site yakında yayında</title>"
            "<body style='margin:0;font-family:system-ui,sans-serif;background:#f5f7fb;"
            "min-height:100vh;display:flex;align-items:center;justify-content:center'>"
            "<div style='text-align:center;padding:40px 24px;max-width:420px'>"
            "<div style='width:56px;height:56px;margin:0 auto 16px;border-radius:14px;"
            "background:#0c352f;color:#fff;font-size:26px;line-height:56px'>&#129715;</div>"
            "<h1 style='color:#102033;font-size:20px;margin:0 0 8px'>Bu site yakında yayında</h1>"
            "<p style='color:#53657B;font-size:14px;line-height:1.6;margin:0'>"
            "Site sahibi içeriğini hazırlıyor. Kısa süre içinde tekrar deneyin.</p>"
            "</div></body>",
            status_code=404, headers={"Cache-Control": "no-store"},
        )
    _record_page_view(site, path)
    bundle = _load_bundle(site)
    if not bundle or "index.html" not in bundle:
        return HTMLResponse("Site paketi hazırlanıyor.", status_code=404, headers={"Cache-Control": "no-store"})
    headers = _HEADERS_PREVIEW_NOINDEX if preview_mode else dict(_HEADERS_BASE)
    return _serve_file(bundle, path, headers=headers)


def _record_page_view(site: SiteProject, path: str) -> None:
    """HTML sayfa görüntülemelerini sayar (ana sayfa + blog yazıları).

    Varlıklar (görseller), sitemap ve robots sayılmaz; yalnız insanların
    açtığı sayfalar istatistiğe girer. Blog yolu uzantısız gelir
    (blog/slug); dosya çözümlemesi .html ekler.
    """
    is_home = path in ("", "index.html")
    is_post = path.startswith("blog/") and not path.endswith((".xml", ".txt"))
    if is_home or is_post:
        _record_view(site.id, path)


def serve_site_asset(site: SiteProject, key: str) -> Response:
    """Site görselini object storage'dan servis eder (taslakken de: ön izleme).

    Anahtarlar rastgele üretilir; yalnız geçerli biçimli anahtarlar diskten
    okunur. Yol denemesi (../ vb.) düzenli ifade tarafından elenir.
    """
    from app import object_storage

    if not re.match(r"^[A-Za-z0-9._-]{1,120}$", key or ""):
        return Response("Görsel bulunamadı.", status_code=404, headers={"Cache-Control": "no-store"})
    path = f"site-assets/{site.slug}/{key}"
    try:
        local = object_storage.ensure_local(path)
        data = local.read_bytes()
    except Exception:
        return Response("Görsel bulunamadı.", status_code=404, headers={"Cache-Control": "no-store"})
    media = "image/jpeg"
    lower = key.lower()
    if lower.endswith(".png"):
        media = "image/png"
    elif lower.endswith(".webp"):
        media = "image/webp"
    return Response(
        content=data,
        media_type=media,
        headers={**_HEADERS_BASE, "Cache-Control": "public, max-age=3600"},
    )


def invalidate_bundle_cache(site_id: int) -> None:
    with _cache_lock:
        _bundle_cache.pop(str(site_id), None)
    with _domain_lock:
        _domain_cache.clear()


class SiteHostMiddleware:
    """Özel alan adından gelen istekleri doğrudan site paketine yönlendirir.

    Yalnızca ACTIVE durumlu kayıtlı domain host'ları yakalar; app domain'i,
    statik dosyalar ve sağlık uçları hiçbir zaman eşleşmediği için akış
    değişmez. Saf ASGI: websocket/streaming akışını bozmaz. Yalnız GET
    istekleri paketten servis edilir; POST'lar app rotalarına düşer.
    """

    def __init__(self, app, engine_provider):
        self.app = app
        # Lambda: test monkeypatch'leri istek anında devreye girsin.
        self._engine_provider = engine_provider

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or scope.get("method", "GET") != "GET":
            # Yalnız GET statik paketten servis edilir; POST'lar (randevu formu
            # gibi) app rotalarına düşer.
            await self.app(scope, receive, send)
            return
        headers = scope.get("headers") or []
        host = ""
        for key, value in headers:
            if key == b"host":
                host = value.decode("latin-1", "ignore")
                break
        host = host.split(":", 1)[0].strip().lower()
        if not host:
            await self.app(scope, receive, send)
            return

        from starlette.concurrency import run_in_threadpool
        from sqlmodel import Session

        engine = self._engine_provider()
        if engine is None:
            await self.app(scope, receive, send)
            return

        def lookup():
            try:
                with Session(engine) as s:
                    return _get_site_by_domain(s, host)
            except Exception:
                return None

        site = await run_in_threadpool(lookup)
        if site is None:
            await self.app(scope, receive, send)
            return

        path = scope.get("path", "/").lstrip("/")

        def serve():
            with Session(engine) as s:
                fresh = s.get(SiteProject, site.id)
                if fresh is None:
                    return None
                # Özel alan adından görsel: /g/{anahtar} — paket dosyası değil.
                if path.startswith("g/") and "/" not in path[2:]:
                    return serve_site_asset(fresh, path[2:])
                return serve_site_response(s, fresh, path, preview_mode=False)

        response = await run_in_threadpool(serve)
        if response is None:
            await self.app(scope, receive, send)
            return
        await response(scope, receive, send)


def _serve_profile_photo(session, site: SiteProject) -> Response:
    """Hekimin profil fotoğrafını object storage'dan (R2/yerel) servis eder."""
    from app import object_storage

    if site.status != "PUBLISHED":
        return HTMLResponse("Site henüz yayınlanmadı.", status_code=404, headers={"Cache-Control": "no-store"})
    main_mod = _main_module
    if main_mod is None:
        return Response("Fotoğraf kullanılamıyor.", status_code=404, headers={"Cache-Control": "no-store"})

    user = session.get(main_mod.User, site.user_id)
    photo_path = getattr(user, "profile_photo_path", None) if user else None
    if not photo_path:
        return Response("Fotoğraf bulunamadı.", status_code=404, headers={"Cache-Control": "no-store"})
    try:
        local = object_storage.ensure_local(photo_path)
        data = local.read_bytes()
    except Exception:
        return Response("Fotoğraf bulunamadı.", status_code=404, headers={"Cache-Control": "no-store"})
    media = "image/jpeg"
    lower = photo_path.lower()
    if lower.endswith(".png"):
        media = "image/png"
    elif lower.endswith(".webp"):
        media = "image/webp"
    return Response(
        content=data,
        media_type=media,
        headers={**_HEADERS_BASE, "Cache-Control": "public, max-age=3600"},
    )
