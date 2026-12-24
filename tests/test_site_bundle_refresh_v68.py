"""V68 blog penceresi imza yenilemesi sözleşmesi.

Dağıtım öncesi (pre-deploy) yenileyici:
- imza taşımayan YAYINLI paket yeni şablonla inşa edilir ve sürümü artar;
- imza taşıyan paket idempotent şekilde atlanır (sürüm değişmez);
- TASLAK site hiçbir koşulda yenilenmez;
- yenilenen pakette en yeni yazı en üstte sıralanır.
"""

import json
from datetime import datetime, timedelta

from sqlmodel import Session, SQLModel, create_engine

from app import main  # isort:skip  (main önce: model tabloları oluşsun)
from app import site_bundle_refresh_v68, site_builder
from app.site_bundle_refresh_v68 import BLOG_WINDOW_SIGNATURE
from app.site_web_models import SitePost, SiteProject

_CONTENT = {
    "template_id": "klinik",
    "site_name": "Akak Dent",
    "hero": {"title": "Akak Dent", "subtitle": "Kızıltepe'de modern diş hekimliği", "cta_label": "Randevu Al"},
    "about_title": "Hakkımızda",
    "about_text": "Kliniğimiz 2015'ten beri hizmet veriyor.",
    "services": [{"key": "implant", "title": "İmplant", "description": "Kalıcı çözüm."}],
    "hours": [{"days": "Hafta içi", "time": "09:00 – 18:00"}],
    "contact": {"phone": "0555 111 22 33", "email": "", "address": "", "city": "Kızıltepe", "district": "Mardin"},
    "social": {"instagram": "", "whatsapp": ""},
    "reviews": [],
    "seo": {"title": "Akak Dent", "description": "Diş kliniği."},
    "credentials": {"display_name": "Dr. Cihan Akak", "academic_title": "Doç. Dr.", "professional_title": "", "specialty": "İmplantoloji"},
    "analytics_id": "",
    "profile_photo": "",
}


def _engine():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False})
    SQLModel.metadata.create_all(engine)
    return engine


def _seed_site(engine, user_id: int, slug: str, status: str, posts: list[SitePost]) -> SiteProject:
    with Session(engine) as s:
        site = SiteProject(
            user_id=user_id, slug=slug, template_id="klinik", status=status,
            bundle_version=1, domain_status="NONE",
        )
        content = dict(_CONTENT)
        bundle = site_builder.render_bundle(site, content, posts)
        site.content_json = json_dump(content)
        # Bayat paket simülasyonu: yeni şablonun imzası ilk pakette YOK.
        # V70 sonrası imza HTML yorumudur (dentalai-site-v70); V68/V69
        # paketlerindeki --blog-card-h CSS değişkenleriyle birlikte tüm imza
        # biçimleri çıkarılır — simülasyon gerçek bayat paketi taklit eder.
        if slug == "bayat":
            index = bundle["index.html"]
            index = index.replace("<!-- dentalai-site-v70 -->", "")
            index = index.replace("--blog-cover-h:120px;--blog-card-h:314px;", "")
            index = index.replace("max-height:calc(var(--blog-card-h)*4 + 64px);", "")
            index = index.replace("{--blog-card-h:120px}", "{}")
            assert BLOG_WINDOW_SIGNATURE not in index, "simülasyon imzayı tamamen kaldırmalı"
            bundle["index.html"] = index
        site.bundle_json = json_dump(bundle)
        s.add(site)
        s.flush()
        now = datetime(2026, 12, 22, 9, 0, 0)
        for order, post in enumerate(posts):
            post.site_project_id = site.id
            post.published_at = now + timedelta(days=order)
            s.add(post)
        s.commit()
        s.refresh(site)
        return site


def json_dump(value) -> str:
    return json.dumps(value, ensure_ascii=False)


def test_bayat_yayinli_paket_imzayla_yenilenir_ve_idempotenttir():
    engine = _engine()
    posts = [
        SitePost(slug="eski-yazi", title="Eski Yazı", excerpt="Eski içerik.",
                 body_text="Eski gövde.", status="PUBLISHED"),
        SitePost(slug="yeni-yazi", title="Yeni Yazı", excerpt="Yeni içerik.",
                 body_text="Yeni gövde.", status="PUBLISHED"),
    ]
    stale = _seed_site(engine, 1, "bayat", "PUBLISHED", posts)
    fresh = _seed_site(engine, 2, "taze", "PUBLISHED", [])
    draft = _seed_site(engine, 3, "taslak", "DRAFT", [])

    with Session(engine) as s:
        original_draft_bundle = s.get(SiteProject, draft.id).bundle_json

    rebuilt = site_bundle_refresh_v68.refresh(engine)
    assert rebuilt == 1, "yalnızca bayat yayınlı paket yenilenir"

    with Session(engine) as s:
        refreshed = s.get(SiteProject, stale.id)
        index = json.loads(refreshed.bundle_json)["index.html"]
        assert BLOG_WINDOW_SIGNATURE in index, "yeni şablon imzası pakete girer"
        assert refreshed.bundle_version == 2, "paket sürümü bir artar"
        # En yeni yazı (son yayınlanan) en üstte listelenir.
        assert index.index("Yeni Yazı") < index.index("Eski Yazı"), "en yeni yazı en üstte"
        # Taze pakete dokunulmaz.
        assert s.get(SiteProject, fresh.id).bundle_version == 1
        # Taslak site yenilenmez.
        untouched = s.get(SiteProject, draft.id)
        assert untouched.bundle_version == 1
        assert untouched.bundle_json == original_draft_bundle

    # İkinci çalıştırma idempotent: hiçbir paket yeniden inşa edilmez.
    assert site_bundle_refresh_v68.refresh(engine) == 0
    with Session(engine) as s:
        assert s.get(SiteProject, stale.id).bundle_version == 2, "işaretli paket yeniden inşa edilmez"
