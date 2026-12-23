"""V68 blog penceresi dağıtım yenilemesi.

Render pre-deploy adımı olarak çalışır (render.yaml):

    python -m app.migrate && python -m app.site_bundle_refresh_v68

"Parmakla kayan blog penceresi" şablonundan ÖNCE üretilmiş yayınlı site
paketlerini, dağıtım trafiğe açılmadan önce yeni şablonla yeniden inşa eder.
Böylece kullanıcı uygulama güncellemesi veya elle yeniden yayınlama yapmadan
sitedeki yeni blog bölümünü kazanır.

Yenileme anahtarı İÇERİK İMZASIDIR: index.html içinde --blog-card-h CSS
değişkeni yoksa paket eski şablonla üretilmiştir ve yenilenir. İmza taşıyan
paketler atlanır — işlem idempotenttir, her dağıtımda yalnızca gerçekten
bayat paketler inşa edilir.

Başlangıçtaki app.site_web_api._refresh_stale_published_bundles iş parçacığı
v4 işaretine bakar ve v4 işaretli paketlere dokunmaz; bu modül o boşluğu imza
tabanlı olarak kapatır. İki yenileyici de birbirini bozmaz: v4 işaretli YENİ
paketler her ikisi tarafından atlanır (churn yok), v4 işaretli ESKİ paketler
yalnızca burada yenilenir.

Hata asla dağıtımı bloklamaz: tek site hatası atlanır, beklenmedik durumda
modül 0 döner ve dağıtım devam eder.
"""

from __future__ import annotations

import json

# Yeni blog penceresinin ayırt edici imzası: yalnızca V68+ şablonu bu CSS
# değişkenini üretir (blog-strip max-height hesabı --blog-card-h ile yapılır).
BLOG_WINDOW_SIGNATURE = "--blog-card-h:"

# V70 imzası: butik temada koyu zemin üstündeki siyah kart başlıkları BEYAZA
# alındı (hizmet kartı h3 + blog kartı h3). Bu HTML yorumu yalnızca V70+
# şablonuyla üretilen paketlerde bulunur; taşımayan V68/V69 paketleri de
# bayattır ve aynı yenileme akışıyla onarılır.
BOUTIQUE_TITLE_SIGNATURE = "dentalai-site-v70"


def refresh(engine) -> int:
    """İmza taşımayan yayınlı paketleri yeni şablonla yeniden inşa eder.

    Dönen değer yenilenen site sayısıdır. Tek sitenin hatası diğerlerini
    durdurmaz; işlem idempotenttir.
    """
    from sqlmodel import Session, select

    from app import site_builder
    from app.site_web_models import SitePost, SiteProject

    rebuilt = 0
    with Session(engine) as s:
        sites = s.exec(
            select(SiteProject).where(SiteProject.status == "PUBLISHED")
        ).all()
        for site in sites:
            bundle = json.loads(site.bundle_json or "{}")
            index_html = bundle.get("index.html") or ""
            if BLOG_WINDOW_SIGNATURE in index_html and BOUTIQUE_TITLE_SIGNATURE in index_html:
                continue
            try:
                content = json.loads(site.content_json or "{}")
                content["template_id"] = site.template_id
                posts = s.exec(
                    select(SitePost)
                    .where(SitePost.site_project_id == site.id)
                    .order_by(SitePost.id.desc())
                ).all()
                site.bundle_json = json.dumps(
                    site_builder.render_bundle(site, content, posts),
                    ensure_ascii=False,
                )
                site.bundle_version += 1
                s.add(site)
                rebuilt += 1
            except Exception:  # noqa: BLE001 - tek site hatası diğerlerini durdurmaz
                continue
        s.commit()
    return rebuilt


def main() -> None:
    """python -m app.site_bundle_refresh_v68 giriş noktası (pre-deploy)."""
    try:
        from app import main as app_main

        count = refresh(app_main.engine)
        print(f"site_bundle_refresh_v68: {count} bayat paket yeni blog penceresiyle yenilendi")
    except Exception as exc:  # noqa: BLE001 - bakım hatası dağıtımı asla bloklamaz
        print(f"site_bundle_refresh_v68: atlandi — {exc}")


if __name__ == "__main__":
    main()
