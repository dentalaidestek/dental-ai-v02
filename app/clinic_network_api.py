"""KlinikArkadaşım native API: clinics, job listings, partnership, offers,
professional messaging and abuse guards.

Security contract (mirrors app/mobile_api.py):
- every endpoint requires a verified bearer session via _mobile_user;
- a profile flag never proves ownership: publishing rights come only from an
  explicit clinicmembership row with can_publish_listings;
- participant/owner checks happen server-side on every read and write (IDOR);
- server-side filtering and id-cursor pagination; no full-table downloads;
- spam limits reuse the shared atomic authratebucket store.
"""

import json
import math
import re
from datetime import datetime, timedelta
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field as RequestField
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, func, select

from app.auth_rate import admit as admit_rate_limit, bucket_key
from app.clinic_network_models import (
    APPLICATION_STATUSES,
    ClinicJobApplication,
    ClinicJobListing,
    ClinicMembership,
    ClinicNetworkReport,
    ClinicOwnerSetting,
    ClinicPartnershipOffer,
    ClinicPartnershipProfile,
    ClinicProfile,
    HEKIM_TYPES,
    LISTING_STATUSES,
    MEMBERSHIP_ROLES,
    MESSAGE_TYPES,
    OFFER_STATUSES,
    OFFER_TYPES,
    PARTNERSHIP_MODELS,
    ProfessionalConversation,
    ProfessionalMessage,
    SEEKING_KINDS,
    WORK_TYPES,
    now,
)
from app.main import (
    AdminNotice,
    RealtimeEvent,
    User,
    UserBlock,
    _publish_realtime_event,
    _record_realtime_event,
    _users_blocked,
    engine,
    on_loop,
)
from app.mobile_api import _mobile_access_token, _mobile_user

router = APIRouter(prefix="/api/mobile/v1/clinic-network", tags=["clinic-network"])

PAGE_LIMIT_DEFAULT = 20
PAGE_LIMIT_MAX = 30
OFFER_TTL_DAYS = 30
OFFER_REJECT_COOLDOWN_DAYS = 30
OFFERS_PER_DAY = 10
MESSAGES_PER_HOUR_AUTHORIZED = 120
# Kabul edilmemiş (teklif/başvuru kabulü olmayan) konuşmada karşı tarafın
# günlük mesaj sınırı: kullanıcı akışına göre tek mesaj + sohbet içi kart
# (kabul et/reddet) yeterli; kabul edilince _authorized_pair yüksek kotaya geçirir.
MESSAGES_PER_DAY_UNAUTHORIZED = 1
CONVERSATIONS_PER_DAY = 10
APPLICATIONS_PER_DAY = 20
REPORT_REASONS = ("SPAM", "ABUSE", "FAKE", "WRONG_INFO", "OTHER")

TEXT_SAFE = re.compile(r"^[\w\s.,:;()'\-+/&%ığüşöçİĞÜŞÖÇ]*$", re.UNICODE)


class ClinicNetworkError(HTTPException):
    pass


def _rate_limit(scope: str, identity: str, *, limit: int, window: int, message: str) -> None:
    """Shared-bucket spam bound with an honest, action-specific Turkish message."""
    try:
        admit_rate_limit(engine, scope, identity, limit=limit, window=window)
    except HTTPException as exc:
        if exc.status_code == 429:
            raise HTTPException(status_code=429, detail=message,
                                headers=exc.headers or None) from exc
        raise


def _bad_request(detail: str) -> HTTPException:
    return HTTPException(status_code=422, detail=detail)


def _not_found(detail: str = "Kayıt bulunamadı.") -> HTTPException:
    return HTTPException(status_code=404, detail=detail)


def _forbidden(detail: str = "Bu işlem için yetkiniz yok.") -> HTTPException:
    return HTTPException(status_code=403, detail=detail)


def _clean_text(value: str, *, max_length: int, field: str, required: bool = True) -> str:
    if value is None:
        value = ""
    cleaned = " ".join(str(value).split())
    if required and not cleaned:
        raise _bad_request(f"{field} zorunludur.")
    if len(cleaned) > max_length:
        raise _bad_request(f"{field} en fazla {max_length} karakter olabilir.")
    return cleaned


def _clean_optional(value, *, max_length: int, field: str) -> Optional[str]:
    if value is None:
        return None
    cleaned = _clean_text(value, max_length=max_length, field=field, required=False)
    return cleaned or None


def _valid_idempotency_key(value: str) -> str:
    if not isinstance(value, str) or not re.fullmatch(r"[A-Za-z0-9_-]{16,96}", value or ""):
        raise _bad_request("İşlem anahtarı geçersiz.")
    return value


def _expire_listings(session: Session) -> None:
    """Flip stale PUBLISHED listings to EXPIRED lazily; no worker required."""
    stale = session.exec(
        select(ClinicJobListing).where(
            ClinicJobListing.status == "PUBLISHED",
            ClinicJobListing.expires_at != None,  # noqa: E711
            ClinicJobListing.expires_at < now(),
        )
    ).all()
    for listing in stale:
        listing.status = "EXPIRED"
        session.add(listing)
    if stale:
        session.commit()


def _expire_offers(session: Session) -> None:
    """Flip stale PENDING offers to EXPIRED lazily."""
    deadline = now() - timedelta(days=OFFER_TTL_DAYS)
    stale = session.exec(
        select(ClinicPartnershipOffer).where(
            ClinicPartnershipOffer.status == "PENDING",
            ClinicPartnershipOffer.created_at < deadline,
        )
    ).all()
    for offer in stale:
        offer.status = "EXPIRED"
        session.add(offer)
    if stale:
        session.commit()


def _notice_and_events(session: Session, user_id: int, *, message: str,
                       notice_type: str, related_type: Optional[str], related_id: Optional[int],
                       event_type: Optional[str], event_payload: Optional[dict] = None,
                       target_url: Optional[str] = None) -> list:
    """Create the durable notice plus realtime events; push rides NOTICE_CREATED."""
    notice = AdminNotice(
        user_id=user_id,
        title="Dental AI",
        message=message,
        notice_type=notice_type,
        related_type=related_type,
        related_id=str(related_id) if related_id is not None else None,
        target_url=target_url,
    )
    session.add(notice)
    session.flush()
    events = [_record_realtime_event(
        session, user_id, "NOTICE_CREATED", "notification", notice.id,
        {"notice_id": notice.id, "notice_type": notice_type},
    )]
    if event_type and event_type != "NOTICE_CREATED":
        events.append(_record_realtime_event(
            session, user_id, event_type, related_type or "clinic", related_id,
            event_payload or {},
        ))
    return events


def _publish(events) -> None:
    """Publish committed realtime events through the existing pipeline."""
    for event in events or ():
        on_loop(_publish_realtime_event, event)


def _ensure_owner_setting(session: Session, user_id: int) -> ClinicOwnerSetting:
    row = session.exec(
        select(ClinicOwnerSetting).where(ClinicOwnerSetting.user_id == user_id)
    ).first()
    if not row:
        row = ClinicOwnerSetting(user_id=user_id)
        session.add(row)
        session.commit()
    return row


def _public_user(session: Session, user_id: int) -> Optional[User]:
    user = session.get(User, user_id)
    if not user or not user.is_active or not user.email_verified_at:
        return None
    return user


def _membership(session: Session, clinic_id: int, user_id: int) -> Optional[ClinicMembership]:
    return session.exec(
        select(ClinicMembership).where(
            ClinicMembership.clinic_id == clinic_id,
            ClinicMembership.user_id == user_id,
        )
    ).first()


def _clinic_for_publish(session: Session, clinic_id: int, user_id: int) -> ClinicProfile:
    clinic = session.get(ClinicProfile, clinic_id)
    if not clinic or not clinic.is_active:
        raise _not_found("Klinik bulunamadı.")
    membership = _membership(session, clinic_id, user_id)
    if not membership or not membership.can_publish_listings:
        raise _forbidden("Bu klinik adına ilan yayınlama yetkiniz yok.")
    return clinic


def _listing_publisher(session: Session, listing: ClinicJobListing, user_id: int) -> bool:
    if listing.created_by_user_id == user_id:
        return True
    membership = _membership(session, listing.clinic_id, user_id)
    return bool(membership and membership.can_publish_listings)


def _user_card(user: User) -> dict:
    return {
        "user_id": user.id,
        "display_name": user.display_name,
        "professional_title": None,
        "photo_url": f"/api/mobile/v1/account/photo/{user.id}" if user.profile_photo_path else None,
    }


# === Klinik sahibi tercihi ve klinik profilleri ===

class OwnerSettingPayload(BaseModel):
    is_owner: bool


@router.post("/owner-setting")
def set_owner_setting(payload: OwnerSettingPayload, user: User = Depends(_mobile_user)):
    with Session(engine, expire_on_commit=False) as session:
        row = _ensure_owner_setting(session, user.id)
        row.is_owner = payload.is_owner
        row.updated_at = now()
        session.add(row)
        session.commit()
        return {"ok": True, "is_owner": row.is_owner}


@router.get("/me")
def network_me(user: User = Depends(_mobile_user)):
    with Session(engine, expire_on_commit=False) as session:
        setting = session.exec(
            select(ClinicOwnerSetting).where(ClinicOwnerSetting.user_id == user.id)
        ).first()
        clinics = session.exec(
            select(ClinicProfile)
            .join(ClinicMembership, ClinicMembership.clinic_id == ClinicProfile.id)
            .where(
                ClinicMembership.user_id == user.id,
                ClinicProfile.is_active == True,  # noqa: E712
            )
            .order_by(ClinicProfile.id.desc())
        ).all()
        memberships = {
            membership.clinic_id: membership
            for membership in session.exec(
                select(ClinicMembership).where(ClinicMembership.user_id == user.id)
            ).all()
        }
        profile = session.exec(
            select(ClinicPartnershipProfile).where(ClinicPartnershipProfile.user_id == user.id)
        ).first()
        return {
            "clinic_owner": bool(setting and setting.is_owner) or bool(clinics),
            "clinics": [
                {
                    "id": clinic.id,
                    "name": clinic.name,
                    "city": clinic.city,
                    "district": clinic.district,
                    "address": clinic.address,
                    "phone": clinic.phone,
                    "website": clinic.website,
                    "clinic_type": clinic.clinic_type,
                    "verification_status": clinic.verification_status,
                    "membership_role": memberships.get(clinic.id).role if memberships.get(clinic.id) else None,
                    "can_publish_listings": bool(memberships.get(clinic.id) and memberships.get(clinic.id).can_publish_listings),
                }
                for clinic in clinics
            ],
            "partnership_profile_public": bool(profile and profile.is_public),
        }


class ClinicPayload(BaseModel):
    name: str = RequestField(max_length=160)
    city: str = RequestField(max_length=60)
    district: str = RequestField(max_length=60)
    address: str = RequestField(max_length=300)
    phone: Optional[str] = RequestField(default=None, max_length=32)
    website: Optional[str] = RequestField(default=None, max_length=200)
    clinic_type: Optional[str] = RequestField(default=None, max_length=60)


def _clinic_fields(clinic: ClinicProfile, payload: ClinicPayload) -> None:
    clinic.name = _clean_text(payload.name, max_length=160, field="Klinik adı")
    clinic.city = _clean_text(payload.city, max_length=60, field="Klinik ili")
    clinic.district = _clean_text(payload.district, max_length=60, field="Klinik ilçesi")
    clinic.address = _clean_text(payload.address, max_length=300, field="Klinik adresi")
    clinic.phone = _clean_optional(payload.phone, max_length=32, field="Klinik telefonu")
    clinic.website = _clean_optional(payload.website, max_length=200, field="Klinik web sitesi")
    clinic.clinic_type = _clean_optional(payload.clinic_type, max_length=60, field="Klinik türü")
    clinic.updated_at = now()


@router.post("/clinics")
def create_clinic(payload: ClinicPayload, user: User = Depends(_mobile_user)):
    with Session(engine, expire_on_commit=False) as session:
        clinic = ClinicProfile(owner_user_id=user.id)
        _clinic_fields(clinic, payload)
        session.add(clinic)
        session.flush()
        setting = _ensure_owner_setting(session, user.id)
        if not setting.is_owner:
            setting.is_owner = True
            setting.updated_at = now()
            session.add(setting)
        session.add(ClinicMembership(
            clinic_id=clinic.id, user_id=user.id, role="OWNER", can_publish_listings=True,
        ))
        session.commit()
        return {"ok": True, "clinic_id": clinic.id}


@router.put("/clinics/{clinic_id}")
def update_clinic(clinic_id: int, payload: ClinicPayload, user: User = Depends(_mobile_user)):
    with Session(engine, expire_on_commit=False) as session:
        clinic = session.get(ClinicProfile, clinic_id)
        if not clinic or not clinic.is_active:
            raise _not_found("Klinik bulunamadı.")
        membership = _membership(session, clinic_id, user.id)
        if not membership or membership.role not in ("OWNER", "MANAGER"):
            raise _forbidden("Klinik bilgilerini düzenleme yetkiniz yok.")
        _clinic_fields(clinic, payload)
        session.add(clinic)
        session.commit()
        return {"ok": True}


@router.delete("/clinics/{clinic_id}")
def remove_clinic(clinic_id: int, user: User = Depends(_mobile_user)):
    with Session(engine, expire_on_commit=False) as session:
        clinic = session.get(ClinicProfile, clinic_id)
        if not clinic or not clinic.is_active:
            raise _not_found("Klinik bulunamadı.")
        if clinic.owner_user_id != user.id:
            raise _forbidden("Kliniği yalnızca klinik sahibi kaldırabilir.")
        clinic.is_active = False
        clinic.updated_at = now()
        session.add(clinic)
        listings = session.exec(
            select(ClinicJobListing).where(
                ClinicJobListing.clinic_id == clinic_id,
                ClinicJobListing.status == "PUBLISHED",
            )
        ).all()
        for listing in listings:
            listing.status = "CLOSED"
            session.add(listing)
        setting = _ensure_owner_setting(session, user.id)
        remaining = session.exec(
            select(func.count()).select_from(ClinicProfile).where(
                ClinicProfile.owner_user_id == user.id,
                ClinicProfile.is_active == True,  # noqa: E712
            )
        ).one()
        if int(remaining) == 0:
            setting.is_owner = False
            setting.updated_at = now()
            session.add(setting)
        session.commit()
        return {"ok": True}


class MemberPayload(BaseModel):
    username: str = RequestField(max_length=80)
    can_publish_listings: bool = False


@router.post("/clinics/{clinic_id}/members")
def add_clinic_member(clinic_id: int, payload: MemberPayload, user: User = Depends(_mobile_user)):
    with Session(engine, expire_on_commit=False) as session:
        clinic = session.get(ClinicProfile, clinic_id)
        if not clinic or not clinic.is_active:
            raise _not_found("Klinik bulunamadı.")
        membership = _membership(session, clinic_id, user.id)
        if not membership or membership.role != "OWNER":
            raise _forbidden("Üye ekleme yetkisi yalnızca klinik sahibindedir.")
        target = session.exec(
            select(User).where(User.username == payload.username.strip().lower())
        ).first()
        if not target or not target.is_active or not target.email_verified_at:
            raise _bad_request("Bu kullanıcı adıyla doğrulanmış bir hesap bulunamadı.")
        if _users_blocked(session, user.id, target.id):
            raise _forbidden("Bu kullanıcıyla klinik ilişkisi kurulamıyor.")
        existing = _membership(session, clinic_id, target.id)
        if existing:
            raise HTTPException(status_code=409, detail="Kullanıcı bu kliniğe zaten üye.")
        session.add(ClinicMembership(
            clinic_id=clinic_id, user_id=target.id, role="STAFF",
            can_publish_listings=bool(payload.can_publish_listings),
        ))
        session.commit()
        events = _notice_and_events(
            session, target.id,
            message=f"{clinic.name} kliniğinin üyesi olarak eklendiniz.",
            notice_type="CLINIC_NETWORK", related_type="clinic", related_id=clinic.id,
            event_type="CLINIC_MEMBERSHIP_ADDED",
        )
        session.commit()
        _publish(events)
        return {"ok": True, "user_id": target.id}


@router.delete("/clinics/{clinic_id}/members/{user_id}")
def remove_clinic_member(clinic_id: int, user_id: int, user: User = Depends(_mobile_user)):
    with Session(engine, expire_on_commit=False) as session:
        clinic = session.get(ClinicProfile, clinic_id)
        if not clinic:
            raise _not_found("Klinik bulunamadı.")
        membership = _membership(session, clinic_id, user.id)
        if not membership or membership.role != "OWNER":
            raise _forbidden("Üye çıkarma yetkisi yalnızca klinik sahibindedir.")
        if user_id == user.id:
            raise _bad_request("Klinik sahibi üyelikten kendisini çıkaramaz.")
        target = _membership(session, clinic_id, user_id)
        if not target:
            raise _not_found("Üyelik bulunamadı.")
        session.delete(target)
        session.commit()
        return {"ok": True}


# === İş ilanları ===

def _listing_public(session: Session, listing: ClinicJobListing) -> dict:
    clinic = session.get(ClinicProfile, listing.clinic_id)
    publisher = session.get(User, listing.created_by_user_id)
    return {
        "id": listing.id,
        "title": listing.title,
        "clinic_id": listing.clinic_id,
        "clinic_name": clinic.name if clinic else "",
        "clinic_verified": bool(clinic and clinic.verification_status == "VERIFIED"),
        "city": listing.city,
        "district": listing.district,
        "hekim_type": listing.hekim_type,
        "specialty": listing.specialty,
        "work_type": listing.work_type,
        "application_count": listing.application_count,
        "status": listing.status,
        "published_at": listing.published_at.isoformat() if listing.published_at else None,
        "publisher_name": publisher.display_name if publisher else "",
    }


def _listing_detail(session: Session, listing: ClinicJobListing) -> dict:
    clinic = session.get(ClinicProfile, listing.clinic_id)
    payload = _listing_public(session, listing)
    payload.update({
        "address": listing.address,
        "experience_required": listing.experience_required,
        "work_days": listing.work_days,
        "work_hours": listing.work_hours,
        "salary_range": listing.salary_range,
        "description": listing.description,
        "benefits": listing.benefits,
        "contact_method": listing.contact_method,
        "expires_at": listing.expires_at.isoformat() if listing.expires_at else None,
    })
    return payload


def _validate_listing_payload(payload: "ListingPayload") -> dict:
    hekim_type = payload.hekim_type if payload.hekim_type in HEKIM_TYPES else None
    if not hekim_type:
        raise _bad_request("Aranan hekim türü geçersiz.")
    if payload.work_type not in WORK_TYPES:
        raise _bad_request("Çalışma şekli geçersiz.")
    specialty = None
    if payload.specialty:
        specialty = _clean_text(payload.specialty, max_length=80, field="Uzmanlık branşı")
    return {
        "title": _clean_text(payload.title, max_length=140, field="İlan başlığı"),
        "city": _clean_text(payload.city, max_length=60, field="Klinik ili"),
        "district": _clean_text(payload.district, max_length=60, field="Klinik ilçesi"),
        "address": _clean_text(payload.address, max_length=300, field="Açık adres"),
        "hekim_type": hekim_type,
        "specialty": specialty if hekim_type == "SPECIALIST" else specialty,
        "work_type": payload.work_type,
        "experience_required": _clean_optional(payload.experience_required, max_length=120, field="Deneyim şartı"),
        "work_days": _clean_text(payload.work_days, max_length=160, field="Çalışma günleri"),
        "work_hours": _clean_text(payload.work_hours, max_length=160, field="Çalışma saatleri"),
        "salary_range": _clean_optional(payload.salary_range, max_length=120, field="Maaş/ücret aralığı"),
        "description": _clean_text(payload.description, max_length=4000, field="İş tanımı"),
        "benefits": _clean_optional(payload.benefits, max_length=1000, field="Sunulan imkanlar"),
        "contact_method": _clean_text(payload.contact_method, max_length=200, field="Başvuru iletişim yöntemi"),
    }


class ListingPayload(BaseModel):
    clinic_id: int = RequestField(gt=0)
    title: str = RequestField(max_length=140)
    city: str = RequestField(max_length=60)
    district: str = RequestField(max_length=60)
    address: str = RequestField(max_length=300)
    hekim_type: str = RequestField(default="GENERAL", max_length=20)
    specialty: Optional[str] = RequestField(default=None, max_length=80)
    work_type: str = RequestField(default="FULL_TIME", max_length=20)
    experience_required: Optional[str] = RequestField(default=None, max_length=120)
    work_days: str = RequestField(max_length=160)
    work_hours: str = RequestField(max_length=160)
    salary_range: Optional[str] = RequestField(default=None, max_length=120)
    description: str = RequestField(max_length=4000)
    benefits: Optional[str] = RequestField(default=None, max_length=1000)
    contact_method: str = RequestField(max_length=200)
    publish: bool = True
    expires_in_days: Optional[int] = RequestField(default=30, ge=1, le=180)
    idempotency_key: str = RequestField(default="", max_length=96)


@router.get("/job-listings")
def list_job_listings(
    user: User = Depends(_mobile_user),
    before: Optional[int] = Query(default=None, ge=1),
    limit: int = Query(default=PAGE_LIMIT_DEFAULT, ge=1, le=PAGE_LIMIT_MAX),
    city: str = "",
    district: str = "",
    hekim_type: str = "",
    specialty: str = "",
    work_type: str = "",
    q: str = Query(default="", max_length=100),
):
    with Session(engine, expire_on_commit=False) as session:
        _expire_listings(session)
        stmt = (
            select(ClinicJobListing, ClinicProfile, User)
            .join(ClinicProfile, ClinicProfile.id == ClinicJobListing.clinic_id)
            .join(User, User.id == ClinicJobListing.created_by_user_id)
            .where(
                ClinicJobListing.status == "PUBLISHED",
                ClinicProfile.is_active == True,  # noqa: E712
                User.is_active == True,  # noqa: E712
                User.email_verified_at != None,  # noqa: E711
            )
        )
        city = (city or "").strip()
        district = (district or "").strip()
        specialty = (specialty or "").strip()
        q = (q or "").strip()
        if city:
            stmt = stmt.where(ClinicJobListing.city == city)
        if district:
            stmt = stmt.where(ClinicJobListing.district == district)
        if hekim_type in HEKIM_TYPES:
            stmt = stmt.where(ClinicJobListing.hekim_type == hekim_type)
        if specialty:
            stmt = stmt.where(ClinicJobListing.specialty == specialty)
        if work_type in WORK_TYPES:
            stmt = stmt.where(ClinicJobListing.work_type == work_type)
        if q:
            stmt = stmt.where(ClinicJobListing.title.ilike(f"%{q[:100]}%"))
        if before:
            stmt = stmt.where(ClinicJobListing.id < before)
        stmt = stmt.order_by(ClinicJobListing.id.desc()).limit(limit + 1)
        rows = session.exec(stmt).all()
        items = [_listing_public(session, row[0]) for row in rows[:limit]]
        next_before = rows[limit - 1][0].id if len(rows) > limit and items else None
        return {"items": items, "next_before": next_before}


@router.get("/job-listings/mine")
def my_job_listings(
    user: User = Depends(_mobile_user),
    before: Optional[int] = Query(default=None, ge=1),
    limit: int = Query(default=PAGE_LIMIT_DEFAULT, ge=1, le=PAGE_LIMIT_MAX),
):
    with Session(engine, expire_on_commit=False) as session:
        _expire_listings(session)
        publishable = [
            membership.clinic_id
            for membership in session.exec(
                select(ClinicMembership).where(
                    ClinicMembership.user_id == user.id,
                    ClinicMembership.can_publish_listings == True,  # noqa: E712
                )
            ).all()
        ]
        if not publishable:
            return {"items": [], "next_before": None}
        stmt = select(ClinicJobListing).where(ClinicJobListing.clinic_id.in_(publishable))
        if before:
            stmt = stmt.where(ClinicJobListing.id < before)
        stmt = stmt.order_by(ClinicJobListing.id.desc()).limit(limit + 1)
        rows = session.exec(stmt).all()
        items = [_listing_public(session, listing) for listing in rows[:limit]]
        next_before = rows[limit - 1].id if len(rows) > limit and items else None
        return {"items": items, "next_before": next_before}


@router.post("/job-listings")
def create_job_listing(payload: ListingPayload, user: User = Depends(_mobile_user)):
    with Session(engine, expire_on_commit=False) as session:
        clinic = _clinic_for_publish(session, payload.clinic_id, user.id)
        fields = _validate_listing_payload(payload)
        key = _valid_idempotency_key(payload.idempotency_key)
        existing = session.exec(
            select(ClinicJobListing).where(
                ClinicJobListing.created_by_user_id == user.id,
                ClinicJobListing.idempotency_key == key,
            )
        ).first()
        if existing:
            return {"ok": True, "listing_id": existing.id, "replayed": True}
        listing = ClinicJobListing(
            clinic_id=clinic.id,
            created_by_user_id=user.id,
            idempotency_key=key,
            status="PUBLISHED" if payload.publish else "DRAFT",
            published_at=now() if payload.publish else None,
            expires_at=(now() + timedelta(days=payload.expires_in_days or 30)) if payload.publish else None,
            **fields,
        )
        session.add(listing)
        try:
            session.commit()
        except IntegrityError:
            session.rollback()
            replay = session.exec(
                select(ClinicJobListing).where(
                    ClinicJobListing.created_by_user_id == user.id,
                    ClinicJobListing.idempotency_key == key,
                )
            ).first()
            if not replay:
                raise
            return {"ok": True, "listing_id": replay.id, "replayed": True}
        return {"ok": True, "listing_id": listing.id, "replayed": False}


@router.get("/job-listings/{listing_id}")
def job_listing_detail(listing_id: int, user: User = Depends(_mobile_user)):
    with Session(engine, expire_on_commit=False) as session:
        _expire_listings(session)
        listing = session.get(ClinicJobListing, listing_id)
        if not listing:
            raise _not_found("İlan bulunamadı.")
        if listing.status != "PUBLISHED" and not _listing_publisher(session, listing, user.id):
            raise _not_found("İlan bulunamadı.")
        return _listing_detail(session, listing)


class ListingUpdatePayload(ListingPayload):
    publish: bool = True


@router.put("/job-listings/{listing_id}")
def update_job_listing(listing_id: int, payload: ListingUpdatePayload, user: User = Depends(_mobile_user)):
    with Session(engine, expire_on_commit=False) as session:
        listing = session.get(ClinicJobListing, listing_id)
        if not listing:
            raise _not_found("İlan bulunamadı.")
        if not _listing_publisher(session, listing, user.id):
            raise _forbidden("Bu ilanı düzenleme yetkiniz yok.")
        if listing.status in ("CLOSED", "EXPIRED"):
            raise HTTPException(status_code=409, detail="Kapanmış ilan düzenlenemez.")
        fields = _validate_listing_payload(payload)
        if payload.clinic_id != listing.clinic_id:
            _clinic_for_publish(session, payload.clinic_id, user.id)
            listing.clinic_id = payload.clinic_id
        for key, value in fields.items():
            setattr(listing, key, value)
        listing.updated_at = now()
        session.add(listing)
        session.commit()
        return {"ok": True}


class ListingStatusPayload(BaseModel):
    status: str = RequestField(max_length=20)


@router.post("/job-listings/{listing_id}/status")
def change_listing_status(listing_id: int, payload: ListingStatusPayload, user: User = Depends(_mobile_user)):
    allowed = ("PUBLISHED", "PAUSED", "FILLED", "CLOSED")
    if payload.status not in allowed:
        raise _bad_request("İlan durumu geçersiz.")
    with Session(engine, expire_on_commit=False) as session:
        listing = session.get(ClinicJobListing, listing_id)
        if not listing:
            raise _not_found("İlan bulunamadı.")
        if not _listing_publisher(session, listing, user.id):
            raise _forbidden("Bu ilanın durumunu değiştirme yetkiniz yok.")
        listing.status = payload.status
        if payload.status == "PUBLISHED" and not listing.published_at:
            listing.published_at = now()
            if not listing.expires_at:
                listing.expires_at = now() + timedelta(days=30)
        listing.updated_at = now()
        session.add(listing)
        session.commit()
        return {"ok": True, "status": listing.status}


class ApplicationPayload(BaseModel):
    idempotency_key: str = RequestField(default="", max_length=96)


@router.delete("/job-listings/{listing_id}")
def delete_job_listing(listing_id: int, user: User = Depends(_mobile_user)):
    """İlan sahibi ilanını tamamen siler: ilişkili başvurular da silinir."""
    with Session(engine, expire_on_commit=False) as session:
        listing = session.get(ClinicJobListing, listing_id)
        if not listing or listing.created_by_user_id != user.id:
            raise HTTPException(status_code=404, detail="İlan bulunamadı.")
        for app in session.exec(select(ClinicJobApplication).where(ClinicJobApplication.listing_id == listing_id)).all():
            session.delete(app)
        session.delete(listing)
        session.commit()
        return {"ok": True}


@router.post("/job-listings/{listing_id}/applications")
def apply_to_listing(listing_id: int, payload: ApplicationPayload, user: User = Depends(_mobile_user)):
    _rate_limit("clinic-apply", str(user.id), limit=APPLICATIONS_PER_DAY, window=86400,
                message="Bugün için başvuru sınırına ulaştınız. Yarın tekrar deneyin.")
    with Session(engine, expire_on_commit=False) as session:
        _expire_listings(session)
        listing = session.get(ClinicJobListing, listing_id)
        if not listing or listing.status != "PUBLISHED":
            raise _not_found("İlan bulunamadı veya yayında değil.")
        if listing.created_by_user_id == user.id:
            raise _bad_request("Kendi ilanınıza başvuramazsınız.")
        existing = session.exec(
            select(ClinicJobApplication).where(
                ClinicJobApplication.listing_id == listing_id,
                ClinicJobApplication.applicant_user_id == user.id,
            )
        ).first()
        if existing:
            return {"ok": True, "application_id": existing.id, "replayed": True}
        key = _valid_idempotency_key(payload.idempotency_key)
        application = ClinicJobApplication(
            listing_id=listing_id,
            applicant_user_id=user.id,
            clinic_owner_user_id=listing.created_by_user_id,
        )
        session.add(application)
        session.flush()
        listing.application_count = (listing.application_count or 0) + 1
        session.add(listing)
        events = _notice_and_events(
            session, listing.created_by_user_id,
            message=f"'{listing.title}' ilanınıza yeni bir başvuru geldi.",
            notice_type="CLINIC_NETWORK", related_type="listing", related_id=listing.id,
            event_type="CLINIC_LISTING_APPLICATION",
            event_payload={"listing_id": listing.id, "application_id": application.id},
        )
        session.commit()
        _publish(events)
        return {"ok": True, "application_id": application.id, "replayed": False}


@router.get("/job-listings/{listing_id}/applications")
def listing_applications(
    listing_id: int,
    user: User = Depends(_mobile_user),
    before: Optional[int] = Query(default=None, ge=1),
    limit: int = Query(default=PAGE_LIMIT_DEFAULT, ge=1, le=PAGE_LIMIT_MAX),
):
    with Session(engine, expire_on_commit=False) as session:
        listing = session.get(ClinicJobListing, listing_id)
        if not listing:
            raise _not_found("İlan bulunamadı.")
        if not _listing_publisher(session, listing, user.id):
            raise _forbidden("Başvuruları yalnızca ilanın yetkili yayıncısı görebilir.")
        stmt = select(ClinicJobApplication, User).join(
            User, User.id == ClinicJobApplication.applicant_user_id
        ).where(ClinicJobApplication.listing_id == listing_id)
        if before:
            stmt = stmt.where(ClinicJobApplication.id < before)
        stmt = stmt.order_by(ClinicJobApplication.id.desc()).limit(limit + 1)
        rows = session.exec(stmt).all()
        items = [
            {
                "id": application.id,
                "status": application.status,
                "created_at": application.created_at.isoformat(),
                "applicant": _user_card(applicant),
            }
            for application, applicant in rows[:limit]
        ]
        next_before = rows[limit - 1][0].id if len(rows) > limit and items else None
        return {"items": items, "next_before": next_before}


@router.get("/applications/incoming")
def incoming_applications(
    user: User = Depends(_mobile_user),
    before: Optional[int] = Query(default=None, ge=1),
    limit: int = Query(default=PAGE_LIMIT_DEFAULT, ge=1, le=PAGE_LIMIT_MAX),
):
    """İlan yayıncısının tüm ilanlarına gelen başvurular — KlinikArkadaşım mesaj listesinde
    profil kartı olarak gösterilir; sahibi profili açar, isterse kabul/reddeder ve konuşur."""
    with Session(engine, expire_on_commit=False) as session:
        _expire_listings(session)
        stmt = select(ClinicJobApplication, ClinicJobListing, User).join(
            ClinicJobListing, ClinicJobListing.id == ClinicJobApplication.listing_id
        ).join(
            User, User.id == ClinicJobApplication.applicant_user_id
        ).where(ClinicJobApplication.clinic_owner_user_id == user.id)
        if before:
            stmt = stmt.where(ClinicJobApplication.id < before)
        stmt = stmt.order_by(ClinicJobApplication.id.desc()).limit(limit + 1)
        rows = session.exec(stmt).all()
        items = [
            {
                "id": application.id,
                "status": application.status,
                "created_at": application.created_at.isoformat(),
                "applicant": _user_card(applicant),
                "listing": {"id": listing.id, "title": listing.title, "city": listing.city},
            }
            for application, listing, applicant in rows[:limit]
        ]
        next_before = rows[limit - 1].id if len(rows) > limit and items else None
        return {"items": items, "next_before": next_before}


@router.get("/applications/mine")
def my_applications(
    user: User = Depends(_mobile_user),
    before: Optional[int] = Query(default=None, ge=1),
    limit: int = Query(default=PAGE_LIMIT_DEFAULT, ge=1, le=PAGE_LIMIT_MAX),
):
    with Session(engine, expire_on_commit=False) as session:
        stmt = select(ClinicJobApplication, ClinicJobListing).join(
            ClinicJobListing, ClinicJobListing.id == ClinicJobApplication.listing_id
        ).where(ClinicJobApplication.applicant_user_id == user.id)
        if before:
            stmt = stmt.where(ClinicJobApplication.id < before)
        stmt = stmt.order_by(ClinicJobApplication.id.desc()).limit(limit + 1)
        rows = session.exec(stmt).all()
        items = [
            {
                "id": application.id,
                "status": application.status,
                "created_at": application.created_at.isoformat(),
                "listing": _listing_public(session, listing),
            }
            for application, listing in rows[:limit]
        ]
        next_before = rows[limit - 1][0].id if len(rows) > limit and items else None
        return {"items": items, "next_before": next_before}


class ApplicationReviewPayload(BaseModel):
    status: str = RequestField(max_length=20)


@router.post("/applications/{application_id}/review")
def review_application(application_id: int, payload: ApplicationReviewPayload, user: User = Depends(_mobile_user)):
    if payload.status not in ("REVIEWED", "ACCEPTED", "REJECTED"):
        raise _bad_request("Başvuru değerlendirmesi geçersiz.")
    with Session(engine, expire_on_commit=False) as session:
        application = session.get(ClinicJobApplication, application_id)
        if not application:
            raise _not_found("Başvuru bulunamadı.")
        listing = session.get(ClinicJobListing, application.listing_id)
        if not listing or not _listing_publisher(session, listing, user.id):
            raise _forbidden("Bu başvuruyu değerlendirme yetkiniz yok.")
        if application.status in ("ACCEPTED", "REJECTED"):
            raise HTTPException(status_code=409, detail="Bu başvuru zaten sonuçlandırıldı.")
        application.status = payload.status
        application.decided_at = now()
        session.add(application)
        status_text = {"REVIEWED": "incelendi", "ACCEPTED": "kabul edildi", "REJECTED": "reddedildi"}[payload.status]
        events = _notice_and_events(
            session, application.applicant_user_id,
            message=f"'{listing.title}' ilanındaki başvurunuz {status_text}.",
            notice_type="CLINIC_NETWORK", related_type="listing", related_id=listing.id,
            event_type="CLINIC_APPLICATION_REVIEWED",
            event_payload={"listing_id": listing.id, "application_id": application.id, "status": payload.status},
        )
        session.commit()
        _publish(events)
        return {"ok": True, "status": application.status}


# === Ortaklık profilleri ===

SEEKING_LABELS = {
    "OPEN_NEW_CLINIC": "Birlikte klinik açmak istiyorum",
    "SEEK_PARTNER_OWN_CLINIC": "Mevcut kliniğime ortak arıyorum",
    "JOIN_EXISTING_CLINIC": "Mevcut bir kliniğe ortak olmak istiyorum",
    "SAME_BRANCH_COLLEAGUE": "Branşımda birlikte çalışabileceğim hekim arıyorum",
    "HAS_PLAN_SEEKING_MATE": "Klinik açma planım var, meslektaş arıyorum",
}
NEW_CLINIC_KINDS = ("OPEN_NEW_CLINIC", "HAS_PLAN_SEEKING_MATE")
EXISTING_CLINIC_KINDS = ("SEEK_PARTNER_OWN_CLINIC", "JOIN_EXISTING_CLINIC")

PARTNERSHIP_LABELS = {
    "EQUAL_SHARE": "Eşit ortaklık",
    "MAJORITY_PARTNER": "Çoğunluk ortağı",
    "MINORITY_PARTNER": "Azınlık ortağı",
    "SILENT_PARTNER": "Sessiz ortak",
    "WORK_SHARE": "İş paylaşımı",
    "OTHER": "Diğer",
}


def _partnership_public(session: Session, profile: ClinicPartnershipProfile) -> dict:
    user = session.get(User, profile.user_id)
    if not user:
        return {}
    setting = session.exec(
        select(ClinicOwnerSetting).where(ClinicOwnerSetting.user_id == profile.user_id)
    ).first()
    return {
        "user_id": profile.user_id,
        "display_name": user.display_name,
        "photo_url": f"/api/mobile/v1/account/photo/{user.id}" if user.profile_photo_path else None,
        "professional_title": profile.professional_title,
        "hekim_type": profile.hekim_type,
        "specialty": profile.specialty,
        "city": profile.city,
        "district": profile.district,
        "experience_years": profile.experience_years,
        "is_clinic_owner": bool(setting and setting.is_owner),
        "is_public": bool(profile.is_public),
        "seeking_kind": profile.seeking_kind,
        "seeking_label": SEEKING_LABELS.get(profile.seeking_kind, profile.seeking_kind),
        "intro": profile.intro,
        "partnership_model": profile.partnership_model,
        "partnership_model_label": PARTNERSHIP_LABELS.get(profile.partnership_model or "", profile.partnership_model),
        "updated_at": profile.updated_at.isoformat() if profile.updated_at else None,
    }


class PartnershipPayload(BaseModel):
    is_public: bool = True
    seeking_kind: str = RequestField(default="OPEN_NEW_CLINIC", max_length=40)
    city: Optional[str] = RequestField(default=None, max_length=60)
    district: Optional[str] = RequestField(default=None, max_length=60)
    professional_title: Optional[str] = RequestField(default=None, max_length=80)
    hekim_type: str = RequestField(default="GENERAL", max_length=20)
    specialty: Optional[str] = RequestField(default=None, max_length=80)
    experience_years: Optional[int] = RequestField(default=None, ge=0, le=60)
    intro: str = RequestField(default="", max_length=1000)
    partnership_expectation: str = RequestField(default="", max_length=1000)
    planned_opening: Optional[str] = RequestField(default=None, max_length=80)
    partnership_model: Optional[str] = RequestField(default=None, max_length=40)
    interested_cities: Optional[str] = RequestField(default=None, max_length=300)


@router.get("/partnership/profile")
def my_partnership_profile(user: User = Depends(_mobile_user)):
    with Session(engine, expire_on_commit=False) as session:
        profile = session.exec(
            select(ClinicPartnershipProfile).where(ClinicPartnershipProfile.user_id == user.id)
        ).first()
        if not profile:
            return {"profile": None, "options": {
                "seeking_kinds": [{"value": kind, "label": label} for kind, label in SEEKING_LABELS.items()],
                "partnership_models": [{"value": model, "label": label} for model, label in PARTNERSHIP_LABELS.items()],
                "specialties": list(_verified_specialties()),
            }}
        return {"profile": _partnership_public(session, profile), "options": {
            "seeking_kinds": [{"value": kind, "label": label} for kind, label in SEEKING_LABELS.items()],
            "partnership_models": [{"value": model, "label": label} for model, label in PARTNERSHIP_LABELS.items()],
            "specialties": list(_verified_specialties()),
        }}


@router.put("/partnership/profile")
def upsert_partnership_profile(payload: PartnershipPayload, user: User = Depends(_mobile_user)):
    if payload.seeking_kind not in SEEKING_KINDS:
        raise _bad_request("Ortaklık arama durumu geçersiz.")
    if payload.hekim_type not in HEKIM_TYPES:
        raise _bad_request("Hekim türü geçersiz.")
    if payload.partnership_model and payload.partnership_model not in PARTNERSHIP_MODELS:
        raise _bad_request("Ortaklık modeli geçersiz.")
    with Session(engine, expire_on_commit=False) as session:
        profile = session.exec(
            select(ClinicPartnershipProfile).where(ClinicPartnershipProfile.user_id == user.id)
        ).first()
        if not profile:
            profile = ClinicPartnershipProfile(user_id=user.id)
            session.add(profile)
        profile.is_public = bool(payload.is_public)
        profile.seeking_kind = payload.seeking_kind
        profile.city = _clean_optional(payload.city, max_length=60, field="Şehir")
        profile.district = _clean_optional(payload.district, max_length=60, field="İlçe")
        profile.professional_title = _clean_optional(payload.professional_title, max_length=80, field="Mesleki unvan")
        profile.hekim_type = payload.hekim_type
        profile.specialty = _clean_optional(payload.specialty, max_length=80, field="Uzmanlık alanı")
        profile.experience_years = payload.experience_years
        profile.intro = _clean_text(payload.intro, max_length=1000, field="Kısa tanıtım", required=False)
        profile.partnership_expectation = _clean_text(
            payload.partnership_expectation, max_length=1000, field="Ortaklık beklentisi", required=False)
        profile.planned_opening = _clean_optional(payload.planned_opening, max_length=80, field="Planlanan açılış")
        profile.partnership_model = payload.partnership_model
        profile.interested_cities = _clean_optional(payload.interested_cities, max_length=300, field="İlgilendiği şehirler")
        profile.updated_at = now()
        session.add(profile)
        session.commit()
        return {"ok": True, "user_id": user.id}


def _verified_specialties():
    from app.main import EXPERT_SPECIALTIES
    return EXPERT_SPECIALTIES


@router.get("/partnerships")
def discover_partnerships(
    user: User = Depends(_mobile_user),
    before: Optional[int] = Query(default=None, ge=1),
    limit: int = Query(default=PAGE_LIMIT_DEFAULT, ge=1, le=PAGE_LIMIT_MAX),
    city: str = "",
    district: str = "",
    hekim_type: str = "",
    specialty: str = "",
    seeking_kind: str = "",
    intent: str = "",
    partnership_model: str = "",
    clinic_owner: Optional[bool] = Query(default=None),
    q: str = Query(default="", max_length=100),
):
    """Server-side filtered discovery; clients never download the full register."""
    with Session(engine, expire_on_commit=False) as session:
        stmt = (
            select(ClinicPartnershipProfile, User)
            .join(User, User.id == ClinicPartnershipProfile.user_id)
            .where(
                ClinicPartnershipProfile.is_public == True,  # noqa: E712
                User.is_active == True,  # noqa: E712
                User.email_verified_at != None,  # noqa: E711
                ClinicPartnershipProfile.user_id != user.id,
            )
        )
        city = (city or "").strip()
        district = (district or "").strip()
        specialty = (specialty or "").strip()
        q = (q or "").strip()
        if city:
            stmt = stmt.where(ClinicPartnershipProfile.city == city)
        if district:
            stmt = stmt.where(ClinicPartnershipProfile.district == district)
        if hekim_type in HEKIM_TYPES:
            stmt = stmt.where(ClinicPartnershipProfile.hekim_type == hekim_type)
        if specialty:
            stmt = stmt.where(ClinicPartnershipProfile.specialty == specialty)
        if seeking_kind in SEEKING_KINDS:
            stmt = stmt.where(ClinicPartnershipProfile.seeking_kind == seeking_kind)
        elif intent == "NEW_CLINIC":
            stmt = stmt.where(ClinicPartnershipProfile.seeking_kind.in_(NEW_CLINIC_KINDS))
        elif intent == "EXISTING_CLINIC":
            stmt = stmt.where(ClinicPartnershipProfile.seeking_kind.in_(EXISTING_CLINIC_KINDS))
        if partnership_model in PARTNERSHIP_MODELS:
            stmt = stmt.where(ClinicPartnershipProfile.partnership_model == partnership_model)
        if clinic_owner is not None:
            stmt = stmt.join(
                ClinicOwnerSetting, ClinicOwnerSetting.user_id == ClinicPartnershipProfile.user_id
            ).where(ClinicOwnerSetting.is_owner == clinic_owner)
        if q:
            stmt = stmt.where(User.display_name.ilike(f"%{q[:100]}%"))
        if before:
            stmt = stmt.where(ClinicPartnershipProfile.id < before)
        stmt = stmt.order_by(ClinicPartnershipProfile.id.desc()).limit(limit + 1)
        rows = session.exec(stmt).all()
        items = [_partnership_public(session, profile) for profile, _ in rows[:limit]]
        next_before = rows[limit - 1][0].id if len(rows) > limit and items else None
        return {"items": items, "next_before": next_before}


@router.get("/partnerships/{user_id}")
def partnership_public_profile(user_id: int, user: User = Depends(_mobile_user)):
    with Session(engine, expire_on_commit=False) as session:
        if user_id == user.id:
            raise _bad_request("Kendi profilinizi bu ekranda görüntüleyemezsiniz.")
        target = _public_user(session, user_id)
        if not target or _users_blocked(session, user.id, user_id):
            raise _not_found("Profil bulunamadı.")
        profile = session.exec(
            select(ClinicPartnershipProfile).where(ClinicPartnershipProfile.user_id == user_id)
        ).first()
        if not profile:
            # Ortaklık profili hiç kurmamış kullanıcılar — örn. ilan başvuranları —
            # 404 yerine temel kimlik kartıyla görüntülensin; ilan sahibi 'Profili
            # İncele' ile en az adını ve fotoğrafını görebilsin. Bilinçli gizlenmiş
            # (is_public=False) profiller aşağıdaki 404'le aynen gizli kalır.
            basic_card = _user_card(target)
            role_titles = {"DOCTOR": "Diş Hekimi", "CLINIC": "Klinik Hesabı", "ROLE_DENTIST": "Diş Hekimi"}
            return {
                "basic": True,
                "user_id": user_id,
                "display_name": target.display_name,
                "professional_title": getattr(target, "role", None) and role_titles.get(target.role),
                "photo_url": basic_card.get("photo_url"),
                "hekim_type": "GENERAL",
                "is_clinic_owner": False,
                "seeking_kind": "NONE",
                "seeking_label": "",
                "intro": "",
                "city": None,
            }
        if not profile.is_public:
            raise _not_found("Profil bulunamadı.")
        payload = _partnership_public(session, profile)
        payload.update({
            "partnership_expectation": profile.partnership_expectation,
            "planned_opening": profile.planned_opening,
            "interested_cities": profile.interested_cities,
        })
        return payload


# === Teklif sistemi ===

OFFER_TYPE_LABELS = {
    "OPEN_CLINIC_TOGETHER": "Birlikte klinik açmak istiyorum",
    "JOIN_MY_CLINIC_AS_PARTNER": "Mevcut kliniğime ortak olmak istiyorum",
    "JOIN_YOUR_CLINIC_AS_PARTNER": "Mevcut kliniğinize ortak olmak istiyorum",
    "WORK_SAME_BRANCH": "Aynı branşta çalışmak istiyorum",
    "WORK_AT_YOUR_CLINIC": "Kliniğinizde çalışmak istiyorum",
    "OTHER": "Diğer",
}


def _offer_public(session: Session, offer: ClinicPartnershipOffer, viewer_id: int) -> dict:
    sender = session.get(User, offer.sender_user_id)
    receiver = session.get(User, offer.receiver_user_id)
    listing = session.get(ClinicJobListing, offer.listing_id) if offer.listing_id else None
    return {
        "id": offer.id,
        "offer_type": offer.offer_type,
        "offer_type_label": OFFER_TYPE_LABELS.get(offer.offer_type, offer.offer_type),
        "title": offer.title,
        "description": offer.description,
        "city": offer.city,
        "meeting_at": offer.meeting_at.isoformat() if offer.meeting_at else None,
        "status": offer.status,
        "listing_id": offer.listing_id,
        "listing_title": listing.title if listing else None,
        "conversation_id": offer.conversation_id,
        "direction": "SENT" if offer.sender_user_id == viewer_id else "RECEIVED",
        "sender": _user_card(sender) if sender else None,
        "receiver": _user_card(receiver) if receiver else None,
        "created_at": offer.created_at.isoformat(),
        "decided_at": offer.decided_at.isoformat() if offer.decided_at else None,
    }


class OfferPayload(BaseModel):
    receiver_user_id: int = RequestField(gt=0)
    offer_type: str = RequestField(default="OTHER", max_length=40)
    title: str = RequestField(max_length=140)
    description: str = RequestField(max_length=3000)
    city: Optional[str] = RequestField(default=None, max_length=60)
    meeting_at: Optional[str] = RequestField(default=None, max_length=40)
    listing_id: Optional[int] = RequestField(default=None, gt=0)
    idempotency_key: str = RequestField(default="", max_length=96)


@router.post("/offers")
def create_offer(payload: OfferPayload, user: User = Depends(_mobile_user)):
    if payload.offer_type not in OFFER_TYPES:
        raise _bad_request("Teklif türü geçersiz.")
    _rate_limit("clinic-offer", str(user.id), limit=OFFERS_PER_DAY, window=86400,
                message="Günlük teklif sınırına ulaştınız. Yarın tekrar deneyin.")
    with Session(engine, expire_on_commit=False) as session:
        if payload.receiver_user_id == user.id:
            raise _bad_request("Kendinize teklif gönderemezsiniz.")
        receiver = _public_user(session, payload.receiver_user_id)
        if not receiver:
            raise _not_found("Alıcı hesap bulunamadı.")
        if _users_blocked(session, user.id, payload.receiver_user_id):
            raise _forbidden("Bu kullanıcıya teklif gönderilemez.")
        key = _valid_idempotency_key(payload.idempotency_key)
        replay = session.exec(
            select(ClinicPartnershipOffer).where(
                ClinicPartnershipOffer.sender_user_id == user.id,
                ClinicPartnershipOffer.receiver_user_id == payload.receiver_user_id,
                ClinicPartnershipOffer.idempotency_key == key,
            )
        ).first()
        if replay:
            return {"ok": True, "offer_id": replay.id, "replayed": True}
        pending = session.exec(
            select(ClinicPartnershipOffer).where(
                ClinicPartnershipOffer.sender_user_id == user.id,
                ClinicPartnershipOffer.receiver_user_id == payload.receiver_user_id,
                ClinicPartnershipOffer.status == "PENDING",
            )
        ).first()
        if pending:
            raise HTTPException(status_code=409, detail="Bu kullanıcıya bekleyen bir teklifiniz var.")
        rejected_recent = session.exec(
            select(ClinicPartnershipOffer).where(
                ClinicPartnershipOffer.sender_user_id == user.id,
                ClinicPartnershipOffer.receiver_user_id == payload.receiver_user_id,
                ClinicPartnershipOffer.status == "REJECTED",
                ClinicPartnershipOffer.decided_at != None,  # noqa: E711
                ClinicPartnershipOffer.decided_at > now() - timedelta(days=OFFER_REJECT_COOLDOWN_DAYS),
            ).order_by(ClinicPartnershipOffer.decided_at.desc())
        ).first()
        if rejected_recent:
            raise HTTPException(
                status_code=429,
                detail="Reddedilen teklifin ardından bu kullanıcıya bir süre yeni teklif gönderemezsiniz.",
            )
        meeting_at = None
        if payload.meeting_at:
            try:
                meeting_at = datetime.fromisoformat(payload.meeting_at.replace("Z", "+00:00")).replace(tzinfo=None)
            except ValueError:
                raise _bad_request("Görüşme zamanı geçersiz.")
        if payload.listing_id:
            listing = session.get(ClinicJobListing, payload.listing_id)
            if not listing or listing.status != "PUBLISHED":
                raise _bad_request("İlişkilendirilen ilan yayında değil.")
        offer = ClinicPartnershipOffer(
            sender_user_id=user.id,
            receiver_user_id=payload.receiver_user_id,
            offer_type=payload.offer_type,
            title=_clean_text(payload.title, max_length=140, field="Teklif başlığı"),
            description=_clean_text(payload.description, max_length=3000, field="Açıklama"),
            city=_clean_optional(payload.city, max_length=60, field="Şehir"),
            meeting_at=meeting_at,
            listing_id=payload.listing_id,
            idempotency_key=key,
        )
        session.add(offer)
        session.flush()
        events = _notice_and_events(
            session, payload.receiver_user_id,
            message="Size yeni bir ortaklık teklifi geldi.",
            notice_type="CLINIC_NETWORK", related_type="offer", related_id=offer.id,
            event_type="CLINIC_OFFER_CREATED",
            event_payload={"offer_id": offer.id},
            target_url="/clinic-network/offers",
        )
        session.commit()
        _publish(events)
        return {"ok": True, "offer_id": offer.id, "replayed": False}


@router.get("/offers/sent")
def offers_sent(
    user: User = Depends(_mobile_user),
    before: Optional[int] = Query(default=None, ge=1),
    limit: int = Query(default=PAGE_LIMIT_DEFAULT, ge=1, le=PAGE_LIMIT_MAX),
):
    with Session(engine, expire_on_commit=False) as session:
        _expire_offers(session)
        stmt = select(ClinicPartnershipOffer).where(ClinicPartnershipOffer.sender_user_id == user.id)
        if before:
            stmt = stmt.where(ClinicPartnershipOffer.id < before)
        stmt = stmt.order_by(ClinicPartnershipOffer.id.desc()).limit(limit + 1)
        rows = session.exec(stmt).all()
        items = [_offer_public(session, offer, user.id) for offer in rows[:limit]]
        next_before = rows[limit - 1].id if len(rows) > limit and items else None
        return {"items": items, "next_before": next_before}


@router.get("/offers/received")
def offers_received(
    user: User = Depends(_mobile_user),
    before: Optional[int] = Query(default=None, ge=1),
    limit: int = Query(default=PAGE_LIMIT_DEFAULT, ge=1, le=PAGE_LIMIT_MAX),
):
    with Session(engine, expire_on_commit=False) as session:
        _expire_offers(session)
        stmt = select(ClinicPartnershipOffer).where(ClinicPartnershipOffer.receiver_user_id == user.id)
        if before:
            stmt = stmt.where(ClinicPartnershipOffer.id < before)
        stmt = stmt.order_by(ClinicPartnershipOffer.id.desc()).limit(limit + 1)
        rows = session.exec(stmt).all()
        items = [_offer_public(session, offer, user.id) for offer in rows[:limit]]
        next_before = rows[limit - 1].id if len(rows) > limit and items else None
        return {"items": items, "next_before": next_before}


class OfferDecisionPayload(BaseModel):
    decision: str = RequestField(max_length=20)


@router.post("/offers/{offer_id}/decision")
def decide_offer(offer_id: int, payload: OfferDecisionPayload, user: User = Depends(_mobile_user)):
    if payload.decision not in ("ACCEPT", "REJECT"):
        raise _bad_request("Teklif kararı geçersiz.")
    with Session(engine, expire_on_commit=False) as session:
        offer = session.get(ClinicPartnershipOffer, offer_id)
        if not offer or offer.receiver_user_id != user.id:
            raise _not_found("Teklif bulunamadı.")
        if offer.status != "PENDING":
            raise HTTPException(status_code=409, detail="Bu teklif zaten sonuçlandırıldı.")
        conversation = None
        if payload.decision == "ACCEPT":
            offer.status = "ACCEPTED"
            conversation = _ensure_conversation(session, offer.sender_user_id, user.id)
            offer.conversation_id = conversation.id
        else:
            offer.status = "REJECTED"
        offer.decided_at = now()
        session.add(offer)
        status_text = "kabul etti" if payload.decision == "ACCEPT" else "reddetti"
        sender_name = session.get(User, user.id).display_name
        events = _notice_and_events(
            session, offer.sender_user_id,
            message=f"{sender_name}, teklifinizi {status_text}.",
            notice_type="CLINIC_NETWORK", related_type="offer", related_id=offer.id,
            event_type="CLINIC_OFFER_DECIDED",
            target_url="/clinic-network/offers",
            event_payload={"offer_id": offer.id, "status": offer.status,
                           "conversation_id": conversation.id if conversation else None},
        )
        session.commit()
        _publish(events)
        return {
            "ok": True,
            "status": offer.status,
            "conversation_id": offer.conversation_id,
        }


@router.post("/offers/{offer_id}/withdraw")
def withdraw_offer(offer_id: int, user: User = Depends(_mobile_user)):
    with Session(engine, expire_on_commit=False) as session:
        offer = session.get(ClinicPartnershipOffer, offer_id)
        if not offer or offer.sender_user_id != user.id:
            raise _not_found("Teklif bulunamadı.")
        if offer.status != "PENDING":
            raise HTTPException(status_code=409, detail="Yalnızca bekleyen teklif geri çekilebilir.")
        offer.status = "WITHDRAWN"
        offer.decided_at = now()
        session.add(offer)
        session.commit()
        return {"ok": True}


# === Profesyonel mesajlaşma (danışmanlık görüşmelerinden bağımsız) ===

def _conversation_other(conversation: ProfessionalConversation, viewer_id: int) -> int:
    return conversation.user_b_id if conversation.user_a_id == viewer_id else conversation.user_a_id


def _conversation_for(session: Session, conversation_id: int, viewer_id: int) -> ProfessionalConversation:
    conversation = session.get(ProfessionalConversation, conversation_id)
    if not conversation:
        raise _not_found("Konuşma bulunamadı.")
    if viewer_id not in (conversation.user_a_id, conversation.user_b_id):
        # Do not reveal existence of foreign conversations (IDOR).
        raise _not_found("Konuşma bulunamadı.")
    return conversation


def _ensure_conversation(session: Session, user_a: int, user_b: int) -> ProfessionalConversation:
    """Return the canonical ordered-pair conversation, creating it when missing."""
    if user_a == user_b:
        raise _bad_request("Kendinizle konuşma açamazsınız.")
    a, b = min(user_a, user_b), max(user_a, user_b)
    conversation = session.exec(
        select(ProfessionalConversation).where(
            ProfessionalConversation.user_a_id == a,
            ProfessionalConversation.user_b_id == b,
        )
    ).first()
    if not conversation:
        conversation = ProfessionalConversation(user_a_id=a, user_b_id=b)
        session.add(conversation)
        session.flush()
    return conversation


def _offer_connection(session: Session, user_a: int, user_b: int) -> bool:
    """True when the pair shares an ACCEPTED offer; unlocks higher message caps."""
    return session.exec(
        select(ClinicPartnershipOffer).where(
            ClinicPartnershipOffer.status == "ACCEPTED",
            ((ClinicPartnershipOffer.sender_user_id == user_a) & (ClinicPartnershipOffer.receiver_user_id == user_b)) |
            ((ClinicPartnershipOffer.sender_user_id == user_b) & (ClinicPartnershipOffer.receiver_user_id == user_a)),
        )
    ).first() is not None


def _authorized_pair(session: Session, user_a: int, user_b: int) -> bool:
    """Kabul edilmiş bağın (teklif ya da ilan başvurusu) çifti yüksek kotaya geçer."""
    if _offer_connection(session, user_a, user_b):
        return True
    return session.exec(
        select(ClinicJobApplication).join(
            ClinicJobListing, ClinicJobListing.id == ClinicJobApplication.listing_id
        ).where(
            ClinicJobApplication.status == "ACCEPTED",
            ((ClinicJobListing.created_by_user_id == user_a) & (ClinicJobApplication.applicant_user_id == user_b)) |
            ((ClinicJobListing.created_by_user_id == user_b) & (ClinicJobApplication.applicant_user_id == user_a)),
        )
    ).first() is not None


class ConversationCreatePayload(BaseModel):
    other_user_id: int = RequestField(gt=0)


@router.post("/conversations")
def open_conversation(payload: ConversationCreatePayload, user: User = Depends(_mobile_user)):
    _rate_limit("clinic-conversation", str(user.id), limit=CONVERSATIONS_PER_DAY, window=86400,
                message="Günlük yeni konuşma sınırına ulaştınız. Yarın tekrar deneyin.")
    with Session(engine, expire_on_commit=False) as session:
        if payload.other_user_id == user.id:
            raise _bad_request("Kendinizle konuşma açamazsınız.")
        target = _public_user(session, payload.other_user_id)
        if not target:
            raise _not_found("Kullanıcı bulunamadı.")
        if _users_blocked(session, user.id, payload.other_user_id):
            raise _forbidden("Bu kullanıcıyla konuşma açılamaz.")
        conversation = _ensure_conversation(session, user.id, payload.other_user_id)
        session.commit()
        return {"ok": True, "conversation_id": conversation.id}


@router.get("/conversations")
def list_conversations(
    user: User = Depends(_mobile_user),
    before: Optional[int] = Query(default=None, ge=1),
    limit: int = Query(default=PAGE_LIMIT_DEFAULT, ge=1, le=PAGE_LIMIT_MAX),
):
    with Session(engine, expire_on_commit=False) as session:
        stmt = select(ProfessionalConversation).where(
            (ProfessionalConversation.user_a_id == user.id) |
            (ProfessionalConversation.user_b_id == user.id)
        )
        if before:
            stmt = stmt.where(ProfessionalConversation.id < before)
        stmt = stmt.order_by(ProfessionalConversation.id.desc()).limit(limit + 1)
        rows = session.exec(stmt).all()
        items = []
        for conversation in rows[:limit]:
            other_id = _conversation_other(conversation, user.id)
            other = session.get(User, other_id)
            last = session.exec(
                select(ProfessionalMessage)
                .where(ProfessionalMessage.conversation_id == conversation.id)
                .order_by(ProfessionalMessage.id.desc())
            ).first()
            unread = session.exec(
                select(func.count()).select_from(ProfessionalMessage).where(
                    ProfessionalMessage.conversation_id == conversation.id,
                    ProfessionalMessage.sender_user_id != user.id,
                    ProfessionalMessage.read_at == None,  # noqa: E711
                )
            ).one()
            # Sohbet kartında "ilan mı, ortaklık mı" görünsün: ilk mesajın bağlamı
            # (başvuru/teklif ile başlayan konuşmalarda ilan başlığı) summary'ye taşınır.
            first = session.exec(
                select(ProfessionalMessage)
                .where(ProfessionalMessage.conversation_id == conversation.id)
                .order_by(ProfessionalMessage.id.asc())
            ).first()
            related_listing_title = None
            if first is not None and first.related_listing_id:
                listing_row = session.get(ClinicJobListing, first.related_listing_id)
                if listing_row:
                    related_listing_title = listing_row.title
            items.append({
                "id": conversation.id,
                "other": _user_card(other) if other else None,
                "last_message": last.content[:140] if last else None,
                "last_message_at": last.created_at.isoformat() if last else None,
                "unread": int(unread),
                "related_listing_id": first.related_listing_id if first else None,
                "related_listing_title": related_listing_title,
                "related_offer_id": first.related_offer_id if first else None,
            })
        next_before = rows[limit - 1].id if len(rows) > limit and items else None
        return {"items": items, "next_before": next_before}


@router.get("/conversations/{conversation_id}/messages")
def conversation_messages(
    conversation_id: int,
    user: User = Depends(_mobile_user),
    before: Optional[int] = Query(default=None, ge=1),
    limit: int = Query(default=PAGE_LIMIT_DEFAULT, ge=1, le=PAGE_LIMIT_MAX),
):
    with Session(engine, expire_on_commit=False) as session:
        _conversation_for(session, conversation_id, user.id)
        stmt = select(ProfessionalMessage).where(
            ProfessionalMessage.conversation_id == conversation_id
        )
        if before:
            stmt = stmt.where(ProfessionalMessage.id < before)
        stmt = stmt.order_by(ProfessionalMessage.id.desc()).limit(limit + 1)
        rows = session.exec(stmt).all()
        items = [
            {
                "id": message.id,
                "sender_user_id": message.sender_user_id,
                "is_mine": message.sender_user_id == user.id,
                "message_type": message.message_type,
                "content": message.content,
                "related_listing_id": message.related_listing_id,
                "related_offer_id": message.related_offer_id,
                "created_at": message.created_at.isoformat(),
                "read_at": message.read_at.isoformat() if message.read_at else None,
            }
            for message in rows[:limit]
        ]
        next_before = rows[limit - 1].id if len(rows) > limit and items else None
        return {"items": items, "next_before": next_before}


class MessagePayload(BaseModel):
    content: str = RequestField(max_length=4000)
    client_message_id: str = RequestField(max_length=96)
    related_listing_id: Optional[int] = RequestField(default=None, gt=0)
    related_offer_id: Optional[int] = RequestField(default=None, gt=0)


@router.post("/conversations/{conversation_id}/messages")
def send_message(conversation_id: int, payload: MessagePayload, user: User = Depends(_mobile_user)):
    content = _clean_text(payload.content, max_length=4000, field="Mesaj")
    if not re.fullmatch(r"[A-Za-z0-9_-]{16,96}", payload.client_message_id or ""):
        raise _bad_request("Mesaj işlem anahtarı geçersiz.")
    with Session(engine, expire_on_commit=False) as session:
        conversation = _conversation_for(session, conversation_id, user.id)
        if _users_blocked(session, user.id, _conversation_other(conversation, user.id)):
            raise _forbidden("Bu konuşmada mesaj gönderilemiyor.")
        replay = session.exec(
            select(ProfessionalMessage).where(
                ProfessionalMessage.conversation_id == conversation_id,
                ProfessionalMessage.client_message_id == payload.client_message_id,
                ProfessionalMessage.sender_user_id == user.id,
            )
        ).first()
        if replay:
            return {"ok": True, "message_id": replay.id, "replayed": True}
        # Spam bound before an accepted offer/application unlocks the higher cap.
        if _authorized_pair(session, conversation.user_a_id, conversation.user_b_id):
            _rate_limit("clinic-message", str(user.id),
                        limit=MESSAGES_PER_HOUR_AUTHORIZED, window=3600,
                        message="Mesaj gönderme sınırına ulaştınız. Kısa bir süre sonra tekrar deneyin.")
        else:
            _rate_limit("clinic-message-cold", f"{user.id}:{conversation_id}",
                        limit=MESSAGES_PER_DAY_UNAUTHORIZED, window=86400,
                        message="Teklif kabul edilene kadar bu konuşmada günde 5 mesaj gönderebilirsiniz.")
        message = ProfessionalMessage(
            conversation_id=conversation_id,
            sender_user_id=user.id,
            message_type="TEXT",
            content=content,
            related_listing_id=payload.related_listing_id,
            related_offer_id=payload.related_offer_id,
            client_message_id=payload.client_message_id,
        )
        session.add(message)
        session.flush()
        conversation.last_message_at = message.created_at
        session.add(conversation)
        other_id = _conversation_other(conversation, user.id)
        unread_left = session.exec(
            select(func.count()).select_from(ProfessionalMessage).where(
                ProfessionalMessage.conversation_id == conversation_id,
                ProfessionalMessage.sender_user_id != user.id,
                ProfessionalMessage.read_at == None,  # noqa: E711
            )
        ).one()
        events = _notice_and_events(
            session, other_id,
            message="KlinikArkadaşım'da yeni bir mesajınız var.",
            notice_type="CLINIC_NETWORK", related_type="conversation", related_id=conversation_id,
            event_type="CLINIC_MESSAGE_CREATED",
            event_payload={
                "conversation_id": conversation_id,
                "message_id": message.id,
                "is_outgoing": False,
                "unread": int(unread_left) + 1,
            },
        )
        session.commit()
        _publish(events)
        return {"ok": True, "message_id": message.id, "replayed": False}


@router.post("/conversations/{conversation_id}/read")
def mark_conversation_read(conversation_id: int, user: User = Depends(_mobile_user)):
    with Session(engine, expire_on_commit=False) as session:
        _conversation_for(session, conversation_id, user.id)
        unread = session.exec(
            select(ProfessionalMessage).where(
                ProfessionalMessage.conversation_id == conversation_id,
                ProfessionalMessage.sender_user_id != user.id,
                ProfessionalMessage.read_at == None,  # noqa: E711
            )
        ).all()
        stamp = now()
        for message in unread:
            message.read_at = stamp
            session.add(message)
        session.commit()
        return {"ok": True, "read_count": len(unread)}


@router.get("/messages/unread-count")
def professional_unread_count(user: User = Depends(_mobile_user)):
    with Session(engine, expire_on_commit=False) as session:
        conversations = session.exec(
            select(ProfessionalConversation).where(
                (ProfessionalConversation.user_a_id == user.id) |
                (ProfessionalConversation.user_b_id == user.id)
            )
        ).all()
        if not conversations:
            return {"count": 0}
        ids = [conversation.id for conversation in conversations]
        total = session.exec(
            select(func.count()).select_from(ProfessionalMessage).where(
                ProfessionalMessage.conversation_id.in_(ids),
                ProfessionalMessage.sender_user_id != user.id,
                ProfessionalMessage.read_at == None,  # noqa: E711
            )
        ).one()
        return {"count": int(total)}


# === Engelleme, şikayet ve fırsat akışı ===

class ReportPayload(BaseModel):
    target_type: str = RequestField(max_length=30)
    target_id: int = RequestField(gt=0)
    reason: str = RequestField(max_length=80)
    detail: Optional[str] = RequestField(default=None, max_length=1000)


REPORT_TARGET_TYPES = ("LISTING", "OFFER", "PROFILE", "USER", "MESSAGE")


@router.post("/block/{user_id}")
def block_user(user_id: int, user: User = Depends(_mobile_user)):
    with Session(engine, expire_on_commit=False) as session:
        if user_id == user.id:
            raise _bad_request("Kendinizi engelleyemezsiniz.")
        target = _public_user(session, user_id)
        if not target:
            raise _not_found("Kullanıcı bulunamadı.")
        existing = session.exec(
            select(UserBlock).where(
                UserBlock.blocker_user_id == user.id,
                UserBlock.blocked_user_id == user_id,
            )
        ).first()
        if not existing:
            session.add(UserBlock(blocker_user_id=user.id, blocked_user_id=user_id))
            session.commit()
        return {"ok": True, "blocked": True}


@router.delete("/block/{user_id}")
def unblock_user(user_id: int, user: User = Depends(_mobile_user)):
    with Session(engine, expire_on_commit=False) as session:
        existing = session.exec(
            select(UserBlock).where(
                UserBlock.blocker_user_id == user.id,
                UserBlock.blocked_user_id == user_id,
            )
        ).first()
        if existing:
            session.delete(existing)
            session.commit()
        return {"ok": True, "blocked": False}


@router.get("/blocked")
def blocked_users(user: User = Depends(_mobile_user)):
    with Session(engine, expire_on_commit=False) as session:
        rows = session.exec(
            select(UserBlock, User).join(
                User, User.id == UserBlock.blocked_user_id
            ).where(UserBlock.blocker_user_id == user.id).order_by(UserBlock.id.desc())
        ).all()
        return {"items": [{"user_id": user.id, "display_name": user.display_name}
                          for _, user in rows]}


@router.post("/report")
def report_content(payload: ReportPayload, user: User = Depends(_mobile_user)):
    if payload.target_type not in REPORT_TARGET_TYPES:
        raise _bad_request("Şikayet hedefi geçersiz.")
    if payload.reason not in REPORT_REASONS:
        raise _bad_request("Şikayet nedeni geçersiz.")
    _rate_limit("clinic-report", str(user.id), limit=20, window=86400,
                message="Günlük şikayet sınırına ulaştınız.")
    with Session(engine, expire_on_commit=False) as session:
        owner_id: Optional[int] = None
        if payload.target_type == "LISTING":
            listing = session.get(ClinicJobListing, payload.target_id)
            if not listing:
                raise _not_found("İlan bulunamadı.")
            owner_id = listing.created_by_user_id
        elif payload.target_type == "OFFER":
            offer = session.get(ClinicPartnershipOffer, payload.target_id)
            if not offer or user.id not in (offer.sender_user_id, offer.receiver_user_id):
                raise _not_found("Teklif bulunamadı.")
            owner_id = offer.sender_user_id if offer.receiver_user_id == user.id else offer.receiver_user_id
        elif payload.target_type == "PROFILE":
            profile = session.get(ClinicPartnershipProfile, payload.target_id)
            if not profile:
                raise _not_found("Profil bulunamadı.")
            owner_id = profile.user_id
        elif payload.target_type == "MESSAGE":
            message = session.get(ProfessionalMessage, payload.target_id)
            if not message:
                raise _not_found("Mesaj bulunamadı.")
            conversation = session.get(ProfessionalConversation, message.conversation_id)
            _conversation_for(session, message.conversation_id, user.id)
            owner_id = message.sender_user_id
        report = ClinicNetworkReport(
            reporter_user_id=user.id,
            target_type=payload.target_type,
            target_id=payload.target_id,
            target_owner_user_id=owner_id,
            reason=payload.reason,
            detail=_clean_optional(payload.detail, max_length=1000, field="Ayrıntı"),
        )
        session.add(report)
        session.commit()
        return {"ok": True, "report_id": report.id}


@router.get("/feed")
def opportunities_feed(
    user: User = Depends(_mobile_user),
    before: Optional[int] = Query(default=None, ge=1),
    limit: int = Query(default=PAGE_LIMIT_DEFAULT, ge=1, le=PAGE_LIMIT_MAX),
):
    """Yeni Fırsatlar akışı: ilanlar ve ortaklık profilleri tek listede."""
    with Session(engine, expire_on_commit=False) as session:
        _expire_listings(session)
        listing_stmt = (
            select(ClinicJobListing.id)
            .join(ClinicProfile, ClinicProfile.id == ClinicJobListing.clinic_id)
            .join(User, User.id == ClinicJobListing.created_by_user_id)
            .where(
                ClinicJobListing.status == "PUBLISHED",
                ClinicProfile.is_active == True,  # noqa: E712
                User.is_active == True,  # noqa: E712
                User.email_verified_at != None,  # noqa: E711
            )
        )
        if before:
            listing_stmt = listing_stmt.where(ClinicJobListing.id < before)
        listings = session.exec(
            listing_stmt.order_by(ClinicJobListing.id.desc()).limit(limit)
        ).all()
        profile_stmt = select(ClinicPartnershipProfile).where(
            ClinicPartnershipProfile.is_public == True,  # noqa: E712
            ClinicPartnershipProfile.user_id != user.id,
        )
        if before:
            profile_stmt = profile_stmt.where(ClinicPartnershipProfile.id < before)
        profiles = session.exec(
            profile_stmt.order_by(ClinicPartnershipProfile.id.desc()).limit(limit)
        ).all()
        entries = [
            {"kind": "LISTING", "id": listing_id, "sort_id": listing_id,
             "listing": _listing_public(session, session.get(ClinicJobListing, listing_id))}
            for listing_id in listings
        ] + [
            {"kind": "PARTNERSHIP", "id": profile.id, "sort_id": profile.id,
             "partnership": _partnership_public(session, profile)}
            for profile in profiles
        ]
        entries.sort(key=lambda entry: entry["sort_id"], reverse=True)
        items = entries[:limit]
        next_before = items[-1]["sort_id"] if len(entries) > limit and items else None
        return {"items": items, "next_before": next_before}
