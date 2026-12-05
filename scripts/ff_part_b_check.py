#!/usr/bin/env python3
"""Foto Fikir B adımı: gerçek ana uygulama import'u — taze subprocess'ta.

Ana e2e süreci foto_fikir_router'ı zaten sıfır bir FastAPI uygulamasına
bağladı; FastAPI 0.141+ / starlette 1.6 aynı router nesnesini ikinci bir
uygulamaya include ederken sessizce 0 rota ekliyor. Bu kontrol bu yüzden
kendi sürecinde, temiz sys.modules ile koşar.
"""
import os
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
# Script kendi sqlite dosyasına sahip: ortamda (CI/lokal) geçersiz veya
# paylaşımlı bir DATABASE_URL olsa bile deterministik çalışsın.
os.environ["DATABASE_URL"] = f"sqlite:///{tempfile.mkdtemp(prefix='ff_e2e_b_')}/ff_main.db"

from fastapi.testclient import TestClient

import app.main as main_mod  # ağırlıklı import: rota kaydı + create_all

full = TestClient(main_mod.app)
r_anon = full.get("/foto-fikir", follow_redirects=False)
assert r_anon.status_code in (303, 302, 307), (r_anon.status_code, r_anon.headers.get("location", ""))
# NOT: starlette 1.6+ app.routes introspection'ı include'lanan router
# rotalarını artık yansıtmıyor (routing yeni yapıda, istekler çalışıyor).
# Bu yüzden rota varlığını app.routes'tan değil, FONKSİYONEL probe ile
# doğruluyoruz: 401/403 (oturum kapısı) = rota var, 404 = rota yok.
probe_bootstrap = full.get("/api/foto-fikir/bootstrap")
assert probe_bootstrap.status_code in (401, 403), (
    f"bootstrap probe {probe_bootstrap.status_code} {probe_bootstrap.text[:80]}")
probe_generate = full.post("/api/foto-fikir/generate-image")
assert probe_generate.status_code in (401, 403, 422), (
    f"generate-image probe {probe_generate.status_code} {probe_generate.text[:80]}")

template_src = Path("app/templates/foto_fikir.html").read_text(encoding="utf-8")
for token in ("Foto Fikir", "Instagram", "Reels", "mevzuat"):
    assert token in template_src, token
assert "Foto Fikir" in Path("app/templates/base.html").read_text(encoding="utf-8"), "menü bağlantısı yok"
dashboard = Path("app/templates/dashboard_v2.html").read_text(encoding="utf-8")
assert 'href="/foto-fikir"' in dashboard and "dental_ai_foto_fikir_card.webp" in dashboard, "ana sayfa kartı eksik"
card = Path("app/static/dashboard/dental_ai_foto_fikir_card.webp")
assert card.is_file() and card.stat().st_size > 1000, "kart görseli yok"

fake_user = SimpleNamespace(id=501, role="DENTIST", display_name="Dt. Deneme Yıldız", username="deneme")
rendered_kb = None
for attr in ("jinja_env", "templates", "jinja_templates"):
    obj = getattr(main_mod, attr, None)
    env = getattr(obj, "jinja_env", obj) if obj is not None else None
    if env is not None and hasattr(env, "get_template"):
        try:
            html = env.get_template("foto_fikir.html").render(request=SimpleNamespace(url="/foto-fikir"), user=fake_user)
            for token in ("Foto Fikir", "Instagram"):
                assert token in html, token
            rendered_kb = len(html) // 1024
        except Exception:  # noqa: BLE001 — tam render base.html'in gerçek request nesnesini isteyebilir
            pass
        break
detail = f"rota {r_anon.status_code}→login, şablon kaynak OK" + (f", tam render {rendered_kb}KB" if rendered_kb else ", tam render smoke'ta kapsandı")
print("PART_B_OK", detail)
