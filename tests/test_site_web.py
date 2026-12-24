"""Hekim Web Sitesi uçtan uca senaryolar: sihirbaz, prefill, yayın, sunum,
blog, alan adı sipariş/ödeme/yönetici akışı, güvenlik, SEO invaryantları,
mobil V60 uçları ve randevu formu."""
import json
import re
import uuid
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session, SQLModel, create_engine, select

from app.clinic_network_models import ClinicProfile  # isort:skip
from app import main  # isort:skip  (main önce: site_web_api main'e register olur)
from app import mobile_api, site_builder, site_host, site_web_api
from app.site_web_models import DomainOrder, SiteAppointment, SiteEvent, SitePost, SiteProject

SESSION_COOKIE = "dental_ai_session"
_TOKENS = {}


def _token_for(user_id: int) -> str:
    if user_id not in _TOKENS:
        _TOKENS[user_id] = "tok" + str(user_id) + "-" + uuid.uuid4().hex[:24]
    return _TOKENS[user_id]


@pytest.fixture
def site_env(monkeypatch, tmp_path):
    engine = create_engine("sqlite:///" + str(tmp_path / "site.db"), connect_args={"check_same_thread": False})
    SQLModel.metadata.create_all(engine)
    monkeypatch.setattr(main, "engine", engine)
    monkeypatch.setattr(site_web_api, "engine", engine)
    monkeypatch.setattr(mobile_api, "engine", engine)
    monkeypatch.chdir(tmp_path)
    with Session(engine) as s:
        now = main._utcnow_naive()
        s.add(main.User(id=1, username="dr-demo", display_name="Demet Yılmaz", role="DOCTOR",
                        email="dr@example.test", email_verified_at=now))
        s.add(main.User(id=2, username="dr-diger", display_name="Demet Yılmaz", role="DOCTOR",
                        email="dr2@example.test", email_verified_at=now))
        s.add(main.User(id=3, username="admin", display_name="Yonetici", role="ADMIN",
                        email="dentalaidestek@gmail.com", email_verified_at=now))
        for user_id in (1, 2, 3):
            s.add(main.SessionToken(token_hash=main.hash_session_token(_token_for(user_id)), user_id=user_id,
                                   expires_at=now + timedelta(days=1)))
        s.add(main.AdminVerifiedSession(token_hash=main.hash_session_token(_token_for(3)), user_id=3))
        s.add(main.ExpertProfile(user_id=1, specialty="İmplantoloji", academic_title="Dr. Dt.",
                                 institution="Yılmaz Dental", phone="+90 555 111 22 33",
                                 bio="Kliniğimiz 2015'ten beri Kadıköy'de hizmet veriyor."))
        s.add(main.UserAccountMeta(user_id=1, professional_title="Diş Hekimi"))
        s.commit()
    site_host._bundle_cache.clear()
    site_host._domain_cache.clear()
    site_host._view_buffer.clear()
    site_web_api._appoint_seen.clear()
    yield engine
    site_host._bundle_cache.clear()
    site_host._domain_cache.clear()
    site_host._view_buffer.clear()
    site_web_api._appoint_seen.clear()



def _site_of(engine, user_id: int):
    from sqlmodel import select

    with Session(engine) as s:
        return s.exec(select(SiteProject).where(SiteProject.user_id == user_id)).first()

def _client(engine) -> TestClient:
    return TestClient(main.app)


def _login(client: TestClient, user_id: int) -> None:
    client.cookies.set(SESSION_COOKIE, _token_for(user_id))


def _create_site(engine, client, template="klinik", services="implant,ortodonti") -> dict:
    _login(client, 1)
    response = client.post("/web-sitem/olustur", data={"template_id": template, "service_keys": services},
                           headers={"Origin": "http://testserver", "Host": "testserver"}, follow_redirects=False)
    assert response.status_code == 303, response.text
    site = _site_of(engine, 1)
    return {"id": site.id, "slug": site.slug, "status": site.status}


def _publish(client, engine, user_id=1) -> SiteProject:
    _login(client, user_id)
    response = client.post("/web-sitem/yayinla", headers={"Origin": "http://testserver"})
    assert response.status_code == 200, response.text
    assert response.json()["ok"]
    return _site_of(engine, user_id)


# ---------------------------------------------------------------------------
# Sihirbaz + prefill
# ---------------------------------------------------------------------------

def test_wizard_gorunur_ve_site_olusur(site_env):
    client = _client(site_env)
    _login(client, 1)
    html = client.get("/web-sitem").text
    assert "Şablon seçin" in html
    assert "İmplant Tedavisi" in html  # hizmet kataloğu listeleniyor

    site = _create_site(site_env, client)
    assert site["status"] == "DRAFT"
    panel = client.get("/web-sitem").text
    assert site["slug"] in panel
    assert "Taslak" in panel


def test_prefill_olgusal_alanlar_birebir_kopyalanir(site_env):
    client = _client(site_env)
    site = _create_site(site_env, client)
    with Session(site_env) as s:
        project = s.get(SiteProject, site["id"])
        content = json.loads(project.content_json)
    # DB'den kelimesi kelimesine: telefon, kurum, bio; LLM asla dokunmaz.
    assert content["contact"]["phone"] == "+90 555 111 22 33"
    assert content["site_name"] == "Yılmaz Dental"
    assert "Kadıköy" in content["about_text"]
    assert content["credentials"]["professional_title"] == "Diş Hekimi"
    assert [s["key"] for s in content["services"]] == ["implant", "ortodonti"]


def test_ikinci_site_acilamaz_ve_slug_benzersizdir(site_env):
    client = _client(site_env)
    _create_site(site_env, client)
    response = client.post("/web-sitem/olustur", data={"template_id": "modern", "service_keys": ""},
                           headers={"Origin": "http://testserver"}, follow_redirects=False)
    assert response.status_code == 303
    with Session(site_env) as s:
        count = len(s.exec(__import__("sqlmodel").select(SiteProject)).all())
    assert count == 1

    client2 = _client(site_env)
    _login(client2, 2)
    client2.post("/web-sitem/olustur", data={"template_id": "klinik", "service_keys": "implant"},
                 headers={"Origin": "http://testserver"})
    with Session(site_env) as s:
        projects = s.exec(__import__("sqlmodel").select(SiteProject)).all()
        slugs = [p.slug for p in projects]
    assert len(projects) == 2
    assert len(set(slugs)) == 2  # aynı isimli iki hekim farklı slug alır


# ---------------------------------------------------------------------------
# Yayın + sunum
# ---------------------------------------------------------------------------

def test_yayin_oncesi_gizli_sonrasi_herkese_acik(site_env):
    client = _client(site_env)
    site = _create_site(site_env, client)
    public = _client(site_env)

    response = public.get(f"/s/{site['slug']}")
    assert response.status_code == 404  # taslak herkese kapalı

    _login(client, 1)
    assert public.get(f"/s/{site['slug']}/sitemap.xml").status_code == 404

    project = _publish(client, site_env)
    response = public.get(f"/s/{project.slug}")
    assert response.status_code == 200
    assert "Yılmaz Dental" in response.text
    assert "+90 555 111 22 33" in response.text
    # Sahip önizlemesi taslakta da çalışır.
    _login(client, 1)
    assert client.get("/web-sitem/onizleme").status_code == 200


def test_seo_invaryantlari(site_env):
    client = _client(site_env)
    _create_site(site_env, client)
    project = _publish(client, site_env)
    public = _client(site_env)

    home = public.get(f"/s/{project.slug}")
    assert '<link rel="canonical" href="/s/' + project.slug + '/">' in home.text
    assert '"@type": "Dentist"' in home.text or '"@type":"Dentist"' in home.text
    assert '<meta name="description"' in home.text
    assert "X-Robots-Tag" in home.headers and "noindex" in home.headers["X-Robots-Tag"]

    sitemap = public.get(f"/s/{project.slug}/sitemap.xml")
    assert sitemap.status_code == 200
    assert f"/s/{project.slug}/</loc>" in sitemap.text
    robots = public.get(f"/s/{project.slug}/robots.txt")
    assert "/sitemap.xml" in robots.text


def test_ozel_alan_adindan_sunum(site_env):
    client = _client(site_env)
    _create_site(site_env, client)
    project = _publish(client, site_env)
    with Session(site_env) as s:
        project.custom_domain = "dremetyilmaz.com"
        project.domain_status = "ACTIVE"
        s.add(project)
        s.commit()
    site_host._domain_cache.clear()

    own_domain = TestClient(main.app, base_url="https://dremetyilmaz.com")
    response = own_domain.get("/")
    assert response.status_code == 200
    assert "Yılmaz Dental" in response.text
    assert "noindex" not in (response.headers.get("X-Robots-Tag") or "")

    # Eşleşmeyen host app akışına düşer; site middleware'i karışmaz.
    other = TestClient(main.app, base_url="https://bilinmeyen-site.com")
    fallthrough = other.get("/")
    assert "Yılmaz Dental" not in fallthrough.text


def test_icerik_guncelleme_yeniden_yayin(site_env):
    client = _client(site_env)
    _create_site(site_env, client)
    _login(client, 1)
    payload = {
        "site_name": "Yılmaz Dental Klinik",
        "hero_title": "Gülüşünüz Bize Emanet",
        "phone": "+90 216 555 44 33",
        "template_id": "modern",
        "services": [{"key": "implant", "description": "Yeni implant açıklaması."}],
        "hours": [{"days": "Pzt – Cum", "time": "09:00 – 18:00"}],
    }
    response = client.post("/web-sitem/duzenle-kaydet", json=payload, headers={"Origin": "http://testserver"})
    assert response.status_code == 200 and response.json()["ok"]

    project = _publish(client, site_env)
    with Session(site_env) as s:
        fresh = s.get(SiteProject, project.id)
        content = json.loads(fresh.content_json)
    assert content["site_name"] == "Yılmaz Dental Klinik"
    assert content["contact"]["phone"] == "+90 216 555 44 33"
    assert content["template_id"] == "modern"

    public = _client(site_env)
    assert "Gülüşünüz Bize Emanet" in public.get(f"/s/{project.slug}").text


# ---------------------------------------------------------------------------
# Blog
# ---------------------------------------------------------------------------

def _create_post(client, title="İmplant sonrası bakım", body="## Başlık\n\nİlk paragraf.\n- madde"):
    response = client.post("/web-sitem/blog/kaydet", json={"title": title, "body_text": body},
                            headers={"Origin": "http://testserver"})
    assert response.status_code == 200, response.text
    return response.json()["id"]


def test_blog_yayin_ve_sunum(site_env):
    client = _client(site_env)
    _create_site(site_env, client)
    _login(client, 1)
    post_id = _create_post(client)

    # Taslak yazı pakette yok.
    project = _publish(client, site_env)
    public = _client(site_env)
    assert "/blog/" not in public.get(f"/s/{project.slug}").text

    response = client.post(f"/web-sitem/blog/{post_id}/durum", json={"action": "yayinla"},
                           headers={"Origin": "http://testserver"})
    assert response.status_code == 200 and response.json()["ok"]

    with Session(site_env) as s:
        slug = s.get(SitePost, post_id).slug
    home = public.get(f"/s/{project.slug}")
    assert "İmplant sonrası bakım" in home.text
    post_page = public.get(f"/s/{project.slug}/blog/{slug}")
    assert post_page.status_code == 200
    assert "<h2>Başlık</h2>" in post_page.text

    # Yayından alınınca paket tazelenir ve yazı kalkar.
    client.post(f"/web-sitem/blog/{post_id}/durum", json={"action": "geri-al"},
                headers={"Origin": "http://testserver"})
    assert "İmplant sonrası bakım" not in public.get(f"/s/{project.slug}").text


def test_blog_yetki_siniri(site_env):
    client = _client(site_env)
    _create_site(site_env, client)
    _login(client, 1)
    post_id = _create_post(client)

    other = _client(site_env)
    _login(other, 2)
    response = other.post(f"/web-sitem/blog/{post_id}/durum", json={"action": "sil"},
                          headers={"Origin": "http://testserver"})
    assert response.status_code == 404
    with Session(site_env) as s:
        assert s.get(SitePost, post_id) is not None


# ---------------------------------------------------------------------------
# AI metinleri
# ---------------------------------------------------------------------------

def test_ai_metinleri_duser_ve_kusulur(site_env, monkeypatch):
    # AI çalışıyor: anlatı metinleri değişir, olgusal alanlar korunur.
    def fake_ai(prompt, response_schema=None):
        return json.dumps({
            "hero_subtitle": "Yeni nesil, sakin bir klinik deneyimi.",
            "about_text": "Hakkımızda paragrafı AI tarafından yazıldı. " * 5,
            "seo_description": "AI SEO açıklaması 1450.",
            "service_descriptions": [{"key": "implant", "description": "AI implant açıklaması yeterince uzun bir cümle."}],
        })

    monkeypatch.setattr(site_web_api, "_ask", fake_ai)
    client = _client(site_env)
    site = _create_site(site_env, client)
    with Session(site_env) as s:
        project = s.get(SiteProject, site["id"])
        content = json.loads(project.content_json)
    assert project.ai_text_ok is True
    assert content["hero"]["subtitle"] == "Yeni nesil, sakin bir klinik deneyimi."
    assert content["contact"]["phone"] == "+90 555 111 22 33"  # olgusal alan kopyası bozulmaz

    # AI hata verirse varsayılan metinlerle site kurulmaya devam eder.
    def broken_ai(prompt, response_schema=None):
        raise RuntimeError("provider arizali")

    monkeypatch.setattr(site_web_api, "_ask", broken_ai)
    other_client = _client(site_env)
    _login(other_client, 2)
    other_client.post("/web-sitem/olustur", data={"template_id": "klinik", "service_keys": "implant"},
                      headers={"Origin": "http://testserver"})
    with Session(site_env) as s:
        second = _site_of(site_env, 2)
    assert second.ai_text_ok is False
    content2 = json.loads(second.content_json)
    assert content2["hero"]["subtitle"]  # varsayılan metin dolu


# ---------------------------------------------------------------------------
# Alan adı akışı
# ---------------------------------------------------------------------------

def _rdap(monkeypatch, status):
    monkeypatch.setattr(site_builder, "check_domain_availability", lambda domain: (status, None))


def test_domain_musaitlik_ve_gecersiz_istekler(site_env, monkeypatch):
    client = _client(site_env)
    _login(client, 1)
    _rdap(monkeypatch, "available")

    response = client.post("/web-sitem/alan-adi/musaitlik", json={"domain": "dremet"},
                           headers={"Origin": "http://testserver"})
    data = response.json()
    assert data["domain"] == "dremet.com"
    assert data["status"] == "available"

    # URL yapıştırılıp yazılsa da normalleştirilir.
    pasted = client.post("/web-sitem/alan-adi/musaitlik", json={"domain": "https://dremet.com/"},
                         headers={"Origin": "http://testserver"}).json()
    assert pasted["domain"] == "dremet.com"

    for bad in [("hekim@dremet.com", "e-posta değil"), ("dremet.net.tr", ".com"),
                ("", "boş olamaz"), ("-gecerliolmaz-.com", "başta/sonda tire")]:
        result = client.post("/web-sitem/alan-adi/musaitlik", json={"domain": bad[0]},
                             headers={"Origin": "http://testserver"})
        assert result.status_code == 400, bad

    _rdap(monkeypatch, "taken")
    data = client.post("/web-sitem/alan-adi/musaitlik", json={"domain": "dremet.com"},
                       headers={"Origin": "http://testserver"}).json()
    assert data["status"] == "taken"


def test_odeme_akisi_ve_admin_onayi(site_env, monkeypatch):
    client = _client(site_env)
    _create_site(site_env, client)
    _publish(client, site_env)
    _login(client, 1)
    _rdap(monkeypatch, "available")

    response = client.post("/web-sitem/alan-adi/siparis", json={"domain": "dremet.com", "years": 2},
                           headers={"Origin": "http://testserver"})
    assert response.status_code == 200
    order_id = response.json()["order_id"]
    assert response.json()["price_try"] > 0

    # Aynı sıırada ikinci sipariş açılamaz.
    again = client.post("/web-sitem/alan-adi/siparis", json={"domain": "digerad.com"},
                        headers={"Origin": "http://testserver"})
    assert again.status_code == 409

    payment = client.post("/web-sitem/alan-adi/odeme",
                          data={"note": "21.12.2026 havale"},
                          files={"receipt": ("dekont.png", b"\x89PNG-fake", "image/png")},
                          headers={"Origin": "http://testserver"})
    assert payment.status_code == 200 and payment.json()["ok"]

    with Session(site_env) as s:
        order = s.get(DomainOrder, order_id)
        assert order.status == "PAYMENT_SUBMITTED"
        assert order.receipt_path and "site-receipts" in order.receipt_path

    # Yönetici olmayan onaylayamaz。
    _login(client, 1)
    admin_path = main.ADMIN_CENTER_PATH
    assert client.post(f"{admin_path}/web-siteleri/siparis/{order_id}/onayla",
                       headers={"Origin": "http://testserver"}).status_code == 403

    # Yönetici onayı -> kayıt -> alan adı aktif。
    admin = _client(site_env)
    _login(admin, 3)
    page = admin.get(f"{admin_path}/web-siteleri")
    assert "dremet.com" in page.text
    assert admin.post(f"{admin_path}/web-siteleri/siparis/{order_id}/onayla",
                      headers={"Origin": "http://testserver"}, follow_redirects=False).status_code == 303

    # Kayıt: site PUBLISHED olmalı; alan adı bağlanır。
    assert admin.post(f"{admin_path}/web-siteleri/siparis/{order_id}/kayit-tamamlandi",
                      headers={"Origin": "http://testserver"}, follow_redirects=False).status_code == 303

    with Session(site_env) as s:
        order = s.get(DomainOrder, order_id)
        project = s.get(SiteProject, order.site_project_id)
        assert order.status == "REGISTERED"
        assert project.domain_status == "ACTIVE"
        assert project.custom_domain == "dremet.com"

    site_host._domain_cache.clear()
    own = TestClient(main.app, base_url="https://dremet.com")
    assert own.get("/").status_code == 200

    # Denetim izi tamamlandı mı?
    with Session(site_env) as s:
        events = s.exec(__import__("sqlmodel").select(SiteEvent).where(
            SiteEvent.site_project_id == project.id)).all()
    actions = {e.action for e in events}
    assert {"SITE_CREATED", "SITE_PUBLISHED", "DOMAIN_ORDERED", "PAYMENT_SUBMITTED",
            "PAYMENT_APPROVED", "DOMAIN_ACTIVATED"} <= actions


def test_admin_siteyi_askiya_alir(site_env):
    client = _client(site_env)
    _create_site(site_env, client)
    project = _publish(client, site_env)
    admin_path = main.ADMIN_CENTER_PATH
    admin = _client(site_env)
    _login(admin, 3)
    assert admin.post(f"{admin_path}/web-siteleri/site/{project.id}/askiya-al",
                     headers={"Origin": "http://testserver"}, follow_redirects=False).status_code == 303
    public = _client(site_env)
    assert public.get(f"/s/{project.slug}").status_code == 404
    admin.post(f"{admin_path}/web-siteleri/site/{project.id}/askiya-al",
               headers={"Origin": "http://testserver"})
    assert public.get(f"/s/{project.slug}").status_code == 200


# ---------------------------------------------------------------------------
# Güvenlik
# ---------------------------------------------------------------------------

def test_csrf_origin_koruma(site_env):
    client = _client(site_env)
    _login(client, 1)
    response = client.post("/web-sitem/olustur", data={"template_id": "klinik"},
                           headers={"Origin": "https://kotu-site.example"})
    assert response.status_code == 403
    with Session(site_env) as s:
        assert s.exec(__import__("sqlmodel").select(SiteProject)).first() is None


def test_anonim_istekler_login_yonlendirir(site_env):
    client = _client(site_env)
    assert client.get("/web-sitem", follow_redirects=False).status_code == 303
    assert client.get("/web-sitem/duzenle", follow_redirects=False).status_code == 303
    assert client.get("/web-sitem/alan-adi", follow_redirects=False).status_code == 303


# ---------------------------------------------------------------------------
# Mobil uçlar (V60 NativeWebSitem şeması) + randevu formu。
# ---------------------------------------------------------------------------

def _bearer(client: TestClient, user_id: int) -> TestClient:
    client.headers["Authorization"] = "Bearer " + _token_for(user_id)
    return client


def test_mobil_site_overview_ucusu(site_env):
    mobile = _bearer(_client(site_env), 1)
    overview = mobile.get("/api/mobile/v1/site/overview").json()
    # V73: sitesiz yanıt artık klinik işaretini de taşır (kurulum galerisi).
    assert overview == {"has_site": False, "has_clinic": False}

    client = _client(site_env)
    _create_site(site_env, client)
    _publish(client, site_env)
    overview = mobile.get("/api/mobile/v1/site/overview").json()
    assert overview["has_site"] is True
    site = overview["site"]
    # V60 siteApi.ts doğrulamasındaki zorunlu alanlar birebir mevcut.
    for key in ("slug", "template_id", "template_name", "status", "domain_status",
                "site_path", "editor_path", "seo_score", "seo_grade", "service_count",
                "appointment_form_enabled", "new_appointments", "appointments_total",
                "posts_published"):
        assert key in site, key
    assert site["site_path"].startswith("/s/")
    assert site["editor_path"] == "/web-sitem"
    assert 0 <= site["seo_score"] <= 100
    assert site["appointment_form_enabled"] is True


def test_randevu_formu_ve_mobil_gelen_kutusu(site_env):
    client = _client(site_env)
    _create_site(site_env, client)

    # Yayınlanmamış sitede randevu formu kapalı。
    blocked = client.post("/s/boyle-bir-site-yok/randevu", json={"name": "Ayşe", "phone": "0555 123 45 67"})
    assert blocked.status_code == 404
    project = _publish(client, site_env)

    # Geçersiz telefon reddedilir。
    bad = client.post(f"/s/{project.slug}/randevu", json={"name": "Ayşe", "phone": "123"})
    assert bad.status_code == 400

    # Geçerli talep kayda geçer。
    ok = client.post(f"/s/{project.slug}/randevu", json={
        "name": "Ayşe Yılmaz", "phone": "0555 123 45 67",
        "topic": "İmplant Tedavisi", "note": "Sabah saatleri uygun.",
    })
    assert ok.status_code == 200 and ok.json()["ok"]
    ok2 = client.post(f"/s/{project.slug}/randevu", json={
        "name": "Mehmet Kaya", "phone": "0532 999 88 77", "topic": "Diş Temizliği ve Bakım",
    })
    assert ok2.status_code == 200

    mobile = _bearer(_client(site_env), 1)
    inbox = mobile.get("/api/mobile/v1/site/appointments").json()
    assert inbox["new_count"] == 2
    assert [a["name"] for a in inbox["items"]] == ["Mehmet Kaya", "Ayşe Yılmaz"]  # yeni önce
    first_id = inbox["items"][0]["id"]

    # Okundu işaretle: new_count düşer。
    marked = mobile.post(f"/api/mobile/v1/site/appointments/{first_id}/status",
                        json={"action": "okundu"})
    assert marked.json() == {"ok": True, "status": "READ"}
    inbox = mobile.get("/api/mobile/v1/site/appointments").json()
    assert inbox["new_count"] == 1
    assert next(a for a in inbox["items"] if a["id"] == first_id)["status"] == "READ"

    # Sil: listeden kalkar。
    deleted = mobile.post(f"/api/mobile/v1/site/appointments/{first_id}/status",
                           json={"action": "sil"})
    assert deleted.json()["ok"]
    inbox = mobile.get("/api/mobile/v1/site/appointments").json()
    assert all(a["id"] != first_id for a in inbox["items"])

    # Özet sayaçları: overview uyumlu。
    overview = mobile.get("/api/mobile/v1/site/overview").json()
    assert overview["site"]["appointments_total"] == 1
    assert overview["site"]["new_appointments"] == 1

    # Yetkisiz kullanıcı (hekim 2) başkasının randevularını göremez。
    other = _bearer(_client(site_env), 2)
    assert other.get("/api/mobile/v1/site/appointments").json() == {"items": [], "new_count": 0}


def test_randevu_hiz_limiti(site_env):
    client = _client(site_env)
    _create_site(site_env, client)
    project = _publish(client, site_env)
    codes = []
    for _ in range(7):
        response = client.post(f"/s/{project.slug}/randevu", json={"name": "Test", "phone": "05550001122"})
        codes.append(response.status_code)
    assert codes[:5] == [200] * 5
    assert codes[5:] == [429, 429]


def test_ozel_domain_randevu_formu(site_env):
    client = _client(site_env)
    _create_site(site_env, client)
    project = _publish(client, site_env)
    with Session(site_env) as s:
        row = s.get(SiteProject, project.id)
        row.custom_domain = "dremetyilmaz.com"
        row.domain_status = "ACTIVE"
        s.add(row)
        s.commit()
    site_host._domain_cache.clear()

    own_domain = TestClient(main.app, base_url="https://dremetyilmaz.com")
    home = own_domain.get("/")
    assert home.status_code == 200
    # Randevu formu özel domainden de çalışır (Host çözümlemesiyle).
    response = own_domain.post("/randevu", json={"name": "Zeynep Ada", "phone": "0544 555 66 77", "topic": "İmplant"})
    assert response.status_code == 200 and response.json()["ok"]
    with Session(site_env) as s:
        count = len(s.exec(__import__("sqlmodel").select(SiteAppointment)).all())
    assert count == 1

    # Geçersiz host'a randevu gitmez。
    stranger = TestClient(main.app, base_url="https://bilinmeyen-site.com")
    assert stranger.post("/randevu", json={"name": "X", "phone": "05550001122"}).status_code == 404


def test_panel_sayfalari_hatasiz_render_olur(site_env, monkeypatch):
    client = _client(site_env)
    _create_site(site_env, client)
    _login(client, 1)
    _rdap(monkeypatch, "available")

    for path in ["/web-sitem", "/web-sitem/duzenle", "/web-sitem/blog",
                 "/web-sitem/blog/yeni", "/web-sitem/alan-adi"]:
        response = client.get(path)
        assert response.status_code == 200, (path, response.status_code)

    post_id = _create_post(client)
    for path in [f"/web-sitem/blog/{post_id}", "/web-sitem/alan-adi"]:
        response = client.get(path)
        assert response.status_code == 200, (path, response.status_code)

    # Alan adı sayfası sipariş sonrası durum görünümünü de hatasız çizer。
    client.post("/web-sitem/alan-adi/siparis", json={"domain": "dremet.com", "years": 1},
                headers={"Origin": "http://testserver"})
    assert client.get("/web-sitem/alan-adi").status_code == 200

    # Yönetici sayfası tablolarla birlikte render olur。
    admin = _client(site_env)
    _login(admin, 3)
    page = admin.get(f"{main.ADMIN_CENTER_PATH}/web-siteleri")
    assert page.status_code == 200 and "web-siteleri" in page.text


# ---------------------------------------------------------------------------
# V62: mobil site akışı — şablon galerisi, uygulama içi kurulum, blok blog,
# taslak ön izleme görselleri, yayın ve canlı içerik güncellemesi。
# ---------------------------------------------------------------------------

_TINY_PNG = bytes.fromhex(
    "89504e470d0a1a0a0000000d4948445200000001000000010806000000"
    "1f15c4890000000d4944415478da63fcffff3f032511100000000049454e44ae426082"
)


def test_blok_serilestirme_gidis_donus(site_env):
    blocks = [
        {"type": "heading", "text": "Diş Eti Kanaması"},
        {"type": "subheading", "text": "Ne Zaman Tehlikeli?"},
        {"type": "paragraph", "text": "Diş eti kanaması çoğu zaman hafif sebeplerden kaynaklanır."},
        {"type": "bullets", "items": ["Sabah fırçalama sonrası", "Sert yiyeceklerde"]},
        {"type": "image", "url": "/s/cihan-akak/g/abc123.jpg", "alt": "Klinik görseli"},
        {"type": "paragraph", "text": ""},
        {"type": "unknown", "text": "atlanır"},
    ]
    body = site_builder.blocks_to_body_text(blocks)
    assert body == (
        "## Diş Eti Kanaması\n"
        "### Ne Zaman Tehlikeli?\n"
        "Diş eti kanaması çoğu zaman hafif sebeplerden kaynaklanır.\n"
        "- Sabah fırçalama sonrası\n"
        "- Sert yiyeceklerde\n"
        "![Klinik görseli](asset:abc123.jpg)"
    )
    parsed = site_builder.parse_body_blocks(body, "cihan-akak")
    assert [b["type"] for b in parsed] == ["heading", "subheading", "paragraph", "bullets", "image"]
    assert parsed[0]["text"] == "Diş Eti Kanaması"
    assert parsed[1]["text"] == "Ne Zaman Tehlikeli?"
    assert parsed[3]["items"] == ["Sabah fırçalama sonrası", "Sert yiyeceklerde"]
    assert parsed[4]["url"] == "/s/cihan-akak/g/abc123.jpg"
    assert parsed[4]["alt"] == "Klinik görseli"
    # Geçersiz görsel adresi (başka sunucu/şema) serileştirilmez。
    assert site_builder.blocks_to_body_text([{"type": "image", "url": "https://evil.com/x.jpg"}]) == ""
    assert site_builder.blocks_to_body_text([{"type": "image", "url": "javascript:alert(1)"}]) == ""
    # HTML kaçışları: gövde HTML'de betik enjeksiyonu blok metninden geçmez。
    html = site_builder.render_body_html("## <script>alert(1)</script>", "/s/x")
    assert "<script>alert(1)</script>" not in html
    assert "&lt;script&gt;" in html


def test_mobil_akis_sablon_galerisinden_yayina(site_env):
    mobile = _bearer(_client(site_env), 1)

    # 1) Şablon galerisi verisi: dört şablon + hizmet kataloğu。
    catalog = mobile.get("/api/mobile/v1/site/templates").json()
    assert [t["id"] for t in catalog["templates"]] == ["klinik", "modern", "kisisel", "butik"]
    assert all({"name", "description", "palette", "hero_style"} <= set(t) for t in catalog["templates"])
    assert len(catalog["services"]) == 10

    # 2) Uygulama içinden site kurulumu: şablon + hizmet seçimi。
    created = mobile.post("/api/mobile/v1/site/create", json={
        "template_id": "modern", "service_keys": ["implant", "temizlik", "acil"]})
    assert created.status_code == 200
    body = created.json()
    assert body["ok"] is True and body["slug"]
    assert body["template"]["name"] == "Modern Minimal"
    assert [s["key"] for s in body["content"]["services"]] == ["implant", "temizlik", "acil"]

    # 3) İkinci kurulum reddedilir。
    again = mobile.post("/api/mobile/v1/site/create", json={"template_id": "klinik", "service_keys": []})
    assert again.status_code == 409

    # 4) İçerik okuma ve düzenleme (taslakken).
    content = mobile.get("/api/mobile/v1/site/content").json()
    assert content["content"]["hero"]["title"]
    slug = body["slug"]
    saved = mobile.post("/api/mobile/v1/site/content", json={
        "hero_title": "Dt. Cihan Akak Diş Kliniği",
        "hero_subtitle": "İstanbul'da modern ve güvenilir diş sağlığı.",
        "about_text": "Hastalarımızı dinler, planı birlikte belirleriz.",
        "phone": "05001112233",
        "hours": [{"days": "Pazartesi", "time": "09:00 – 18:00"}],
        "services": [{"key": "implant", "description": "Titanyum implantlarla kalıcı çözüm."},
                     {"key": "temizlik", "description": ""}],
        "seo_description": "Modern diş kliniği.",
    })
    assert saved.status_code == 200 and saved.json()["ok"] is True
    refreshed = mobile.get("/api/mobile/v1/site/content").json()["content"]
    assert refreshed["hero"]["title"] == "Dt. Cihan Akak Diş Kliniği"
    assert refreshed["contact"]["phone"] == "05001112233"
    assert refreshed["hours"] == [{"days": "Pazartesi", "time": "09:00 – 18:00"}]
    assert len(refreshed["services"]) == 2
    assert refreshed["services"][1]["description"]  # boşsa katalog varsayılanı

    # 5) Blog: blok tabanlı yazı (başlık + alt başlık + görsel) taslakken yazılır。
    post = mobile.post("/api/mobile/v1/site/posts", json={
        "title": "Diş Eti Kanaması Ne Zaman Tehlikeli?",
        "blocks": [
            {"type": "paragraph", "text": "Diş eti kanaması sık görülür ama bazen ciddidir."},
            {"type": "subheading", "text": "Dikkat Çeken Belirtiler"},
            {"type": "bullets", "items": ["Uzun süren kanama", "Şişlik"]},
        ]}).json()
    assert post["ok"] is True and post["status"] == "DRAFT"
    assert [b["type"] for b in post["blocks"]] == ["paragraph", "subheading", "bullets"]
    assert post["excerpt"].startswith("Diş eti kanaması")

    # 6) Görsel yükleme: taslak sitede bile servis edilir (ön izleme gereği).
    upload = mobile.post("/api/mobile/v1/site/upload-image",
                         files={"file": ("klinik.png", _TINY_PNG, "image/png")})
    assert upload.status_code == 200
    image_url = upload.json()["url"]
    assert image_url.startswith(f"/s/{slug}/g/") and image_url.endswith(".png")
    served = _client(site_env).get(image_url)
    assert served.status_code == 200 and served.content == _TINY_PNG
    assert served.headers["content-type"].startswith("image/png")
    # Geçersiz istekler: yanlış tür reddedilir。
    bad = mobile.post("/api/mobile/v1/site/upload-image",
                      files={"file": ("a.txt", b"selam", "text/plain")})
    assert bad.status_code == 415

    # 7) Görselli blok ekleme ve yazı yayını (kapak görseli olmadan yayınlamaz)。
    updated = mobile.post(f"/api/mobile/v1/site/posts/{post['id']}", json={
        "title": "Diş Eti Kanaması Ne Zaman Tehlikeli?",
        "blocks": post["blocks"] + [{"type": "image", "url": image_url, "alt": "Klinik görseli"}],
    }).json()
    assert updated["ok"] is True
    assert updated["blocks"][-1]["url"] == image_url
    blocked = mobile.post(f"/api/mobile/v1/site/posts/{post['id']}/status", json={"action": "yayinla"})
    assert blocked.status_code == 400 and "kapak görseli" in blocked.json()["error"]
    with_cover = mobile.post(f"/api/mobile/v1/site/posts/{post['id']}", json={
        "title": "Diş Eti Kanaması Ne Zaman Tehlikeli?",
        "blocks": updated["blocks"],
        "cover": image_url,
    }).json()
    assert with_cover["ok"] is True and with_cover["cover_url"] == image_url

    published = mobile.post(f"/api/mobile/v1/site/posts/{post['id']}/status", json={"action": "yayinla"})
    assert published.json() == {"ok": True, "status": "PUBLISHED"}
    listed = mobile.get("/api/mobile/v1/site/posts").json()["items"]
    assert listed[0]["status"] == "PUBLISHED"

    # 8) Siteyi yayınla: paket HTML'de başlık, alt başlık, madde ve görsel var。
    live = mobile.post("/api/mobile/v1/site/publish")
    assert live.json() == {"ok": True, "site_path": f"/s/{slug}", "status": "PUBLISHED"}
    public = _client(site_env)
    index = public.get(f"/s/{slug}").text
    assert "Dt. Cihan Akak Diş Kliniği" in index
    post_page = public.get(f"/s/{slug}/blog/{post['slug']}").text
    assert "<h3>Dikkat Çeken Belirtiler</h3>" in post_page
    assert "<li>Uzun süren kanama</li>" in post_page
    assert f'src="/s/{slug}/g/' in post_page
    assert 'alt="Klinik görseli"' in post_page

    # 9) Yayındaki sitede içerik kaydı anında canlıya iner (paket tazelenir)。
    overview_before = mobile.get("/api/mobile/v1/site/overview").json()["site"]
    republished = mobile.post("/api/mobile/v1/site/content", json={
        "hero_title": "Yeni Başlık Kliniği"})
    assert republished.json()["ok"] is True
    overview_after = mobile.get("/api/mobile/v1/site/overview").json()["site"]
    assert overview_after["status"] == "PUBLISHED"
    assert overview_after["posts_published"] == 1
    assert "Yeni Başlık Kliniği" in public.get(f"/s/{slug}").text

    # 10) Yazı geri alınır; silinir; paket yine tutarlıdır。
    mobile.post(f"/api/mobile/v1/site/posts/{post['id']}/status", json={"action": "geri-al"})
    assert mobile.get("/api/mobile/v1/site/overview").json()["site"]["posts_published"] == 0
    assert public.get(f"/s/{slug}/blog/{post['slug']}").status_code == 404
    deleted = mobile.post(f"/api/mobile/v1/site/posts/{post['id']}/status", json={"action": "sil"})
    assert deleted.json()["status"] == "SILINDI"
    assert mobile.get("/api/mobile/v1/site/posts").json()["items"] == []


# ---------------------------------------------------------------------------
# V63: blog bölümü her zaman görünür, ziyaret istatistiği, JSON 500 işleyici。
# ---------------------------------------------------------------------------

def test_blog_bolumu_yazisizken_de_gorunur(site_env):
    client = _client(site_env)
    _create_site(site_env, client)
    _publish(client, site_env)
    index = client.get("/s/" + _slug_of(site_env)).text
    assert 'href="#blog"' in index
    assert "Blog yazıları hazırlanıyor" in index
    # İlk yazı yayınlanınca yer tutucu kaybolur, yazı listesi belirir。
    _login(client, 1)
    client.post("/web-sitem/blog/kaydet", headers={"Origin": "http://testserver"},
                json={"title": "Diş Eti Kanaması", "body_text": "## Başlık\nMetin satırı."})
    posts = client.get("/web-sitem/blog").text
    post_id = int(re.search(r"/web-sitem/blog/(\d+)", posts).group(1))
    client.post(f"/web-sitem/blog/{post_id}/durum", headers={"Origin": "http://testserver"},
                json={"action": "yayinla"})
    index = client.get("/s/" + _slug_of(site_env)).text
    assert "Diş Eti Kanaması" in index
    assert "Blog yazıları hazırlanıyor" not in index


def _slug_of(site_env):
    with Session(main.engine) as s:
        return s.exec(select(SiteProject).where(SiteProject.user_id == 1)).first().slug


def test_ziyaret_sayaci_ve_mobil_gosterim(site_env):
    client = _client(site_env)
    _create_site(site_env, client)
    _publish(client, site_env)
    slug = _slug_of(site_env)
    # Ana sayfa 2 + blog yazısı 1 görüntüleme。
    _login(client, 1)
    client.post("/web-sitem/blog/kaydet", headers={"Origin": "http://testserver"},
                json={"title": "Ziyaret Testi", "body_text": "Paragraf."})
    posts = client.get("/web-sitem/blog").text
    post_id = int(re.search(r"/web-sitem/blog/(\d+)", posts).group(1))
    client.post(f"/web-sitem/blog/{post_id}/durum", headers={"Origin": "http://testserver"},
                json={"action": "yayinla"})
    with Session(main.engine) as s:
        post = s.get(SitePost, post_id)
        post_slug = post.slug
    public = _client(site_env)
    assert public.get(f"/s/{slug}").status_code == 200
    assert public.get(f"/s/{slug}").status_code == 200
    assert public.get(f"/s/{slug}/blog/{post_slug}").status_code == 200
    # Varlık istekleri sayılmaz。
    assert public.get(f"/s/{slug}/g/yok.jpg").status_code == 404
    site_host.flush_site_views()
    mobile = _bearer(_client(site_env), 1)
    overview = mobile.get("/api/mobile/v1/site/overview").json()["site"]
    assert overview["views_total"] == 3
    assert overview["views_7d"] == 3
    # Web paneli ve yönetici sayfası ziyaret bilgisini taşır。
    _login(client, 1)
    assert "toplaml" in client.get("/web-sitem").text.replace("ı", "i") or "görüntüleme" in client.get("/web-sitem").text
    _login(client, 3)
    assert "görüntüleme" in client.get(f"{main.ADMIN_CENTER_PATH}/web-siteleri").text


def test_beklenmeyen_istisna_json_dondu(site_env, monkeypatch):
    # Yakalanmayan istisna artık düz metin değil, okunabilir JSON döndürür:
    # mobil istemci "yanıt okunamadı" yerine anlamlı mesaj görür。
    def boom(*args, **kwargs):
        raise RuntimeError("test patlaması")

    monkeypatch.setattr(site_host, "_get_site_by_slug", boom)
    client = TestClient(main.app, raise_server_exceptions=False)
    response = client.get("/s/herhangibir")
    assert response.status_code == 500
    assert response.headers["content-type"].startswith("application/json")
    assert "tekrar deneyin" in response.json()["detail"]


def test_bayat_yayin_paketi_otomatik_yenilenir(site_env):
    client = _client(site_env)
    _create_site(site_env, client)
    _publish(client, site_env)
    slug = _slug_of(site_env)
    # Eski şablon paketi simüle et: sürüm işareti yok, blog bölümü yok。
    with Session(main.engine) as s:
        site = s.exec(select(SiteProject).where(SiteProject.user_id == 1)).one()
        bundle = json.loads(site.bundle_json)
        bundle["index.html"] = bundle["index.html"].replace("<!-- dentalai-site-v4 -->", "")
        site.bundle_json = json.dumps(bundle, ensure_ascii=False)
        s.add(site)
        s.commit()
    index = client.get(f"/s/{slug}").text
    assert "dentalai-site-v4" not in index
    # Yenileme: işaret geri gelir, içerik korunur。
    site_web_api._refresh_stale_published_bundles(main.engine)
    index = client.get(f"/s/{slug}").text
    assert "dentalai-site-v4" in index
    assert "Blog yazıları hazırlanıyor" in index
    assert site_builder.render_bundle  # içe aktarma zinciri sağlam
    # İdempotent: işaretli paket ikinci çağrıda değişmez。
    with Session(main.engine) as s:
        site = s.exec(select(SiteProject).where(SiteProject.user_id == 1)).one()
        version_before = site.bundle_version
    site_web_api._refresh_stale_published_bundles(main.engine)
    with Session(main.engine) as s:
        site = s.exec(select(SiteProject).where(SiteProject.user_id == 1)).one()
        assert site.bundle_version == version_before, "işaretli paket yenilenmez"


def test_v4_isaretli_ama_v68_imzasiz_paket_startup_yenilemesinde_onarilir(site_env):
    """Canlı V67 vakası: paket dentalai-site-v4 işaretini TAŞIR ama V68 blog
    penceresi imzası (--blog-card-h) yok. Eski startup yenilemesi bu paketi
    işarete bakıp atlıyordu; imza tabanlı yenileme onarır ve onarımdan sonra
    idempotent olur. (Render'da pre-deploy komutu yapılandırılmadığı için
    startup yolu canlı paketleri güncelleyen garantili mekanizmadır.)
    """
    client = _client(site_env)
    _create_site(site_env, client)
    _publish(client, site_env)
    slug = _slug_of(site_env)
    from app.site_bundle_refresh_v68 import BLOG_WINDOW_SIGNATURE
    with Session(main.engine) as s:
        site = s.exec(select(SiteProject).where(SiteProject.user_id == 1)).one()
        bundle = json.loads(site.bundle_json)
        index = bundle["index.html"]
        assert "dentalai-site-v4" in index, "taze paket işaret taşır"
        # V67 paketini taklit et: imza TÜM oluşumlarıyla yok, işaret duruyor.
        bundle["index.html"] = index.replace(BLOG_WINDOW_SIGNATURE, "")
        site.bundle_json = json.dumps(bundle, ensure_ascii=False)
        s.add(site)
        s.commit()
    served = client.get(f"/s/{slug}").text
    assert "dentalai-site-v4" in served and BLOG_WINDOW_SIGNATURE not in served
    # Startup yenilemesi: imza eksik paket işarete rağmen yeniden inşa edilir。
    site_web_api._refresh_stale_published_bundles(main.engine)
    served = client.get(f"/s/{slug}").text
    assert BLOG_WINDOW_SIGNATURE in served, "v4 işaretli bayat paket imzayla onarılır"
    assert "max-height:calc(var(--blog-card-h)*4" in served
    # İdempotent: işaret + imza taşıyan paket ikinci çağrıda değişmez。
    with Session(main.engine) as s:
        version_before = s.exec(
            select(SiteProject).where(SiteProject.user_id == 1)).one().bundle_version
    site_web_api._refresh_stale_published_bundles(main.engine)
    with Session(main.engine) as s:
        assert s.exec(select(SiteProject).where(SiteProject.user_id == 1)).one().bundle_version == version_before, \
            "güncel paket yenilenmez"


def test_dort_sablon_gercekten_farkli_duzen_uretir(site_env):
    """Şablonlar yalnızca palet değil, YERLEŞİM değiştirir.

    Aynı içerik dört şablonla render edilir; her paketin gövde sınıfı,
    hero kurgusu ve hizmet bölümü birbirinden farklıdır. Renk swap'ı
    "tek tip şablon" gerilemesini (kullanıcı şikâyeti) bu test yakalar.
    """
    client = _client(site_env)
    _create_site(site_env, client)
    slug = _slug_of(site_env)
    with Session(main.engine) as s:
        site = s.exec(select(SiteProject).where(SiteProject.user_id == 1)).one()
        content = json.loads(site.content_json)
        content["template_id"] = site.template_id
        posts = s.exec(
            select(SitePost).where(SitePost.site_project_id == site.id)
        ).all()
        markers = {}
        for template_id in ("klinik", "modern", "kisisel", "butik"):
            site.template_id = template_id
            content["template_id"] = template_id
            bundle = site_builder.render_bundle(site, content, posts)
            index = bundle["index.html"]
            assert f'<body class="tpl-{template_id}">' in index, template_id
            markers[template_id] = index
        # Hero kurguları farklıdır: split / centered / personal / boutique.
        assert '<div class="container hero-grid">' in markers["klinik"]
        assert '<div class="container hero-center">' not in markers["klinik"]
        assert '<div class="container hero-center">' in markers["modern"]
        assert '<div class="container hero-grid">' not in markers["modern"]
        assert '<div class="container hero-personal">' in markers["kisisel"]
        assert '<div class="container hero-grid">' not in markers["kisisel"]
        assert '<div class="container hero-grid hero-grid-boutique">' in markers["butik"]
        # Hizmet bölümü yerleşimi farklıdır: butik 2 sütun, kişisel liste。
        assert ".tpl-butik .grid-3{grid-template-columns:repeat(2,1fr)" in markers["butik"]
        assert ".tpl-kisisel .grid-3{grid-template-columns:1fr" in markers["kisisel"]
        # Üst çubuk modern/butik şablonlarda koyudur。
        assert ".tpl-modern .site-header{background:rgba(15,23,42,.96)}" in markers["modern"]
        s.rollback()


# ---------------------------------------------------------------------------
# V68: zorunlu kapak + parmakla dikey kayan blog penceresi + site silme。
# ---------------------------------------------------------------------------

def test_kapak_zorunlu_ve_parmakla_kayan_blog_penceresi(site_env):
    """V68 blog penceresi sözleşmesi: tek başlık, koyu şerit ve köşe okları YOK.

    Kartlar çerçeve İÇİNDE parmakla dikey kayar (overflow-y + scroll-snap);
    pencere tam 4 kart yüksekliğine boyutlanır, fazlası içeride kayar; en
    yeni yazı en üstte listelenir. Kapak zorunluluğu ve yazı sayfası kapağı
    V67'den aynen korunur。
    """
    client = _client(site_env)
    _create_site(site_env, client)
    mobile = _bearer(client, 1)
    slug = _slug_of(site_env)
    upload = mobile.post("/api/mobile/v1/site/upload-image",
                         files={"file": ("kapak.png", _TINY_PNG, "image/png")})
    assert upload.status_code == 200
    cover_url = upload.json()["url"]

    # Kapaksız yazı yayınlamaz; kapaklı yazı yayınlanır。
    post = mobile.post("/api/mobile/v1/site/posts", json={
        "title": "Kapaklı Yazı", "blocks": [{"type": "paragraph", "text": "İçerik."}],
        "cover": cover_url}).json()
    assert post["ok"] is True and post["cover_url"] == cover_url
    assert mobile.post(f"/api/mobile/v1/site/posts/{post['id']}/status",
                       json={"action": "yayinla"}).json()["status"] == "PUBLISHED"

    # Pencere SON 4 yazıyı içine alır: 6 yazı pencereyi taşırır ama DOM'da
    # hepsi kalır — fazlası çerçeve içinde kaydırılır。
    for n in range(2, 7):
        extra = mobile.post("/api/mobile/v1/site/posts", json={
            "title": f"Blog Yazısı {n}",
            "blocks": [{"type": "paragraph", "text": f"{n}. yazının içeriği."}],
            "cover": cover_url}).json()
        mobile.post(f"/api/mobile/v1/site/posts/{extra['id']}/status", json={"action": "yayinla"})
    live = mobile.post("/api/mobile/v1/site/publish")
    assert live.json()["ok"] is True
    index = client.get(f"/s/{slug}").text
    # Tek başlık: bölüm başlığı kalır; üstündeki koyu "Blog Yazıları" şeridi
    # ve köşedeki ‹ › okları kaldırıldı。
    assert '<div class="section-head"><h2>Blog</h2>' in index
    assert "Blog Yazıları" not in index
    assert 'id="blogPrev"' not in index and 'id="blogNext"' not in index
    assert 'class="blog-frame"' in index and 'id="blogStrip"' in index
    # Parmakla DİKEY kaydırma: kartlar sıkışmaz (flex:0 0 auto), içerik
    # çerçeve içinde akar; pencere tam 4 kart yüksekliğine sabitlenir。
    assert "overflow-y:auto" in index
    assert "scroll-snap-type:y proximity" in index
    assert "flex:0 0 auto" in index
    assert "max-height:calc(var(--blog-card-h)*4" in index
    assert "--blog-card-h:" in index, "imza: site_bundle_refresh_v68 bu değişkeni arar"
    # 6 kart da DOM'dadır ve her kart kapak görseli taşır。
    assert index.count('class="post-card"') == 6, "taşan yazılar DOM'da kalır, kaydırma içeride"
    assert index.count('class="post-cover"') >= 6, "her kart kapak görseli taşır"
    # En yeni yazı en üstte: son yayınlanan ilk karttır。
    assert index.find("Blog Yazısı 6") < index.find("Blog Yazısı 5") < index.find("Kapaklı Yazı")
    # Yazı sayfası da kapakla açılır。
    post_page = client.get(f"/s/{slug}/blog/{post['slug']}").text
    assert 'class="post-cover"' in post_page and cover_url in post_page


def test_kisisel_sablon_blog_penceresi_satir_kart_olculudur(site_env):
    """V68: kişisel şablonun satır kartları için --blog-card-h:120px。

    Satır kartlar 314px'lik görsel kartından alçaktır; pencere aynı "son 4
    yazı" sözleşmesini bu ölçüyle tutar (satır kart sayfası taşmaz)。
    """
    client = _client(site_env)
    _create_site(site_env, client, template="kisisel", services="implant")
    mobile = _bearer(client, 1)
    upload = mobile.post("/api/mobile/v1/site/upload-image",
                         files={"file": ("kapak.png", _TINY_PNG, "image/png")})
    assert upload.status_code == 200
    cover_url = upload.json()["url"]
    post = mobile.post("/api/mobile/v1/site/posts", json={
        "title": "Kişisel Yazı", "blocks": [{"type": "paragraph", "text": "İçerik."}],
        "cover": cover_url}).json()
    mobile.post(f"/api/mobile/v1/site/posts/{post['id']}/status", json={"action": "yayinla"})
    assert mobile.post("/api/mobile/v1/site/publish").json()["ok"] is True
    index = client.get(f"/s/{_slug_of(site_env)}").text
    assert ".tpl-kisisel .blog-frame{--blog-card-h:120px}" in index
    assert ".tpl-kisisel .blog-strip{gap:8px;scroll-snap-type:none}" in index


def test_site_silme_onay_ister_ve_her_seyi_temizler(site_env):
    client = _client(site_env)
    _create_site(site_env, client)
    mobile = _bearer(client, 1)
    slug = _slug_of(site_env)
    upload = mobile.post("/api/mobile/v1/site/upload-image",
                         files={"file": ("kapak.png", _TINY_PNG, "image/png")})
    cover_url = upload.json()["url"]
    post = mobile.post("/api/mobile/v1/site/posts", json={
        "title": "Silinecek Yazı", "blocks": [{"type": "paragraph", "text": "İçerik."}],
        "cover": cover_url}).json()
    mobile.post(f"/api/mobile/v1/site/posts/{post['id']}/status", json={"action": "yayinla"})
    assert mobile.post("/api/mobile/v1/site/publish").json()["ok"] is True

    # Onaysız istek reddedilir。
    denied = mobile.post("/api/mobile/v1/site/sil", json={})
    assert denied.status_code == 400

    # Onaylı silme: site, yazılar ve paket gider; adres 404 döner。
    done = mobile.post("/api/mobile/v1/site/sil", json={"confirm": True})
    assert done.json() == {"ok": True, "deleted": True}
    assert client.get(f"/s/{slug}").status_code == 404
    assert mobile.get("/api/mobile/v1/site/posts").json()["items"] == []
    assert mobile.get("/api/mobile/v1/site/overview").json()["has_site"] is False

    # Aynı kullanıcı yeni site kurabilir (slug yeniden alınabilir)。
    again = mobile.post("/api/mobile/v1/site/create",
                        json={"template_id": "butik", "service_keys": ["implant"]})
    assert again.status_code == 200 and again.json()["ok"] is True
    assert mobile.get("/api/mobile/v1/site/overview").json()["has_site"] is True


def test_require_schema_eski_sitepost_tablosuna_kapak_kolonunu_ekler():
    """Render'da init_db koşmaz; eski sitepost tablosu cover_asset'suzdur。

    migrate.require_schema kolonu tamamlamalıdır — aksi hâlde tüm site
    uçları 500 verir (V67 canlı kazası: model kolonu SELECT'te ister)。
    """
    from sqlalchemy import create_engine, inspect as sa_inspect, text
    from app import migrate
    from app.site_web_models import SitePost, SiteProject

    engine = create_engine("sqlite://")
    with engine.begin() as conn:
        # Kasıtlı ESKİ şema: kapak kolonu yok。
        conn.exec_driver_sql(
            "CREATE TABLE siteproject (id INTEGER PRIMARY KEY, user_id INTEGER UNIQUE, "
            "slug VARCHAR, template_id VARCHAR, status VARCHAR, content_json VARCHAR, "
            "bundle_json VARCHAR, ai_text_ok BOOLEAN, domain_status VARCHAR, "
            "custom_domain VARCHAR, domain_dns_target VARCHAR, bundle_version INTEGER, "
            "published_at TIMESTAMP, created_at TIMESTAMP, updated_at TIMESTAMP)"
        )
        conn.exec_driver_sql(
            "CREATE TABLE sitepost (id INTEGER PRIMARY KEY, site_project_id INTEGER, "
            "slug VARCHAR, title VARCHAR, body_text VARCHAR, excerpt VARCHAR, "
            "status VARCHAR, ai_generated BOOLEAN, published_at TIMESTAMP, "
            "created_at TIMESTAMP, updated_at TIMESTAMP)"
        )
    migrate._ensure_site_web_tables(engine)
    columns = {c["name"] for c in sa_inspect(engine).get_columns("sitepost")}
    assert "cover_asset" in columns, "eski sitepost tablosu kapak kolonuyla tamamlanmalı"


# ---------------------------------------------------------------------------
# V69: blog bölümü kaldırma/geri ekleme + görsel genişliği + butik kontrast
# ---------------------------------------------------------------------------

def test_v69_show_blog_false_blog_bolumunu_paketten_kaldirir(site_env):
    """show_blog=false: index'te blog bölümü ve nav bağlantısı yok; yazılar korunur。

    Geri açılınca (show_blog=true) bölüm VE blog sayfaları pakete döner —
    kullanıcı isterse sitede hiç blog olmasın, isterse sonradan geri eklesin。
    """
    client = _client(site_env)
    mobile = _bearer(_client(site_env), 1)
    site = _create_site(site_env, client)
    _login(client, 1)

    # Yayınlanmış bir yazı olsun (mobil uçlar Bearer ile çağrılır; blok tabanlı).
    created = mobile.post("/api/mobile/v1/site/posts", json={
        "title": "Diş Eti Kanaması Ne Zaman Tehlikeli?",
        "blocks": [
            {"type": "paragraph", "text": "Diş eti kanaması sık görülür ama bazen ciddidir."},
            {"type": "image", "url": "/s/marmara-klinik/g/gorsel-1.jpg", "alt": "Klinik görseli"},
        ],
        "cover": "asset:kapak.jpg",
    }).json()
    assert created["ok"] is True, created
    mobile.post(f"/api/mobile/v1/site/posts/{created['id']}/status", json={"action": "yayinla"})
    _publish(client, site_env)

    project = _site_of(site_env, 1)
    bundle = json.loads(project.bundle_json)
    assert "index.html" in bundle
    assert any(k.startswith("blog/") for k in bundle), "blog sayfası pakette"
    assert 'id="blog"' in bundle["index.html"], "blog bölümü sitede"
    assert ">Blog</a>" in bundle["index.html"], "nav bağlantısı var"

    # Anahtar kapalı: bölüm ve sayfalar paketten kalkar, yazı DB'de kalır。
    content = json.loads(project.content_json)
    content["show_blog"] = False
    project.content_json = json.dumps(content, ensure_ascii=False)
    with Session(site_env) as s:
        s.add(project)
        s.commit()
    client.post("/web-sitem/yayinla", headers={"Origin": "http://testserver"})
    project = _site_of(site_env, 1)
    bundle = json.loads(project.bundle_json)
    assert 'id="blog"' not in bundle["index.html"], "blog bölümü kaldırıldı"
    assert ">Blog</a>" not in bundle["index.html"], "nav bağlantısı kaldırıldı"
    assert not any(k.startswith("blog/") for k in bundle), "blog sayfaları paketten kalkar"
    with Session(site_env) as s:
        from sqlmodel import select
        remaining = s.exec(select(SitePost).where(SitePost.site_project_id == project.id)).all()
    assert len(remaining) == 1, "yazı silinmez — yalnızca siteden kalkar"

    # Geri ekleme: her şey yerine döner。
    content["show_blog"] = True
    project.content_json = json.dumps(content, ensure_ascii=False)
    with Session(site_env) as s:
        s.add(project)
        s.commit()
    client.post("/web-sitem/yayinla", headers={"Origin": "http://testserver"})
    project = _site_of(site_env, 1)
    bundle = json.loads(project.bundle_json)
    assert 'id="blog"' in bundle["index.html"], "geri eklemede bölüm döner"
    assert any(k.startswith("blog/") for k in bundle), "geri eklemede sayfalar döner"


def test_v69_apply_content_update_show_blog_anahtarini_kabul_eder(site_env):
    """Mobil editörden gelen show_blog payload'da işlenir; eksik alan dokunmaz."""
    client = _client(site_env)
    _create_site(site_env, client)
    _login(client, 1)

    response = client.post("/web-sitem/duzenle-kaydet", json={"show_blog": False},
                           headers={"Origin": "http://testserver"})
    assert response.status_code == 200, response.text
    project = _site_of(site_env, 1)
    content = json.loads(project.content_json)
    assert content.get("show_blog") is False, "anahtar kapatma kaydedildi"

    response = client.post("/web-sitem/duzenle-kaydet", json={"show_blog": True},
                           headers={"Origin": "http://testserver"})
    project = _site_of(site_env, 1)
    assert json.loads(project.content_json).get("show_blog") is True

    # Alan gönderilmezse mevcut değer korunur (geriye dönük uyumluluk).
    response = client.post("/web-sitem/duzenle-kaydet", json={"site_name": "Yeni Ad"},
                           headers={"Origin": "http://testserver"})
    project = _site_of(site_env, 1)
    assert json.loads(project.content_json).get("show_blog") is True, "eksik payload anahtara dokunmaz"


def test_v69_render_body_html_gorsel_genisligi_uygular():
    """@w60 eki: görsel %60 genişlikte ve ortalanır; geçersiz değer tam genişlik."""
    from app.site_builder import render_body_html
    html = render_body_html("![Klinik](asset:test.jpg@w60)", "/s/slug")
    assert "width:60%" in html and "max-width:60%" in html, "genişlik yüzdesi uygulanır"
    assert "margin:0 auto" in html, "küçük görsel ortalanır"

    html_full = render_body_html("![Klinik](asset:test.jpg)", "/s/slug")
    assert "max-width:100%" in html_full and "width:100%" in html_full, "ek yoksa tam genişlik"

    # Aralık dışı değer yok sayılır: @w20 → tam genişlik (40-100 sözleşmesi).
    html_bad = render_body_html("![Klinik](asset:test.jpg@w20)", "/s/slug")
    assert "max-width:100%" in html_bad, "geçersiz genişlik tam genişliğe düşer"

    # Aynı işaret gövde bloklarına çözümlenir (mobil parse sözleşmesi).
    html_inline = render_body_html("Başlık\n![Görsel](asset:test-2.png@w80)\nMetin", "/s/slug")
    assert "width:80%" in html_inline and "<p>Metin</p>" in html_inline, "genişlikli görsel metin akışında korunur"


def test_v69_butik_sablonunda_blog_kart_basligi_okunur_kontrastta():
    """Butik koyu zemininde blog kartı başlığı görünür olmalı (kullanıcı ekranı).

    Genel .post-card h3 rengi var(--deep); butik kart zemini koyu olduğundan
    şablon override'ı açık krem (var(--ink)) getirmelidir — CSS sözleşmesi.
    """
    import re
    css = open("app/site_templates/site.html", encoding="utf-8").read()
    override = re.search(r"\.tpl-butik \.post-card h3\{color:#fff\}", css)
    assert override, "butik blog kartı başlığı açık krem (var(--ink)) olmalı"

    # Palette gerçeği: butik bg/alt koyu, ink açık — çift AA kontrastı sağlar.
    butik = site_builder.TEMPLATES["butik"]["palette"]
    def _lum(h):
        r, g, b = (int(h[i:i+2], 16) / 255 for i in (1, 3, 5))
        f = lambda c: c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4
        return 0.2126 * f(r) + 0.7152 * f(g) + 0.0722 * f(b)
    ratio = (_lum(butik["ink"]) + 0.05) / (_lum(butik["alt"]) + 0.05)
    assert ratio >= 4.5, f"butik kart metni/zemini kontrastı {ratio:.2f}:1 — AA altına düşmemeli"


# ---------------------------------------------------------------------------
# V73: klinik görselleri — content.gallery + has_clinic + kurulum akışı.
# ---------------------------------------------------------------------------

def test_klinik_gorselleri_kurulum_ve_kayit_akisi(site_env):
    client = _client(site_env)
    _create_site(site_env, client)
    mobile = _bearer(client, 1)
    slug = _slug_of(site_env)

    # Kurulum aşaması fotoğrafları: yükle → create clinic_images ile (başka
    # kullanıcı sitesinde) → görseller şeritte görünür.
    upload = mobile.post("/api/mobile/v1/site/upload-image",
                         files={"file": ("klinik.png", _TINY_PNG, "image/png")})
    cover_url = upload.json()["url"]
    # Yeni kullanıcı: klinik kaydı OLUŞTUR → has_clinic true → clinic_images kabul.
    other = _bearer(client, 2)
    from app.clinic_network_models import ClinicProfile
    with Session(site_env) as s:
        s.add(ClinicProfile(owner_user_id=2, name="Başka Klinik", city="İzmir",
                            district="Bornova", address="X cad. 5"))
        s.commit()
    overview = other.get("/api/mobile/v1/site/overview").json()
    assert overview["has_site"] is False and overview["has_clinic"] is True

    created = other.post("/api/mobile/v1/site/create",
                          json={"template_id": "klinik", "service_keys": ["implant"],
                                "clinic_images": [cover_url, cover_url, "gecersiz", ""]})
    assert created.status_code == 200
    body = created.json()
    gallery = body["content"]["gallery"]
    assert len(gallery) == 1, "tekrar ve geçersiz girdiler elenir"
    assert body["content"]["has_clinic"] is True
    assert cover_url.endswith(gallery[0])

    # Yayınla → sitede "Kliniğimizden Kesitler" (V75 yeni başlık) şeridi render edilir.
    publish = other.post("/api/mobile/v1/site/publish")
    assert publish.json()["ok"] is True
    other_slug = body["slug"]
    html = client.get(f"/s/{other_slug}").text
    assert 'class="clinic-gallery"' in html
    assert 'class="clinic-shot"' in html
    assert html.count('class="clinic-shot"') == 1
    assert 'href="#galeri"' in html, "menüde Kesitler bağlantısı görünür"
    assert "Kliniğimizden Kesitler" in html, "V75: bölüm başlığı yeniden adlandı"
    # V75: saat tablosu Randevu bölümünde, formun ÜSTÜNDE; Hakkımızda'da yok.
    assert html.find('id="randevu"') < html.find('class="hours hours-standalone"') < html.find('id="apptForm"')
    assert 'class="hours hours-standalone"' in html
    assert "Çalışma Saatleri" in html
    # V75: bölüm boşlukları daraltıldı — section padding 4rem yerine 2.6rem.
    assert "padding:2.6rem 0" in html

    # Düzenlemede sırayı değiştir + on farklı görselle maks 10 sınırı.
    urls = [cover_url]
    for n in range(3, 12):  # 1 + 9 yeni = 10 geçerli; 11. eleman taşmalı
        up = other.post("/api/mobile/v1/site/upload-image",
                        files={"file": (f"klinik{n}.png", _TINY_PNG, "image/png")})
        urls.append(up.json()["url"])
    saved = other.post("/api/mobile/v1/site/content", json={
        "gallery": urls})
    assert saved.status_code == 200
    content = saved.json()["content"]
    assert len(content["gallery"]) == 10, "maksimum 10 görsel sınırı uygulanır"
    html = client.get(f"/s/{other_slug}").text
    assert html.count('class="clinic-shot"') == 10

    # Boş liste kaydı: bölüm siteden kalkar (görsellerin kendisi DB'de durur).
    cleared = other.post("/api/mobile/v1/site/content", json={"gallery": []})
    assert cleared.status_code == 200
    html = client.get(f"/s/{other_slug}").text
    assert 'class="clinic-gallery"' not in html
    assert 'href="#galeri"' not in html


def test_klinigi_olmayan_site_gorsel_alani_yok(site_env):
    client = _client(site_env)
    _create_site(site_env, client)  # kullanıcı 1: ClinicProfile yok
    mobile = _bearer(client, 1)
    overview = mobile.get("/api/mobile/v1/site/overview").json()
    assert overview["has_clinic"] is False
    content = mobile.get("/api/mobile/v1/site/content").json()["content"]
    assert content["gallery"] == [] and content["has_clinic"] is False
    # clinic_images yollansa bile klinik işareti olmadığından gallery boş kalır.
    # (Yeni site kurulumu var olan siteyi ikinci kez kuramaz; create ucu 409 verir.)
    denied = mobile.post("/api/mobile/v1/site/create",
                         json={"template_id": "klinik", "clinic_images": ["x.png"]})
    assert denied.status_code == 409


# ---------------------------------------------------------------------------
# V74: has_clinic canlı hesap + show_gallery (blog tarzı kaldır/geri ekle).
# ---------------------------------------------------------------------------

def test_eski_siteye_sonradan_klinik_acilirsa_gorsellerim_gorunur(site_env):
    client = _client(site_env)
    _create_site(site_env, client)  # V73-öncesi gibi: content'te clinic alanı yok
    mobile = _bearer(client, 1)
    with Session(site_env) as s:
        # Site kurulduktan SONRA klinik kaydı açılır (gerçek dünyadaki akış).
        s.add(ClinicProfile(owner_user_id=1, name="Yeni Klinik", city="Ankara",
                            district="Çankaya", address="Y cad. 3"))
        s.commit()
        # İçerikte bayrak hâlâ eski/eksik olsun — okuma canlı hesapla düzeltir.
        site = s.exec(select(SiteProject).where(SiteProject.user_id == 1)).first()
        content = json.loads(site.content_json or "{}")
        content.pop("has_clinic", None)
        site.content_json = json.dumps(content, ensure_ascii=False)
        s.add(site)
        s.commit()
    # Mobil içerik okuma: bayrak canlı hesapla TRUE döner.
    got = mobile.get("/api/mobile/v1/site/content").json()
    assert got["content"]["has_clinic"] is True, "sonradan açılan klinik görünür"
    # Overview de aynı sözleşme.
    overview = mobile.get("/api/mobile/v1/site/overview").json()
    assert overview["has_clinic"] is True


def test_kliniksiz_sitede_gorsellerim_gizli_kalir(site_env):
    client = _client(site_env)
    _create_site(site_env, client)
    mobile = _bearer(client, 1)
    got = mobile.get("/api/mobile/v1/site/content").json()
    assert got["content"]["has_clinic"] is False


def test_galeri_siteden_kaldir_ve_geri_ekle_fotograflar_korunur(site_env):
    client = _client(site_env)
    _create_site(site_env, client)
    other = _bearer(client, 2)
    from app.clinic_network_models import ClinicProfile
    with Session(site_env) as s:
        s.add(ClinicProfile(owner_user_id=2, name="Galeri Kliniği", city="İzmir",
                            district="Bornova", address="X cad. 5"))
        s.commit()
    # Site kurulur (clinic_images'suz — yükleme ucu site ister), sonra
    # fotoğraflar yüklenir ve galeri content kaydıyla eklenir.
    created = other.post("/api/mobile/v1/site/create",
                         json={"template_id": "klinik", "service_keys": ["implant"]})
    assert created.status_code == 200
    slug = created.json()["slug"]
    urls = []
    for n in (1, 2):
        up = other.post("/api/mobile/v1/site/upload-image",
                        files={"file": (f"g{n}.png", _TINY_PNG, "image/png")})
        assert up.status_code == 200
        urls.append(up.json()["url"])
    added = other.post("/api/mobile/v1/site/content", json={"gallery": urls})
    assert added.status_code == 200 and len(added.json()["content"]["gallery"]) == 2
    other.post("/api/mobile/v1/site/publish")
    html = client.get(f"/s/{slug}").text
    assert html.count('class="clinic-shot"') == 2, "iki görsel şeritte görünür"
    # Siteden Kaldır: show_gallery=false — görseller content'te KORUNUR.
    hidden = other.post("/api/mobile/v1/site/content", json={"show_gallery": False})
    assert hidden.status_code == 200
    content = hidden.json()["content"]
    assert content["show_gallery"] is False
    assert len(content["gallery"]) == 2, "fotoğraflar silinmez, yalnızca bölüm gizlenir"
    html = client.get(f"/s/{slug}").text
    assert 'class="clinic-gallery"' not in html
    assert 'href="#galeri"' not in html, "menüdeki Galeri bağlantısı da kalkar"
    # Geri Ekle: bölüm yine aynı iki görselle döner.
    back = other.post("/api/mobile/v1/site/content", json={"show_gallery": True})
    assert back.status_code == 200
    html = client.get(f"/s/{slug}").text
    assert html.count('class="clinic-shot"') == 2, "geri eklemede fotoğraflar yerinde"
    # V76: kök neden — content'te gallery ANAHTAR olarak durur; mobil editör
    # aynen geri gönderir. Eski asset_key_from_url yalnız '/s/.../g/...' çözer,
    # bare anahtarı atardı → HERHANGİ bir içerik kaydı galeriyi boşaltıyordu.
    content_now = other.get("/api/mobile/v1/site/content").json()["content"]
    bare_keys = content_now["gallery"]  # anahtar listesi (ör 'abc.png')
    assert bare_keys and all(not k.startswith("/s/") for k in bare_keys), "content'te gallery anahtar olarak durur"
    saved_again = other.post("/api/mobile/v1/site/content", json={
        "gallery": bare_keys,  # mobilin yaptığı gibi aynen geri
        "about_text": "Kontrol kaydı — galeri korunmalı.",
    })
    assert saved_again.status_code == 200
    after_keys = saved_again.json()["content"]["gallery"]
    assert after_keys == bare_keys, "V76: bare anahtarlar artık kabul edilir; galeri kaydınız yok olmaz"
    html = client.get(f"/s/{slug}").text
    assert html.count('class="clinic-shot"') == 2, "içerik kaydından sonra görseller yerinde"
