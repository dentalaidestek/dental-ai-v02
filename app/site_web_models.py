"""Hekim Web Sitesi modelleri.

Sahiplik: her SiteProject bir User'a aittir; içerik JSON olarak saklanır,
yayınlanan statik paket (bundle) ayrı bir JSON sütununda tutulur. Bundle
DB'de durur; ileride R2'ye taşınması tek fonksiyon değişikliğidir.

İçerik prefill prensibi: telefon/adres/unvan gibi olgusal alanlar
ExpertProfile/ClinicProfile'dan kelimesi kelimesine kopyalanır; LLM yalnızca
anlatı metinleri (hakkımda, hizmet açıklamaları, SEO) üretir.
"""

from __future__ import annotations

from datetime import date, datetime, timezone
from typing import Optional

from sqlalchemy import UniqueConstraint
from sqlmodel import Field, SQLModel


def _utcnow_naive() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None, microsecond=0)


class SiteProject(SQLModel, table=True):
    """Bir hekimin web sitesi: taslak içerik + yayınlanmış statik paket."""

    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: int = Field(index=True, unique=True)
    slug: str = Field(index=True, unique=True, max_length=80)
    template_id: str = Field(default="klinik", max_length=32)
    # DRAFT | PUBLISHED | SUSPENDED
    status: str = Field(default="DRAFT", index=True)
    # Düzenlenebilir içerik; site_builder.CONTENT_SCHEMA ile uyumlu JSON.
    content_json: str = Field(default="{}")
    # Yayınlanmış statik paket: {"index.html": "...", "blog/..": "..."}
    bundle_json: str = Field(default="{}")
    # AI anlatı metinleri bu yayında üretilebildi mi (bilgi amaçlı gösterilir).
    ai_text_ok: bool = Field(default=False)
    # NONE | ORDERED | PAYMENT_SUBMITTED | APPROVED | ACTIVE | REJECTED
    domain_status: str = Field(default="NONE", index=True)
    custom_domain: Optional[str] = Field(default=None, index=True, max_length=190)
    domain_dns_target: Optional[str] = Field(default=None, max_length=190)
    bundle_version: int = Field(default=1)
    published_at: Optional[datetime] = Field(default=None, index=True)
    created_at: datetime = Field(default_factory=_utcnow_naive, index=True)
    updated_at: datetime = Field(default_factory=_utcnow_naive)


class SitePost(SQLModel, table=True):
    """Siteye bağlı blog yazısı (klinik haber / bilgilendirme)."""

    id: Optional[int] = Field(default=None, primary_key=True)
    site_project_id: int = Field(index=True)
    slug: str = Field(max_length=120)
    title: str = Field(max_length=180)
    body_text: str = Field(default="")
    # Yayın için zorunlu kapak görseli: /s/{slug}/g/{anahtar} anahtarı.
    cover_asset: Optional[str] = Field(default=None, max_length=140)
    excerpt: Optional[str] = Field(default=None, max_length=300)
    # DRAFT | PUBLISHED
    status: str = Field(default="DRAFT", index=True)
    ai_generated: bool = Field(default=False)
    published_at: Optional[datetime] = Field(default=None, index=True)
    created_at: datetime = Field(default_factory=_utcnow_naive)
    updated_at: datetime = Field(default_factory=_utcnow_naive)


class DomainOrder(SQLModel, table=True):
    """Alan adı siparişi: ödeme bildirimi -> yönetici onayı -> kayıt."""

    id: Optional[int] = Field(default=None, primary_key=True)
    site_project_id: int = Field(index=True)
    user_id: int = Field(index=True)
    domain_name: str = Field(index=True, max_length=190)
    years: int = Field(default=1)
    quoted_price_try: int = Field(default=0)
    # PENDING_PAYMENT | PAYMENT_SUBMITTED | APPROVED | REGISTERED | REJECTED
    status: str = Field(default="PENDING_PAYMENT", index=True)
    payment_note: Optional[str] = Field(default=None, max_length=500)
    receipt_path: Optional[str] = Field(default=None, max_length=300)
    admin_note: Optional[str] = Field(default=None, max_length=500)
    reviewed_by_user_id: Optional[int] = Field(default=None, index=True)
    reviewed_at: Optional[datetime] = Field(default=None)
    created_at: datetime = Field(default_factory=_utcnow_naive, index=True)
    updated_at: datetime = Field(default_factory=_utcnow_naive)


class SiteEvent(SQLModel, table=True):
    """Site yaşam döngüsünün değiştirilemez denetim kaydı."""

    id: Optional[int] = Field(default=None, primary_key=True)
    site_project_id: int = Field(index=True)
    actor_user_id: Optional[int] = Field(default=None, index=True)
    # USER | ADMIN | SYSTEM
    actor_role: str = Field(default="USER", index=True)
    action: str = Field(index=True, max_length=80)
    detail_json: Optional[str] = None
    created_at: datetime = Field(default_factory=_utcnow_naive, index=True)


class SiteViewDaily(SQLModel, table=True):
    """Yayınlanan sitenin günlük sayfa görüntüleme sayacı.

    `views` ana sayfa + blog dahil tüm HTML sayfa görüntülemelerini, `blog_views`
    yalnız blog yazısı sayfalarını sayar (hosting paneli istatistiği gibi).
    Sayım bellek içinde toplanır ve arka plan iş parçacığıyla periyodik yazılır;
    sunum yolu asla istatistik yüzünden kesilmez.
    """

    id: Optional[int] = Field(default=None, primary_key=True)
    site_project_id: int = Field(index=True)
    day: date = Field(index=True)
    views: int = Field(default=0)
    blog_views: int = Field(default=0)
    updated_at: datetime = Field(default_factory=_utcnow_naive)

    __table_args__ = (UniqueConstraint("site_project_id", "day", name="uq_site_view_daily_site_day"),)


class SiteAppointment(SQLModel, table=True):
    """Sitedeki randevu formundan gelen hasta talebi (NEW | READ)."""

    id: Optional[int] = Field(default=None, primary_key=True)
    site_project_id: int = Field(index=True)
    name: str = Field(max_length=120)
    phone: str = Field(max_length=32)
    topic: str = Field(default="", max_length=120)
    note: Optional[str] = Field(default=None, max_length=1000)
    # NEW | READ
    status: str = Field(default="NEW", index=True)
    created_at: datetime = Field(default_factory=_utcnow_naive, index=True)
