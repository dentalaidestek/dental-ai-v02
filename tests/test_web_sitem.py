"""Hekim Web Sitesi: sihirbaz, düzenleme, yayın, blog, alan adı, SEO denetimi.

Kapsam:
- Şablon akışı: sihirbaz -> prefill (olgusal alanlar profilden birebir) -> düzenle -> yayınla.
- Manuel akış: JSON düzenleme kaydı, önizleme, yeniden yayın.
- Yayın paketi: index + blog + sitemap + robots + JSON-LD + canonical, /s/ sunumu.
- Blog: oluştur/yayınla/geri-al/sil + AI taslağı anahtarsız 503.
- Alan adı: doğrulama, sipariş, çift sipariş 409, dekont, yönetici onayı,
  reddi, kayıt -> özel alan adından sunum (Host middleware).
- SEO: analyze_site/analyze_post puan sınırları + panel uçları (rapor, puan,
  canlı site analizi, canlı yazı analizi) + kimlik/CSRF korumaları.
"""
from __future__ import annotations

import json
import re
from datetime import timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session, SQLModel, create_engine, select

from app import main, seo_analyzer, seo_web_api, site_builder, site_host, site_web_api
from app.site_web_models import DomainOrder, SiteEvent, SitePost, SiteProject

_SESSION_TOKEN = {1: "token1-" + "C" * 28, 2: "token2-" + "C" * 28, 9: "token9-" + "C" * 28}
ADMIN_BASE = main.ADMIN_CENTER_PATH


@pytest.fixture
def web(monkeypatch, tmp_path):
    engine = create_engine(
        "sqlite:///" + str(tmp_path / "web-sitem.db"), connect_args={"check_same_thread": False}
    )
    SQLModel.metadata.create_all(engine)
    monkeypatch.setattr(main, "engine", engine)
    monkeypatch.setattr(site_web_api, "engine", engine)
    monkeypatch.setattr(seo_web_api, "engine", engine)
    monkeypatch.setattr(main, "UPLOAD_DIR", tmp_path / "uploads")
    monkeypatch.setattr(main, "storage_write_bytes", lambda path, raw, **kw: Path(path).write_bytes(raw))
    monkeypatch.setattr(main, "storage_ensure_local", lambda path: Path(path))
    monkeypatch.setattr(main, "storage_delete", lambda *args: None)
    # Dekont yazımları object_storage üzerinden; testte tmp dizine.
    receipts = tmp_path / "receipts"
    receipts.mkdir()

    def _fake_write(path, raw, *, content_type=None):
        target = receipts / Path(path).name
        target.write_bytes(raw)
        return str(target)

    def _fake_ensure(ref):
        local = Path(ref)
        if local.is_file():
            return local
        candidate = receipts / Path(ref).name
        if candidate.is_file():
            return candidate
        raise FileNotFoundError(str(ref))

    monkeypatch.setattr(site_web_api.object_storage, "write_bytes", _fake_write)
    monkeypatch.setattr(site_web_api.object_storage, "ensure_local", _fake_ensure)
    # AI çağrıları deterministik olarak başarısız: güvenli varsayılan metinler.
    def _no_ai(prompt, response_schema=None):
        raise RuntimeError("AI yok")
    monkeypatch.setattr(site_web_api, "_ask", _no_ai)
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    # Sunum önbellekleri testler arasında birikmesin (site id'leri sıfırdan başlar).
    site_host._bundle_cache.clear()
    site_host._domain_cache.clear()

    with Session(engine) as s:
        s.add(main.User(
            id=1, username="site-owner", display_name="Demet Yılmaz", role="DOCTOR",
            is_active=True, email="owner@example.com", email_verified_at=main._utcnow_naive(),
        ))
        s.add(main.User(
            id=2, username="site-other", display_name="Ahmet Kaya", role="DOCTOR",
            is_active=True, email="other@example.com", email_verified_at=main._utcnow_naive(),
        ))
        s.add(main.User(
            id=9, username="site-admin", display_name="Site Admin", role="ADMIN",
            is_active=True, email=main.ADMIN_FIXED_EMAIL, email_verified_at=main._utcnow_naive(),
        ))
        for uid in (1, 2, 9):
            s.add(main.SessionToken(
                token_hash=main.hash_session_token(_SESSION_TOKEN[uid]), user_id=uid,
                expires_at=main._utcnow_naive() + timedelta(days=1),
            ))
        s.add(main.AdminVerifiedSession(
            token_hash=main.hash_session_token(_SESSION_TOKEN[9]), user_id=9,
        ))
        s.add(main.ExpertProfile(
            user_id=1, specialty="Ortodonti", academic_title="Dt.",
            institution="Demet Diş Kliniği", phone="+90 532 111 22 33",
            bio="Uzun yıllardır ortodonti alanında çalışan bir hekim.",
        ))
        s.add(main.UserAccountMeta(user_id=1, professional_title="Dt."))
        s.commit()

    client = TestClient(main.app)

    def as_user(uid: int) -> TestClient:
        client.cookies.set(main.SESSION_COOKIE, _SESSION_TOKEN[uid])
        return client

    return client, engine, as_user


def _create_site(client, template="klinik", services="implant,estetik,temizlik"):
    return client.post(
        "/web-sitem/olustur",
        data={"template_id": template, "service_keys": services},
        follow_redirects=False,
    )


def _owned_site(engine) -> SiteProject:
    with Session(engine) as s:
        return s.exec(select(SiteProject).where(SiteProject.user_id == 1)).first()


def _publish(client):
    return client.post("/web-sitem/yayinla")


# ---------------------------------------------------------------------------
# Sihirbaz ve oluşturma.
# ---------------------------------------------------------------------------

def test_wizard_renders_for_user_without_site(web):
    client, _engine, as_user = web
    as_user(2)
    r = client.get("/web-sitem")
    assert r.status_code == 200
    assert "Klasik Klinik" in r.text and "Modern Minimal" in r.text and "Kişisel Marka" in r.text
    assert "Hekim Web Sitenizi Oluşturun" in r.text


def test_create_site_prefills_factual_fields_from_profile(web):
    client, engine, as_user = web
    as_user(1)
    r = _create_site(client)
    assert r.status_code == 303, r.text
    site = _owned_site(engine)
    assert site is not None
    assert site.status == "DRAFT"
    assert site.template_id == "klinik"
    assert site.ai_text_ok is False  # AI erişilemez: güvenli varsayılanlarla kuruldu
    content = json.loads(site.content_json)
    assert content["site_name"] == "Demet Diş Kliniği"           # kurum adı tercih edildi
    assert content["contact"]["phone"] == "+90 532 111 22 33"    # olgusal alan birebir
    assert content["hero"]["title"] == "Demet Diş Kliniği"
    assert {s["key"] for s in content["services"]} == {"implant", "estetik", "temizlik"}
    assert re.match(r"^[a-z0-9][a-z0-9-]{0,79}$", site.slug)


def test_second_create_attempt_is_ignored(web):
    client, engine, as_user = web
    as_user(1)
    assert _create_site(client).status_code == 303
    assert _create_site(client, template="modern").status_code == 303
    with Session(engine) as s:
        assert s.exec(select(SiteProject)).all().__len__() == 1


def test_panel_and_editor_pages_render(web):
    client, _engine, as_user = web
    as_user(1)
    _create_site(client)
    panel = client.get("/web-sitem")
    assert panel.status_code == 200
    assert "Web Sitem" in panel.text
    assert "Klasik Klinik" in panel.text  # şablon adı düzeltmesi
    assert "/web-sitem/seo" in panel.text  # SEO puan kartı bağlantısı
    editor = client.get("/web-sitem/duzenle")
    assert editor.status_code == 200
    for tab_label in ("Genel", "Hizmetler", "İletişim", "SEO"):
        assert tab_label in editor.text
    assert "SEO Uyumunu Denetle" in editor.text


def test_csrf_cross_site_requests_rejected(web):
    client, _engine, as_user = web
    as_user(1)
    _create_site(client)
    r = client.post(
        "/web-sitem/duzenle-kaydet",
        json={"site_name": "x"},
        headers={"sec-fetch-site": "cross-site"},
    )
    assert r.status_code == 403
    r = client.post("/web-sitem/yayinla", headers={"sec-fetch-site": "cross-site"})
    assert r.status_code == 403


# ---------------------------------------------------------------------------
# Manuel düzenleme, önizleme, yayın paketi.
# ---------------------------------------------------------------------------

def test_manual_edit_save_and_owner_preview(web):
    client, engine, as_user = web
    as_user(1)
    _create_site(client)
    r = client.post("/web-sitem/duzenle-kaydet", json={
        "site_name": "Demet Diş Kliniği",
        "hero_title": "Gülüşünüz Bizim İşimiz",
        "hero_subtitle": "Ortodonti ve estetik diş hekimliği",
        "phone": "+90 532 111 22 33",
        "city": "İstanbul",
        "address": "Bağdat Caddesi No: 1",
        "seo_title": "Demet Diş Kliniği | İstanbul Ortodonti",
        "seo_description": "İstanbul Bağdat Caddesi'nde ortodonti ve estetik diş hekimliği. Randevu: +90 532 111 22 33",
        "hours": [{"days": "Pazartesi – Cuma", "time": "09:00 – 19:00"}],
        "reviews": [{"author": "Ayşe", "text": "Çok ilgili bir klinik."}],
        "services": [{"key": "implant", "description": "Titanyum implantlarla kalıcı çözüm."}],
    })
    assert r.status_code == 200 and r.json()["ok"]
    site = _owned_site(engine)
    content = json.loads(site.content_json)
    assert content["hero"]["title"] == "Gülüşünüz Bizim İşimiz"
    assert content["contact"]["city"] == "İstanbul"
    assert content["reviews"][0]["author"] == "Ayşe"
    preview = client.get("/web-sitem/onizleme")
    assert preview.status_code == 200
    assert "Gülüşünüz Bizim İşimiz" in preview.text


def test_publish_creates_full_bundle_with_seo_assets(web):
    client, engine, as_user = web
    as_user(1)
    _create_site(client)
    assert client.get("/s/" + _owned_site(engine).slug).status_code == 404  # yayın öncesi kapalı
    r = _publish(client)
    assert r.status_code == 200 and r.json()["ok"]
    slug = _owned_site(engine).slug
    index = client.get(f"/s/{slug}")
    assert index.status_code == 200
    body = index.text
    assert '"@type":"Dentist"' in body.replace(" ", "").replace("\\u003c", "<") or "Dentist" in body
    assert 'rel="canonical"' in body
    assert "og:title" in body
    assert "Demet Diş Kliniği" in body
    sitemap = client.get(f"/s/{slug}/sitemap.xml")
    assert sitemap.status_code == 200 and "<urlset" in sitemap.text
    robots = client.get(f"/s/{slug}/robots.txt")
    assert robots.status_code == 200 and "Sitemap:" in robots.text
    with Session(engine) as s:
        site = _owned_site(engine)
        refreshed = s.get(SiteProject, site.id)
        assert refreshed.status == "PUBLISHED"
        bundle = json.loads(refreshed.bundle_json)
        assert "index.html" in bundle and "sitemap.xml" in bundle and "robots.txt" in bundle


def test_whatsapp_value_is_normalized_to_clickable_link(web):
    """Ham telefon '+90 555 ...' da tıklanabilir wa.me bağlantısına dönüşmeli.

    Ham telefon href'e yazılırsa tarayıcı onu göreli yol olarak çözümler ve
    CTA bandındaki WhatsApp düğmesi kırık olur (demo doğrulamasında bulundu).
    """
    client, engine, as_user = web
    as_user(1)
    _create_site(client)
    r = client.post("/web-sitem/duzenle-kaydet", json={
        "phone": "+90 532 111 22 33",
        "whatsapp": "+90 555 555 55 55",
    })
    assert r.status_code == 200 and r.json()["ok"]
    assert _publish(client).json()["ok"]
    slug = _owned_site(engine).slug
    assert 'href="https://wa.me/905555555555"' in client.get(f"/s/{slug}").text
    # Kullanıcı hazır bağlantı yapıştırdıysa olduğu gibi kalmalı.
    client.post("/web-sitem/duzenle-kaydet", json={
        "phone": "+90 532 111 22 33",
        "whatsapp": "https://wa.me/905555555555",
    })
    assert _publish(client).json()["ok"]
    assert 'href="https://wa.me/905555555555"' in client.get(f"/s/{slug}").text


# ---------------------------------------------------------------------------
# Blog.
# ---------------------------------------------------------------------------

def test_blog_full_lifecycle_and_bundle_refresh(web):
    client, engine, as_user = web
    as_user(1)
    _create_site(client)
    _publish(client)
    site = _owned_site(engine)

    r = client.post("/web-sitem/blog/kaydet", json={
        "title": "İmplant Sonrası Bakım Rehberi",
        "body_text": "## İlk günler\nİmplant sonrası ilk 24 saat çok önemlidir.\n- Yemeklerden sonra tuzlu su ile gargara yapın.\n- Ağrı kesiciyi hekiminizin önerdiği şekilde kullanın.\n\n## Kontroller\nDüzenli kontrol randevuları iyileşmeyi hızlandırır.",
        "excerpt": "İmplant tedavisi sonrası ilk günlerde dikkat edilmesi gerekenler ve bakım önerileri.",
    })
    assert r.status_code == 200, r.text
    post_id = r.json()["id"]
    assert r.json()["status"] == "DRAFT"

    edit_page = client.get(f"/web-sitem/blog/{post_id}")
    assert edit_page.status_code == 200 and "İmplant Sonrası Bakım Rehberi" in edit_page.text
    new_page = client.get("/web-sitem/blog/yeni")
    assert new_page.status_code == 200 and "SEO Analizi" in new_page.text
    blog_list = client.get("/web-sitem/blog")
    assert blog_list.status_code == 200 and "İmplant Sonrası Bakım Rehberi" in blog_list.text

    r = client.post(f"/web-sitem/blog/{post_id}/durum", json={"action": "yayinla"})
    assert r.status_code == 200 and r.json()["status"] == "PUBLISHED"
    with Session(engine) as s:
        post = s.get(SitePost, post_id)
        slug = post.slug
    published = client.get(f"/s/{site.slug}/blog/{slug}.html")
    assert published.status_code == 200 and "İmplant Sonrası Bakım Rehberi" in published.text

    # Yayından al: paket tazelenir, yazı sayfası kalkar.
    assert client.post(f"/web-sitem/blog/{post_id}/durum", json={"action": "geri-al"}).json()["status"] == "DRAFT"
    assert client.get(f"/s/{site.slug}/blog/{slug}.html").status_code == 404

    # Sil.
    assert client.post(f"/web-sitem/blog/{post_id}/durum", json={"action": "sil"}).json()["status"] == "SILINDI"
    with Session(engine) as s:
        assert s.get(SitePost, post_id) is None


def test_blog_requires_title_and_motor_draft_without_key(web):
    """2027-01-01 sözleşme değişikliği: Gemini anahtarı yoksa 503 yerine MOTOR
    taslağı döner (TEK BİLGİ DEPOSU'ndan kaynaklı; motor=True işaretli).
    Motor da başarısız olursa (depoyok) 503 korunur."""
    client, _engine, as_user = web
    as_user(1)
    _create_site(client)
    assert client.post("/web-sitem/blog/kaydet", json={"title": "", "body_text": "x"}).status_code == 400
    r = client.post("/web-sitem/blog/ai-taslak", json={"topic": "diş eti kanaması"})
    assert r.status_code == 200
    body = r.json()
    assert body.get("ok") is True
    assert body.get("motor") is True
    assert len((body.get("text") or "").strip()) > 50
    assert "hekiminize danışın" in body["text"]


# ---------------------------------------------------------------------------
# Alan adı ve yönetici akışı.
# ---------------------------------------------------------------------------

def test_domain_validation_and_order_flow(web, monkeypatch):
    client, engine, as_user = web
    as_user(1)
    _create_site(client)
    _publish(client)

    bad = client.post("/web-sitem/alan-adi/musaitlik", json={"domain": "a b"})
    assert bad.status_code == 400 and "error" in bad.json()
    monkeypatch.setattr(site_web_api.site_builder, "check_domain_availability",
                        lambda d: ("available", None))
    ok = client.post("/web-sitem/alan-adi/musaitlik", json={"domain": "drdemet"})
    assert ok.status_code == 200 and ok.json()["domain"] == "drdemet.com"

    order = client.post("/web-sitem/alan-adi/siparis", json={"domain": "drdemet.com", "years": 2})
    assert order.status_code == 200 and order.json()["price_try"] > 0
    duplicate = client.post("/web-sitem/alan-adi/siparis", json={"domain": "drdemet.com"})
    assert duplicate.status_code == 409

    domain_page = client.get("/web-sitem/alan-adi")
    assert domain_page.status_code == 200 and "drdemet.com" in domain_page.text

    receipt = client.post(
        "/web-sitem/alan-adi/odeme",
        data={"note": "Havale yapıldı"},
        files={"receipt": ("dekont.png", b"png-bytes", "image/png")},
    )
    assert receipt.status_code == 200 and receipt.json()["ok"]
    with Session(engine) as s:
        order_row = s.exec(select(DomainOrder).order_by(DomainOrder.id.desc())).first()
        assert order_row.status == "PAYMENT_SUBMITTED"
        assert order_row.receipt_path


def test_admin_domain_approval_activates_custom_domain_serving(web):
    client, engine, as_user = web
    as_user(1)
    _create_site(client)
    _publish(client)
    client.post("/web-sitem/alan-adi/siparis", json={"domain": "drdemet.com", "years": 1})
    client.post(
        "/web-sitem/alan-adi/odeme",
        files={"receipt": ("dekont.png", b"png-bytes", "image/png")},
    )

    # Yönetici olmayan erişemez.
    as_user(2)
    assert client.get(f"{ADMIN_BASE}/web-siteleri").status_code == 403
    as_user(9)
    page = client.get(f"{ADMIN_BASE}/web-siteleri")
    assert page.status_code == 200 and "drdemet.com" in page.text and "Web Siteleri Yönetimi" in page.text

    with Session(engine) as s:
        order_id = s.exec(select(DomainOrder).order_by(DomainOrder.id.desc())).first().id
    receipt_view = client.get(f"{ADMIN_BASE}/web-siteleri/siparis/{order_id}/dekont")
    assert receipt_view.status_code == 200 and receipt_view.headers["content-type"].startswith("image/")

    approve = client.post(f"{ADMIN_BASE}/web-siteleri/siparis/{order_id}/onayla", follow_redirects=False)
    assert approve.status_code == 303
    register = client.post(f"{ADMIN_BASE}/web-siteleri/siparis/{order_id}/kayit-tamamlandi",
                           follow_redirects=False)
    assert register.status_code == 303

    with Session(engine) as s:
        site = _owned_site(engine)
        site = s.get(SiteProject, site.id)
        assert site.domain_status == "ACTIVE"
        assert site.custom_domain == "drdemet.com"

    # Özel alan adından sunum: Host başlığı middleware'i yakalar.
    r = client.get("/", headers={"Host": "drdemet.com"})
    assert r.status_code == 200
    assert "Demet Diş Kliniği" in r.text


def test_admin_reject_resets_domain_and_allows_new_order(web):
    client, engine, as_user = web
    as_user(1)
    _create_site(client)
    _publish(client)
    client.post("/web-sitem/alan-adi/siparis", json={"domain": "drdemet.com"})
    client.post("/web-sitem/alan-adi/odeme",
                files={"receipt": ("d.png", b"x", "image/png")})
    as_user(9)
    with Session(engine) as s:
        order_id = s.exec(select(DomainOrder).order_by(DomainOrder.id.desc())).first().id
    reject = client.post(f"{ADMIN_BASE}/web-siteleri/siparis/{order_id}/reddet",
                         data={"reason": "Dekont okunamadı"}, follow_redirects=False)
    assert reject.status_code == 303
    with Session(engine) as s:
        site = _owned_site(engine)
        site = s.get(SiteProject, site.id)
        assert site.domain_status == "REJECTED"
        assert site.custom_domain is None
    as_user(1)
    again = client.post("/web-sitem/alan-adi/siparis", json={"domain": "drdemet.com"})
    assert again.status_code == 200  # yeni sipariş açılabilir


def test_admin_suspend_and_resume_site(web):
    client, engine, as_user = web
    as_user(1)
    _create_site(client)
    _publish(client)
    slug = _owned_site(engine).slug
    as_user(9)
    with Session(engine) as s:
        site_id = _owned_site(engine).id
    assert client.post(f"{ADMIN_BASE}/web-siteleri/site/{site_id}/askiya-al",
                       follow_redirects=False).status_code == 303
    assert client.get(f"/s/{slug}").status_code == 404
    assert client.post(f"{ADMIN_BASE}/web-siteleri/site/{site_id}/askiya-al",
                       follow_redirects=False).status_code == 303
    assert client.get(f"/s/{slug}").status_code == 200


def test_audit_events_are_written(web):
    client, engine, as_user = web
    as_user(1)
    _create_site(client)
    _publish(client)
    with Session(engine) as s:
        actions = {e.action for e in s.exec(select(SiteEvent)).all()}
    assert "SITE_CREATED" in actions
    assert "SITE_PUBLISHED" in actions


# ---------------------------------------------------------------------------
# SEO denetim motoru (saf fonksiyonlar).
# ---------------------------------------------------------------------------

def _rich_site_content() -> dict:
    return {
        "site_name": "Demet Diş Kliniği",
        "hero": {"title": "Demet Diş Kliniği", "subtitle": "Ortodonti ve estetik.", "cta_label": "Randevu Al"},
        "about_title": "Hakkımızda",
        "about_text": "Demet Diş Kliniği olarak İstanbul Bağdat Caddesi'nde modern donanımla hizmet veriyoruz. "
                      "Hastalarımızı dinler, tedavi planını şeffaf biçimde birlikte belirleriz. "
                      "Amacımız uzun vadede ağız ve diş sağlığınızı korumaktır.",
        "services": [
            {"key": "implant", "title": "İmplant", "description": "Eksik dişler için kalıcı çözüm."},
            {"key": "ortodonti", "title": "Ortodonti", "description": "Düzgün diş dizilimi."},
            {"key": "estetik", "title": "Estetik", "description": "Gülüş tasarımı."},
            {"key": "temizlik", "title": "Temizlik", "description": "Diş taşı temizliği."},
            {"key": "protez", "title": "Protez", "description": "Sabit ve hareketli protezler."},
        ],
        "hours": [{"days": "Pazartesi – Cuma", "time": "09:00 – 19:00"}],
        "contact": {
            "phone": "+90 532 111 22 33", "email": "info@drdemet.com",
            "address": "Bağdat Caddesi No: 1", "city": "İstanbul", "district": "Kadıköy",
        },
        "social": {"instagram": "", "whatsapp": ""},
        "reviews": [{"author": "Ayşe", "text": "Çok ilgili bir klinik."}],
        "credentials": {
            "display_name": "Demet Yılmaz", "professional_title": "Dt.",
            "academic_title": "Dt.", "institution": "Demet Diş Kliniği",
            "specialty": "Ortodonti", "publications_text": "",
        },
        "seo": {
            "title": "Demet Diş Kliniği | İstanbul Ortodonti ve İmplant",
            "description": "İstanbul Kadıköy Bağdat Caddesi'nde ortodonti, implant ve estetik diş hekimliği. Randevu için +90 532 111 22 33.",
        },
    }


def test_analyze_site_scores_and_categories():
    site = SiteProject(id=1, user_id=1, slug="demet", template_id="klinik")
    content = _rich_site_content()
    posts = [SitePost(id=1, site_project_id=1, slug="rehber", title="İmplant Rehberi",
                      body_text="uzun metin", status="PUBLISHED")]
    bundle = site_builder.render_bundle(site, content, posts)
    report = seo_analyzer.analyze_site(content, bundle)
    assert 0 <= report["score"] <= 100
    assert report["score"] >= 85, report
    assert [c["name"] for c in report["categories"]] == [
        "Temel Bilgiler", "İçerik", "Yerel SEO", "Teknik"]
    assert report["keyword"] == "Demet Diş Kliniği"
    empty = seo_analyzer.analyze_site({}, None)
    assert empty["score"] <= 30
    assert empty["counts"]["error"] >= 5
    # Paket yoksa teknik kontroller uyarıya düşer ama sıfırlanmaz.
    draft = seo_analyzer.analyze_site(_rich_site_content(), None)
    teknik = [c for c in draft["categories"] if c["key"] == "teknik"][0]
    assert all(chk["status"] == "warn" for chk in teknik["checks"])
    assert teknik["points"] > 0


def test_analyze_post_scores_and_turkish_feedback():
    body = (
        "İmplant tedavisi gören hastaların en çok merak ettiği konu, iyileşme sürecini "
        "nasıl yönetecekleridir. İmplant bakımı, doğal dişlerin bakımından çok farklı "
        "olmamakla birlikte birkaç önemli noktaya dikkat etmek gerekir.\n\n"
        "## İlk günler\n"
        "Operasyonu takip eden ilk 24 saatte hafif kanama ve şişlik normaldir. "
        "Bu dönemde bölgeye müdahale etmemek, iyileşmenin sağlıklı ilerlemesi için "
        "en önemli kuraldır. Doktorunuzun önerdiği ağrı kesicileri düzenli kullanın.\n"
        "- Yemeklerden sonra tuzlu su ile nazikçe gargara yapın.\n"
        "- İlk hafta sert ve kabuklu yiyeceklerden kaçının.\n"
        "- Sigara ve alkol tüketimini bu süreçte azaltın.\n"
        "- Kanama artarsa kliniğinizi arayın.\n\n"
        "## Uzun dönem bakım\n"
        "İyileşme tamamlandıktan sonra implantlarınız, doğal dişleriniz gibi "
        "günlük fırçalama ve diş ipi rutiniyle korunur. Arayüz fırçası kullanmak, "
        "protezin altındaki bölgeyi temiz tutmaya yardımcı olur. İmplant bakımı "
        "için özel ürün şart değildir; asıl nokta düzenlilik ve doğru tekniktir.\n\n"
        "## Kontroller neden önemli\n"
        "Altı ayda bir kontrol randevusu, olası sorunları erken yakalamanın en "
        "pratik yoludur. Kontrolde diş eti sağlığı, implant çevresi kemik düzeyi "
        "ve protezin oturma durumu değerlendirilir. Randevu için kliniğimizi "
        "telefonla arayabilir veya mesaj gönderebilirsiniz. Ağrı, kızarıklık veya "
        "sallanma fark ederseniz beklemeyin; hekiminize danışın."
    )
    good = seo_analyzer.analyze_post(
        "İmplant Bakımı Rehberi: İlk Günler ve Uzun Dönem", body,
        "İmplant sonrası ilk günlerde dikkat edilmesi gerekenler ve düzenli implant bakımı önerileri.",
        keyword="implant bakımı",
    )
    assert good["score"] >= 70, good
    assert good["keyword"] == "implant bakımı"
    thin = seo_analyzer.analyze_post("Kısa", "İyi bilgi.", "")
    assert thin["score"] <= 45
    assert thin["counts"]["error"] >= 3
    # Her eksik kontrolde Türkçe düzeltme önerisi var.
    for cat in thin["categories"]:
        for chk in cat["checks"]:
            if chk["status"] != "ok":
                assert chk["fix"], chk


def test_derive_keyword_is_turkish_aware():
    assert seo_analyzer.derive_keyword("İmplant Sonrası Bakım Rehberi") == "implant bakım rehberi"


# ---------------------------------------------------------------------------
# SEO panel uçları.
# ---------------------------------------------------------------------------

def test_seo_report_page_and_score_endpoint(web):
    client, _engine, as_user = web
    as_user(1)
    _create_site(client)
    page = client.get("/web-sitem/seo")
    assert page.status_code == 200
    assert "SEO Uyum Raporu" in page.text
    assert "%<small>SEO uyumu" in page.text or "SEO uyumu" in page.text
    score = client.get("/web-sitem/seo/puan")
    assert score.status_code == 200
    data = score.json()
    assert data["ok"] and 0 <= data["score"] <= 100 and data["grade"]


def test_seo_live_analysis_for_site_and_post(web):
    client, _engine, as_user = web
    as_user(1)
    _create_site(client)
    r = client.post("/web-sitem/seo/analiz", json=_rich_site_content())
    assert r.status_code == 200
    report = r.json()["report"]
    assert report["score"] >= 80, report
    assert any(c["key"] == "teknik" for c in report["categories"])

    post = client.post("/web-sitem/seo/yazi-analiz", json={
        "title": "İmplant Bakımı Rehberi",
        "body_text": "İmplant bakımı düzenli fırçalama ile başlar. " * 12,
        "excerpt": "İmplant bakımı için bilmeniz gerekenler.",
        "keyword": "implant bakımı",
    })
    assert post.status_code == 200
    assert post.json()["report"]["score"] > 0
    empty = client.post("/web-sitem/seo/yazi-analiz", json={"title": "", "body_text": ""})
    assert empty.status_code == 400


def test_seo_endpoints_require_authentication(web):
    client, _engine, _as_user = web
    client.cookies.delete(main.SESSION_COOKIE)
    assert client.get("/web-sitem/seo/puan").status_code == 401
    r = client.get("/web-sitem/seo", follow_redirects=False)
    assert r.status_code == 303


def test_seo_report_includes_post_scores(web):
    client, _engine, as_user = web
    as_user(1)
    _create_site(client)
    client.post("/web-sitem/blog/kaydet", json={
        "title": "İmplant Bakımı Rehberi",
        "body_text": "İmplant bakımı hakkında bilgilendirici metin " * 10,
        "excerpt": "İmplant bakımı özet.",
    })
    page = client.get("/web-sitem/seo")
    assert page.status_code == 200
    assert "İmplant Bakımı Rehberi" in page.text
    assert "Hedef kelime" in page.text
