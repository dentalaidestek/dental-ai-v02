"""Hekim Web Sitesi şema uyumluluğu: Render'da init_db() hiç koşmadığı için
siteproject/sitepost/domainorder/siteevent tabloları require_schema/apply
uyumluluk yolundan kurulmalıdır (material receipt / Foto Fikir ile aynı desen).
Tablo + index kurulumu, user_id/slug tekil index sözleşmeleri, idempotentlik
ve yazılabilirlik burada test edilir."""

from datetime import datetime, timezone
from pathlib import Path

import pytest
from sqlalchemy import inspect
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, create_engine, select

import app.migrate as migrate_module
from app.migrate import _ensure_site_web_tables

EXPECTED_COLUMNS = {
    "siteproject": {"id", "user_id", "slug", "template_id", "status",
                    "content_json", "bundle_json", "bundle_version",
                    "domain_status", "custom_domain", "published_at"},
    "sitepost": {"id", "site_project_id", "slug", "title", "body_text",
                 "status", "published_at"},
    "domainorder": {"id", "site_project_id", "user_id", "domain_name",
                    "years", "status", "receipt_path"},
    "siteevent": {"id", "site_project_id", "actor_user_id", "actor_role",
                  "action", "created_at"},
    # V60 randevu formu: mobil /site/overview ve /site/appointments uçları
    # bu tabloyu sorgular; ensure listesinde unutulursa canlı Neon DB'de
    # UndefinedTable 500 döner (Web Sitem ekranı açılmaz).
    "siteappointment": {"id", "site_project_id", "name", "phone", "topic",
                        "note", "status", "created_at"},
}

# SQLModel Field(unique=True) değeri tekil INDEX olarak kurulur: ikinci site
# aynı user/slug ile eklenemez — sahiplik ve /s/{slug} sunum sözleşmesi bunu varsayar.
EXPECTED_UNIQUE_INDEXES = {"ix_siteproject_user_id", "ix_siteproject_slug"}
EXPECTED_INDEXES = {
    "sitepost": {"ix_sitepost_site_project_id"},
    "domainorder": {"ix_domainorder_site_project_id"},
    "siteevent": {"ix_siteevent_site_project_id"},
    "siteappointment": {"ix_siteappointment_site_project_id",
                        "ix_siteappointment_status",
                        "ix_siteappointment_created_at"},
}


def test_ensure_site_web_tables_creates_tables_and_indexes(tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path}/site-web.db")
    _ensure_site_web_tables(engine)
    inspector = inspect(engine)
    for table, columns in EXPECTED_COLUMNS.items():
        assert inspector.has_table(table), table
        actual = {column["name"] for column in inspector.get_columns(table)}
        assert columns <= actual, table
    site_indexes = {index["name"] for index in inspector.get_indexes("siteproject")}
    assert EXPECTED_UNIQUE_INDEXES <= site_indexes
    for table, indexes in EXPECTED_INDEXES.items():
        names = {index["name"] for index in inspector.get_indexes(table)}
        assert indexes <= names, table


def test_ensure_site_web_tables_is_idempotent_and_writable(tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path}/site-web.db")
    _ensure_site_web_tables(engine)
    # Render her açılışta require_schema ile bu yardımcıyı çağırır; ikinci
    # çağrı hata vermemeli (checkfirst=True idempotentlik sözleşmesi).
    _ensure_site_web_tables(engine)
    from app.site_web_models import (
        DomainOrder,
        SiteAppointment,
        SiteEvent,
        SitePost,
        SiteProject,
    )

    with Session(engine) as session:
        project = SiteProject(user_id=9, slug="sehir-dis-klinigi", template_id="klinik")
        session.add(project)
        session.flush()
        session.add(SitePost(site_project_id=project.id, slug="implant-rehberi",
                             title="İmplant Rehberi"))
        session.add(DomainOrder(site_project_id=project.id, user_id=9,
                                domain_name="sehirdisklinigi.com"))
        session.add(SiteEvent(site_project_id=project.id, actor_user_id=9,
                              action="SITE_CREATED"))
        # Randevu talebi yazıp geri okumak, canlıda UndefinedTable ile patlayan
        # mobil overview/randevular sorgusunun şema tarafını kanıtlar.
        session.add(SiteAppointment(site_project_id=project.id, name="Hasta Adı",
                                    phone="05551112233", topic="Kontrol"))
        session.commit()
        assert session.get(SiteProject, project.id) is not None
        saved = session.exec(
            select(SiteAppointment).where(
                SiteAppointment.site_project_id == project.id)
        ).first()
        assert saved is not None and saved.status == "NEW"

        # Tekil sözleşmeler: aynı kullanıcı ve aynı slug tekrar edilemez.
        session.add(SiteProject(user_id=9, slug="baska-bir-site"))
        with pytest.raises(IntegrityError):
            session.commit()
        session.rollback()
        session.add(SiteProject(user_id=10, slug="sehir-dis-klinigi"))
        with pytest.raises(IntegrityError):
            session.commit()
        session.rollback()


def test_migrate_wires_site_web_tables_into_apply_and_require_schema():
    source = Path(migrate_module.__file__).read_text(encoding="utf-8")
    # require_schema(engine) yolunda mevcut üretim veritabanları için kurulmalı.
    assert "_ensure_site_web_tables(engine)" in source
    # apply() (python -m app.migrate) yolunda da kurulmalı.
    assert "_ensure_site_web_tables(main.engine)" in source
