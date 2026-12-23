"""Site paketi dağıtım yenilemesi (V68 blog penceresi → V70 butik beyaz başlıklar).

Render pre-deploy adımı olarak çalışır (render.yaml):

    python -m app.migrate && python -m app.site_bundle_refresh_v68

Yenileme anahtarı İÇERİK İMZASIDIR: imza taşımayan yayınlı paket eski
şablonla üretilmiştir ve yenilenir. İmza taşıyan paketler atlanır — işlem
idempotenttir, her dağıtımda yalnızca gerçekten bayat paketler inşa edilir.

ÖNEMLİ (V70): imza TEK KAYNAKTIR — app.site_web_api'deki startup yenileyicisi
buradan BLOG_WINDOW_SIGNATURE'ı IMPORT EDER. Sabit değeri V70' görünce
taşımayan TÜM eski paketler (V67 ve daha öncekiler olduğu gibi V68/V69 blog
pencereli paketler dahil) startup'ta yeni şablonla otomatik onarılır;
site_web_api dosyası değişmeden çalışır.

Hata asla dağıtımı bloklamaz: tek site hatası atlanır, beklenmedik durumda
modül 0 döner ve dağıtım devam eder.
"""

from __future__ import annotations

import json

# V70 imzası: butik temada koyu kahve zemin üstündeki siyah kart başlıkları
# BEYAZA alındı (hizmet kartı h3 + blog kartı h3). Bu HTML yorumu yalnızca
# V70+ şablonuyla üretilen paketlerde bulunur; taşımayan paketler bayattır.
# site_web_api._refresh_stale_published_bundles aynı sabiti import eder.
BLOG_WINDOW_SIGNATURE = "dentalai-site-v70"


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
            if BLOG_WINDOW_SIGNATURE in index_html:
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
