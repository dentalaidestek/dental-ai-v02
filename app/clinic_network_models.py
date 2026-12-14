"""KlinikArkadaşım (clinic friend network) additive tables.

Independent from the baseline revision, mirrors the social extension pattern:
identifiers always refer to existing accounts, tables are additive and created
with checkfirst so old deployments stay valid. No existing table is altered.
"""

from datetime import datetime, timezone
from typing import Optional

from sqlmodel import SQLModel, Field
from sqlalchemy import CheckConstraint, Index, UniqueConstraint, text


def now():
    return datetime.now(timezone.utc).replace(tzinfo=None)


WORK_TYPES = ("FULL_TIME", "PART_TIME", "SELECTED_DAYS", "ON_CALL", "TEMPORARY")
HEKIM_TYPES = ("GENERAL", "SPECIALIST")
LISTING_STATUSES = ("DRAFT", "PUBLISHED", "PAUSED", "FILLED", "EXPIRED", "CLOSED")
APPLICATION_STATUSES = ("SENT", "REVIEWED", "ACCEPTED", "REJECTED")
MEMBERSHIP_ROLES = ("OWNER", "MANAGER", "STAFF")
SEEKING_KINDS = (
    "OPEN_NEW_CLINIC",          # Birlikte klinik açmak istiyorum
    "SEEK_PARTNER_OWN_CLINIC",  # Mevcut kliniğime ortak arıyorum
    "JOIN_EXISTING_CLINIC",     # Mevcut bir kliniğe ortak olmak istiyorum
    "SAME_BRANCH_COLLEAGUE",    # Branşımda birlikte çalışabileceğim hekim arıyorum
    "HAS_PLAN_SEEKING_MATE",    # Klinik açma planım var, meslektaş arıyorum
)
PARTNERSHIP_MODELS = ("EQUAL_SHARE", "MAJORITY_PARTNER", "MINORITY_PARTNER", "SILENT_PARTNER", "WORK_SHARE", "OTHER")
OFFER_TYPES = (
    "OPEN_CLINIC_TOGETHER",     # Birlikte klinik açmak istiyorum
    "JOIN_MY_CLINIC_AS_PARTNER",   # Mevcut kliniğime ortak olmak istiyorum
    "JOIN_YOUR_CLINIC_AS_PARTNER", # Mevcut kliniğinize ortak olmak istiyorum
    "WORK_SAME_BRANCH",         # Aynı branşta çalışmak istiyorum
    "WORK_AT_YOUR_CLINIC",      # Kliniğinizde çalışmak istiyorum
    "OTHER",                    # Diğer
)
OFFER_STATUSES = ("PENDING", "ACCEPTED", "REJECTED", "WITHDRAWN", "EXPIRED")
MESSAGE_TYPES = ("TEXT", "SYSTEM")


class ClinicOwnerSetting(SQLModel, table=True):
    """The registration/profile question 'Klinik sahibi misiniz?'.

    Declares self-reported ownership intent only; it never proves ownership of
    any clinic and never grants publishing rights by itself.
    """

    __table_args__ = (
        Index("ix_clinicownersetting_owner", "is_owner", "user_id"),
    )
    user_id: int = Field(primary_key=True, foreign_key="user.id", ondelete="CASCADE")
    is_owner: bool = False
    updated_at: datetime = Field(default_factory=now)


class ClinicProfile(SQLModel, table=True):
    __table_args__ = (
        Index("ix_clinicprofile_owner", "owner_user_id", "is_active"),
        Index("ix_clinicprofile_location", "city", "district"),
    )
    id: Optional[int] = Field(default=None, primary_key=True)
    owner_user_id: int = Field(foreign_key="user.id", ondelete="CASCADE", index=True)
    name: str = Field(max_length=160)
    city: str = Field(max_length=60, index=True)
    district: str = Field(max_length=60)
    address: str = Field(max_length=300)
    phone: Optional[str] = Field(default=None, max_length=32)
    website: Optional[str] = Field(default=None, max_length=200)
    clinic_type: Optional[str] = Field(default=None, max_length=60)
    verification_status: str = Field(default="UNVERIFIED", index=True)
    is_active: bool = True
    created_at: datetime = Field(default_factory=now)
    updated_at: datetime = Field(default_factory=now)


class ClinicMembership(SQLModel, table=True):
    """Links users to clinics; publishing right is explicit, never implied."""

    __table_args__ = (
        UniqueConstraint("clinic_id", "user_id", name="uq_clinicmembership_pair"),
        Index("ix_clinicmembership_user", "user_id", "clinic_id"),
    )
    id: Optional[int] = Field(default=None, primary_key=True)
    clinic_id: int = Field(foreign_key="clinicprofile.id", ondelete="CASCADE", index=True)
    user_id: int = Field(foreign_key="user.id", ondelete="CASCADE", index=True)
    role: str = Field(default="OWNER")
    can_publish_listings: bool = False
    created_at: datetime = Field(default_factory=now)


class ClinicJobListing(SQLModel, table=True):
    __table_args__ = (
        CheckConstraint(
            "status IN ('DRAFT','PUBLISHED','PAUSED','FILLED','EXPIRED','CLOSED')",
            name="ck_clinicjoblisting_status",
        ),
        CheckConstraint(
            "work_type IN ('FULL_TIME','PART_TIME','SELECTED_DAYS','ON_CALL','TEMPORARY')",
            name="ck_clinicjoblisting_worktype",
        ),
        CheckConstraint(
            "hekim_type IN ('GENERAL','SPECIALIST')",
            name="ck_clinicjoblisting_hekimtype",
        ),
        UniqueConstraint("created_by_user_id", "idempotency_key", name="uq_clinicjoblisting_idem"),
        Index("ix_clinicjoblisting_feed", "status", "id"),
        Index("ix_clinicjoblisting_location", "city", "district", "status"),
        Index("ix_clinicjoblisting_owner", "created_by_user_id", "status"),
    )
    id: Optional[int] = Field(default=None, primary_key=True)
    clinic_id: int = Field(foreign_key="clinicprofile.id", ondelete="CASCADE", index=True)
    created_by_user_id: int = Field(foreign_key="user.id", ondelete="CASCADE", index=True)
    title: str = Field(max_length=140)
    city: str = Field(max_length=60, index=True)
    district: str = Field(max_length=60)
    address: str = Field(max_length=300)
    hekim_type: str = Field(default="GENERAL")
    specialty: Optional[str] = Field(default=None, max_length=80)
    work_type: str = Field(default="FULL_TIME")
    experience_required: Optional[str] = Field(default=None, max_length=120)
    work_days: str = Field(max_length=160)
    work_hours: str = Field(max_length=160)
    salary_range: Optional[str] = Field(default=None, max_length=120)
    description: str = Field(max_length=4000)
    benefits: Optional[str] = Field(default=None, max_length=1000)
    contact_method: str = Field(max_length=200)
    status: str = Field(default="DRAFT")
    idempotency_key: str = Field(max_length=96)
    published_at: Optional[datetime] = Field(default=None, index=True)
    expires_at: Optional[datetime] = Field(default=None, index=True)
    application_count: int = 0
    created_at: datetime = Field(default_factory=now)
    updated_at: datetime = Field(default_factory=now)


class ClinicJobApplication(SQLModel, table=True):
    __table_args__ = (
        UniqueConstraint("listing_id", "applicant_user_id", name="uq_clinicjobapplication_pair"),
        Index("ix_clinicjobapplication_listing", "listing_id", "id"),
        Index("ix_clinicjobapplication_applicant", "applicant_user_id", "id"),
        CheckConstraint(
            "status IN ('SENT','REVIEWED','ACCEPTED','REJECTED')",
            name="ck_clinicjobapplication_status",
        ),
    )
    id: Optional[int] = Field(default=None, primary_key=True)
    listing_id: int = Field(foreign_key="clinicjoblisting.id", ondelete="CASCADE", index=True)
    applicant_user_id: int = Field(foreign_key="user.id", ondelete="CASCADE", index=True)
    clinic_owner_user_id: int = Field(foreign_key="user.id", ondelete="CASCADE", index=True)
    status: str = Field(default="SENT")
    created_at: datetime = Field(default_factory=now)
    decided_at: Optional[datetime] = None


class ClinicPartnershipProfile(SQLModel, table=True):
    __table_args__ = (
        UniqueConstraint("user_id", name="uq_clinicpartnershipprofile_user"),
        Index("ix_clinicpartnershipprofile_discover", "city", "district", "seeking_kind"),
        Index("ix_clinicpartnershipprofile_public", "is_public", "id"),
    )
    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: int = Field(foreign_key="user.id", ondelete="CASCADE")
    is_public: bool = True
    seeking_kind: str = Field(default="OPEN_NEW_CLINIC")
    city: Optional[str] = Field(default=None, max_length=60)
    district: Optional[str] = Field(default=None, max_length=60)
    professional_title: Optional[str] = Field(default=None, max_length=80)
    hekim_type: str = Field(default="GENERAL")
    specialty: Optional[str] = Field(default=None, max_length=80)
    experience_years: Optional[int] = None
    intro: str = Field(default="", max_length=1000)
    partnership_expectation: str = Field(default="", max_length=1000)
    planned_opening: Optional[str] = Field(default=None, max_length=80)
    partnership_model: Optional[str] = Field(default=None, max_length=40)
    interested_cities: Optional[str] = Field(default=None, max_length=300)
    created_at: datetime = Field(default_factory=now)
    updated_at: datetime = Field(default_factory=now)


class ClinicPartnershipOffer(SQLModel, table=True):
    __table_args__ = (
        CheckConstraint(
            "status IN ('PENDING','ACCEPTED','REJECTED','WITHDRAWN','EXPIRED')",
            name="ck_clinicpartnershipoffer_status",
        ),
        CheckConstraint("sender_user_id <> receiver_user_id", name="ck_clinicpartnershipoffer_self"),
        UniqueConstraint("sender_user_id", "receiver_user_id", "idempotency_key", name="uq_clinicpartnershipoffer_idem"),
        Index("ix_clinicpartnershipoffer_receiver", "receiver_user_id", "status", "id"),
        Index("ix_clinicpartnershipoffer_sender", "sender_user_id", "status", "id"),
    )
    id: Optional[int] = Field(default=None, primary_key=True)
    sender_user_id: int = Field(foreign_key="user.id", ondelete="CASCADE", index=True)
    receiver_user_id: int = Field(foreign_key="user.id", ondelete="CASCADE", index=True)
    offer_type: str = Field(default="OTHER")
    title: str = Field(max_length=140)
    description: str = Field(max_length=3000)
    city: Optional[str] = Field(default=None, max_length=60)
    meeting_at: Optional[datetime] = None
    listing_id: Optional[int] = Field(default=None, foreign_key="clinicjoblisting.id", ondelete="SET NULL")
    conversation_id: Optional[int] = None
    status: str = Field(default="PENDING")
    idempotency_key: str = Field(max_length=96)
    created_at: datetime = Field(default_factory=now, index=True)
    decided_at: Optional[datetime] = None


class ProfessionalConversation(SQLModel, table=True):
    """User-to-user professional chat, separate from consultation case rooms."""

    __table_args__ = (
        UniqueConstraint("user_a_id", "user_b_id", name="uq_professionalconversation_pair"),
        CheckConstraint("user_a_id < user_b_id", name="ck_professionalconversation_order"),
        Index("ix_professionalconversation_a", "user_a_id", "last_message_at"),
        Index("ix_professionalconversation_b", "user_b_id", "last_message_at"),
    )
    id: Optional[int] = Field(default=None, primary_key=True)
    user_a_id: int = Field(foreign_key="user.id", ondelete="CASCADE", index=True)
    user_b_id: int = Field(foreign_key="user.id", ondelete="CASCADE", index=True)
    created_at: datetime = Field(default_factory=now)
    last_message_at: Optional[datetime] = Field(default=None, index=True)


class ProfessionalMessage(SQLModel, table=True):
    __table_args__ = (
        UniqueConstraint("conversation_id", "client_message_id", name="uq_professionalmessage_idem"),
        Index("ix_professionalmessage_feed", "conversation_id", "id"),
    )
    id: Optional[int] = Field(default=None, primary_key=True)
    conversation_id: int = Field(foreign_key="professionalconversation.id", ondelete="CASCADE", index=True)
    sender_user_id: int = Field(foreign_key="user.id", ondelete="CASCADE", index=True)
    message_type: str = Field(default="TEXT")
    content: str = Field(max_length=4000)
    related_listing_id: Optional[int] = None
    related_offer_id: Optional[int] = None
    client_message_id: str = Field(max_length=96)
    created_at: datetime = Field(default_factory=now, index=True)
    read_at: Optional[datetime] = None


class ClinicNetworkReport(SQLModel, table=True):
    """Abuse reports for listings, offers and partnership profiles."""

    __table_args__ = (
        Index("ix_clinicnetworkreport_target", "target_type", "target_id"),
        Index("ix_clinicnetworkreport_moderation", "status", "id"),
    )
    id: Optional[int] = Field(default=None, primary_key=True)
    reporter_user_id: int = Field(foreign_key="user.id", ondelete="CASCADE", index=True)
    target_type: str = Field(max_length=30)
    target_id: int = Field(index=True)
    target_owner_user_id: Optional[int] = Field(default=None, index=True)
    reason: str = Field(max_length=80)
    detail: Optional[str] = Field(default=None, max_length=1000)
    status: str = Field(default="OPEN", index=True)
    created_at: datetime = Field(default_factory=now, index=True)


CLINIC_NETWORK_MODELS = (
    ClinicOwnerSetting,
    ClinicProfile,
    ClinicMembership,
    ClinicJobListing,
    ClinicJobApplication,
    ClinicPartnershipProfile,
    ClinicPartnershipOffer,
    ProfessionalConversation,
    ProfessionalMessage,
    ClinicNetworkReport,
)
