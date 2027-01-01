import os
import json
import html
import re
import uuid
import secrets
import hashlib
import hmac
import base64
import binascii
import io
import tempfile
from collections import deque
import urllib.request
import urllib.error
import select as select_module
from urllib.parse import quote_plus, urlparse
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path
from PIL import Image, ImageOps, UnidentifiedImageError

import shutil
UPLOAD_DIR = Path("uploads")
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
from typing import Optional
from zoneinfo import ZoneInfo

from dental_rag.rag import (
    get_relevant_context,
    get_specialty_relevant_context,
)
from app.clinical_rag_router import route_clinical_case
from app.clinical_media import sanitize_clinical_media_image
from app.tooth_surface_status import (
    observation_revision,
    upsert_tooth_observation,
    upsert_tooth_surface_observation,
    valid_fdi_tooth_number,
    is_applicable_tooth_surface,
)
from app.vision_llm_context import structured_vision_payload
from app.modality_classifier import classify_dental_image
from vision_service.tooth_evidence import build_tooth_evidence_package

# === TEMP_STUDY_TRACE_MAIN_IMPORT_BEGIN ===
import logging as _study_trace_logging
import sys as _study_trace_sys
import time as _study_trace_time
from app.study_trace import begin_trace, get_trace_events, trace_event
logger = _study_trace_logging.getLogger(__name__)
# === TEMP_STUDY_TRACE_MAIN_IMPORT_END ===

# === TEMP_XRAY_TRACE_MAIN_IMPORT_BEGIN ===
import time as _xray_trace_time
import asyncio
from app.execution import offload, on_loop, LoopWakeup
from app.realtime_io import PostgresNotices, socket_writes
from starlette.concurrency import run_in_threadpool
from app.database import create_app_engine
from app.expert_social_identity import expert_display_name
from app.auth_rate import AuthRateBucket, LOGIN_WINDOW_SECONDS, LOGIN_MAX_FAILURES, admit as admit_auth_attempt, clear as clear_auth_attempt
from app import work_jobs
from app.upload_io import copy_image, validate_upload_batch, validate_path_batch
from app.upload_limits import (MAX_PATIENT_MEDIA_FILES, MAX_PATIENT_MEDIA_FILE_BYTES, MAX_PATIENT_MEDIA_BATCH_BYTES, MAX_ANALYSIS_IMAGES, MAX_ANALYSIS_IMAGE_BYTES, MAX_ANALYSIS_BATCH_BYTES, MAX_CLINICAL_IMAGE_PIXELS)
from app.provider_budget import ProviderCounter, ProviderSlot, ProviderBusy
from app.object_cache import scoped as storage_scoped, CacheCapacityError
from app.object_storage import ObjectStorageError
from app.request_limits import RequestLimits
import psycopg2
from app.xray_trace import (
    begin_xray_trace,
    end_xray_trace,
    get_xray_trace_events,
    xray_trace_event,
)
# === TEMP_XRAY_TRACE_MAIN_IMPORT_END ===

from app.legal_texts import LEGAL_TEXTS, LEGAL_VERSION
from app.study_ai import StudyAIError, delete_file as delete_study_ai_file
from app.study_ai_v2 import ask_rag_v2 as ask_study_ai_v2, stream_rag_v2 as stream_study_ai_v2
from app.study_index_jobs import (
    StudyDeletionJob, StudyIndexChunk, StudyIndexJob, StudyIndexPage, StudyProviderCircuit,
    enqueue_material_deletion, tombstone_material,
)
# Register durable broad-academic job metadata before init_db/create_all.
from app.academic_generation_jobs import AcademicGenerationJob
from app.expert_consultation_requests import (
    ConsultationRequestReceipt, consultation_capacity_limit,
    consultation_expert_is_verified, normalize_request_key, request_payload_hash,
)
from app.academic_learning import StudyLearningState,StudyReview,StudyAttempt
from app.academic_study_runs import StudyRun
from app.academic_course_receipts import StudyCourseCreateReceipt
from app.academic_material_upload_receipts import StudyMaterialUploadReceipt
from app.academic_recovery_store import AcademicRecoveryEvent
from app.study_retrieval_v2 import materialize_visual_sources, invalidate_retrieval_caches, invalidate_user_retrieval_caches
from app.study_v2_service import (
    course_v2_ready, enqueue_legacy_materials_v2, enqueue_material_v2, legacy_indexing_required, validate_configuration,
    reactivate_configured_ocr_jobs,
    streaming_enabled as study_v2_streaming_enabled,
)
from app.study_colocated_worker import start_colocated_worker_task
from app.study_rag import (
    StudyRAGChunk,
    StudyRAGMemory,
    StudyRAGError,
    classify_course_scope,
    delete_course_rag_index,
    delete_course_rag_memory,
    delete_material_rag_index,
    ensure_course_index,
    remember_exchange,
)
from fastapi import (
    FastAPI,
    HTTPException,
    Form,
    Request,
    UploadFile,
    File,
    BackgroundTasks,
    Cookie,
    WebSocket,
    WebSocketDisconnect,
)
from fastapi.responses import HTMLResponse, RedirectResponse, FileResponse, JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.gzip import GZipMiddleware
from sqlmodel import Field, Session, SQLModel, create_engine, select
from sqlalchemy import Index, String, cast, delete, func, or_ as sa_or, text
from app.approved_anamnesis import ApprovedAnamnesis
from sqlalchemy.exc import IntegrityError

try:
    from pywebpush import webpush, WebPushException
except ImportError:  # Push stays optional until the deployment installs requirements.
    webpush = None
    WebPushException = Exception
from starlette.templating import Jinja2Templates

from app.auth import (
    hash_password,
    verify_password,
    create_session_token,
    hash_session_token,
    needs_password_rehash,
)
from app.object_storage import (
    check_connection as storage_check_connection,
    delete as storage_delete,
    ensure_local as storage_ensure_local,
    exists as storage_exists,
    persist_file as storage_persist_file,
    size as storage_size,
    write_bytes as storage_write_bytes,
    write_text as storage_write_text,
)

BASE = Path(__file__).resolve().parent

# Keep legacy TIMESTAMP WITHOUT TIME ZONE storage while avoiding datetime.utcnow(),
# which newer SQLModel/Pydantic stacks reject/deprecate in stricter datetime paths.
def _utcnow_naive() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)

DATABASE_URL = os.getenv("DATABASE_URL")

if DATABASE_URL:
    engine = create_app_engine(DATABASE_URL, role="web", allow_sqlite=not bool(os.getenv("RENDER")))
else:
    if os.getenv("RENDER"):
        raise RuntimeError("Render requires a PostgreSQL DATABASE_URL")
    DB_PATH = BASE.parent / "dental_ai.db"
    engine = create_engine(
        f"sqlite:///{DB_PATH}",
        connect_args={"check_same_thread": False},
    )

class User(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    username: str = Field(index=True)
    role: str
    display_name: str
    password_hash: Optional[str] = None
    email: Optional[str] = Field(default=None, index=True)
    email_verified_at: Optional[datetime] = None
    profile_photo_path: Optional[str] = None
    is_active: bool = True
    created_at: datetime = Field(default_factory=_utcnow_naive)


class EmailVerificationChallenge(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: int = Field(index=True, unique=True)
    public_token: str = Field(index=True, unique=True)
    code_hash: str
    expires_at: datetime = Field(index=True)
    attempts: int = 0
    sent_at: datetime = Field(default_factory=_utcnow_naive)
    verified_at: Optional[datetime] = None


class AdminVerifiedSession(SQLModel, table=True):
    token_hash: str = Field(primary_key=True)
    user_id: int = Field(index=True)


class AdminLoginChallenge(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: int = Field(index=True)
    token_hash: str = Field(index=True, unique=True)
    code_hash: str
    expires_at: datetime
    attempts: int = 0
    used_at: Optional[datetime] = None


class EmailChangeChallenge(SQLModel, table=True):
    user_id: int = Field(primary_key=True)
    new_email: str
    old_email: Optional[str] = None
    password_snapshot: str
    session_hash: str
    code_hash: str
    expires_at: datetime
    attempts: int = 0

class DoctorProfile(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: int = Field(index=True, unique=True)
    university: Optional[str] = None
    graduation_status: Optional[str] = None
    graduation_year: Optional[int] = None
    is_specialist: bool = False
    specialty: Optional[str] = None



class UserAccountMeta(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: int = Field(index=True, unique=True)
    professional_title: Optional[str] = None
    username_changed_at: Optional[datetime] = None


class AgreementAcceptance(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: int = Field(index=True)
    agreement_type: str = Field(index=True)
    agreement_version: str
    accepted_at: datetime = Field(default_factory=_utcnow_naive)



class SiteSetting(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    key: str = Field(index=True, unique=True)
    value: Optional[str] = None
    updated_by_user_id: Optional[int] = Field(default=None, index=True)
    updated_at: datetime = Field(default_factory=_utcnow_naive, index=True)

class SupportTicket(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: Optional[int] = Field(default=None, index=True)
    subject: str
    message: str
    case_id: Optional[int] = Field(default=None, index=True)
    source_type: str = Field(default="SUPPORT", index=True)
    source_id: Optional[int] = Field(default=None, index=True)
    status: str = Field(default="OPEN", index=True)
    created_at: datetime = Field(default_factory=_utcnow_naive, index=True)
    updated_at: datetime = Field(default_factory=_utcnow_naive, index=True)

class SupportTicketMessage(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    ticket_id: int = Field(index=True)
    sender_user_id: int = Field(index=True)
    sender_role: str = Field(index=True)
    message: Optional[str] = None
    e2ee_ciphertext: Optional[str] = None
    e2ee_ephemeral_public_key: Optional[str] = None
    e2ee_key_version: Optional[str] = Field(default=None, index=True)
    created_at: datetime = Field(default_factory=_utcnow_naive, index=True)


class SupportTicketReadState(SQLModel, table=True):
    """Durable read cursor for the support conversation; independent from normal Messages."""
    id: Optional[int] = Field(default=None, primary_key=True)
    reader_key: str = Field(index=True, unique=True)
    ticket_id: int = Field(index=True)
    reader_role: str = Field(index=True)
    last_read_message_id: int = Field(default=-1, index=True)
    updated_at: datetime = Field(default_factory=_utcnow_naive, index=True)


class MobilePushDevice(SQLModel, table=True):
    """User-scoped Expo device registration; no patient content is stored here."""
    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: int = Field(index=True)
    device_id: str = Field(index=True)
    # Hash of the installation-held proof; never persist the raw proof or Expo token in delivery rows.
    device_proof_hash: Optional[str] = None
    expo_push_token: str = Field(index=True, unique=True)
    # V96: raw Android FCM registration token for the direct FCM v1 transport
    # (Expo project has no FCM credentials, so the Expo hop cannot deliver on
    # Android). Nullable: legacy rows and iOS devices keep the Expo transport.
    fcm_device_token: Optional[str] = Field(default=None, index=True)
    platform: str
    enabled: bool = True
    updated_at: datetime = Field(default_factory=_utcnow_naive)


class MobilePushDelivery(SQLModel, table=True):
    """Minimal per-event/device Expo receipt state; never stores notification content or raw tokens."""
    __table_args__ = (
        Index("uq_mobilepushdelivery_event_device", "event_id", "device_id", unique=True),
        Index("ix_mobilepushdelivery_due", "status", "next_check_at", "lease_until", "id"),
    )
    id: Optional[int] = Field(default=None, primary_key=True)
    event_id: int = Field(index=True)
    user_id: int = Field(index=True)
    device_id: str = Field(index=True)
    token_fingerprint: str
    # V96: "fcm" rows carry direct FCM v1 deliveries (synchronous, no Expo
    # ticket/receipt follow-up); "expo" keeps the classic ticket lifecycle.
    transport: str = Field(default="expo")
    ticket_id: Optional[str] = Field(default=None, unique=True, index=True)
    status: str = Field(default="SENDING", index=True)
    error_code: Optional[str] = None
    attempts: int = 0
    next_check_at: datetime = Field(default_factory=_utcnow_naive, index=True)
    lease_token: Optional[str] = None
    lease_until: Optional[datetime] = None
    created_at: datetime = Field(default_factory=_utcnow_naive, index=True)
    updated_at: datetime = Field(default_factory=_utcnow_naive)
    checked_at: Optional[datetime] = None


class AdminNotice(SQLModel, table=True):
    """Durable non-message notification.

    Messages keep their own unread/inbox lifecycle.  This table is for
    actionable/system notifications that may be delivered through realtime
    now and Web Push later.
    """
    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: int = Field(index=True)
    title: str
    message: str
    is_read: bool = False  # Canonical read state used by web and native notification centers.
    notice_type: str = Field(default="ADMIN", index=True)
    related_type: Optional[str] = Field(default=None, index=True)
    related_id: Optional[str] = Field(default=None, index=True)
    dedup_key: Optional[str] = Field(default=None, index=True)
    target_url: Optional[str] = None
    status: str = Field(default="ACTIVE", index=True)
    read_at: Optional[datetime] = Field(default=None, index=True)  # Read timestamp for retention/audit; it does not override is_read.
    resolved_at: Optional[datetime] = Field(default=None, index=True)
    created_at: datetime = Field(default_factory=_utcnow_naive, index=True)


class WebPushSubscription(SQLModel, table=True):
    """One browser/device Web Push subscription; a user may own many."""
    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: int = Field(index=True)
    endpoint: str = Field(index=True, unique=True)
    p256dh: str
    auth: str
    user_agent: Optional[str] = None
    created_at: datetime = Field(default_factory=_utcnow_naive, index=True)
    updated_at: datetime = Field(default_factory=_utcnow_naive, index=True)
    disabled_at: Optional[datetime] = Field(default=None, index=True)


class WebPushDelivery(SQLModel, table=True):
    """Durable per-notice/per-device dedup record for the delivery channel."""
    id: Optional[int] = Field(default=None, primary_key=True)
    notice_id: int = Field(index=True)
    subscription_id: int = Field(index=True)
    delivery_key: str = Field(index=True, unique=True)
    status: str = Field(default="PENDING", index=True)
    attempt_count: int = 0
    last_error: Optional[str] = None
    created_at: datetime = Field(default_factory=_utcnow_naive, index=True)
    updated_at: datetime = Field(default_factory=_utcnow_naive, index=True)


class WebPushMessageDelivery(SQLModel, table=True):
    """Durable per-message-event/per-device dedup; separate from AdminNotice."""
    id: Optional[int] = Field(default=None, primary_key=True)
    realtime_event_id: int = Field(index=True)
    subscription_id: int = Field(index=True)
    delivery_key: str = Field(index=True, unique=True)
    status: str = Field(default="PENDING", index=True)
    last_error: Optional[str] = None
    created_at: datetime = Field(default_factory=_utcnow_naive, index=True)
    updated_at: datetime = Field(default_factory=_utcnow_naive, index=True)


class AdminAuditLog(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    admin_user_id: int = Field(index=True)
    action: str = Field(index=True)
    target_user_id: Optional[int] = Field(default=None, index=True)
    detail: Optional[str] = None
    created_at: datetime = Field(default_factory=_utcnow_naive, index=True)


class DeletedAccountEmail(SQLModel, table=True):
    """Permanent registration block for an administratively deleted account."""

    id: Optional[int] = Field(default=None, primary_key=True)
    email_fingerprint: str = Field(index=True, unique=True)
    deleted_user_id: int = Field(index=True, unique=True)
    deleted_by_admin_id: int = Field(index=True)
    created_at: datetime = Field(default_factory=_utcnow_naive, index=True)


class PatientProfile(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    patient_id: int = Field(index=True, unique=True)
    address: Optional[str] = None


class SessionToken(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    token_hash: str = Field(index=True)
    user_id: int = Field(index=True)
    expires_at: datetime
    created_at: datetime = Field(default_factory=_utcnow_naive)


class PasswordResetToken(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: int = Field(index=True)
    token_hash: str = Field(index=True)
    expires_at: datetime
    used_at: Optional[datetime] = None
    created_at: datetime = Field(default_factory=_utcnow_naive)


class Patient(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    anonymous_id: str = Field(index=True)
    tc_kimlik_no: Optional[str] = Field(default=None, index=True)
    first_name: Optional[str] = None
    last_name: Optional[str] = None
    phone: Optional[str] = None
    birth_date: Optional[str] = None
    age: Optional[int] = None
    chief_complaint: Optional[str] = None
    owner_user_id: Optional[int] = Field(default=None, index=True)
    created_at: datetime = Field(default_factory=_utcnow_naive)

class Analysis(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    patient_id: int = Field(index=True)
    tooth_number: Optional[str] = None
    image_path: Optional[str] = None
    radiograph_path: Optional[str] = None
    clinical_notes: Optional[str] = None
    result_path: Optional[str] = None
    status: str = "DRAFT"
    created_at: datetime = Field(default_factory=_utcnow_naive)

class ToothStatus(SQLModel, table=True):
    __table_args__ = (
        Index("uq_toothstatus_patient_tooth", "patient_id", "tooth_number", unique=True),
    )
    id: Optional[int] = Field(default=None, primary_key=True)
    patient_id: int = Field(index=True)
    tooth_number: str = Field(index=True)
    status: str = "HEALTHY"
    note: Optional[str] = None
    updated_at: datetime = Field(default_factory=_utcnow_naive)


class ToothSurfaceStatus(SQLModel, table=True):
    __tablename__ = "toothsurfacestatus"
    __table_args__ = (
        Index("uq_toothsurfacestatus_patient_tooth_surface", "patient_id", "tooth_number", "surface", unique=True),
    )

    id: Optional[int] = Field(default=None, primary_key=True)
    patient_id: int = Field(index=True)
    tooth_number: str = Field(index=True)
    surface: str
    status: str = "HEALTHY"
    note: Optional[str] = None
    updated_at: datetime = Field(default_factory=_utcnow_naive)


class Treatment(SQLModel, table=True):
    __table_args__ = (
        Index("ix_treatment_patient_created_id", "patient_id", "created_at", "id"),
    )
    id: Optional[int] = Field(default=None, primary_key=True)
    patient_id: int = Field(index=True)
    tooth_number: Optional[str] = Field(default=None, index=True)
    treatment_name: str
    treatment_date: Optional[str] = None
    material: Optional[str] = None
    doctor_note: Optional[str] = None
    result: Optional[str] = None
    analysis_id: Optional[int] = Field(default=None, index=True)
    created_at: datetime = Field(default_factory=_utcnow_naive)


class ImageAsset(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    analysis_id: int = Field(index=True)
    original_filename: str
    stored_filename: str
    file_path: str
    image_type: str = "OTHER"
    uploaded_at: datetime = Field(default_factory=_utcnow_naive)
    vision_snapshot_json: Optional[str] = None


class PatientMedia(SQLModel, table=True):
    """Hastaya ait uzun süreli klinik fotoğraf/röntgen arşivi."""
    id: Optional[int] = Field(default=None, primary_key=True)
    patient_id: int = Field(index=True)
    owner_user_id: int = Field(index=True)
    original_filename: str
    stored_filename: str = Field(index=True)
    file_path: str
    media_type: str = Field(default="PHOTO", index=True)
    tooth_number: Optional[str] = None
    note: Optional[str] = None
    uploaded_at: datetime = Field(default_factory=_utcnow_naive, index=True)


class GuestAnalysis(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    owner_user_id: int = Field(index=True)
    tooth_number: Optional[str] = None
    clinical_notes: Optional[str] = None
    result_path: Optional[str] = None
    status: str = "DRAFT"
    created_at: datetime = Field(default_factory=_utcnow_naive)


class GuestImageAsset(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    guest_analysis_id: int = Field(index=True)
    original_filename: str
    stored_filename: str
    file_path: str
    image_type: str = "OTHER"
    uploaded_at: datetime = Field(default_factory=_utcnow_naive)
    vision_snapshot_json: Optional[str] = None


class ExpertTitleChange(SQLModel, table=True):
    """A pending professional-title credential review; never replaces the active verified profile before approval."""
    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: int = Field(index=True)
    requested_title: str = Field(index=True)
    previous_title: Optional[str] = None
    status: str = Field(default="AWAITING_DOCUMENT", index=True)
    credential_document_path: Optional[str] = None
    credential_document_name: Optional[str] = None
    credential_document_mime: Optional[str] = None
    submitted_at: Optional[datetime] = Field(default=None, index=True)
    reviewed_at: Optional[datetime] = None
    reviewed_by_user_id: Optional[int] = None
    rejection_reason: Optional[str] = None
    created_at: datetime = Field(default_factory=_utcnow_naive, index=True)
    updated_at: datetime = Field(default_factory=_utcnow_naive, index=True)


class ExpertProfile(SQLModel, table=True):
    """Uzmandan Destek Al için doğrulanabilir profesyonel profil."""
    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: int = Field(index=True, unique=True)
    specialty: str = Field(index=True)
    academic_title: Optional[str] = Field(default=None, index=True)
    institution: Optional[str] = None
    bio: Optional[str] = None
    orcid_url: Optional[str] = None
    publications_text: Optional[str] = None
    consultation_price: int = 0
    availability: str = Field(default="PASSIVE", index=True)
    # True only while BUSY was set automatically because open-case capacity was full.
    # Manual, timeout, policy and admin availability changes must clear this marker.
    capacity_auto_busy: bool = Field(default=False, index=True)
    max_active_cases: int = 5
    phone: Optional[str] = Field(default=None, index=True)
    phone_verified: bool = False
    credential_document_path: Optional[str] = None
    credential_document_name: Optional[str] = None
    credential_document_mime: Optional[str] = None
    identity_verified: bool = False
    specialty_verified: bool = False
    academic_title_verified: bool = False
    # identity_verified eski sürümlerle veritabanı uyumluluğu için tutulur; uzman
    # yetkilendirmesinde kullanılmaz. Tek doğrulama, e-Devlet mesleki belgesinin
    # yönetici tarafından incelenmesidir.
    application_status: str = Field(default="SUBMITTED", index=True)
    verification_status: str = Field(default="PENDING", index=True)
    application_reviewed_at: Optional[datetime] = Field(default=None, index=True)
    verified_at: Optional[datetime] = Field(default=None, index=True)
    created_at: datetime = Field(default_factory=_utcnow_naive)
    updated_at: datetime = Field(default_factory=_utcnow_naive)


class ExpertTrustedDevice(SQLModel, table=True):
    """Mobil uzman hesabında doğrulanmış cihaz kaydı. Ham donanım kimliği tutulmaz."""
    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: int = Field(index=True)
    device_key_hash: str = Field(index=True)
    device_name: Optional[str] = None
    platform: Optional[str] = None
    public_key: Optional[str] = None
    is_active: bool = True
    verified_at: datetime = Field(default_factory=_utcnow_naive)
    last_seen_at: datetime = Field(default_factory=_utcnow_naive, index=True)
    revoked_at: Optional[datetime] = None

class ExpertDeviceChallenge(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: int = Field(index=True)
    device_key_hash: str = Field(index=True)
    # Cihaz doğrulama challenge'ının herkese açık adresi; hem web /verify-email
    # formu hem mobil verify ucu bu token ile challenge'ı bulur. Nullable ve
    # idempotent migrasyonla eklenir (create_all mevcut tabloya kolon eklemez).
    public_token: Optional[str] = Field(default=None, index=True, unique=True)
    device_name: Optional[str] = None
    platform: Optional[str] = None
    public_key: Optional[str] = None
    code_hash: str
    expires_at: datetime = Field(index=True)
    attempts: int = 0
    used_at: Optional[datetime] = None
    created_at: datetime = Field(default_factory=_utcnow_naive, index=True)

class ExpertPolicyState(SQLModel, table=True):
    """Uzmanın vaka kabul kuralları, otomatik kısıtlaması ve kural onayı."""
    id: Optional[int] = Field(default=None, primary_key=True)
    expert_user_id: int = Field(index=True, unique=True)
    rules_version: str = "2026-09-v1"
    rules_accepted_at: Optional[datetime] = Field(default=None, index=True)
    new_case_blocked_until: Optional[datetime] = Field(default=None, index=True)
    block_reason: Optional[str] = None
    updated_at: datetime = Field(default_factory=_utcnow_naive)


class DisputeAccessAudit(SQLModel, table=True):
    """Sorun/itiraz içeriğine yapılan yetkili erişimlerin değiştirilemez denetim kaydı."""
    id: Optional[int] = Field(default=None, primary_key=True)
    case_id: int = Field(index=True)
    admin_user_id: int = Field(index=True)
    action: str = Field(default="VIEW", index=True)
    created_at: datetime = Field(default_factory=_utcnow_naive, index=True)


class ConsultationCase(SQLModel, table=True):
    """Hekimler arası vaka danışmanlığı; Dental AI analizi bu kayda dahil edilmez."""
    id: Optional[int] = Field(default=None, primary_key=True)
    requester_user_id: int = Field(index=True)
    expert_user_id: int = Field(index=True)
    patient_id: Optional[int] = Field(default=None, index=True)
    specialty: str = Field(index=True)
    tooth_region: Optional[str] = None
    clinical_summary: str
    requester_opinion: Optional[str] = None
    question: str
    status: str = Field(default="REQUESTED", index=True)
    price_amount: int = 0
    requested_at: datetime = Field(default_factory=_utcnow_naive, index=True)
    expert_response_deadline: datetime = Field(index=True)
    proposed_start_minutes: Optional[int] = None
    proposed_start_label: Optional[str] = None
    proposed_at: Optional[datetime] = None
    requester_decision_deadline: Optional[datetime] = Field(default=None, index=True)
    requester_accepted_at: Optional[datetime] = None
    consultation_start_deadline: Optional[datetime] = Field(default=None, index=True)
    expert_started_at: Optional[datetime] = None
    expert_completed_at: Optional[datetime] = None
    requester_completed_at: Optional[datetime] = None
    completed_at: Optional[datetime] = Field(default=None, index=True)
    chat_retention_started_at: Optional[datetime] = None
    messages_deleted_at: Optional[datetime] = None
    dispute_opened_at: Optional[datetime] = None
    completion_confirmation_deadline: Optional[datetime] = Field(default=None, index=True)
    urgency: str = "NORMAL"
    expert_proposal_note: Optional[str] = None


class ConsultationDeadlineJob(SQLModel, table=True):
    """Durable PostgreSQL-backed queue for consultation deadline work."""
    id: Optional[int] = Field(default=None, primary_key=True)
    case_id: int = Field(index=True)
    job_type: str = Field(index=True)
    run_at: datetime = Field(index=True)
    dedup_key: str = Field(index=True, unique=True)
    status: str = Field(default="PENDING", index=True)
    attempts: int = 0
    last_error: Optional[str] = None
    created_at: datetime = Field(default_factory=_utcnow_naive)
    completed_at: Optional[datetime] = None


class ExpertAvailabilityWatch(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: int = Field(index=True)
    specialty: str = Field(index=True)
    is_active: bool = True
    created_at: datetime = Field(default_factory=_utcnow_naive)


class ConsultationCaseMedia(SQLModel, table=True):
    """Vakaya açıkça seçilerek eklenen klinik medya; kapsamlı hasta erişimi vermez."""
    id: Optional[int] = Field(default=None, primary_key=True)
    case_id: int = Field(index=True)
    patient_media_id: int = Field(index=True)
    added_by_user_id: int = Field(index=True)
    created_at: datetime = Field(default_factory=_utcnow_naive)


class ConsultationPayment(SQLModel, table=True):
    """Ödeme sağlayıcısı entegrasyonu için sunucu tarafı durum kaydı; kart verisi tutulmaz."""
    id: Optional[int] = Field(default=None, primary_key=True)
    case_id: int = Field(index=True, unique=True)
    provider: Optional[str] = None
    provider_transaction_id: Optional[str] = Field(default=None, index=True)
    amount: int
    platform_fee_rate: int = 20
    status: str = Field(default="NOT_STARTED", index=True)
    created_at: datetime = Field(default_factory=_utcnow_naive)
    updated_at: datetime = Field(default_factory=_utcnow_naive)


class ExpertReview(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    case_id: int = Field(index=True, unique=True)
    reviewer_user_id: int = Field(index=True)
    expert_user_id: int = Field(index=True)
    rating: int
    comment: Optional[str] = None
    created_at: datetime = Field(default_factory=_utcnow_naive, index=True)


class ConsultationInboxState(SQLModel, table=True):
    """Kullanıcıya özel gelen kutusu durumu. Sohbeti diğer taraftan silmez."""
    id: Optional[int] = Field(default=None, primary_key=True)
    case_id: int = Field(index=True)
    user_id: int = Field(index=True)
    last_read_at: Optional[datetime] = Field(default=None, index=True)
    deleted_at: Optional[datetime] = Field(default=None, index=True)
    recover_until: Optional[datetime] = Field(default=None, index=True)
    created_at: datetime = Field(default_factory=_utcnow_naive)


class UserBlock(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    blocker_user_id: int = Field(index=True)
    blocked_user_id: int = Field(index=True)
    created_at: datetime = Field(default_factory=_utcnow_naive, index=True)

class UserReport(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    reporter_user_id: int = Field(index=True)
    reported_user_id: int = Field(index=True)
    case_id: Optional[int] = Field(default=None, index=True)
    reason: str
    detail: Optional[str] = None
    status: str = Field(default="OPEN", index=True)
    created_at: datetime = Field(default_factory=_utcnow_naive, index=True)

class E2EEDeviceKey(SQLModel, table=True):
    """Public device identity key; private key never leaves the client."""
    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: int = Field(index=True)
    device_id: str = Field(index=True, unique=True)
    algorithm: str = Field(default="X25519")
    public_key: str
    key_version: str = Field(default="v1", index=True)
    created_at: datetime = Field(default_factory=_utcnow_naive, index=True)
    revoked_at: Optional[datetime] = Field(default=None, index=True)


class ConsultationMessage(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    case_id: int = Field(index=True)
    sender_user_id: int = Field(index=True)
    message_type: str = Field(default="TEXT", index=True)
    content: Optional[str] = None
    e2ee_ciphertext: Optional[str] = None
    e2ee_ephemeral_public_key: Optional[str] = None
    e2ee_key_version: Optional[str] = Field(default=None, index=True)
    media_path: Optional[str] = None
    annotation_json: Optional[str] = None
    reply_to_message_id: Optional[int] = Field(default=None, index=True)
    original_media_path: Optional[str] = None
    created_at: datetime = Field(default_factory=_utcnow_naive, index=True)


class ConsultationMessageReceipt(SQLModel, table=True):
    """Compact per-sender idempotency receipt; stores only a digest and message ID."""
    case_id: int = Field(primary_key=True)
    sender_user_id: int = Field(primary_key=True)
    client_message_id: str = Field(primary_key=True, max_length=96)
    payload_hash: str = Field(max_length=64)
    message_id: int
    created_at: datetime = Field(default_factory=_utcnow_naive)


def _normalize_consultation_client_message_id(value: Optional[str]) -> Optional[str]:
    key = str(value or "").strip()
    if not key:
        return None
    if not re.fullmatch(r"[A-Za-z0-9_-]{16,96}", key):
        raise HTTPException(status_code=422, detail="Geçersiz mesaj istek anahtarı.")
    return key


def _consultation_message_payload_hash(
    case_id: int, sender_user_id: int, message_type: str, content: Optional[str],
    reply_to_message_id: Optional[int], raw_bytes: Optional[bytes] = None,
    caption: Optional[str] = None,
) -> str:
    payload = {
        "case_id": case_id,
        "sender_user_id": sender_user_id,
        "message_type": message_type,
        "content": "" if raw_bytes is not None else (content or ""),
        "reply_to_message_id": reply_to_message_id,
        "media_sha256": hashlib.sha256(raw_bytes).hexdigest() if raw_bytes is not None else None,
    }
    # Only captioned (native text+attachment) sends enter the hash; legacy
    # receipt payloads keep byte-identical hashes for replay compatibility.
    caption_value = (caption or "").strip()[:4000]
    if caption_value:
        payload["caption"] = caption_value
    encoded = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def _consultation_message_payload(case: ConsultationCase, message: ConsultationMessage, client_message_id: Optional[str]):
    return {
        "id": message.id,
        "sender_user_id": message.sender_user_id,
        "message_type": message.message_type,
        "content": message.content,
        "media_url": f"/expert-support/cases/{case.id}/message-media/{message.id}" if message.media_path else None,
        "reply_to_message_id": message.reply_to_message_id,
        "created_at": message.created_at.isoformat(),
        "client_message_id": client_message_id,
        "has_media": bool(message.media_path),
    }


def _consultation_message_receipt_replay(
    session: Session, case: ConsultationCase, sender_user_id: int,
    client_message_id: Optional[str], payload_hash: str,
):
    if not client_message_id:
        return None, None
    receipt = session.exec(select(ConsultationMessageReceipt).where(
        ConsultationMessageReceipt.case_id == case.id,
        ConsultationMessageReceipt.sender_user_id == sender_user_id,
        ConsultationMessageReceipt.client_message_id == client_message_id,
    )).first()
    if not receipt:
        return None, None
    if not hmac.compare_digest(receipt.payload_hash, payload_hash):
        return None, ("Bu mesaj anahtarı farklı içerik için kullanılmış.", 409)
    message = session.get(ConsultationMessage, receipt.message_id)
    if not message or message.case_id != case.id or message.sender_user_id != sender_user_id:
        return None, ("Bu mesajın saklama süresi sona ermiş.", 410)
    return _consultation_message_payload(case, message, client_message_id), None


class ConsultationMediaDeletion(SQLModel, table=True):
    """Committed outbox: retry attachment removal after message deletion commits."""
    id: Optional[int] = Field(default=None, primary_key=True)
    case_id: int = Field(index=True)
    reference: str


class ConsultationEvent(SQLModel, table=True):
    """Performans ve uyuşmazlık incelemesi için değiştirilemez zaman çizgisi kaydı."""
    id: Optional[int] = Field(default=None, primary_key=True)
    case_id: int = Field(index=True)
    actor_user_id: Optional[int] = Field(default=None, index=True)
    event_type: str = Field(index=True)
    metadata_json: Optional[str] = None
    created_at: datetime = Field(default_factory=_utcnow_naive, index=True)


class RealtimeEvent(SQLModel, table=True):
    """Per-user durable event log used by web/mobile realtime synchronization."""
    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: int = Field(index=True)
    event_type: str = Field(index=True)
    entity_type: Optional[str] = Field(default=None, index=True)
    entity_id: Optional[str] = Field(default=None, index=True)
    payload_json: Optional[str] = None
    created_at: datetime = Field(default_factory=_utcnow_naive, index=True)


class ClinicalRecord(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    clinical_id: str = Field(index=True)
    topic: str
    clinical_question: str
    claim: str
    evidence_grade: str = "UNASSESSED"
    consensus_status: str = "UNASSESSED"
    ai_use: str = "NOT_DEFINED"
    safety_notes: Optional[str] = None


class StudyCourse(SQLModel, table=True):
    """Kullanıcıya ait akademik ders klasörü."""
    id: Optional[int] = Field(default=None, primary_key=True)
    owner_user_id: int = Field(index=True)
    title: str = Field(index=True)
    description: Optional[str] = None
    created_at: datetime = Field(default_factory=_utcnow_naive)
    updated_at: datetime = Field(default_factory=_utcnow_naive, index=True)


class StudyMaterial(SQLModel, table=True):
    """Bir ders altındaki özel PDF veya görsel not dosyası."""
    id: Optional[int] = Field(default=None, primary_key=True)
    course_id: int = Field(index=True)
    owner_user_id: int = Field(index=True)
    original_filename: str
    display_name: str
    stored_filename: str = Field(index=True)
    file_path: str
    material_type: str = Field(index=True)
    mime_type: str
    size_bytes: int
    gemini_file_name: Optional[str] = None
    gemini_file_uri: Optional[str] = None
    gemini_file_expires_at: Optional[datetime] = None
    created_at: datetime = Field(default_factory=_utcnow_naive, index=True)
    # Academic AI V2 visibility contract. V1 ignores these fields until the
    # durable worker is enabled behind its feature flag.
    index_status: str = Field(default="LEGACY", index=True)
    active_index_version: Optional[str] = Field(default=None, index=True)
    building_index_version: Optional[str] = Field(default=None, index=True)
    index_error: Optional[str] = None
    deleted_at: Optional[datetime] = Field(default=None, index=True)


class AcademicPdfRevision(SQLModel, table=True):
    """Kullanıcının düzenlediği AI üretimi PDF sürümü; orijinal cevap içeriği dokunulmaz."""
    id: Optional[int] = Field(default=None, primary_key=True)
    owner_user_id: int = Field(index=True)
    course_id: int = Field(index=True)
    message_id: int = Field(index=True)
    content: str
    images_json: str = Field(default='[]')
    created_at: datetime = Field(default_factory=_utcnow_naive, index=True)
    updated_at: datetime = Field(default_factory=_utcnow_naive)


class StudyChatMessage(SQLModel, table=True):
    """Ders bazlı çok turlu Akademik AI sohbet geçmişi."""
    id: Optional[int] = Field(default=None, primary_key=True)
    course_id: int = Field(index=True)
    owner_user_id: int = Field(index=True)
    role: str = Field(index=True)
    content: str
    source_ids_json: Optional[str] = None
    source_evidence_json: Optional[str] = None
    mode: str = "NOTES_PLUS"
    created_at: datetime = Field(default_factory=_utcnow_naive, index=True)


class ScheduleEvent(SQLModel, table=True):
    """Kullanıcının ders, randevu, görev ve klinik program kayıtları.

    Tarihler UTC olarak saklanır. timezone_name alanı, ileride Android/iOS
    bildirimlerinin doğru yerel saate kurulabilmesi için kayıtla birlikte tutulur.
    """
    # Native create retries use the event row itself as a durable receipt. Web
    # events leave both fields NULL; the unique owner/key pair permits many NULLs.
    __table_args__ = (
        Index("uq_scheduleevent_owner_client_request", "owner_user_id",
              "client_request_hash", unique=True),
        # Program reads are owner-scoped. Composite indexes avoid scanning all
        # of one owner's historical rows for a bounded calendar or snapshot page.
        Index("ix_scheduleevent_owner_start_at", "owner_user_id", "start_at"),
        Index("ix_scheduleevent_owner_created_at", "owner_user_id", "created_at"),
        Index("ix_scheduleevent_owner_updated_at", "owner_user_id", "updated_at"),
    )
    id: Optional[int] = Field(default=None, primary_key=True)
    owner_user_id: int = Field(index=True)
    event_type: str = Field(index=True)
    title: str
    start_at: datetime = Field(index=True)
    end_at: Optional[datetime] = None
    patient_id: Optional[int] = Field(default=None, index=True)
    location: Optional[str] = None
    notes: Optional[str] = None
    status: str = Field(default="ACTIVE", index=True)
    reminder_minutes: Optional[int] = 30
    notification_enabled: bool = True
    recurrence_rule: str = "NONE"
    recurrence_until: Optional[str] = None
    timezone_name: str = "Europe/Istanbul"
    created_at: datetime = Field(default_factory=_utcnow_naive)
    updated_at: datetime = Field(default_factory=_utcnow_naive)
    client_request_hash: Optional[str] = None
    client_payload_hash: Optional[str] = None


class ProgramReminderJob(SQLModel, table=True):
    """Durable occurrence-specific queue for Program reminders."""
    __table_args__ = (
        # The worker claims due jobs in run_at order and cancels jobs by event
        # or owner. Keep these hot paths indexable as the durable queue grows.
        # The reminder worker and wakeup query only read PENDING rows. A partial
        # ordered index excludes terminal history and avoids scanning old DONE rows
        # before the first due reminder when LIMIT is used.
        Index(
            "ix_programreminderjob_pending_run_at",
            "run_at",
            postgresql_where=text("status = 'PENDING'"),
            sqlite_where=text("status = 'PENDING'"),
        ),
        Index("ix_programreminderjob_event_status", "schedule_event_id", "status"),
        Index("ix_programreminderjob_owner_status", "owner_user_id", "status"),
    )
    id: Optional[int] = Field(default=None, primary_key=True)
    schedule_event_id: int = Field(index=True)
    owner_user_id: int = Field(index=True)
    occurrence_start_at: datetime = Field(index=True)
    run_at: datetime
    reminder_minutes: int
    event_updated_at: datetime
    dedup_key: str = Field(index=True, unique=True)
    status: str = Field(default="PENDING", index=True)
    attempts: int = 0
    last_error: Optional[str] = None
    created_at: datetime = Field(default_factory=_utcnow_naive)
    completed_at: Optional[datetime] = None


PROFESSIONAL_TITLES = {
    "Öğrenci",
    "Diş Hekimi",
    "Uzman Diş Hekimi",
    "Asistan / Araştırma Görevlisi",
    "Dr. Öğr. Üyesi",
    "Doç. Dr.",
    "Prof. Dr.",
}

PROGRAM_EVENT_TYPES = {
    "APPOINTMENT": "Hasta / Randevu",
    "CLASS": "Ders",
    "CLINIC": "Klinik / Pratik",
    "EXAM": "Sınav",
    "ASSIGNMENT": "Ödev",
    "THESIS": "Tez",
    "MEETING": "Toplantı",
    "TASK": "Görev",
    "PERSONAL": "Kişisel",
}

PROGRAM_TYPE_ICONS = {
    "APPOINTMENT": "tooth",
    "CLASS": "book",
    "CLINIC": "clinic",
    "EXAM": "exam",
    "ASSIGNMENT": "assignment",
    "THESIS": "thesis",
    "MEETING": "meeting",
    "TASK": "task",
    "PERSONAL": "personal",
}

REMINDER_OPTIONS = {0, 15, 30, 60, 120, 1440}
RECURRENCE_OPTIONS = {"NONE", "WEEKLY"}

_program_reminder_wakeup = LoopWakeup()
PROGRAM_REMINDER_RECOVERY_SECONDS = 300
PROGRAM_REMINDER_BATCH_SIZE = 100
PROGRAM_REMINDER_RETENTION_DAYS = 30
_program_reminder_last_cleanup: Optional[datetime] = None
PG_PROGRAM_REMINDER_CHANNEL = "dentalai_program_reminders"


def _wake_program_reminder_worker() -> None:
    _program_reminder_wakeup.set()


def _program_occurrence_key(event_id: int, occurrence_start_at: datetime, reminder_minutes: int) -> str:
    return f"program-reminder:{event_id}:{occurrence_start_at.isoformat()}:{reminder_minutes}"


def _next_program_occurrence_utc(event: ScheduleEvent, after_utc: Optional[datetime] = None) -> Optional[datetime]:
    if event.status != "ACTIVE" or not event.notification_enabled or event.reminder_minutes is None:
        return None
    anchor = event.start_at
    after = after_utc or _utcnow_naive()
    if event.recurrence_rule != "WEEKLY":
        return anchor if anchor - timedelta(minutes=event.reminder_minutes) >= after else None

    current = anchor
    grace_after = after
    if current < grace_after:
        delta = grace_after - current
        weeks = max(0, delta.days // 7)
        current += timedelta(weeks=weeks)
        while current - timedelta(minutes=event.reminder_minutes) < grace_after:
            current += timedelta(weeks=1)
    if event.recurrence_until:
        try:
            until_local = date.fromisoformat(event.recurrence_until)
            current_local = _utc_to_local(current)
            if not current_local or current_local.date() > until_local:
                return None
        except ValueError:
            return None
    return current


def _enqueue_next_program_reminder(session: Session, event: ScheduleEvent, after_utc: Optional[datetime] = None) -> None:
    occurrence = _next_program_occurrence_utc(event, after_utc)
    if occurrence is None or event.reminder_minutes is None:
        return
    run_at = occurrence - timedelta(minutes=event.reminder_minutes)
    key = _program_occurrence_key(event.id, occurrence, event.reminder_minutes)
    existing = session.exec(
        select(ProgramReminderJob).where(ProgramReminderJob.dedup_key == key)
    ).first()
    if existing:
        # Editing title/location/notes can keep the same occurrence/reminder key.
        # _sync_program_reminder cancels the old pending snapshot first; revive
        # only that cancelled job with the current event snapshot. Never revive
        # DONE jobs, otherwise an already-delivered reminder could be sent twice.
        if existing.status == "CANCELLED":
            existing.owner_user_id = event.owner_user_id
            existing.occurrence_start_at = occurrence
            existing.run_at = run_at
            existing.reminder_minutes = event.reminder_minutes
            existing.event_updated_at = event.updated_at
            existing.status = "PENDING"
            existing.attempts = 0
            existing.last_error = None
            existing.completed_at = None
            session.add(existing)
            if engine.dialect.name == "postgresql":
                session.exec(text("SELECT pg_notify(:channel, :payload)").bindparams(
                    channel=PG_PROGRAM_REMINDER_CHANNEL, payload=str(event.id)
                ))
        return
    job = ProgramReminderJob(
        schedule_event_id=event.id,
        owner_user_id=event.owner_user_id,
        occurrence_start_at=occurrence,
        run_at=run_at,
        reminder_minutes=event.reminder_minutes,
        event_updated_at=event.updated_at,
        dedup_key=key,
    )
    try:
        with session.begin_nested():
            session.add(job)
            session.flush()
            if engine.dialect.name == "postgresql":
                session.exec(text("SELECT pg_notify(:channel, :payload)").bindparams(
                    channel=PG_PROGRAM_REMINDER_CHANNEL, payload=str(event.id)
                ))
    except IntegrityError:
        if session.exec(select(ProgramReminderJob.id).where(ProgramReminderJob.dedup_key == key)).first():
            return
        raise


def _backfill_program_reminder_jobs() -> None:
    """Ensure active pre-queue Program records have their next durable reminder."""
    now = _utcnow_naive()
    with Session(engine, expire_on_commit=False) as session:
        if engine.dialect.name == "postgresql":
            session.exec(text("SELECT pg_advisory_xact_lock(824260927)"))
        events = session.exec(select(ScheduleEvent).where(
            ScheduleEvent.status == "ACTIVE",
            ScheduleEvent.notification_enabled == True,
            ScheduleEvent.reminder_minutes != None,
        )).all()
        for event in events:
            pending_jobs = session.exec(select(ProgramReminderJob).where(
                ProgramReminderJob.schedule_event_id == event.id,
                ProgramReminderJob.status == "PENDING",
            )).all()
            owner = session.get(User, event.owner_user_id)
            if not owner or not owner.is_active:
                for pending in pending_jobs:
                    pending.status = "CANCELLED"
                    pending.completed_at = now
                    session.add(pending)
                continue
            has_current_pending = False
            for pending in pending_jobs:
                if _program_reminder_is_current(event, pending):
                    # Keep overdue durable work pending: the worker must recover
                    # it after a restart instead of startup silently discarding it.
                    has_current_pending = True
                else:
                    pending.status = "CANCELLED"
                    pending.completed_at = now
                    session.add(pending)
            if not has_current_pending:
                _enqueue_next_program_reminder(session, event, now)
        session.commit()


def _cancel_pending_program_reminders(session: Session, event_id: int) -> None:
    now = _utcnow_naive()
    for job in session.exec(select(ProgramReminderJob).where(
        ProgramReminderJob.schedule_event_id == event_id,
        ProgramReminderJob.status == "PENDING",
    )).all():
        job.status = "CANCELLED"
        job.completed_at = now
        session.add(job)


def _sync_program_reminder(session: Session, event: ScheduleEvent) -> None:
    _cancel_pending_program_reminders(session, event.id)
    _enqueue_next_program_reminder(session, event)


def _cancel_user_program_reminders(session: Session, user_id: int) -> None:
    """Cancel queued Program reminders when an account can no longer receive them."""
    now = _utcnow_naive()
    for job in session.exec(select(ProgramReminderJob).where(
        ProgramReminderJob.owner_user_id == user_id,
        ProgramReminderJob.status == "PENDING",
    )).all():
        job.status = "CANCELLED"
        job.completed_at = now
        session.add(job)


def _restore_user_program_reminders(session: Session, user_id: int) -> None:
    """Rebuild the next valid reminder after an account is re-enabled."""
    events = session.exec(select(ScheduleEvent).where(
        ScheduleEvent.owner_user_id == user_id,
        ScheduleEvent.status == "ACTIVE",
        ScheduleEvent.notification_enabled == True,
        ScheduleEvent.reminder_minutes != None,
    )).all()
    now = _utcnow_naive()
    for event in events:
        occurrence = _next_program_occurrence_utc(event, now)
        if occurrence is None or event.reminder_minutes is None:
            continue
        key = _program_occurrence_key(event.id, occurrence, event.reminder_minutes)
        cancelled = session.exec(select(ProgramReminderJob).where(
            ProgramReminderJob.dedup_key == key,
            ProgramReminderJob.status == "CANCELLED",
        )).first()
        if cancelled and _program_reminder_is_current(event, cancelled):
            cancelled.status = "PENDING"
            cancelled.attempts = 0
            cancelled.last_error = None
            cancelled.completed_at = None
            cancelled.run_at = occurrence - timedelta(minutes=event.reminder_minutes)
            session.add(cancelled)
            if engine.dialect.name == "postgresql":
                session.exec(text("SELECT pg_notify(:channel, :payload)").bindparams(
                    channel=PG_PROGRAM_REMINDER_CHANNEL, payload=str(event.id)
                ))
        else:
            _enqueue_next_program_reminder(session, event, now)

try:
    APP_TIMEZONE = ZoneInfo("Europe/Istanbul")
except Exception:
    APP_TIMEZONE = timezone(timedelta(hours=3))


def _local_to_utc(value: str) -> datetime:
    local_dt = datetime.strptime(value, "%Y-%m-%dT%H:%M")
    aware_local = local_dt.replace(tzinfo=APP_TIMEZONE)
    return aware_local.astimezone(timezone.utc).replace(tzinfo=None)


def _utc_to_local(value: Optional[datetime]) -> Optional[datetime]:
    if not value:
        return None
    aware_utc = value.replace(tzinfo=timezone.utc)
    return aware_utc.astimezone(APP_TIMEZONE).replace(tzinfo=None)


def _date_to_local_start(value: date) -> datetime:
    return datetime.combine(value, time.min)


def _date_to_local_end(value: date) -> datetime:
    return datetime.combine(value, time.max)


def _professional_group(title: Optional[str]) -> str:
    if title == "Öğrenci":
        return "STUDENT"
    if title == "Asistan / Araştırma Görevlisi":
        return "ASSISTANT"
    if title in {"Dr. Öğr. Üyesi", "Doç. Dr.", "Prof. Dr."}:
        return "ACADEMIC"
    return "DENTIST"


def _dashboard_actions(title: Optional[str]):
    group = _professional_group(title)
    actions = {
        "new_patient": {"key": "new_patient", "label": "Yeni Hasta", "href": "/patients/new", "hint": "Hasta kaydı oluştur"},
        "ai": {"key": "ai", "label": "Dental AI", "href": "/analysis/new", "hint": "Yeni analiz başlat"},
        "tooth": {"key": "tooth", "label": "Diş Şeması", "href": "/tooth-charts", "hint": "Kayıtlı şemalara ulaş"},
        "program": {"key": "program", "label": "Programım", "href": "/program", "hint": "Ders ve randevular"},
        "appointment": {"key": "appointment", "label": "Randevu Ekle", "href": "/program/new?type=APPOINTMENT", "hint": "Hasta randevusu oluştur"},
        "patients": {"key": "patients", "label": "Hastalar", "href": "/patients", "hint": "Hasta listesini aç"},
        "notes": {"key": "notes", "label": "Notlarım", "href": "/notes", "hint": "Ders notları ve Akademik AI"},
    }
    # Dental AI ana ekranda ayrı, belirgin bir analiz çağrısı olarak gösterilir.
    # Hızlı Başlangıç alanı bu yüzden tamamlayıcı günlük araçlara ayrılır.
    if group == "STUDENT":
        order = ["new_patient", "notes", "patients", "tooth"]
    elif group == "ASSISTANT":
        order = ["program", "patients", "appointment", "tooth"]
    elif group == "ACADEMIC":
        order = ["program", "patients", "appointment", "tooth"]
    else:
        order = ["new_patient", "appointment", "patients", "tooth"]
    return [actions[key] for key in order]


def _dashboard_copy(title: Optional[str]):
    group = _professional_group(title)
    if group == "STUDENT":
        return {"eyebrow": "Öğrenci çalışma alanı", "subtitle": "Derslerinizi, klinik pratiğinizi, hastalarınızı ve Dental AI araçlarını tek yerden takip edin."}
    if group == "ASSISTANT":
        return {"eyebrow": "Asistan çalışma alanı", "subtitle": "Klinik, ders, tez, görev ve hastalarınızı tek akışta yönetin."}
    if group == "ACADEMIC":
        return {"eyebrow": "Akademik çalışma alanı", "subtitle": "Ders, hasta, klinik ve akademik programınızı günlük akışta takip edin."}
    return {"eyebrow": "Klinik çalışma alanı", "subtitle": "Randevularınızı, hastalarınızı ve Dental AI araçlarını hızlıca yönetin."}


def _dashboard_greeting(local_now: datetime) -> str:
    """Ana ekranda kısa, mesleki unvandan bağımsız selamlama üretir."""
    hour = local_now.hour
    if 5 <= hour < 12:
        return "Günaydın"
    if 18 <= hour or hour < 5:
        return "İyi akşamlar"
    return "Merhaba"


def _normalize_patient_name(value: Optional[str]) -> str:
    return " ".join((value or "").strip().casefold().split())


def _normalize_patient_phone(value: Optional[str]) -> str:
    digits = re.sub(r"\D", "", value or "")
    if len(digits) == 12 and digits.startswith("90"):
        digits = "0" + digits[2:]
    elif len(digits) == 10 and digits.startswith("5"):
        digits = "0" + digits
    return digits


def _canonical_registration_email(value: str) -> str:
    """Normalize mailbox aliases for duplicate and deleted-account checks."""

    email = (value or "").strip().casefold()
    local, separator, domain = email.rpartition("@")
    if not separator or not local or not domain:
        return email
    if domain in {"gmail.com", "googlemail.com"}:
        local = local.split("+", 1)[0].replace(".", "")
        domain = "gmail.com"
    return f"{local}@{domain}"


def _deleted_email_fingerprint(value: str) -> str:
    secret = (
        os.getenv("ACCOUNT_BLOCKLIST_SECRET")
        or os.getenv("ADMIN_BOOTSTRAP_TOKEN")
        or "dental-ai-local-blocklist-key"
    )
    canonical = _canonical_registration_email(value)
    return hmac.new(
        secret.encode("utf-8"),
        canonical.encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()


def _email_is_permanently_blocked(session: Session, email: str) -> bool:
    fingerprint = _deleted_email_fingerprint(email)
    return session.exec(
        select(DeletedAccountEmail).where(
            DeletedAccountEmail.email_fingerprint == fingerprint
        )
    ).first() is not None


def _find_duplicate_patient(
    session: Session,
    owner_user_id: int,
    first_name: str,
    last_name: str,
    birth_date: Optional[str],
    age: Optional[int],
    phone: Optional[str],
):
    """Find the strongest duplicate candidate without loading the owner's full patient table."""
    wanted_first = _normalize_patient_name(first_name)
    wanted_last = _normalize_patient_name(last_name)
    wanted_phone = _normalize_patient_phone(phone)

    # Exact stored values are the fast path. A bounded recent-candidate fallback preserves
    # the existing normalization behavior for older records with formatting differences.
    filters = []
    if phone:
        filters.append(Patient.phone == phone)
    if birth_date:
        filters.append(
            (Patient.first_name == first_name)
            & (Patient.last_name == last_name)
            & (Patient.birth_date == birth_date)
        )
    if age is not None:
        filters.append(
            (Patient.first_name == first_name)
            & (Patient.last_name == last_name)
            & (Patient.age == age)
        )

    candidates_by_id = {}
    if filters:
        candidate_query = select(Patient).where(
            Patient.owner_user_id == owner_user_id,
            filters[0] if len(filters) == 1 else sa_or(*filters),
        ).order_by(Patient.id.desc())
        for patient in session.exec(candidate_query).all():
            candidates_by_id[patient.id] = patient

    # If the exact fast path found nothing, preserve legacy normalization by falling
    # back to the original full owner-scoped scan. This keeps duplicate decisions identical.
    if not candidates_by_id:
        for patient in session.exec(
            select(Patient)
            .where(Patient.owner_user_id == owner_user_id)
            .order_by(Patient.id.desc())
        ).all():
            candidates_by_id[patient.id] = patient

    matches = []
    for patient in candidates_by_id.values():
        score = 0
        reason = None
        existing_phone = _normalize_patient_phone(patient.phone)
        same_name = (
            _normalize_patient_name(patient.first_name) == wanted_first
            and _normalize_patient_name(patient.last_name) == wanted_last
        )
        if wanted_phone and existing_phone and wanted_phone == existing_phone:
            score = 100
            reason = "Telefon numarası eşleşiyor."
        if same_name and birth_date and patient.birth_date == birth_date and score < 98:
            score = 98
            reason = "Ad, soyad ve doğum tarihi eşleşiyor."
        elif same_name and age is not None and patient.age is not None and patient.age == age and score < 85:
            score = 85
            reason = "Ad, soyad ve yaş eşleşiyor."
        if score:
            matches.append((score, patient.id or 0, patient, reason))

    if not matches:
        return None, None
    matches.sort(key=lambda item: (item[0], item[1]), reverse=True)
    _, _, patient, reason = matches[0]
    return patient, reason

def _event_occurrences(event: ScheduleEvent, range_start: datetime, range_end: datetime):
    """Bir program kaydının belirtilen yerel tarih aralığındaki görünümlerini üretir."""
    anchor_start = _utc_to_local(event.start_at)
    anchor_end = _utc_to_local(event.end_at) if event.end_at else None
    if not anchor_start:
        return []

    duration = (anchor_end - anchor_start) if anchor_end else None
    until_date = None
    if event.recurrence_until:
        try:
            until_date = datetime.strptime(event.recurrence_until, "%Y-%m-%d").date()
        except ValueError:
            until_date = None

    starts = []
    if event.recurrence_rule == "WEEKLY":
        current = anchor_start
        if current < range_start:
            delta_days = (range_start.date() - current.date()).days
            weeks = max(0, delta_days // 7)
            current = current + timedelta(weeks=weeks)
            while current < range_start:
                current += timedelta(weeks=1)
        safety = 0
        while current <= range_end and safety < 60:
            if not until_date or current.date() <= until_date:
                starts.append(current)
            current += timedelta(weeks=1)
            safety += 1
    else:
        if anchor_start <= range_end and (anchor_end or anchor_start) >= range_start:
            starts.append(anchor_start)

    result = []
    for local_start in starts:
        local_end = local_start + duration if duration else None
        result.append({
            "id": event.id,
            "event_type": event.event_type,
            "type_label": PROGRAM_EVENT_TYPES.get(event.event_type, "Program"),
            "icon_key": PROGRAM_TYPE_ICONS.get(event.event_type, "task"),
            "title": event.title,
            "start_local": local_start,
            "end_local": local_end,
            "patient_id": event.patient_id,
            "location": event.location,
            "notes": event.notes,
            "status": event.status,
            "notification_enabled": event.notification_enabled,
            "reminder_minutes": event.reminder_minutes,
            "recurrence_rule": event.recurrence_rule,
            "is_recurring": event.recurrence_rule != "NONE",
        })
    return result


def _user_schedule_occurrences(
    session: Session,
    user_id: int,
    range_start: datetime,
    range_end: datetime,
    snapshot_at: Optional[datetime] = None,
    include_patient_details: bool = True,
):
    """Expand owner events; optionally freeze rows and skip unused patient hydration."""
    range_end_utc = (
        range_end.replace(tzinfo=APP_TIMEZONE)
        .astimezone(timezone.utc)
        .replace(tzinfo=None)
    )
    range_start_utc = range_start.replace(tzinfo=APP_TIMEZONE).astimezone(timezone.utc).replace(tzinfo=None)
    query = (
        select(ScheduleEvent)
        .where(ScheduleEvent.owner_user_id == user_id)
        .where(ScheduleEvent.status != "DELETED")
        .where(ScheduleEvent.start_at <= range_end_utc)
        .where(sa_or(ScheduleEvent.recurrence_rule == "WEEKLY", ScheduleEvent.start_at >= range_start_utc, ScheduleEvent.end_at >= range_start_utc))
        .where(
            sa_or(
                ScheduleEvent.recurrence_rule != "WEEKLY",
                ScheduleEvent.recurrence_until.is_(None),
                ScheduleEvent.recurrence_until == "",
                ScheduleEvent.recurrence_until >= range_start.date().isoformat(),
            )
        )
    )
    if snapshot_at is not None:
        # ScheduleEvent timestamps are stored as naive UTC values.
        query = query.where(ScheduleEvent.created_at <= snapshot_at).where(ScheduleEvent.updated_at <= snapshot_at)
    events = session.exec(query.order_by(ScheduleEvent.start_at)).all()

    occurrences = []
    for event in events:
        occurrences.extend(_event_occurrences(event, range_start, range_end))

    patient_map = {}
    if include_patient_details:
        patient_ids = {item["patient_id"] for item in occurrences if item.get("patient_id")}
        if patient_ids:
            patients = session.exec(
                select(Patient)
                .where(Patient.id.in_(patient_ids))
                .where(Patient.owner_user_id == user_id)
            ).all()
            patient_map = {patient.id: patient for patient in patients}

    for item in occurrences:
        item["patient"] = patient_map.get(item.get("patient_id")) if include_patient_details else None
    return sorted(occurrences, key=lambda item: item["start_local"])


def _dashboard_next_schedule_occurrence(
    session: Session,
    user_id: int,
    range_start: datetime,
    range_end: datetime,
):
    """Return only the next active dashboard occurrence without loading program history."""
    # Preserve seconds/microseconds from the dashboard clock. Formatting through
    # datetime-local would truncate them and could hide the real next event.
    range_start_utc = (
        range_start.replace(tzinfo=APP_TIMEZONE)
        .astimezone(timezone.utc)
        .replace(tzinfo=None)
    )
    range_end_utc = (
        range_end.replace(tzinfo=APP_TIMEZONE)
        .astimezone(timezone.utc)
        .replace(tzinfo=None)
    )

    # One-off events can be bounded fully in SQL.
    direct_events = session.exec(
        select(ScheduleEvent)
        .where(ScheduleEvent.owner_user_id == user_id)
        .where(ScheduleEvent.status == "ACTIVE")
        .where(ScheduleEvent.recurrence_rule == "NONE")
        .where(ScheduleEvent.start_at >= range_start_utc)
        .where(ScheduleEvent.start_at <= range_end_utc)
        .order_by(ScheduleEvent.start_at)
        .limit(1)
    ).all()

    # Weekly records may have an old anchor but a future occurrence, so only
    # recurring anchors that can still produce an occurrence need expansion.
    recurring_events = session.exec(
        select(ScheduleEvent)
        .where(ScheduleEvent.owner_user_id == user_id)
        .where(ScheduleEvent.status == "ACTIVE")
        .where(ScheduleEvent.recurrence_rule == "WEEKLY")
        .where(ScheduleEvent.start_at <= range_end_utc)
        .where(
            sa_or(
                ScheduleEvent.recurrence_until.is_(None),
                ScheduleEvent.recurrence_until == "",
                ScheduleEvent.recurrence_until >= range_start.date().isoformat(),
            )
        )
        .order_by(ScheduleEvent.start_at)
    ).all()

    candidates = []
    for event in [*direct_events, *recurring_events]:
        candidates.extend(_event_occurrences(event, range_start, range_end))

    if not candidates:
        return None

    next_event = min(candidates, key=lambda item: item["start_local"])
    patient_id = next_event.get("patient_id")
    next_event["patient"] = (
        session.exec(
            select(Patient)
            .where(Patient.id == patient_id)
            .where(Patient.owner_user_id == user_id)
        ).first()
        if patient_id
        else None
    )
    return next_event


def _program_dashboard_realtime_payload(session: Session, user_id: int) -> dict:
    """Small owner-scoped snapshot used to patch the dashboard without a follow-up GET."""
    local_now = datetime.now(APP_TIMEZONE).replace(tzinfo=None)
    next_event = _dashboard_next_schedule_occurrence(
        session, user_id, _date_to_local_start(local_now.date()), _date_to_local_end(local_now.date())
    )
    snapshot = None
    if next_event:
        patient = next_event.get("patient")
        snapshot = {
            "id": next_event["id"],
            "title": next_event["title"],
            "start_time": next_event["start_local"].strftime("%H:%M"),
            "type_label": next_event["type_label"],
            "patient_name": (
                f"{patient.first_name or ''} {patient.last_name or ''}".strip()
                if patient else ""
            ),
        }
    return {
        "payload_version": 1,
        "dashboard_event": snapshot,
        "dashboard_event_label": "Bugün",
    }


def _record_program_realtime_event(
    session: Session, user_id: int, event_type: str, event_id: Optional[int] = None
) -> RealtimeEvent:
    return _record_realtime_event(
        session,
        user_id,
        event_type,
        "schedule_event",
        event_id,
        _program_dashboard_realtime_payload(session, user_id),
    )


def _program_range(view: str, focus_date: date):
    view = view if view in {"today", "week", "month"} else "week"
    if view == "today":
        start_date = focus_date
        end_date = focus_date
        previous = focus_date - timedelta(days=1)
        following = focus_date + timedelta(days=1)
    elif view == "month":
        start_date = focus_date.replace(day=1)
        if start_date.month == 12:
            next_month = start_date.replace(year=start_date.year + 1, month=1)
        else:
            next_month = start_date.replace(month=start_date.month + 1)
        end_date = next_month - timedelta(days=1)
        previous = (start_date - timedelta(days=1)).replace(day=1)
        following = next_month
    else:
        start_date = focus_date
        end_date = focus_date + timedelta(days=6)
        previous = focus_date - timedelta(days=7)
        following = focus_date + timedelta(days=7)
    return (
        view,
        _date_to_local_start(start_date),
        _date_to_local_end(end_date),
        previous,
        following,
    )


PROGRAM_MONTH_NAMES = ("Ocak", "Şubat", "Mart", "Nisan", "Mayıs", "Haziran", "Temmuz", "Ağustos", "Eylül", "Ekim", "Kasım", "Aralık")


def _program_date_label(value: date, *, include_year: bool = False) -> str:
    label = f"{value.day} {PROGRAM_MONTH_NAMES[value.month - 1]}"
    return f"{label} {value.year}" if include_year else label


def _group_program_occurrences(occurrences):
    groups = []
    current = None
    day_names = ("Pazartesi", "Salı", "Çarşamba", "Perşembe", "Cuma", "Cumartesi", "Pazar")
    for item in occurrences:
        item_date = item["start_local"].date()
        if current is None or current["date"] != item_date:
            current = {
                "date": item_date,
                "label": f"{day_names[item_date.weekday()]}, {_program_date_label(item_date)}",
                "events": [],
            }
            groups.append(current)
        current["events"].append(item)
    return groups


def _program_week_days(focus_date: date):
    """Seven-day rolling window beginning on the selected day."""
    short_names = ("Pzt", "Sal", "Çar", "Per", "Cum", "Cmt", "Paz")
    return [
        {
            "date": focus_date + timedelta(days=index),
            "label": short_names[(focus_date + timedelta(days=index)).weekday()],
        }
        for index in range(7)
    ]


def _program_reminder_is_current(event: ScheduleEvent, job: ProgramReminderJob) -> bool:
    if event.owner_user_id != job.owner_user_id or event.status != "ACTIVE":
        return False
    if not event.notification_enabled or event.reminder_minutes is None:
        return False
    if event.reminder_minutes != job.reminder_minutes or event.updated_at != job.event_updated_at:
        return False
    if event.recurrence_rule == "NONE":
        return event.start_at == job.occurrence_start_at
    if event.recurrence_rule != "WEEKLY":
        return False
    delta = job.occurrence_start_at - event.start_at
    if delta.total_seconds() < 0 or delta.total_seconds() % timedelta(weeks=1).total_seconds() != 0:
        return False
    if event.recurrence_until:
        try:
            occurrence_local = _utc_to_local(job.occurrence_start_at)
            if not occurrence_local or occurrence_local.date() > date.fromisoformat(event.recurrence_until):
                return False
        except ValueError:
            return False
    return True


def _program_reminder_copy(event: ScheduleEvent, occurrence_start_at: datetime) -> tuple[str, str]:
    local_start = _utc_to_local(occurrence_start_at)
    when = local_start.strftime("%H:%M") if local_start else ""
    type_label = PROGRAM_EVENT_TYPES.get(event.event_type, "Program")
    title = event.title.strip() or type_label
    return title[:120], f"{when} · {type_label}" if when else type_label


def _process_program_reminder_job(session: Session, job: ProgramReminderJob, now: datetime) -> Optional[RealtimeEvent]:
    stmt = select(ScheduleEvent).where(ScheduleEvent.id == job.schedule_event_id)
    if engine.dialect.name == "postgresql":
        stmt = stmt.with_for_update()
    event = session.exec(stmt).first()
    if not event or not _program_reminder_is_current(event, job):
        return None
    owner = session.get(User, event.owner_user_id)
    if not owner or not owner.is_active:
        return None

    title, message = _program_reminder_copy(event, job.occurrence_start_at)
    _, realtime_event, _ = _notify_user(
        session,
        user_id=event.owner_user_id,
        notice_type="PROGRAM_REMINDER",
        title=title,
        message=message,
        related_type="schedule_event",
        related_id=event.id,
        dedup_key=job.dedup_key,
        target_url="/program",
    )
    if event.recurrence_rule == "WEEKLY":
        _enqueue_next_program_reminder(
            session, event, job.occurrence_start_at + timedelta(seconds=1)
        )
    return realtime_event


def _cleanup_program_reminder_jobs(now: datetime) -> None:
    cutoff = now - timedelta(days=PROGRAM_REMINDER_RETENTION_DAYS)
    with Session(engine) as s:
        s.exec(delete(ProgramReminderJob).where(
            ProgramReminderJob.status.in_({"DONE", "FAILED", "CANCELLED"}),
            ProgramReminderJob.completed_at != None,
            ProgramReminderJob.completed_at < cutoff,
        ))
        s.commit()


def _next_program_reminder_at() -> Optional[datetime]:
    with Session(engine) as s:
        return s.exec(select(ProgramReminderJob.run_at).where(
            ProgramReminderJob.status == "PENDING"
        ).order_by(ProgramReminderJob.run_at.asc()).limit(1)).first()


@offload
def _process_program_reminder_jobs() -> bool:
    now = _utcnow_naive()
    publish_events: list[RealtimeEvent] = []
    with Session(engine, expire_on_commit=False) as s:
        stmt = select(ProgramReminderJob).where(
            ProgramReminderJob.status == "PENDING",
            ProgramReminderJob.run_at <= now,
        ).order_by(ProgramReminderJob.run_at.asc()).limit(PROGRAM_REMINDER_BATCH_SIZE)
        if engine.dialect.name == "postgresql":
            stmt = stmt.with_for_update(skip_locked=True)
        jobs = s.exec(stmt).all()
        for job in jobs:
            try:
                with s.begin_nested():
                    realtime_event = _process_program_reminder_job(s, job, now)
                    job.status = "DONE"
                    job.completed_at = now
                    job.last_error = None
                    s.add(job)
                    s.flush()
                if realtime_event:
                    publish_events.append(realtime_event)
            except Exception as exc:
                job.attempts += 1
                job.last_error = str(exc)[:1000]
                if job.attempts >= 5:
                    job.status = "FAILED"
                    job.completed_at = now
                else:
                    job.run_at = now + timedelta(seconds=min(300, 5 * (2 ** (job.attempts - 1))))
                s.add(job)
                logger.exception("Program reminder job failed: %s", job.id)
        s.commit()
    for event in publish_events:
        on_loop(_publish_realtime_event, event)
    return len(jobs) >= PROGRAM_REMINDER_BATCH_SIZE


async def _program_reminder_worker() -> None:
    global _program_reminder_last_cleanup
    while True:
        try:
            now = _utcnow_naive()
            if _program_reminder_last_cleanup is None or now - _program_reminder_last_cleanup >= timedelta(hours=24):
                await run_in_threadpool(_cleanup_program_reminder_jobs, now)
                _program_reminder_last_cleanup = now
            while await _process_program_reminder_jobs():
                await asyncio.sleep(0)
            _program_reminder_wakeup.clear()
            next_at = await run_in_threadpool(_next_program_reminder_at)
            wait_seconds = PROGRAM_REMINDER_RECOVERY_SECONDS if next_at is None else max(
                0.05, min((next_at - _utcnow_naive()).total_seconds(), PROGRAM_REMINDER_RECOVERY_SECONDS)
            )
            if next_at and next_at <= _utcnow_naive():
                continue
            try:
                await asyncio.wait_for(_program_reminder_wakeup.wait(), timeout=wait_seconds)
            except asyncio.TimeoutError:
                pass
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.exception("Program reminder worker iteration failed")
            await asyncio.sleep(5)


def _owned_patient(session: Session, user: User, patient_id: Optional[int]):
    if not patient_id:
        return None
    patient = session.get(Patient, patient_id)
    if not patient:
        return None
    if user.role != "ADMIN" and patient.owner_user_id != user.id:
        return None
    if user.role == "ADMIN" and patient.owner_user_id not in {None, user.id}:
        return None
    return patient


def _owned_program_patient(session: Session, user: User, patient_id: Optional[int]):
    """Program records may only reference a patient in the user's private workspace."""
    if not patient_id:
        return None
    patient = session.get(Patient, patient_id)
    if not patient or patient.owner_user_id != user.id:
        return None
    return patient


def _validate_schedule_input(
    session: Session,
    user: User,
    event_type: str,
    title: str,
    start_at: str,
    end_at: str,
    patient_id: str,
    location: str,
    notes: str,
    reminder_minutes: str,
    notification_enabled: Optional[str],
    recurrence_rule: str,
    recurrence_until: str,
):
    event_type = event_type.strip().upper()
    title = title.strip()
    location = location.strip()
    notes = notes.strip()
    if len(location) > 160:
        return None, "Konum en fazla 160 karakter olabilir."
    if len(notes) > 2000:
        return None, "Notlar en fazla 2000 karakter olabilir."
    recurrence_rule = recurrence_rule.strip().upper() or "NONE"
    recurrence_until = recurrence_until.strip()

    if event_type not in PROGRAM_EVENT_TYPES:
        return None, "Geçerli bir program türü seçin."
    if len(title) < 2 or len(title) > 160:
        return None, "Başlık 2 ile 160 karakter arasında olmalıdır."

    try:
        start_utc = _local_to_utc(start_at)
    except (TypeError, ValueError):
        return None, "Başlangıç tarih ve saatini kontrol edin."

    end_utc = None
    if end_at.strip():
        try:
            end_utc = _local_to_utc(end_at)
        except (TypeError, ValueError):
            return None, "Bitiş tarih ve saatini kontrol edin."
        if end_utc < start_utc:
            return None, "Bitiş saati başlangıç saatinden önce olamaz."

    parsed_patient_id = None
    # Patient linkage only belongs to appointment/clinical records. A stale
    # hidden form value must not attach a patient to classes, exams or tasks.
    if event_type in {"APPOINTMENT", "CLINIC"} and patient_id.strip():
        try:
            parsed_patient_id = int(patient_id)
        except ValueError:
            return None, "Hasta seçimini kontrol edin."
        patient = _owned_program_patient(session, user, parsed_patient_id)
        if not patient:
            return None, "Bu hastayı program kaydına bağlama yetkiniz yok."

    reminder_raw = (reminder_minutes or "").strip().upper()
    reminder_disabled = reminder_raw == "NONE"
    if reminder_disabled:
        reminder_value = None
    else:
        try:
            reminder_value = int(reminder_raw)
        except (TypeError, ValueError):
            return None, "Hatırlatma süresini kontrol edin."
        if reminder_value not in REMINDER_OPTIONS:
            return None, "Hatırlatma süresi geçersiz."

    if recurrence_rule not in RECURRENCE_OPTIONS:
        return None, "Tekrarlama seçeneği geçersiz."

    if recurrence_rule == "NONE":
        # A hidden/stale end date must not survive after weekly recurrence is disabled.
        recurrence_until = ""
    elif recurrence_until:
        try:
            until = datetime.strptime(recurrence_until, "%Y-%m-%d").date()
        except ValueError:
            return None, "Tekrar bitiş tarihini kontrol edin."
        local_start = _utc_to_local(start_utc)
        if local_start and until < local_start.date():
            return None, "Tekrar bitiş tarihi başlangıç tarihinden önce olamaz."

    return {
        "event_type": event_type,
        "title": title,
        "start_at": start_utc,
        "end_at": end_utc,
        "patient_id": parsed_patient_id,
        "location": location or None,
        "notes": notes or None,
        "reminder_minutes": reminder_value,
        # The reminder selection is the single source of truth. Do not depend on
        # a second checkbox/hidden field that can drift out of sync.
        "notification_enabled": not reminder_disabled,
        "recurrence_rule": recurrence_rule,
        "recurrence_until": recurrence_until or None,
        "timezone_name": "Europe/Istanbul",
    }, None


STUDY_ALLOWED_EXTENSIONS = {".pdf", ".jpg", ".jpeg", ".png", ".webp"}
STUDY_IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp"}
STUDY_MAX_FILE_BYTES = 150 * 1024 * 1024
STUDY_MAX_UPLOAD_COUNT = 12
STUDY_AI_MAX_SOURCES = 20


def _owned_study_course(session: Session, user: User, course_id: int) -> Optional[StudyCourse]:
    course = session.get(StudyCourse, course_id)
    if not course:
        return None
    if user.role != "ADMIN" and course.owner_user_id != user.id:
        return None
    if user.role == "ADMIN" and course.owner_user_id != user.id:
        # Admin olmak kullanıcının özel akademik notlarına otomatik erişim vermez.
        return None
    return course


def _owned_study_material(
    session: Session,
    user: User,
    course_id: int,
    material_id: int,
) -> Optional[StudyMaterial]:
    course = _owned_study_course(session, user, course_id)
    if not course:
        return None
    material = session.get(StudyMaterial, material_id)
    if not material or material.course_id != course_id or material.owner_user_id != user.id:
        return None
    return material


def _study_file_has_valid_signature(path: Path, extension: str) -> bool:
    try:
        with path.open("rb") as source:
            header = source.read(16)
    except OSError:
        return False
    if extension == ".pdf":
        return header.startswith(b"%PDF-")
    if extension in {".jpg", ".jpeg"}:
        return header.startswith(b"\xff\xd8\xff")
    if extension == ".png":
        return header.startswith(b"\x89PNG\r\n\x1a\n")
    if extension == ".webp":
        return len(header) >= 12 and header[:4] == b"RIFF" and header[8:12] == b"WEBP"
    return False


def _study_mime_type(extension: str) -> Optional[str]:
    return {
        ".pdf": "application/pdf",
        ".jpg": "image/jpeg",
        ".jpeg": "image/jpeg",
        ".png": "image/png",
        ".webp": "image/webp",
    }.get(extension)


def _parse_study_material_ids(raw_value: Optional[str]) -> list[int]:
    result: list[int] = []
    for raw in (raw_value or "").split(","):
        raw = raw.strip()
        if not raw:
            continue
        try:
            value = int(raw)
        except ValueError:
            continue
        if value > 0 and value not in result:
            result.append(value)
    return result



def init_db():
    # Register specialist SQLModel classes before the local/test metadata create_all.
    # Render uses the serialized app.migrate.require_schema path instead.
    import app.specialists.memory  # noqa: F401
    SQLModel.metadata.create_all(engine)
    with engine.begin() as conn:
        # Native Program receipts are nullable on web-created events. Keep the
        # unique owner/request index present on both fresh and legacy databases.
        if engine.dialect.name == "postgresql":
            conn.exec_driver_sql('ALTER TABLE scheduleevent ADD COLUMN IF NOT EXISTS client_request_hash VARCHAR')
            conn.exec_driver_sql('ALTER TABLE scheduleevent ADD COLUMN IF NOT EXISTS client_payload_hash VARCHAR')
            conn.exec_driver_sql('CREATE UNIQUE INDEX IF NOT EXISTS uq_scheduleevent_owner_client_request ON scheduleevent(owner_user_id, client_request_hash)')
        elif engine.dialect.name == "sqlite":
            columns = {row[1] for row in conn.exec_driver_sql('PRAGMA table_info("scheduleevent")').fetchall()}
            if "client_request_hash" not in columns:
                conn.exec_driver_sql('ALTER TABLE scheduleevent ADD COLUMN client_request_hash VARCHAR')
            if "client_payload_hash" not in columns:
                conn.exec_driver_sql('ALTER TABLE scheduleevent ADD COLUMN client_payload_hash VARCHAR')
            conn.exec_driver_sql('CREATE UNIQUE INDEX IF NOT EXISTS uq_scheduleevent_owner_client_request ON scheduleevent(owner_user_id, client_request_hash)')
        # V67: blog yazılarında yayın için zorunlu kapak görseli (sitepost.cover_asset).
        if engine.dialect.name == "postgresql":
            conn.exec_driver_sql('ALTER TABLE sitepost ADD COLUMN IF NOT EXISTS cover_asset VARCHAR(140)')
        elif engine.dialect.name == "sqlite":
            site_columns = {row[1] for row in conn.exec_driver_sql('PRAGMA table_info("sitepost")').fetchall()}
            if "cover_asset" not in site_columns:
                conn.exec_driver_sql('ALTER TABLE sitepost ADD COLUMN cover_asset VARCHAR(140)')
        # Additive migration for existing installations; create_all handles fresh databases.
        if engine.dialect.name == "postgresql":
            conn.exec_driver_sql('CREATE TABLE IF NOT EXISTS adminverifiedsession (token_hash VARCHAR PRIMARY KEY, user_id INTEGER NOT NULL)')
            conn.exec_driver_sql('CREATE INDEX IF NOT EXISTS ix_adminverifiedsession_user_id ON adminverifiedsession (user_id)')
        elif engine.dialect.name == "sqlite":
            conn.exec_driver_sql('CREATE TABLE IF NOT EXISTS adminverifiedsession (token_hash VARCHAR PRIMARY KEY, user_id INTEGER NOT NULL)')
            conn.exec_driver_sql('CREATE INDEX IF NOT EXISTS ix_adminverifiedsession_user_id ON adminverifiedsession (user_id)')
        if engine.dialect.name == "postgresql":
            conn.exec_driver_sql('CREATE TABLE IF NOT EXISTS adminloginchallenge (id SERIAL PRIMARY KEY, user_id INTEGER NOT NULL, token_hash VARCHAR NOT NULL UNIQUE, code_hash VARCHAR NOT NULL, expires_at TIMESTAMP NOT NULL, attempts INTEGER NOT NULL DEFAULT 0, used_at TIMESTAMP)')
            conn.exec_driver_sql('CREATE INDEX IF NOT EXISTS ix_adminloginchallenge_user_id ON adminloginchallenge (user_id)')
        elif engine.dialect.name == "sqlite":
            conn.exec_driver_sql('CREATE TABLE IF NOT EXISTS adminloginchallenge (id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL, token_hash VARCHAR NOT NULL UNIQUE, code_hash VARCHAR NOT NULL, expires_at DATETIME NOT NULL, attempts INTEGER NOT NULL DEFAULT 0, used_at DATETIME)')
            conn.exec_driver_sql('CREATE INDEX IF NOT EXISTS ix_adminloginchallenge_user_id ON adminloginchallenge (user_id)')
    with engine.begin() as conn:
        if engine.dialect.name == "postgresql":
            conn.exec_driver_sql('ALTER TABLE "user" ADD COLUMN IF NOT EXISTS email_verified_at TIMESTAMP')
            conn.exec_driver_sql('CREATE TABLE IF NOT EXISTS emailverificationchallenge (id SERIAL PRIMARY KEY, user_id INTEGER NOT NULL UNIQUE, public_token VARCHAR NOT NULL UNIQUE, code_hash VARCHAR NOT NULL, expires_at TIMESTAMP NOT NULL, attempts INTEGER NOT NULL DEFAULT 0, sent_at TIMESTAMP NOT NULL, verified_at TIMESTAMP)')
            conn.exec_driver_sql('CREATE INDEX IF NOT EXISTS ix_emailverificationchallenge_expires_at ON emailverificationchallenge (expires_at)')
        elif engine.dialect.name == "sqlite":
            cols = {row[1] for row in conn.exec_driver_sql('PRAGMA table_info("user")').fetchall()}
            if "email_verified_at" not in cols:
                conn.exec_driver_sql('ALTER TABLE "user" ADD COLUMN email_verified_at DATETIME')

    # expertdevicechallenge: yeni cihaz doğrulama akışı challenge'ı herkese
    # açık token ile adresler ve cihaz üst verisi taşır. Additive, nullable ve
    # idempotent; Render'da ek olarak migrate.require_schema aynı sütunları
    # garantiler (init_db Render'da hiç koşmaz).
    with engine.begin() as conn:
        if engine.dialect.name == "postgresql":
            for column in ("public_token", "device_name", "platform", "public_key"):
                conn.exec_driver_sql(f'ALTER TABLE "expertdevicechallenge" ADD COLUMN IF NOT EXISTS {column} VARCHAR')
            conn.exec_driver_sql('CREATE UNIQUE INDEX IF NOT EXISTS ix_expertdevicechallenge_public_token ON "expertdevicechallenge" (public_token)')
        elif engine.dialect.name == "sqlite":
            cols = {row[1] for row in conn.exec_driver_sql('PRAGMA table_info("expertdevicechallenge")').fetchall()}
            for column in ("public_token", "device_name", "platform", "public_key"):
                if cols and column not in cols:
                    conn.exec_driver_sql(f'ALTER TABLE "expertdevicechallenge" ADD COLUMN {column} VARCHAR')
            if cols:
                conn.exec_driver_sql('CREATE UNIQUE INDEX IF NOT EXISTS ix_expertdevicechallenge_public_token ON "expertdevicechallenge" (public_token)')

    # V96: doğrudan FCM v1 taşıması için additive, nullable, idempotent sütunlar —
    # mobilepushdevice.fcm_device_token (ham Android FCM anahtarı) ve
    # mobilepushdelivery.transport ('expo' | 'fcm'). create_all yeni veritabanlarında
    # halleder; bu blok mevcut Render/SQLite kurulumlarını güvenle yükseltir.
    with engine.begin() as conn:
        if engine.dialect.name == "postgresql":
            conn.exec_driver_sql('ALTER TABLE mobilepushdevice ADD COLUMN IF NOT EXISTS fcm_device_token VARCHAR')
            conn.exec_driver_sql('CREATE INDEX IF NOT EXISTS ix_mobilepushdevice_fcm_token ON mobilepushdevice (fcm_device_token)')
            conn.exec_driver_sql('ALTER TABLE mobilepushdelivery ADD COLUMN IF NOT EXISTS transport VARCHAR DEFAULT \'expo\'')
        elif engine.dialect.name == "sqlite":
            device_cols = {row[1] for row in conn.exec_driver_sql('PRAGMA table_info(mobilepushdevice)').fetchall()}
            if "fcm_device_token" not in device_cols:
                conn.exec_driver_sql('ALTER TABLE mobilepushdevice ADD COLUMN fcm_device_token VARCHAR')
            conn.exec_driver_sql('CREATE INDEX IF NOT EXISTS ix_mobilepushdevice_fcm_token ON mobilepushdevice (fcm_device_token)')
            delivery_cols = {row[1] for row in conn.exec_driver_sql('PRAGMA table_info(mobilepushdelivery)').fetchall()}
            if "transport" not in delivery_cols:
                conn.exec_driver_sql("ALTER TABLE mobilepushdelivery ADD COLUMN transport VARCHAR DEFAULT 'expo'")

    # create_all() does not add columns to existing tables. Keep this additive,
    # nullable migration idempotent for both PostgreSQL (Render) and SQLite.
    with engine.begin() as conn:
        dialect = engine.dialect.name
        for table in ("analysis", "guestanalysis"):
            if dialect == "postgresql":
                conn.exec_driver_sql(f'ALTER TABLE "{table}" ADD COLUMN IF NOT EXISTS result_path TEXT')
            else:
                columns = {row[1] for row in conn.exec_driver_sql(f'PRAGMA table_info("{table}")').fetchall()}
                if "result_path" not in columns:
                    conn.exec_driver_sql(f'ALTER TABLE "{table}" ADD COLUMN result_path TEXT')
        for table in ("imageasset", "guestimageasset"):
            if dialect == "postgresql":
                conn.exec_driver_sql(f'ALTER TABLE "{table}" ADD COLUMN IF NOT EXISTS vision_snapshot_json TEXT')
            elif dialect == "sqlite":
                cols = {row[1] for row in conn.exec_driver_sql(f'PRAGMA table_info("{table}")').fetchall()}
                if "vision_snapshot_json" not in cols:
                    conn.exec_driver_sql(f'ALTER TABLE "{table}" ADD COLUMN vision_snapshot_json TEXT')
        # Sorgulama katmanı (challenger) denetim kayıtları: mevcut satırları
        # bozmayan ek sütun (SpecialistConsultation.challenger_json).
        # Guard: tablo bu aşamada henüz YOKSA (minimal dağıtım/fixture DB'lerinde
        # specialists migration'ı çalışmamış olabilir) sütun eklenmez ve init_db
        # patlamaz; tabloyu specialist migrate'i oluşturur, sonraki init_db
        # turunda sütun sorunsuz eklenir.
        if dialect == "postgresql":
            challenger_table = conn.exec_driver_sql(
                "SELECT to_regclass('public.specialistconsultation')").fetchone()
            if challenger_table and challenger_table[0]:
                conn.exec_driver_sql('ALTER TABLE "specialistconsultation" ADD COLUMN IF NOT EXISTS challenger_json TEXT')
        else:
            challenger_table = conn.exec_driver_sql(
                "SELECT name FROM sqlite_master WHERE type='table' AND name='specialistconsultation'").fetchone()
            if challenger_table:
                challenger_cols = {row[1] for row in conn.exec_driver_sql(
                    'PRAGMA table_info("specialistconsultation")').fetchall()}
                if "challenger_json" not in challenger_cols:
                    conn.exec_driver_sql('ALTER TABLE specialistconsultation ADD COLUMN challenger_json TEXT')
        if dialect == "postgresql":
            conn.exec_driver_sql('ALTER TABLE "supportticket" ADD COLUMN IF NOT EXISTS source_type VARCHAR NOT NULL DEFAULT \'SUPPORT\'')
            conn.exec_driver_sql('ALTER TABLE "supportticket" ADD COLUMN IF NOT EXISTS source_id INTEGER')
            conn.exec_driver_sql('CREATE INDEX IF NOT EXISTS ix_supportticket_source_type ON "supportticket" (source_type)')
            conn.exec_driver_sql('CREATE INDEX IF NOT EXISTS ix_supportticket_source_id ON "supportticket" (source_id)')
            conn.exec_driver_sql('DELETE FROM "supportticket" a USING "supportticket" b WHERE a.source_type = \'REPORT\' AND a.source_id IS NOT NULL AND a.source_type=b.source_type AND a.source_id=b.source_id AND a.id>b.id AND NOT EXISTS (SELECT 1 FROM "supportticketmessage" m WHERE m.ticket_id=a.id)')
            conn.exec_driver_sql('CREATE UNIQUE INDEX IF NOT EXISTS uq_supportticket_source ON "supportticket" (source_type, source_id) WHERE source_id IS NOT NULL')
            for statement in (
                'ALTER TABLE "adminnotice" ADD COLUMN IF NOT EXISTS notice_type VARCHAR NOT NULL DEFAULT \'ADMIN\'',
                'ALTER TABLE "adminnotice" ADD COLUMN IF NOT EXISTS related_type VARCHAR',
                'ALTER TABLE "adminnotice" ADD COLUMN IF NOT EXISTS related_id VARCHAR',
                'ALTER TABLE "adminnotice" ADD COLUMN IF NOT EXISTS dedup_key VARCHAR',
                'ALTER TABLE "adminnotice" ADD COLUMN IF NOT EXISTS target_url VARCHAR',
                'ALTER TABLE "adminnotice" ADD COLUMN IF NOT EXISTS status VARCHAR NOT NULL DEFAULT \'ACTIVE\'',
                'ALTER TABLE "adminnotice" ADD COLUMN IF NOT EXISTS read_at TIMESTAMP',
                'ALTER TABLE "adminnotice" ADD COLUMN IF NOT EXISTS resolved_at TIMESTAMP',
            ):
                conn.exec_driver_sql(statement)
            conn.exec_driver_sql('CREATE UNIQUE INDEX IF NOT EXISTS uq_adminnotice_dedup_key ON "adminnotice" (dedup_key) WHERE dedup_key IS NOT NULL')
            conn.exec_driver_sql('CREATE INDEX IF NOT EXISTS ix_adminnotice_user_active_created ON "adminnotice" (user_id, status, created_at)')
            conn.exec_driver_sql('CREATE INDEX IF NOT EXISTS ix_consultationcase_requester_decision_deadline ON "consultationcase" (requester_decision_deadline)')
            conn.exec_driver_sql('CREATE INDEX IF NOT EXISTS ix_consultationcase_consultation_start_deadline ON "consultationcase" (consultation_start_deadline)')
            conn.exec_driver_sql('CREATE INDEX IF NOT EXISTS ix_consultationcase_completion_confirmation_deadline ON "consultationcase" (completion_confirmation_deadline)')
            conn.exec_driver_sql('CREATE INDEX IF NOT EXISTS ix_consultationcase_status_expert_response_deadline ON "consultationcase" (status, expert_response_deadline)')
            conn.exec_driver_sql('CREATE INDEX IF NOT EXISTS ix_consultationcase_status_requester_decision_deadline ON "consultationcase" (status, requester_decision_deadline)')
            conn.exec_driver_sql('CREATE INDEX IF NOT EXISTS ix_consultationcase_status_consultation_start_deadline ON "consultationcase" (status, consultation_start_deadline)')
            conn.exec_driver_sql('CREATE INDEX IF NOT EXISTS ix_consultationcase_status_completion_confirmation_deadline ON "consultationcase" (status, completion_confirmation_deadline)')
            conn.exec_driver_sql('CREATE INDEX IF NOT EXISTS ix_programreminderjob_status_run_at ON "programreminderjob" (status, run_at)')
            conn.exec_driver_sql('CREATE INDEX IF NOT EXISTS ix_programreminderjob_event_status ON "programreminderjob" (schedule_event_id, status)')
            conn.exec_driver_sql('CREATE INDEX IF NOT EXISTS ix_consultationdeadlinejob_status_run_at ON "consultationdeadlinejob" (status, run_at)')
            conn.exec_driver_sql('CREATE INDEX IF NOT EXISTS ix_consultationdeadlinejob_status_completed_at ON "consultationdeadlinejob" (status, completed_at)')
            conn.exec_driver_sql('ALTER TABLE "consultationcase" ADD COLUMN IF NOT EXISTS expert_proposal_note VARCHAR')
            conn.exec_driver_sql('ALTER TABLE "consultationcase" ADD COLUMN IF NOT EXISTS messages_deleted_at TIMESTAMP')
            conn.exec_driver_sql('ALTER TABLE "consultationcase" ADD COLUMN IF NOT EXISTS chat_retention_started_at TIMESTAMP')
            conn.exec_driver_sql('ALTER TABLE "supportticket" ADD COLUMN IF NOT EXISTS case_id INTEGER')
            conn.exec_driver_sql('ALTER TABLE "user" ADD COLUMN IF NOT EXISTS profile_photo_path VARCHAR')
            for statement in (
                'ALTER TABLE "expertprofile" ADD COLUMN IF NOT EXISTS phone VARCHAR',
                'ALTER TABLE "expertprofile" ADD COLUMN IF NOT EXISTS capacity_auto_busy BOOLEAN NOT NULL DEFAULT FALSE',
                'ALTER TABLE "expertprofile" ADD COLUMN IF NOT EXISTS phone_verified BOOLEAN NOT NULL DEFAULT FALSE',
                'ALTER TABLE "expertprofile" ADD COLUMN IF NOT EXISTS credential_document_path VARCHAR',
                'ALTER TABLE "expertprofile" ADD COLUMN IF NOT EXISTS credential_document_name VARCHAR',
                'ALTER TABLE "expertprofile" ADD COLUMN IF NOT EXISTS credential_document_mime VARCHAR',
            ):
                conn.exec_driver_sql(statement)
        elif dialect == "sqlite":
            supportticket_cols = {row[1] for row in conn.exec_driver_sql('PRAGMA table_info("supportticket")').fetchall()}
            if "source_type" not in supportticket_cols:
                conn.exec_driver_sql('ALTER TABLE "supportticket" ADD COLUMN source_type VARCHAR NOT NULL DEFAULT \'SUPPORT\'')
            if "source_id" not in supportticket_cols:
                conn.exec_driver_sql('ALTER TABLE "supportticket" ADD COLUMN source_id INTEGER')
            conn.exec_driver_sql('CREATE INDEX IF NOT EXISTS ix_supportticket_source_type ON "supportticket" (source_type)')
            conn.exec_driver_sql('CREATE INDEX IF NOT EXISTS ix_supportticket_source_id ON "supportticket" (source_id)')
            conn.exec_driver_sql('DELETE FROM "supportticket" WHERE source_type=\'REPORT\' AND source_id IS NOT NULL AND id NOT IN (SELECT MIN(id) FROM "supportticket" WHERE source_type=\'REPORT\' AND source_id IS NOT NULL GROUP BY source_type,source_id) AND id NOT IN (SELECT DISTINCT ticket_id FROM "supportticketmessage")')
            conn.exec_driver_sql('CREATE UNIQUE INDEX IF NOT EXISTS uq_supportticket_source ON "supportticket" (source_type, source_id) WHERE source_id IS NOT NULL')
            adminnotice_cols = {row[1] for row in conn.exec_driver_sql('PRAGMA table_info("adminnotice")').fetchall()}
            adminnotice_additions = {
                "notice_type": "VARCHAR NOT NULL DEFAULT 'ADMIN'",
                "related_type": "VARCHAR",
                "related_id": "VARCHAR",
                "dedup_key": "VARCHAR",
                "target_url": "VARCHAR",
                "status": "VARCHAR NOT NULL DEFAULT 'ACTIVE'",
                "read_at": "TIMESTAMP",
                "resolved_at": "TIMESTAMP",
            }
            for column, sql_type in adminnotice_additions.items():
                if column not in adminnotice_cols:
                    conn.exec_driver_sql(f'ALTER TABLE "adminnotice" ADD COLUMN {column} {sql_type}')
            conn.exec_driver_sql('CREATE UNIQUE INDEX IF NOT EXISTS uq_adminnotice_dedup_key ON "adminnotice" (dedup_key) WHERE dedup_key IS NOT NULL')
            conn.exec_driver_sql('CREATE INDEX IF NOT EXISTS ix_adminnotice_user_active_created ON "adminnotice" (user_id, status, created_at)')
            conn.exec_driver_sql('CREATE INDEX IF NOT EXISTS ix_consultationcase_requester_decision_deadline ON "consultationcase" (requester_decision_deadline)')
            conn.exec_driver_sql('CREATE INDEX IF NOT EXISTS ix_consultationcase_consultation_start_deadline ON "consultationcase" (consultation_start_deadline)')
            conn.exec_driver_sql('CREATE INDEX IF NOT EXISTS ix_consultationcase_completion_confirmation_deadline ON "consultationcase" (completion_confirmation_deadline)')
            conn.exec_driver_sql('CREATE INDEX IF NOT EXISTS ix_consultationcase_status_expert_response_deadline ON "consultationcase" (status, expert_response_deadline)')
            conn.exec_driver_sql('CREATE INDEX IF NOT EXISTS ix_consultationcase_status_requester_decision_deadline ON "consultationcase" (status, requester_decision_deadline)')
            conn.exec_driver_sql('CREATE INDEX IF NOT EXISTS ix_consultationcase_status_consultation_start_deadline ON "consultationcase" (status, consultation_start_deadline)')
            conn.exec_driver_sql('CREATE INDEX IF NOT EXISTS ix_consultationcase_status_completion_confirmation_deadline ON "consultationcase" (status, completion_confirmation_deadline)')
            conn.exec_driver_sql('CREATE INDEX IF NOT EXISTS ix_consultationdeadlinejob_status_run_at ON "consultationdeadlinejob" (status, run_at)')
            conn.exec_driver_sql('CREATE INDEX IF NOT EXISTS ix_consultationdeadlinejob_status_completed_at ON "consultationdeadlinejob" (status, completed_at)')
            conn.exec_driver_sql('CREATE INDEX IF NOT EXISTS ix_programreminderjob_status_run_at ON "programreminderjob" (status, run_at)')
            conn.exec_driver_sql('CREATE INDEX IF NOT EXISTS ix_programreminderjob_event_status ON "programreminderjob" (schedule_event_id, status)')
            consultation_cols = {row[1] for row in conn.exec_driver_sql('PRAGMA table_info("consultationcase")').fetchall()}
            if "chat_retention_started_at" not in consultation_cols:
                conn.exec_driver_sql('ALTER TABLE "consultationcase" ADD COLUMN chat_retention_started_at TIMESTAMP')
            if "messages_deleted_at" not in consultation_cols:
                conn.exec_driver_sql('ALTER TABLE "consultationcase" ADD COLUMN messages_deleted_at TIMESTAMP')
            if "expert_proposal_note" not in consultation_cols:
                conn.exec_driver_sql('ALTER TABLE "consultationcase" ADD COLUMN expert_proposal_note VARCHAR')
            support_cols = {row[1] for row in conn.exec_driver_sql('PRAGMA table_info("supportticket")').fetchall()}
            if "case_id" not in support_cols:
                conn.exec_driver_sql('ALTER TABLE "supportticket" ADD COLUMN case_id INTEGER')
            user_cols = {row[1] for row in conn.exec_driver_sql('PRAGMA table_info("user")').fetchall()}
            if "profile_photo_path" not in user_cols:
                conn.exec_driver_sql('ALTER TABLE "user" ADD COLUMN profile_photo_path VARCHAR')
            expert_cols = {row[1] for row in conn.exec_driver_sql('PRAGMA table_info("expertprofile")').fetchall()}
            additions = {
                "phone": "VARCHAR",
                "capacity_auto_busy": "BOOLEAN NOT NULL DEFAULT 0",
                "phone_verified": "BOOLEAN NOT NULL DEFAULT 0",
                "credential_document_path": "VARCHAR",
                "credential_document_name": "VARCHAR",
                "credential_document_mime": "VARCHAR",
            }
            for column, sql_type in additions.items():
                if column not in expert_cols:
                    conn.exec_driver_sql(f'ALTER TABLE "expertprofile" ADD COLUMN {column} {sql_type}')
        # Academic AI V2 additive schema. The live V1 indexer keeps working;
        # these fields stay dormant until the durable worker feature is enabled.
        if dialect == "postgresql":
            for statement in (
                'ALTER TABLE "studymaterial" ADD COLUMN IF NOT EXISTS index_status VARCHAR NOT NULL DEFAULT \'LEGACY\'',
                'ALTER TABLE "studymaterial" ADD COLUMN IF NOT EXISTS active_index_version VARCHAR',
                'ALTER TABLE "studymaterial" ADD COLUMN IF NOT EXISTS building_index_version VARCHAR',
                'ALTER TABLE "studymaterial" ADD COLUMN IF NOT EXISTS index_error VARCHAR',
                'ALTER TABLE "studymaterial" ADD COLUMN IF NOT EXISTS deleted_at TIMESTAMP',
                'ALTER TABLE "studyindexjob" ADD COLUMN IF NOT EXISTS resource_class VARCHAR NOT NULL DEFAULT \'NORMAL\'',
                'ALTER TABLE "studyindexjob" ADD COLUMN IF NOT EXISTS failure_attempts INTEGER NOT NULL DEFAULT 0',
                'ALTER TABLE "studyindexjob" ADD COLUMN IF NOT EXISTS first_queued_at TIMESTAMP',
                'ALTER TABLE "studyindexjob" ADD COLUMN IF NOT EXISTS retire_after TIMESTAMP',
                'ALTER TABLE "studyindexjob" ADD COLUMN IF NOT EXISTS expected_page_count INTEGER',
                'ALTER TABLE "studyindexjob" ADD COLUMN IF NOT EXISTS source_sha256 VARCHAR',
                'ALTER TABLE "studyindexjob" ADD COLUMN IF NOT EXISTS index_fingerprint VARCHAR',
                'ALTER TABLE "studyindexchunk" ADD COLUMN IF NOT EXISTS embedding_array DOUBLE PRECISION[]',
                'ALTER TABLE "studychatmessage" ADD COLUMN IF NOT EXISTS source_evidence_json VARCHAR',
            ):
                conn.exec_driver_sql(statement)
            conn.exec_driver_sql('CREATE INDEX IF NOT EXISTS ix_studymaterial_index_status ON "studymaterial" (index_status)')
            conn.exec_driver_sql('CREATE INDEX IF NOT EXISTS ix_studymaterial_active_index_version ON "studymaterial" (active_index_version)')
            conn.exec_driver_sql('CREATE INDEX IF NOT EXISTS ix_studymaterial_building_index_version ON "studymaterial" (building_index_version)')
            conn.exec_driver_sql('CREATE INDEX IF NOT EXISTS ix_studymaterial_deleted_at ON "studymaterial" (deleted_at)')
            conn.exec_driver_sql('CREATE UNIQUE INDEX IF NOT EXISTS uq_studyindexjob_material_version ON "studyindexjob" (material_id, index_version)')
            conn.exec_driver_sql('UPDATE "studyindexjob" SET first_queued_at = created_at WHERE first_queued_at IS NULL')
            conn.exec_driver_sql('CREATE INDEX IF NOT EXISTS ix_studyindexjob_claim ON "studyindexjob" (resource_class, status, next_retry_at, priority, first_queued_at)')
            conn.exec_driver_sql('CREATE INDEX IF NOT EXISTS ix_studyindexjob_lease ON "studyindexjob" (status, lease_until)')
            conn.exec_driver_sql('CREATE INDEX IF NOT EXISTS ix_studyindexjob_retire_after ON "studyindexjob" (status, retire_after)')
            conn.exec_driver_sql('CREATE UNIQUE INDEX IF NOT EXISTS uq_studyindexpage_material_version_page ON "studyindexpage" (material_id, index_version, page_number)')
            conn.exec_driver_sql('CREATE INDEX IF NOT EXISTS ix_studyindexpage_resume ON "studyindexpage" (material_id, index_version, status, page_number)')
            conn.exec_driver_sql('CREATE UNIQUE INDEX IF NOT EXISTS uq_studyindexchunk_material_version_chunk ON "studyindexchunk" (material_id, index_version, chunk_index)')
            conn.exec_driver_sql('CREATE INDEX IF NOT EXISTS ix_studyindexchunk_embed_pending ON "studyindexchunk" (material_id, index_version, chunk_index) WHERE embedding_json IS NULL')
            # PostgreSQL FTS is always available. ``simple`` is intentional:
            # managed PostgreSQL installations do not consistently ship a
            # Turkish dictionary, while dental terminology must not be lost.
            conn.exec_driver_sql(
                "CREATE INDEX IF NOT EXISTS ix_studyindexchunk_fts_simple ON studyindexchunk "
                "USING GIN (to_tsvector('simple', coalesce(section_title, '') || ' ' || text_content))"
            )
            # pgvector is an optional accelerator. The durable double[] column
            # remains the portable PostgreSQL source of truth, so a deployment
            # without extension privileges still has DB-side semantic search.
            conn.exec_driver_sql(
                """
                DO $academic_v2$
                BEGIN
                    IF to_regtype('vector') IS NOT NULL THEN
                        EXECUTE 'ALTER TABLE studyindexchunk ADD COLUMN IF NOT EXISTS embedding_vector vector(768)';
                        IF EXISTS (SELECT 1 FROM pg_am WHERE amname='hnsw') THEN
                            EXECUTE 'CREATE INDEX IF NOT EXISTS ix_studyindexchunk_embedding_hnsw '
                                    'ON studyindexchunk USING hnsw (embedding_vector vector_cosine_ops)';
                        END IF;
                    END IF;
                END
                $academic_v2$
                """
            )
            conn.exec_driver_sql(
                """
                CREATE OR REPLACE FUNCTION study_v2_sync_pgvector(p_chunk_id BIGINT, p_vector_json TEXT)
                RETURNS VOID LANGUAGE plpgsql AS $academic_v2$
                BEGIN
                    IF to_regtype('vector') IS NOT NULL
                       AND jsonb_array_length(p_vector_json::jsonb) = 768
                       AND EXISTS (
                           SELECT 1 FROM information_schema.columns
                           WHERE table_name='studyindexchunk' AND column_name='embedding_vector'
                       ) THEN
                        EXECUTE 'UPDATE studyindexchunk SET embedding_vector = $1::vector WHERE id = $2'
                        USING p_vector_json, p_chunk_id;
                    END IF;
                END
                $academic_v2$
                """
            )
        elif dialect == "sqlite":
            job_cols = {row[1] for row in conn.exec_driver_sql('PRAGMA table_info("studyindexjob")').fetchall()}
            if "resource_class" not in job_cols:
                conn.exec_driver_sql('ALTER TABLE "studyindexjob" ADD COLUMN resource_class VARCHAR NOT NULL DEFAULT \'NORMAL\'')
            if "failure_attempts" not in job_cols:
                conn.exec_driver_sql('ALTER TABLE "studyindexjob" ADD COLUMN failure_attempts INTEGER NOT NULL DEFAULT 0')
            if "first_queued_at" not in job_cols:
                conn.exec_driver_sql('ALTER TABLE "studyindexjob" ADD COLUMN first_queued_at TIMESTAMP')
            if "retire_after" not in job_cols:
                conn.exec_driver_sql('ALTER TABLE "studyindexjob" ADD COLUMN retire_after TIMESTAMP')
            if "expected_page_count" not in job_cols:
                conn.exec_driver_sql('ALTER TABLE "studyindexjob" ADD COLUMN expected_page_count INTEGER')
            if "source_sha256" not in job_cols:
                conn.exec_driver_sql('ALTER TABLE "studyindexjob" ADD COLUMN source_sha256 VARCHAR')
            if "index_fingerprint" not in job_cols:
                conn.exec_driver_sql('ALTER TABLE "studyindexjob" ADD COLUMN index_fingerprint VARCHAR')
            conn.exec_driver_sql('UPDATE "studyindexjob" SET first_queued_at = created_at WHERE first_queued_at IS NULL')
            study_cols = {row[1] for row in conn.exec_driver_sql('PRAGMA table_info("studymaterial")').fetchall()}
            additions = {
                "index_status": "VARCHAR NOT NULL DEFAULT 'LEGACY'",
                "active_index_version": "VARCHAR",
                "building_index_version": "VARCHAR",
                "index_error": "VARCHAR",
                "deleted_at": "TIMESTAMP",
            }
            for column, sql_type in additions.items():
                if column not in study_cols:
                    conn.exec_driver_sql(f'ALTER TABLE "studymaterial" ADD COLUMN {column} {sql_type}')
            chat_cols = {row[1] for row in conn.exec_driver_sql('PRAGMA table_info("studychatmessage")').fetchall()}
            if "source_evidence_json" not in chat_cols:
                conn.exec_driver_sql('ALTER TABLE "studychatmessage" ADD COLUMN source_evidence_json VARCHAR')
            conn.exec_driver_sql('CREATE INDEX IF NOT EXISTS ix_studymaterial_index_status ON "studymaterial" (index_status)')
            conn.exec_driver_sql('CREATE INDEX IF NOT EXISTS ix_studymaterial_active_index_version ON "studymaterial" (active_index_version)')
            conn.exec_driver_sql('CREATE INDEX IF NOT EXISTS ix_studymaterial_building_index_version ON "studymaterial" (building_index_version)')
            conn.exec_driver_sql('CREATE INDEX IF NOT EXISTS ix_studymaterial_deleted_at ON "studymaterial" (deleted_at)')
            conn.exec_driver_sql('CREATE UNIQUE INDEX IF NOT EXISTS uq_studyindexjob_material_version ON "studyindexjob" (material_id, index_version)')
            conn.exec_driver_sql('CREATE INDEX IF NOT EXISTS ix_studyindexjob_claim ON "studyindexjob" (resource_class, status, next_retry_at, priority, first_queued_at)')
            conn.exec_driver_sql('CREATE INDEX IF NOT EXISTS ix_studyindexjob_lease ON "studyindexjob" (status, lease_until)')
            conn.exec_driver_sql('CREATE UNIQUE INDEX IF NOT EXISTS uq_studyindexpage_material_version_page ON "studyindexpage" (material_id, index_version, page_number)')
            conn.exec_driver_sql('CREATE INDEX IF NOT EXISTS ix_studyindexpage_resume ON "studyindexpage" (material_id, index_version, status, page_number)')
            conn.exec_driver_sql('CREATE UNIQUE INDEX IF NOT EXISTS uq_studyindexchunk_material_version_chunk ON "studyindexchunk" (material_id, index_version, chunk_index)')
            conn.exec_driver_sql('CREATE INDEX IF NOT EXISTS ix_studyindexchunk_embed_pending ON "studyindexchunk" (material_id, index_version, chunk_index) WHERE embedding_json IS NULL')

        # Consultation inbox state is logically one row per (case, user).
        # Older releases did not enforce that invariant. Consolidate duplicates
        # before adding the unique index so already-read messages cannot reappear.
        # Lifecycle fields come from the newest state row; a stale deleted row
        # must never hide a conversation that a newer row restored.
        if dialect == "postgresql":
            conn.exec_driver_sql(
                'UPDATE "consultationinboxstate" AS keep SET '
                'last_read_at = merged.last_read_at, deleted_at = newest.deleted_at, recover_until = newest.recover_until '
                'FROM (SELECT case_id, user_id, MAX(last_read_at) AS last_read_at '
                'FROM "consultationinboxstate" GROUP BY case_id, user_id) AS merged, '
                '"consultationinboxstate" AS newest '
                'WHERE keep.case_id = merged.case_id AND keep.user_id = merged.user_id '
                'AND keep.id = (SELECT MIN(x.id) FROM "consultationinboxstate" x '
                'WHERE x.case_id = keep.case_id AND x.user_id = keep.user_id) '
                'AND newest.id = (SELECT MAX(y.id) FROM "consultationinboxstate" y '
                'WHERE y.case_id = keep.case_id AND y.user_id = keep.user_id)'
            )
            conn.exec_driver_sql(
                'DELETE FROM "consultationinboxstate" d USING "consultationinboxstate" k '
                'WHERE d.case_id = k.case_id AND d.user_id = k.user_id AND d.id > k.id'
            )
            conn.exec_driver_sql(
                'CREATE UNIQUE INDEX IF NOT EXISTS uq_consultation_inbox_case_user '
                'ON "consultationinboxstate" (case_id, user_id)'
            )
        elif dialect == "sqlite":
            conn.exec_driver_sql(
                'UPDATE "consultationinboxstate" SET '
                'last_read_at = (SELECT MAX(x.last_read_at) FROM "consultationinboxstate" x '
                'WHERE x.case_id = "consultationinboxstate".case_id AND x.user_id = "consultationinboxstate".user_id), '
                'deleted_at = (SELECT x.deleted_at FROM "consultationinboxstate" x '
                'WHERE x.case_id = "consultationinboxstate".case_id AND x.user_id = "consultationinboxstate".user_id '
                'ORDER BY x.id DESC LIMIT 1), '
                'recover_until = (SELECT x.recover_until FROM "consultationinboxstate" x '
                'WHERE x.case_id = "consultationinboxstate".case_id AND x.user_id = "consultationinboxstate".user_id '
                'ORDER BY x.id DESC LIMIT 1) '
                'WHERE id IN (SELECT MIN(id) FROM "consultationinboxstate" GROUP BY case_id, user_id)'
            )
            conn.exec_driver_sql(
                'DELETE FROM "consultationinboxstate" WHERE id NOT IN '
                '(SELECT MIN(id) FROM "consultationinboxstate" GROUP BY case_id, user_id)'
            )
            conn.exec_driver_sql(
                'CREATE UNIQUE INDEX IF NOT EXISTS uq_consultation_inbox_case_user '
                'ON "consultationinboxstate" (case_id, user_id)'
            )
        # Eski sürüm başvuru onayını yanlışlıkla kimlik/branş doğrulaması olarak
        # kaydediyordu. Yeni alanlar ilk kez eklenirken eski VERIFIED kayıtlarını
        # güvenli duruma çek: başvuru onaylı, belge doğrulaması bekliyor.
        if dialect == "postgresql":
            existing = {
                row[0] for row in conn.exec_driver_sql(
                    "SELECT column_name FROM information_schema.columns WHERE table_name='expertprofile'"
                ).fetchall()
            }
            application_was_missing = "application_status" not in existing
            conn.exec_driver_sql('ALTER TABLE "expertprofile" ADD COLUMN IF NOT EXISTS application_status VARCHAR NOT NULL DEFAULT \'SUBMITTED\'')
            conn.exec_driver_sql('ALTER TABLE "expertprofile" ADD COLUMN IF NOT EXISTS application_reviewed_at TIMESTAMP')
            conn.exec_driver_sql('ALTER TABLE "expertprofile" ADD COLUMN IF NOT EXISTS verified_at TIMESTAMP')
        elif dialect == "sqlite":
            existing = {row[1] for row in conn.exec_driver_sql('PRAGMA table_info("expertprofile")').fetchall()}
            application_was_missing = "application_status" not in existing
            if "application_status" not in existing:
                conn.exec_driver_sql('ALTER TABLE "expertprofile" ADD COLUMN application_status VARCHAR NOT NULL DEFAULT \'SUBMITTED\'')
            if "application_reviewed_at" not in existing:
                conn.exec_driver_sql('ALTER TABLE "expertprofile" ADD COLUMN application_reviewed_at TIMESTAMP')
            if "verified_at" not in existing:
                conn.exec_driver_sql('ALTER TABLE "expertprofile" ADD COLUMN verified_at TIMESTAMP')
        else:
            application_was_missing = False
        if application_was_missing:
            conn.exec_driver_sql(
                "UPDATE expertprofile SET application_status = CASE "
                "WHEN verification_status='REJECTED' THEN 'REJECTED' "
                "WHEN verification_status='VERIFIED' THEN 'APPROVED' ELSE 'SUBMITTED' END"
            )
            conn.exec_driver_sql(
                "UPDATE expertprofile SET verification_status='PENDING', "
                "identity_verified=FALSE, specialty_verified=FALSE, academic_title_verified=FALSE, verified_at=NULL, availability='PASSIVE' "
                "WHERE application_status='APPROVED' AND verification_status='VERIFIED'"
            )
    with Session(engine, expire_on_commit=False) as s:
        if not s.exec(select(User)).first():
            s.add(User(username="admin", role="ADMIN", display_name="DENTAL-AI Administrator"))
            s.add(User(username="doctor", role="DOCTOR", display_name="Demo Dentist"))
        if not s.exec(select(ClinicalRecord)).first():
            s.add(ClinicalRecord(
                clinical_id="CARIES-DX",
                topic="Dental Caries",
                clinical_question="How should dental caries be detected and assessed?",
                claim="RESEARCH REQUIRED — no clinical rule is activated yet.",
                safety_notes="Do not use this prototype for clinical diagnosis or treatment."
            ))
        s.commit()



SESSION_COOKIE = "dental_ai_session"
SESSION_DAYS = 7
WEB_LOGIN_RATE_WINDOW_SECONDS = LOGIN_WINDOW_SECONDS
WEB_LOGIN_RATE_MAX_FAILURES = LOGIN_MAX_FAILURES
_REGISTRATION_WINDOW_SECONDS = max(60, int(os.getenv("REGISTRATION_RATE_WINDOW_SECONDS", "600")))
_REGISTRATION_MAX_ATTEMPTS = max(2, int(os.getenv("REGISTRATION_RATE_MAX_ATTEMPTS", "10")))

def _check_registration_rate(request: Request) -> str:
    identity = request.client.host if request.client else "unknown"
    return admit_auth_attempt(engine, "registration", identity,
        limit=_REGISTRATION_MAX_ATTEMPTS, window=_REGISTRATION_WINDOW_SECONDS)


def _record_registration_attempt(key: str) -> None:
    # Attempts are counted atomically before password/registration processing.
    pass


def _check_web_login_rate(request: Request, login: str) -> str:
    admit_auth_attempt(engine, "login-ip", request.client.host if request.client else "unknown",
        limit=int(os.getenv("AUTH_IP_RATE_MAX_ATTEMPTS", "40")), window=WEB_LOGIN_RATE_WINDOW_SECONDS)
    return admit_auth_attempt(engine, "login", login,
        limit=WEB_LOGIN_RATE_MAX_FAILURES, window=WEB_LOGIN_RATE_WINDOW_SECONDS)


def _record_web_login_failure(key: str) -> None:
    # Admission already reserved this attempt, including concurrent requests.
    pass


def _clear_web_login_failures(key: str) -> None:
    clear_auth_attempt(engine, key)


def get_current_user(request: Request) -> Optional[User]:
    # Route handlers and the Jinja context processor often ask for the same
    # authenticated user during one HTTP request. Reuse that already-validated
    # result only inside this request; never cache authentication across requests.
    state = getattr(request, "state", None)
    if state is not None and getattr(state, "_dai_current_user_checked", False):
        return getattr(state, "_dai_current_user", None)

    token = request.cookies.get(SESSION_COOKIE)

    if not token:
        if state is not None:
            state._dai_current_user_checked = True
            state._dai_current_user = None
        return None

    token_hash = hash_session_token(token)

    with Session(engine, expire_on_commit=False) as s:
        authenticated = s.exec(
            select(SessionToken, User).outerjoin(
                User, User.id == SessionToken.user_id
            ).where(
                SessionToken.token_hash == token_hash
            )
        ).first()

        if not authenticated:
            user = None
        else:
            session_token, user = authenticated
            if session_token.expires_at <= _utcnow_naive():
                s.delete(session_token)
                s.commit()
                user = None
            elif not user or not user.is_active or not user.email_verified_at:
                user = None
            elif user.role == "ADMIN":
                if (user.email or "").strip().lower() != "dentalaidestek@gmail.com":
                    user = None
                elif not s.get(AdminVerifiedSession, token_hash):
                    user = None

    if state is not None:
        state._dai_current_user_checked = True
        state._dai_current_user = user
    return user


def create_user_session(response: RedirectResponse, user_id: int, *, admin_otp_verified: bool = False) -> None:
    token = create_session_token()

    expires_at = _utcnow_naive().replace(
        microsecond=0
    )

    from datetime import timedelta
    expires_at = expires_at + timedelta(days=SESSION_DAYS)

    session_token = SessionToken(
        token_hash=hash_session_token(token),
        user_id=user_id,
        expires_at=expires_at,
    )

    with Session(engine, expire_on_commit=False) as s:
        s.add(session_token)
        if admin_otp_verified:
            s.add(AdminVerifiedSession(token_hash=hash_session_token(token), user_id=user_id))
        s.commit()

    response.set_cookie(
        key=SESSION_COOKIE,
        value=token,
        max_age=SESSION_DAYS * 24 * 60 * 60,
        httponly=True,
        samesite="lax",
        secure=True,
        path="/",
    )


def delete_user_session(request: Request) -> None:
    token = request.cookies.get(SESSION_COOKIE)

    if not token:
        return

    token_hash = hash_session_token(token)

    with Session(engine, expire_on_commit=False) as s:
        session_token = s.exec(
            select(SessionToken).where(
                SessionToken.token_hash == token_hash
            )
        ).first()

        if session_token:
            s.delete(session_token)
            s.commit()


def email_send_error_detail(exc: Exception) -> str:
    """E-posta gönderim hatasının gerçek nedenini kısa ve güvenli metne çevirir.

    Brevo hata gövdeleri (geçersiz anahtar, günlük kota, doğrulanmamış
    gönderen, reddedilen alıcı) aynen yüzeye çıkar: yönetici Render
    loglarına bakmadan 503 ekranından kaynağı görür. Anahtar/gönderen
    kimlik bilgisi gövdede taşınmaz; Brevo anahtarı hata mesajında yansıtmaz.
    """
    if isinstance(exc, urllib.error.HTTPError):
        try:
            body = exc.read().decode("utf-8", "ignore").replace("\n", " ")[:220]
        except Exception:  # noqa: BLE001 - gövde okunamazsa durum kodu yeterli
            body = ""
        return f"Brevo HTTP {exc.code}: {body or 'gövde yok'}"
    text = (str(exc) or exc.__class__.__name__).replace("\n", " ").strip()
    return text[:220]


def turkish_email_send_error(exc: Exception) -> str:
    """Ekranda gösterilecek kısa Türkçe neden; teknik ayrıntı yalnızca logda kalır.

    Kullanıcı ham backend metni (psycopg2, İngilizce sağlayıcı gövdeleri)
    görmez; kategoriye göre dürüst Türkçe cümle + kısa kod döner. Kod, Render
    loglarındaki ayrıntıyla eşleştirmek içindir."""
    detail = email_send_error_detail(exc)
    lowered = detail.lower()
    if "undefinedcolumn" in lowered or "does not exist" in lowered or "undefinedtable" in lowered:
        message, code = "Sunucu veritabanı güncelleniyor; birkaç dakika içinde tekrar deneyin.", "DB-SCHEMA"
    elif "tanımlı değil" in lowered:
        message, code = "E-posta servisi yapılandırılmamış; yönetici kontrolü gerekiyor.", "MAIL-CONFIG"
    elif "brevo http 401" in lowered or "brevo http 403" in lowered:
        message, code = "E-posta servisi anahtarı geçersiz; yönetici kontrolü gerekiyor.", "MAIL-AUTH"
    elif "brevo http 429" in lowered:
        message, code = "E-posta servisi günlük sınırına ulaştı; yarın tekrar deneyin.", "MAIL-QUOTA"
    elif lowered.startswith("brevo http"):
        message, code = "E-posta servisi isteği reddetti; kısa süre sonra tekrar deneyin.", "MAIL-SEND"
    elif "erişim hatası" in lowered or "name resolution" in lowered or "temporary failure" in lowered or "timed out" in lowered:
        message, code = "E-posta servisine ulaşılamadı; tekrar deneyin.", "MAIL-NET"
    else:
        message, code = "E-posta servisi şu anda yanıt vermiyor; kısa süre sonra tekrar deneyin.", "MAIL-ERR"
    logger.warning("E-posta gönderim hatası kod=%s ayrıntı=%s", code, detail)
    return f"{message} (Kod: {code})"


def send_email_verification_code(recipient_email: str, code: str) -> None:
    api_key = os.getenv("BREVO_API_KEY")
    if not api_key:
        raise RuntimeError("BREVO_API_KEY tanımlı değil.")
    payload = {
        "sender": {"name": os.getenv("BREVO_SENDER_NAME", "DENTAL AI Destek"), "email": os.getenv("BREVO_SENDER_EMAIL", "destek@dentalai.tr")},
        "to": [{"email": recipient_email}],
        "subject": "DENTAL AI - E-posta doğrulama kodunuz",
        "htmlContent": f"<div style='font-family:Arial,sans-serif'><h2>DENTAL AI</h2><p>Hesabınızı doğrulamak için kodunuz:</p><p style='font-size:28px;font-weight:700;letter-spacing:5px'>{code}</p><p>Kod 10 dakika geçerlidir ve yalnızca bir kez kullanılabilir.</p></div>",
        "textContent": f"DENTAL AI e-posta doğrulama kodunuz: {code}\nKod 10 dakika geçerlidir ve yalnızca bir kez kullanılabilir.",
    }
    req = urllib.request.Request("https://api.brevo.com/v3/smtp/email", data=json.dumps(payload).encode("utf-8"), method="POST", headers={"accept": "application/json", "api-key": api_key, "content-type": "application/json"})
    with urllib.request.urlopen(req, timeout=20) as response:
        if response.status < 200 or response.status >= 300:
            raise RuntimeError("Doğrulama e-postası gönderilemedi.")


def _ensure_email_verification_challenge(session: Session, user: User, *, renew: bool = False) -> EmailVerificationChallenge:
    locked_user = session.exec(select(User).where(User.id == user.id).with_for_update()).first()
    if not locked_user or not locked_user.is_active or locked_user.email_verified_at or not locked_user.email:
        raise ValueError("EMAIL_ALREADY_VERIFIED")
    challenge = session.exec(select(EmailVerificationChallenge).where(EmailVerificationChallenge.user_id == locked_user.id)).first()
    now = _utcnow_naive()
    if challenge:
        if not challenge.verified_at and challenge.expires_at > now and challenge.attempts < 5:
            return challenge
        if not renew:
            return challenge
        # Only an explicit, credential-verified renewal replaces an unusable
        # challenge, while reusing a valid one to avoid repeated email sends.
        session.delete(challenge)
        session.flush()
    code = f"{secrets.randbelow(1000000):06d}"
    challenge = EmailVerificationChallenge(user_id=locked_user.id, public_token=secrets.token_urlsafe(32), code_hash=hash_session_token(code), expires_at=now + timedelta(minutes=10))
    session.add(challenge)
    session.commit()
    session.refresh(challenge)
    try:
        send_email_verification_code(locked_user.email, code)
    except Exception:
        session.delete(challenge)
        session.commit()
        raise
    return challenge


def _verify_email_code(session: Session, user: User, challenge: EmailVerificationChallenge, code: str) -> bool:
    # Use the same user -> challenge lock order as renewal. This avoids
    # verification/renewal deadlocks and rechecks account state under the lock.
    locked_user = session.exec(
        select(User).where(User.id == user.id).with_for_update()
        .execution_options(populate_existing=True)
    ).first()
    if not locked_user or not locked_user.is_active or locked_user.email_verified_at:
        return False
    # Serialize attempts so a one-time code cannot be consumed twice.
    locked_challenge = session.exec(
        select(EmailVerificationChallenge)
        .where(EmailVerificationChallenge.id == challenge.id, EmailVerificationChallenge.public_token == challenge.public_token)
        .with_for_update()
    ).first()
    if not locked_challenge:
        return False

    now = _utcnow_naive()
    if (
        not user.is_active
        or user.email_verified_at
        or locked_challenge.user_id != user.id
        or locked_challenge.verified_at
        or locked_challenge.expires_at <= now
        or locked_challenge.attempts >= 5
    ):
        return False

    normalized_code = code.strip()
    if (
        not re.fullmatch(r"\d{6}", normalized_code)
        or not secrets.compare_digest(
            locked_challenge.code_hash,
            hash_session_token(normalized_code),
        )
    ):
        locked_challenge.attempts += 1
        session.add(locked_challenge)
        session.commit()
        return False

    locked_challenge.verified_at = now
    # Destroy the verifier secret after successful consumption so replay fails
    # even if a stale challenge object is reused by the caller.
    locked_challenge.code_hash = secrets.token_urlsafe(32)
    user.email_verified_at = now

    # Email verification is an authentication boundary. Revoke any token
    # issued before verification so a stale pre-verification session cannot
    # become valid immediately after the account is verified.
    stale_sessions = session.exec(
        select(SessionToken).where(SessionToken.user_id == user.id)
    ).all()
    for stale_session in stale_sessions:
        session.delete(stale_session)

    session.add(locked_challenge)
    session.add(user)
    session.commit()
    return True


def send_expert_device_code(recipient_email: str, code: str) -> None:
    api_key=os.getenv("BREVO_API_KEY")
    if not api_key: raise RuntimeError("BREVO_API_KEY tanımlı değil.")
    payload={"sender":{"name":os.getenv("BREVO_SENDER_NAME","DENTAL AI Destek"),"email":os.getenv("BREVO_SENDER_EMAIL","destek@dentalai.tr")},"to":[{"email":recipient_email}],"subject":"DENTAL AI - Yeni cihaz doğrulama kodu","htmlContent":f"<div style='font-family:Arial,sans-serif'><h2>DENTAL AI</h2><p>Uzman hesabınıza yeni bir cihazdan giriş yapılmak isteniyor.</p><p style='font-size:28px;font-weight:700;letter-spacing:5px'>{code}</p><p>Kod 10 dakika geçerlidir. Bu giriş size ait değilse kodu paylaşmayın.</p></div>","textContent":f"DENTAL AI yeni cihaz doğrulama kodunuz: {code}\nKod 10 dakika geçerlidir."}
    req=urllib.request.Request("https://api.brevo.com/v3/smtp/email",data=json.dumps(payload).encode("utf-8"),method="POST",headers={"accept":"application/json","api-key":api_key,"content-type":"application/json"})
    with urllib.request.urlopen(req,timeout=20) as response:
        if response.status<200 or response.status>=300: raise RuntimeError("Doğrulama e-postası gönderilemedi.")

def _is_verified_expert(session: Session, user_id: int) -> bool:
    p=session.exec(select(ExpertProfile).where(ExpertProfile.user_id==user_id)).first()
    return bool(
        p
        and p.application_status == "APPROVED"
        and p.verification_status == "VERIFIED"
        and p.specialty_verified
        and bool(p.credential_document_path)
        and bool(p.phone)
    )

# --- Yeni cihaz doğrulama (web + mobil ortak) ---------------------------------
# Hesap sahibi tanıdık cihazdan girerse oturum doğrudan açılır. Tanımadığımız
# bir cihazdan girişte e-postaya 6 haneli kod gider: kod aynı zamanda "yeni
# cihaz bildirimi"dir. Kod hash'li saklanır, 10 dakika geçerlidir, 5 hatalı
# denemede kilitlenir. Web'de cihaz kimliği httpOnly dai_dev çerezidir; mobilde
# istemcinin kalıcı olarak gönderdiği X-Device-Id başlığıdır.
DAI_DEVICE_COOKIE = "dai_dev"
TRUSTED_DEVICE_LIMIT = 5


def _device_key_hash(device_key: str) -> str:
    return hash_session_token(device_key)


def _empty_device_hash() -> str:
    return _device_key_hash("")


def _set_device_cookie(response, device_key: str) -> None:
    response.set_cookie(
        key=DAI_DEVICE_COOKIE,
        value=device_key,
        max_age=365 * 24 * 60 * 60,
        httponly=True,
        samesite="lax",
        secure=True,
        path="/",
    )


def _register_trusted_device(s: Session, user_id: int, device_key_hash: str, device_name: str, platform: str, public_key: Optional[str] = None) -> None:
    now = _utcnow_naive()
    row = s.exec(select(ExpertTrustedDevice).where(ExpertTrustedDevice.user_id == user_id, ExpertTrustedDevice.device_key_hash == device_key_hash)).first()
    if row:
        row.is_active = True
        row.revoked_at = None
        row.verified_at = now
        row.last_seen_at = now
        row.device_name = (device_name or "").strip()[:120] or row.device_name
        row.platform = (platform or "").strip()[:40] or row.platform
        if public_key:
            row.public_key = public_key.strip()[:8000] or row.public_key
        s.add(row)
        return
    # Kullanıcı başına güvenilir cihaz sayısını sınırla; en eskisini pasifleştir.
    active_rows = s.exec(
        select(ExpertTrustedDevice)
        .where(ExpertTrustedDevice.user_id == user_id, ExpertTrustedDevice.is_active == True)  # noqa: E712
        .order_by(ExpertTrustedDevice.last_seen_at.desc())
    ).all()
    for stale in active_rows[TRUSTED_DEVICE_LIMIT - 1:]:
        stale.is_active = False
        stale.revoked_at = now
        s.add(stale)
    s.add(ExpertTrustedDevice(
        user_id=user_id,
        device_key_hash=device_key_hash,
        device_name=(device_name or "").strip()[:120] or None,
        platform=(platform or "").strip()[:40] or None,
        public_key=(public_key or "").strip()[:8000] or None,
    ))


def _create_device_challenge(s: Session, user: User, device_key: str, device_name: str, platform: str, public_key: str = "") -> ExpertDeviceChallenge:
    now = _utcnow_naive()
    device_hash = _device_key_hash(device_key)
    recent = s.exec(
        select(ExpertDeviceChallenge)
        .where(
            ExpertDeviceChallenge.user_id == user.id,
            ExpertDeviceChallenge.device_key_hash == device_hash,
            ExpertDeviceChallenge.used_at == None,  # noqa: E711
            ExpertDeviceChallenge.attempts < 5,
        )
        .order_by(ExpertDeviceChallenge.created_at.desc())
    ).first()
    # 60 saniye içinde aynı cihaz için yeniden kod istenirse mevcut challenge
    # döner (e-posta pompalanmaz); süresi geçmişse yeni kod üretilir.
    if recent and recent.expires_at > now and recent.created_at > now - timedelta(seconds=60):
        return recent
    code = f"{secrets.randbelow(1000000):06d}"
    challenge = ExpertDeviceChallenge(
        user_id=user.id,
        device_key_hash=device_hash,
        device_name=(device_name or "").strip()[:120] or None,
        platform=(platform or "").strip()[:40] or None,
        public_key=(public_key or "").strip()[:8000] or None,
        code_hash=hash_session_token(code),
        expires_at=now + timedelta(minutes=10),
        public_token=secrets.token_urlsafe(32),
    )
    s.add(challenge)
    s.commit()
    s.refresh(challenge)
    send_expert_device_code(user.email, code)
    return challenge


def _verify_device_challenge_code(ch: ExpertDeviceChallenge, code: str) -> bool:
    return secrets.compare_digest(ch.code_hash, hash_session_token((code or "").strip()))

def send_brevo_password_reset_email(
    recipient_email: str,
    reset_link: str,
) -> None:
    api_key = os.getenv("BREVO_API_KEY")
    sender_email = os.getenv("BREVO_SENDER_EMAIL", "destek@dentalai.tr")
    sender_name = os.getenv("BREVO_SENDER_NAME", "DENTAL AI Destek")

    if not api_key:
        raise RuntimeError("BREVO_API_KEY tanımlı değil.")

    payload = {
        "sender": {
            "name": sender_name,
            "email": sender_email,
        },
        "to": [
            {
                "email": recipient_email,
            }
        ],
        "subject": "DENTAL AI - Şifre Sıfırlama",
        "htmlContent": f"""
        <div style="font-family:Arial,sans-serif;max-width:600px;margin:auto;">
            <h2>🦷 DENTAL AI</h2>
            <p>Şifrenizi sıfırlamak için aşağıdaki butona tıklayın:</p>
            <p>
                <a href="{reset_link}"
                   style="display:inline-block;padding:12px 20px;
                          background:#2563eb;color:#fff;
                          text-decoration:none;border-radius:8px;">
                    Şifremi Sıfırla
                </a>
            </p>
            <p>Bu bağlantı 30 dakika boyunca geçerlidir ve yalnızca bir kez kullanılabilir.</p>
            <p>Eğer bu işlemi siz başlatmadıysanız bu e-postayı dikkate almayın.</p>
        </div>
        """,
        "textContent": (
            "DENTAL AI şifre sıfırlama bağlantınız: "
            + reset_link
            + "\n\nBu bağlantı 30 dakika boyunca geçerlidir ve yalnızca bir kez kullanılabilir."
        ),
    }

    data = json.dumps(payload).encode("utf-8")

    request = urllib.request.Request(
        "https://api.brevo.com/v3/smtp/email",
        data=data,
        method="POST",
        headers={
            "accept": "application/json",
            "api-key": api_key,
            "content-type": "application/json",
        },
    )

    try:
        with urllib.request.urlopen(request, timeout=20) as response:
            if response.status < 200 or response.status >= 300:
                raise RuntimeError(
                    f"Brevo e-posta gönderimi başarısız: HTTP {response.status}"
                )
    except urllib.error.HTTPError as exc:
        raise RuntimeError(
            f"Brevo e-posta gönderimi başarısız: HTTP {exc.code}"
        ) from exc
    except urllib.error.URLError as exc:
        raise RuntimeError(
            "Brevo e-posta gönderimi sırasında bağlantı hatası oluştu."
        ) from exc


app = FastAPI(title="DENTAL-AI", version="0.1.0", docs_url=None, redoc_url=None, openapi_url=None)
app.add_middleware(RequestLimits, max_bytes=int(os.getenv("DENTAL_MAX_REQUEST_BYTES", str(128 * 1024 * 1024))))

from app.object_cache import StorageScopeMiddleware
app.add_middleware(StorageScopeMiddleware)



@app.get("/about", response_class=HTMLResponse)
def about_page(request: Request):
    return templates.TemplateResponse(
        request=request,
        name="info_page.html",
        context={
            "page": "about",
            "title": "Hakkında",
        },
    )


@app.get("/legal", response_class=HTMLResponse)
def legal_index(request: Request):
    return templates.TemplateResponse(
        request=request,
        name="info_page.html",
        context={
            "page": "legal",
            "title": "Sözleşmeler ve Politikalar",
        },
    )


@app.get("/contact", response_class=HTMLResponse)
def contact_page(request: Request):
    return templates.TemplateResponse(
        request=request,
        name="info_page.html",
        context={
            "page": "contact",
            "title": "İletişim",
        },
    )


def _support_case_is_selectable(session: Session, case: ConsultationCase, user_id: int, now: Optional[datetime] = None) -> bool:
    """Only real conversations are reportable; requester may also report an unanswered expert timeout."""
    if user_id not in {case.requester_user_id, case.expert_user_id}:
        return False
    has_message=session.exec(select(ConsultationMessage.id).where(ConsultationMessage.case_id==case.id).limit(1)).first() is not None
    if has_message:
        return True
    now=now or _utcnow_naive()
    return user_id==case.requester_user_id and now>case.expert_response_deadline


def _support_read_state(session: Session, ticket_id: int, reader_role: str) -> SupportTicketReadState:
    role = reader_role.strip().upper()
    key = f"{ticket_id}:{role}"
    state = session.exec(select(SupportTicketReadState).where(SupportTicketReadState.reader_key == key)).first()
    if not state:
        state = SupportTicketReadState(reader_key=key, ticket_id=ticket_id, reader_role=role)
        session.add(state)
        session.flush()
    return state


def _support_unread_count(session: Session, ticket_id: int, reader_role: str) -> int:
    role = reader_role.strip().upper()
    state = session.exec(select(SupportTicketReadState).where(
        SupportTicketReadState.reader_key == f"{ticket_id}:{role}"
    )).first()
    cursor = int(state.last_read_message_id) if state and state.last_read_message_id is not None else -1
    message_cursor=max(cursor,0)
    count=int(session.exec(select(func.count(SupportTicketMessage.id)).where(
        SupportTicketMessage.ticket_id == ticket_id,
        SupportTicketMessage.id > message_cursor,
        SupportTicketMessage.sender_role != role,
    )).one() or 0)
    if role=="ADMIN" and cursor < 0:
        count += 1
    return count


def _mark_support_read(session: Session, ticket_id: int, reader_role: str, through_message_id: Optional[int] = None) -> int:
    role = reader_role.strip().upper()
    state = _support_read_state(session, ticket_id, role)
    latest_other = session.exec(select(func.max(SupportTicketMessage.id)).where(
        SupportTicketMessage.ticket_id == ticket_id,
        SupportTicketMessage.sender_role != role,
        *([SupportTicketMessage.id <= through_message_id] if through_message_id is not None else []),
    )).one()
    if latest_other and int(latest_other) > int(state.last_read_message_id if state.last_read_message_id is not None else -1):
        state.last_read_message_id = int(latest_other)
    elif role=="ADMIN" and int(state.last_read_message_id if state.last_read_message_id is not None else -1) < 0:
        state.last_read_message_id = 0
    state.updated_at = _utcnow_naive()
    session.add(state)
    session.flush()
    return _support_unread_count(session, ticket_id, role)


def _support_user_can_reply(session: Session, ticket: SupportTicket) -> bool:
    if ticket.status == "CLOSED":
        return False
    latest = session.exec(select(SupportTicketMessage).where(
        SupportTicketMessage.ticket_id == ticket.id
    ).order_by(SupportTicketMessage.id.desc()).limit(1)).first()
    return bool(latest and latest.sender_role == "ADMIN")


def _support_message_payload(ticket: SupportTicket, message: SupportTicketMessage, *, viewer_role: str) -> dict:
    return {
        "ticket_id": ticket.id,
        "message_id": message.id,
        "sender_role": message.sender_role,
        "is_outgoing": message.sender_role == viewer_role,
        "status": ticket.status,
        "created_at": message.created_at.isoformat(),
        "message": message.message,
    }


def _support_unread_map(session: Session, ticket_ids: list[int], reader_role: str) -> dict[int, int]:
    if not ticket_ids:return {}
    states=session.exec(select(SupportTicketReadState).where(SupportTicketReadState.ticket_id.in_(ticket_ids),SupportTicketReadState.reader_role==reader_role)).all()
    cursors={st.ticket_id:int(st.last_read_message_id) if st.last_read_message_id is not None else -1 for st in states}
    totals_rows=session.exec(select(SupportTicketMessage.ticket_id,func.count(SupportTicketMessage.id)).where(SupportTicketMessage.ticket_id.in_(ticket_ids),SupportTicketMessage.sender_role!=reader_role).group_by(SupportTicketMessage.ticket_id)).all()
    totals={ticket_id:int(count or 0) for ticket_id,count in totals_rows}
    read_rows=session.exec(select(SupportTicketMessage.ticket_id,func.count(SupportTicketMessage.id)).where(SupportTicketMessage.ticket_id.in_(ticket_ids),SupportTicketMessage.sender_role!=reader_role,SupportTicketMessage.id <= func.coalesce(SupportTicketReadState.last_read_message_id,0)).join(SupportTicketReadState,(SupportTicketReadState.ticket_id==SupportTicketMessage.ticket_id)&(SupportTicketReadState.reader_role==reader_role)).group_by(SupportTicketMessage.ticket_id)).all()
    reads={ticket_id:int(count or 0) for ticket_id,count in read_rows}
    return {ticket_id:max(0,totals.get(ticket_id,0)-reads.get(ticket_id,0))+(1 if reader_role=="ADMIN" and cursors.get(ticket_id,-1)<0 else 0) for ticket_id in ticket_ids}


def _ensure_report_support_tickets(session: Session, reports: list[UserReport]) -> dict[int, SupportTicket]:
    """Give moderation reports the same private support-conversation primitive as support requests."""
    report_ids=[r.id for r in reports if r.id is not None]
    if not report_ids:return {}
    linked=session.exec(select(SupportTicket).where(SupportTicket.source_type=="REPORT",SupportTicket.source_id.in_(report_ids))).all()
    by_report={t.source_id:t for t in linked if t.source_id is not None}
    created=False
    for report in reports:
        if report.id is None or report.id in by_report:continue
        ticket=SupportTicket(
            user_id=report.reporter_user_id,
            subject=f"Uzman bildiriminiz · Vaka #{report.case_id}" if report.case_id else "Uzman bildiriminiz",
            message=report.detail or "Ek açıklama yok.",
            case_id=report.case_id,
            source_type="REPORT",
            source_id=report.id,
            status="CLOSED" if report.status=="CLOSED" else ("IN_PROGRESS" if report.status=="IN_PROGRESS" else "OPEN"),
            created_at=report.created_at,
            updated_at=report.created_at,
        )
        session.add(ticket);session.flush();by_report[report.id]=ticket;created=True
    if created:session.commit()
    return by_report

@app.get("/support-request", response_class=HTMLResponse)
def support_request_page(request: Request):
    user=get_current_user(request)
    tickets=[]; reports=[]; conversation_options=[]
    if user:
        with Session(engine, expire_on_commit=False) as s:
            tickets=s.exec(select(SupportTicket).where(SupportTicket.user_id==user.id,SupportTicket.source_type=="SUPPORT").order_by(SupportTicket.created_at.desc())).all()
            reports=s.exec(select(UserReport).where(UserReport.reporter_user_id==user.id).order_by(UserReport.created_at.desc())).all()
            report_ticket_by_report=_ensure_report_support_tickets(s,reports)
            all_visible_tickets=tickets+list(report_ticket_by_report.values())
            ticket_ids=[ticket.id for ticket in all_visible_tickets if ticket.id is not None]
            support_messages_by_ticket={ticket_id:[] for ticket_id in ticket_ids}
            cases=s.exec(select(ConsultationCase).where((ConsultationCase.requester_user_id==user.id) | (ConsultationCase.expert_user_id==user.id)).order_by(ConsultationCase.requested_at.desc())).all()
            case_ids=[case.id for case in cases if case.id is not None]
            messages=s.exec(select(ConsultationMessage).where(ConsultationMessage.case_id.in_(case_ids))).all() if case_ids else []
            messaged_case_ids={m.case_id for m in messages}
            now=_utcnow_naive()
            for case in cases:
                has_message=case.id in messaged_case_ids
                if not has_message and not (user.id==case.requester_user_id and now>case.expert_response_deadline):
                    continue
                other_id=case.expert_user_id if user.id==case.requester_user_id else case.requester_user_id
                other=s.get(User,other_id)
                conversation_options.append({"case":case,"other":other})
            support_states=s.exec(select(SupportTicketReadState).where(SupportTicketReadState.ticket_id.in_(ticket_ids),SupportTicketReadState.reader_role=="USER")).all() if ticket_ids else []
            support_cursors={st.ticket_id:int(st.last_read_message_id) if st.last_read_message_id is not None else -1 for st in support_states}
            support_total_rows=s.exec(select(SupportTicketMessage.ticket_id,func.count(SupportTicketMessage.id)).where(SupportTicketMessage.ticket_id.in_(ticket_ids),SupportTicketMessage.sender_role!="USER").group_by(SupportTicketMessage.ticket_id)).all() if ticket_ids else []
            support_totals={ticket_id:int(count or 0) for ticket_id,count in support_total_rows}
            support_read_rows=s.exec(select(SupportTicketMessage.ticket_id,func.count(SupportTicketMessage.id)).where(SupportTicketMessage.ticket_id.in_(ticket_ids),SupportTicketMessage.sender_role!="USER",SupportTicketMessage.id <= func.coalesce(SupportTicketReadState.last_read_message_id,0)).join(SupportTicketReadState,(SupportTicketReadState.ticket_id==SupportTicketMessage.ticket_id)&(SupportTicketReadState.reader_role=="USER")).group_by(SupportTicketMessage.ticket_id)).all() if ticket_ids else []
            support_reads={ticket_id:int(count or 0) for ticket_id,count in support_read_rows}
            support_unread_by_ticket={ticket_id:max(0,support_totals.get(ticket_id,0)-support_reads.get(ticket_id,0)) for ticket_id in ticket_ids}
            latest_id_rows=s.exec(select(SupportTicketMessage.ticket_id,func.max(SupportTicketMessage.id)).where(SupportTicketMessage.ticket_id.in_(ticket_ids)).group_by(SupportTicketMessage.ticket_id)).all() if ticket_ids else []
            latest_ids=[message_id for _,message_id in latest_id_rows if message_id is not None]
            latest_messages=s.exec(select(SupportTicketMessage).where(SupportTicketMessage.id.in_(latest_ids))).all() if latest_ids else []
            latest_by_ticket={support_msg.ticket_id:support_msg for support_msg in latest_messages}
            support_can_reply_by_ticket={t.id:bool(t.status!="CLOSED" and latest_by_ticket.get(t.id) and latest_by_ticket[t.id].sender_role=="ADMIN") for t in all_visible_tickets if t.id is not None}
            support_waiting_by_ticket={t.id:bool(latest_by_ticket.get(t.id) and latest_by_ticket[t.id].sender_role=="USER") for t in all_visible_tickets if t.id is not None}
    return templates.TemplateResponse(request=request,name="support_request.html",context={"title":"Destek Talebi Oluştur","user":user,"tickets":tickets,"reports":reports,"conversation_options":conversation_options,"support_messages_by_ticket":support_messages_by_ticket if user else {},"support_unread_by_ticket":support_unread_by_ticket if user else {},"support_can_reply_by_ticket":support_can_reply_by_ticket if user else {},"support_waiting_by_ticket":support_waiting_by_ticket if user else {},"report_ticket_by_report":report_ticket_by_report if user else {}})

@app.get("/support-request/fragment", response_class=HTMLResponse)
def support_request_fragment(request: Request):
    user=get_current_user(request)
    if not user:return HTMLResponse("",status_code=401)
    with Session(engine, expire_on_commit=False) as s:
        tickets=s.exec(select(SupportTicket).where(SupportTicket.user_id==user.id,SupportTicket.source_type=="SUPPORT").order_by(SupportTicket.created_at.desc())).all()
        reports=s.exec(select(UserReport).where(UserReport.reporter_user_id==user.id).order_by(UserReport.created_at.desc())).all()
        report_ticket_by_report=_ensure_report_support_tickets(s,reports)
        all_visible_tickets=tickets+list(report_ticket_by_report.values())
        ticket_ids=[t.id for t in all_visible_tickets if t.id is not None]
        by_ticket={ticket_id:[] for ticket_id in ticket_ids}
        support_states=s.exec(select(SupportTicketReadState).where(SupportTicketReadState.ticket_id.in_(ticket_ids),SupportTicketReadState.reader_role=="USER")).all() if ticket_ids else []
        support_cursors={st.ticket_id:int(st.last_read_message_id) if st.last_read_message_id is not None else -1 for st in support_states}
        support_total_rows=s.exec(select(SupportTicketMessage.ticket_id,func.count(SupportTicketMessage.id)).where(SupportTicketMessage.ticket_id.in_(ticket_ids),SupportTicketMessage.sender_role!="USER").group_by(SupportTicketMessage.ticket_id)).all() if ticket_ids else []
        support_totals={ticket_id:int(count or 0) for ticket_id,count in support_total_rows}
        support_read_rows=s.exec(select(SupportTicketMessage.ticket_id,func.count(SupportTicketMessage.id)).where(SupportTicketMessage.ticket_id.in_(ticket_ids),SupportTicketMessage.sender_role!="USER",SupportTicketMessage.id <= func.coalesce(SupportTicketReadState.last_read_message_id,0)).join(SupportTicketReadState,(SupportTicketReadState.ticket_id==SupportTicketMessage.ticket_id)&(SupportTicketReadState.reader_role=="USER")).group_by(SupportTicketMessage.ticket_id)).all() if ticket_ids else []
        support_reads={ticket_id:int(count or 0) for ticket_id,count in support_read_rows}
        support_unread_by_ticket={ticket_id:max(0,support_totals.get(ticket_id,0)-support_reads.get(ticket_id,0)) for ticket_id in ticket_ids}
        latest_id_rows=s.exec(select(SupportTicketMessage.ticket_id,func.max(SupportTicketMessage.id)).where(SupportTicketMessage.ticket_id.in_(ticket_ids)).group_by(SupportTicketMessage.ticket_id)).all() if ticket_ids else []
        latest_ids=[message_id for _,message_id in latest_id_rows if message_id is not None]
        latest_messages=s.exec(select(SupportTicketMessage).where(SupportTicketMessage.id.in_(latest_ids))).all() if latest_ids else []
        latest_by_ticket={support_msg.ticket_id:support_msg for support_msg in latest_messages}
        support_can_reply_by_ticket={t.id:bool(t.status!="CLOSED" and latest_by_ticket.get(t.id) and latest_by_ticket[t.id].sender_role=="ADMIN") for t in all_visible_tickets if t.id is not None}
        support_waiting_by_ticket={t.id:bool(latest_by_ticket.get(t.id) and latest_by_ticket[t.id].sender_role=="USER") for t in all_visible_tickets if t.id is not None}
    return templates.TemplateResponse(request=request,name="_support_status_regions.html",context={"tickets":tickets,"reports":reports,"support_messages_by_ticket":by_ticket,"support_unread_by_ticket":support_unread_by_ticket,"support_can_reply_by_ticket":support_can_reply_by_ticket,"support_waiting_by_ticket":support_waiting_by_ticket,"report_ticket_by_report":report_ticket_by_report})

@app.post("/support-request")
@offload
def contact_submit(request: Request, subject: str = Form(...), message: str = Form(...), case_id: str = Form("")):
    wants_json=request.headers.get("x-requested-with")=="XMLHttpRequest" or "application/json" in request.headers.get("accept","")
    user=get_current_user(request)
    subject=subject.strip()[:160];message=message.strip()[:4000]
    if not subject or not message:return HTMLResponse("Konu ve mesaj gerekli.",status_code=400)
    linked_case_id=None
    raw_case_id=(case_id or "").strip()
    requested_case_id=None
    if raw_case_id:
        try:requested_case_id=int(raw_case_id)
        except ValueError:return HTMLResponse("Geçersiz konuşma seçimi.",status_code=400)
    with Session(engine, expire_on_commit=False) as s:
        if requested_case_id is not None:
            if not user:return HTMLResponse("Bir konuşmayı destek talebine bağlamak için giriş yapmalısınız.",status_code=403)
            case=s.get(ConsultationCase,requested_case_id)
            if not case or not _support_case_is_selectable(s,case,user.id):
                return HTMLResponse("Bu konuşmayı destek talebine bağlama yetkiniz yok.",status_code=403)
            linked_case_id=case.id
        ticket=SupportTicket(user_id=user.id if user else None,subject=subject,message=message,case_id=linked_case_id)
        s.add(ticket);s.flush()
        admin_events=[]
        if user:
            admins=s.exec(select(User).where(User.role=="ADMIN",User.is_active==True)).all()
            for admin in admins:
                admin_events.append(_record_realtime_event(s,admin.id,"SUPPORT_TICKET_CREATED","support_ticket",ticket.id,{"ticket_id":ticket.id,"user_id":user.id,"subject":ticket.subject,"status":"OPEN","requires_fragment":True}))
        s.commit()
    for event in admin_events: on_loop(_publish_realtime_event, event)
    if wants_json:return JSONResponse({"ok":True,"ticket_id":ticket.id,"status":"OPEN"})
    return RedirectResponse("/support-request?sent=1",status_code=303)


@app.get("/support-request/{ticket_id}/conversation", response_class=JSONResponse)
def support_ticket_user_conversation(request: Request, ticket_id: int, before_id: Optional[int] = None):
    user=get_current_user(request)
    if not user:return JSONResponse({"ok":False},status_code=401)
    limit=5
    with Session(engine,expire_on_commit=False) as s:
        ticket=s.get(SupportTicket,ticket_id)
        if not ticket or ticket.user_id!=user.id:return JSONResponse({"ok":False},status_code=404)
        q=select(SupportTicketMessage).where(SupportTicketMessage.ticket_id==ticket.id)
        if before_id is not None:q=q.where(SupportTicketMessage.id < before_id)
        rows=s.exec(q.order_by(SupportTicketMessage.id.desc()).limit(limit+1)).all()
        has_more=len(rows)>limit
        rows=list(reversed(rows[:limit]))
        initial_message=ticket.message
        if ticket.source_type=="REPORT" and ticket.source_id:
            report=s.get(UserReport,ticket.source_id)
            if report:
                parts=[f"Bildirme nedeni: {report.reason}"]
                if report.detail: parts.append(report.detail)
                initial_message="\n\n".join(parts)
        return JSONResponse({"ok":True,"ticket":{"id":ticket.id,"subject":ticket.subject,"status":ticket.status,"created_at":ticket.created_at.isoformat(),"initial_message":initial_message},"messages":[{"id":m.id,"sender_role":m.sender_role,"message":m.message,"created_at":m.created_at.isoformat()} for m in rows],"has_more":has_more,"next_before_id":rows[0].id if has_more and rows else None,"read_through":rows[-1].id if rows else 0,"unread_count":_support_unread_count(s,ticket.id,"USER"),"can_reply":_support_user_can_reply(s,ticket)})


@app.post("/support-request/{ticket_id}/reply")
@offload
def support_ticket_user_reply(request: Request, ticket_id: int, message: str = Form(...)):
    user=get_current_user(request)
    if not user:return RedirectResponse("/login",status_code=303)
    message=message.strip()[:4000]
    if not message:return HTMLResponse("Mesaj boş olamaz.",status_code=400)
    admin_events=[]
    with Session(engine, expire_on_commit=False) as s:
        ticket=s.exec(select(SupportTicket).where(SupportTicket.id==ticket_id).with_for_update()).first()
        if not ticket or ticket.user_id!=user.id:return HTMLResponse("Talep bulunamadı.",status_code=404)
        if ticket.status=="CLOSED":return HTMLResponse("Bu destek talebi kapatılmış. Yeni bir destek talebi oluşturabilirsiniz.",status_code=409)
        # Reply entitlement belongs to the support-message turn, never to ticket lifecycle status.
        if not _support_user_can_reply(s,ticket):
            return HTMLResponse("Destek Ekibinin yeni mesajını beklerken tekrar yanıt gönderemezsiniz.",status_code=409)
        support_message=SupportTicketMessage(ticket_id=ticket.id,sender_user_id=user.id,sender_role="USER",message=message)
        s.add(support_message);s.flush()
        # Conversation turn is authoritative for the waiting direction.
        ticket.status="USER_REPLIED"
        ticket.updated_at=_utcnow_naive();s.add(ticket)
        admins=s.exec(select(User).where(User.role=="ADMIN",User.is_active==True)).all()
        for admin in admins:
            admin_events.append(_record_realtime_event(
                s,admin.id,"SUPPORT_MESSAGE_CREATED","support_ticket_message",support_message.id,
                _support_message_payload(ticket,support_message,viewer_role="ADMIN"),
            ))
        s.commit()
    for event in admin_events:on_loop(_publish_realtime_event, event)
    if request.headers.get("x-requested-with")=="XMLHttpRequest" or "application/json" in request.headers.get("accept",""):
        return JSONResponse({"ok":True,"ticket_id":ticket.id,"status":ticket.status,"message_id":support_message.id,"message":support_message.message,"created_at":support_message.created_at.isoformat(),"sender_role":"USER","can_reply":False})
    return RedirectResponse("/support-request?reply_sent=1",status_code=303)


@app.post("/support-request/{ticket_id}/read")
@offload
def support_ticket_user_read(request: Request, ticket_id: int, through_message_id: Optional[int] = Form(None)):
    user=get_current_user(request)
    if not user:return JSONResponse({"ok":False},status_code=401)
    with Session(engine,expire_on_commit=False) as s:
        ticket=s.get(SupportTicket,ticket_id)
        if not ticket or ticket.user_id!=user.id:return JSONResponse({"ok":False},status_code=404)
        remaining=_mark_support_read(s,ticket.id,"USER",through_message_id)
        s.commit()
    return {"ok":True,"ticket_id":ticket_id,"unread_count":remaining}


@app.get("/legal/{document}", response_class=HTMLResponse)
def legal_document(request: Request, document: str):
    legal = LEGAL_TEXTS.get(document)

    if not legal:
        return HTMLResponse(
            "Hukuki metin bulunamadı.",
            status_code=404,
        )

    return templates.TemplateResponse(
        request=request,
        name="legal.html",
        context={
            "title": legal["title"],
            "content": legal["content"],
            "version": LEGAL_VERSION,
        },
    )


@app.get("/register", response_class=HTMLResponse)
def register_page(request: Request):
    return templates.TemplateResponse(
        request=request,
        name="register.html",
        context={"error": None},
    )


@app.post("/register")
def register_user(
    request: Request,
    display_name: str = Form(...),
    email: str = Form(...),
    username: str = Form(...),
    password: str = Form(...),
    university: str = Form(...),
    professional_title: str = Form(...),
    specialty: str = Form(""),
    accept_terms: Optional[str] = Form(None),
    kvkk_informed: Optional[str] = Form(None),
    accept_clinical: Optional[str] = Form(None),
):
    registration_rate_key = _check_registration_rate(request)
    _record_registration_attempt(registration_rate_key)
    display_name = display_name.strip()
    email = email.strip().lower()
    username = username.strip().lower()
    university = university.strip()
    professional_title = professional_title.strip()
    specialty = specialty.strip()

    if professional_title not in PROFESSIONAL_TITLES:
        return templates.TemplateResponse(
            request=request, name="register.html",
            context={"error": "Geçerli bir mesleki unvan seçin."},
            status_code=400,
        )

    is_student = professional_title == "Öğrenci"
    is_specialist_bool = professional_title in {
        "Uzman Diş Hekimi", "Dr. Öğr. Üyesi", "Doç. Dr.", "Prof. Dr."
    }
    graduation_status = "Öğrenci" if is_student else "Mezun"

    if is_student:
        specialty = ""

    if not accept_terms or not kvkk_informed or not accept_clinical:
        return templates.TemplateResponse(
            request=request,
            name="register.html",
            context={
                "error": "Üyelik koşulları, KVKK bilgilendirmesi ve klinik kullanım koşulları onaylanmalıdır.",
            },
            status_code=400,
        )

    if len(password) < 8:
        return templates.TemplateResponse(
            "register.html",
            {
                "request": request,
                "error": "Şifre en az 8 karakter olmalıdır.",
            },
            status_code=400,
        )

    if len(username) < 8:
        return templates.TemplateResponse(
            "register.html",
            {
                "request": request,
                "error": "Kullanıcı adı en az 8 karakter olmalıdır.",
            },
            status_code=400,
        )

    if not display_name or not email or not username or not university or not professional_title:
        return templates.TemplateResponse(
            "register.html",
            {
                "request": request,
                "error": "Tüm alanları doldurun.",
            },
            status_code=400,
        )

    if is_specialist_bool and not specialty:
        return templates.TemplateResponse(
            "register.html",
            {
                "request": request,
                "error": "Seçtiğiniz unvan için uzmanlık alanını yazmalısınız.",
            },
            status_code=400,
        )

    with Session(engine, expire_on_commit=False) as s:
        _lock_email_changes(s, email)
        if _email_is_permanently_blocked(s, email):
            return templates.TemplateResponse(
                request=request,
                name="register.html",
                context={"error": "Bu e-posta adresiyle yeniden üyelik oluşturulamaz."},
                status_code=403,
            )

        existing_username = s.exec(
            select(User).where(User.username == username)
        ).first()

        if existing_username:
            return templates.TemplateResponse(
                request=request,
                name="register.html",
                context={"error": "Bu kullanıcı adı zaten kullanılıyor."},
                status_code=400,
            )

        canonical_email = _canonical_registration_email(email)
        existing_email = next(
            (
                row
                for row in s.exec(select(User).where(User.email != None)).all()
                if _canonical_registration_email(row.email or "") == canonical_email
            ),
            None,
        )

        if existing_email:
            return templates.TemplateResponse(
                request=request,
                name="register.html",
                context={"error": "Bu e-posta adresi zaten kayıtlı."},
                status_code=400,
            )

        user = User(
            username=username,
            role="DOCTOR",
            display_name=display_name,
            password_hash=hash_password(password),
            email=email,
            is_active=True,
        )

        s.add(user)
        s.commit()
        s.refresh(user)

        doctor_profile = DoctorProfile(
            user_id=user.id,
            university=university,
            graduation_status=graduation_status,
            graduation_year=None,
            is_specialist=is_specialist_bool,
            specialty=specialty if is_specialist_bool else None,
        )
        s.add(doctor_profile)
        s.add(UserAccountMeta(
            user_id=user.id,
            professional_title=professional_title,
        ))

        agreement_records = [
            AgreementAcceptance(
                user_id=user.id,
                agreement_type="TERMS",
                agreement_version=LEGAL_VERSION,
            ),
            AgreementAcceptance(
                user_id=user.id,
                agreement_type="KVKK_INFORMATION",
                agreement_version=LEGAL_VERSION,
            ),
            AgreementAcceptance(
                user_id=user.id,
                agreement_type="CLINICAL_TERMS",
                agreement_version=LEGAL_VERSION,
            ),
        ]

        for agreement in agreement_records:
            s.add(agreement)

        s.commit()

        response = RedirectResponse(
            url="/",
            status_code=303,
        )

        create_user_session(response, user.id)

        return response


@app.get("/account", response_class=HTMLResponse)
def account_page(request: Request):
    return _account_page_response(request)


def _account_page_response(request: Request, *, error=None, pending=None, status=200):
    user = get_current_user(request)

    if not user:
        return RedirectResponse("/login", status_code=303)

    with Session(engine, expire_on_commit=False) as s:
        doctor_profile = s.exec(
            select(DoctorProfile).where(DoctorProfile.user_id == user.id)
        ).first()
        account_meta = s.exec(
            select(UserAccountMeta).where(UserAccountMeta.user_id == user.id)
        ).first()

        challenge = s.get(EmailChangeChallenge, user.id)

    pending_email = None
    if (challenge and challenge.expires_at > _utcnow_naive() and challenge.attempts < 5
            and challenge.session_hash == hash_session_token(request.cookies.get(SESSION_COOKIE, ""))
            and challenge.old_email == user.email and challenge.password_snapshot == hash_session_token(user.password_hash or "")):
        pending_email = challenge.new_email

    next_username_change_at = None
    if account_meta and account_meta.username_changed_at:
        next_username_change_at = account_meta.username_changed_at + timedelta(days=15)

    return templates.TemplateResponse(
        request=request,
        name="account.html",
        context={
            "user": user,
            "doctor_profile": doctor_profile,
            "account_meta": account_meta,
            "next_username_change_at": next_username_change_at,
            "email_change_pending": pending if pending is not None else pending_email,
            "error": error,
            "success": (
                "Profil fotoğrafınız güncellendi."
                if request.query_params.get("photo_saved") == "1"
                else "Ad soyadınız güncellendi."
                if request.query_params.get("name_saved") == "1"
                else "Mesleki durumunuz güncellendi. Ana ekran öncelikleriniz yeni durumunuza göre düzenlendi; mevcut kayıtlarınız silinmedi."
                if request.query_params.get("profile_updated") == "1" else None
            ),
        },
        status_code=status,
    )


def _profile_photo_version(reference: Optional[str]) -> str:
    if not reference:
        return "0"
    return hashlib.sha256(str(reference).encode("utf-8")).hexdigest()[:16]


def _profile_photo_url(user: Optional[User]) -> Optional[str]:
    if not user or not user.id or not user.profile_photo_path:
        return None
    return f"/profile-photo/{user.id}?v={_profile_photo_version(user.profile_photo_path)}"


def _queue_uncommitted_account_asset_cleanup(reference: Optional[str]) -> None:
    """Persist cleanup for a newly written account asset whose DB transaction failed.

    Do not delete directly: the failed write may still share a legacy or
    idempotently reused key with current metadata. The collector performs the
    authoritative reference check before touching object storage.
    """
    if not reference:
        return
    try:
        from app.work_jobs import enqueue_account_asset_cleanup, is_account_asset_reference
        if not is_account_asset_reference(str(reference)):
            logger.warning("Uncommitted account asset is outside the cleanup allowlist")
            return
        with Session(engine, expire_on_commit=False) as cleanup_session:
            if enqueue_account_asset_cleanup(cleanup_session, str(reference)):
                cleanup_session.commit()
    except Exception:
        logger.warning("Uncommitted account asset cleanup could not be queued", exc_info=True)


def _remove_replaced_profile_photo(previous: Optional[str], current: Optional[str]) -> None:
    """Legacy fallback only; current generated keys are queued in the metadata transaction."""
    if previous and previous != current:
        from app.work_jobs import is_account_asset_reference
        if is_account_asset_reference(previous):
            return
        try:
            storage_delete(previous)
        except Exception:
            logger.warning("Legacy superseded profile photo could not be removed", exc_info=True)


@app.get("/profile-photo/{user_id}")
def profile_photo(request: Request, user_id: int):
    viewer = get_current_user(request)
    if not viewer:
        return HTMLResponse("Giriş gerekli.", status_code=401)
    with Session(engine, expire_on_commit=False) as s:
        target = s.get(User, user_id)
        reference = target.profile_photo_path if target else None
    if not reference:
        return HTMLResponse("Profil fotoğrafı bulunamadı.", status_code=404)
    # Avoid a remote HEAD followed by a remote GET on a cold instance. The
    # materialization call already proves existence and fills the local cache.
    try:
        path = storage_ensure_local(reference)
    except FileNotFoundError:
        return HTMLResponse("Profil fotoğrafı bulunamadı.", status_code=404)
    except Exception:
        logger.exception("Profile photo could not be materialized: user_id=%s", user_id)
        return HTMLResponse("Profil fotoğrafı geçici olarak yüklenemedi.", status_code=503)
    return FileResponse(path, media_type="image/jpeg", headers={"Cache-Control": "private, max-age=31536000, immutable"})


@app.post("/account/profile-photo")
@offload
def account_profile_photo(request: Request, profile_photo_data: str = Form(...)):
    user = get_current_user(request)
    if not user:
        return RedirectResponse("/login", status_code=303)
    try:
        path = _save_profile_photo(user.id, profile_photo_data)
    except ValueError as exc:
        return HTMLResponse(str(exc), status_code=400)
    previous_path = None
    try:
        with Session(engine, expire_on_commit=False) as s:
            db_user = s.get(User, user.id)
            previous_path = db_user.profile_photo_path
            db_user.profile_photo_path = path
            from app.work_jobs import enqueue_replaced_account_asset_cleanup
            enqueue_replaced_account_asset_cleanup(s, previous_path, path)
            s.add(db_user)
            photo_version=_profile_photo_version(path)
            photo_event=_record_realtime_event(s,user.id,"PROFILE_PHOTO_UPDATED","user",user.id,
                {"user_id":user.id,"photo_url":f"/profile-photo/{user.id}?v={photo_version}","version":photo_version})
            s.commit()
    except Exception:
        _queue_uncommitted_account_asset_cleanup(path)
        raise
    _remove_replaced_profile_photo(previous_path, path)
    on_loop(_publish_realtime_event, photo_event)
    return RedirectResponse("/account?photo_saved=1", status_code=303)


@app.post("/account/professional-title")
@offload
def change_professional_title(request: Request, professional_title: str = Form(...), confirm_change: str = Form("")):
    user = get_current_user(request)
    if not user:
        return RedirectResponse("/login", status_code=303)
    professional_title = professional_title.strip()
    if professional_title not in PROFESSIONAL_TITLES:
        return HTMLResponse("Geçerli bir mesleki durum seçin.", status_code=400)

    with Session(engine, expire_on_commit=False) as s:
        account_meta = s.exec(select(UserAccountMeta).where(UserAccountMeta.user_id == user.id)).first()
        current_title = account_meta.professional_title if account_meta and account_meta.professional_title else None
        expert_profile = s.exec(select(ExpertProfile).where(ExpertProfile.user_id == user.id)).first()
        active_verified_expert = bool(
            expert_profile
            and expert_profile.application_status == "APPROVED"
            and expert_profile.verification_status == "VERIFIED"
            and expert_profile.specialty_verified
            and expert_profile.credential_document_path
        )
        if current_title == professional_title:
            return RedirectResponse("/account", status_code=303)
        if current_title and confirm_change != "yes":
            return HTMLResponse("Mesleki durum değişikliği için ikinci onay gereklidir.", status_code=400)

        # A verified expert keeps the currently approved public identity and case
        # eligibility until the replacement credential is approved.
        expert_titles = {"Uzman Diş Hekimi", "Dr. Öğr. Üyesi", "Doç. Dr.", "Prof. Dr."}
        if active_verified_expert and current_title:
            if professional_title not in expert_titles:
                return HTMLResponse("Doğrulanmış uzman hesabı bu ekrandan uzman olmayan bir mesleki duruma geçirilemez.", status_code=409)
            pending = s.exec(select(ExpertTitleChange).where(
                ExpertTitleChange.user_id == user.id,
                ExpertTitleChange.status.in_(["AWAITING_DOCUMENT", "PENDING_REVIEW"]),
            ).order_by(ExpertTitleChange.created_at.desc())).first()
            if pending and pending.status == "PENDING_REVIEW":
                if pending.requested_title == professional_title:
                    return RedirectResponse("/account?section=professional#professional-info", status_code=303)
                return HTMLResponse("İncelenmekte olan unvan değişikliği sonuçlanmadan yeni bir unvan değişikliği başlatılamaz.", status_code=409)
            if not pending:
                pending = ExpertTitleChange(
                    user_id=user.id, requested_title=professional_title,
                    previous_title=current_title, status="AWAITING_DOCUMENT",
                )
            else:
                pending.requested_title = professional_title
                pending.previous_title = current_title
                pending.updated_at = _utcnow_naive()
            s.add(pending)
            s.commit()
            return RedirectResponse("/account/professional-title/document", status_code=303)

        if not account_meta:
            account_meta = UserAccountMeta(user_id=user.id)
        account_meta.professional_title = professional_title
        s.add(account_meta)
        doctor_profile = s.exec(select(DoctorProfile).where(DoctorProfile.user_id == user.id)).first()
        if doctor_profile:
            doctor_profile.graduation_status = "Öğrenci" if professional_title == "Öğrenci" else "Mezun"
            doctor_profile.is_specialist = professional_title in {"Uzman Diş Hekimi", "Dr. Öğr. Üyesi", "Doç. Dr.", "Prof. Dr."}
            s.add(doctor_profile)
        profile_event = _record_realtime_event(s, user.id, "PROFILE_UPDATED", "user", user.id,
            {"user_id": user.id, "professional_title": professional_title})
        s.commit()
    on_loop(_publish_realtime_event, profile_event)
    return RedirectResponse("/account?profile_updated=1", status_code=303)


@app.get("/account/professional-title/document", response_class=HTMLResponse)
def professional_title_document_page(request: Request):
    user = get_current_user(request)
    if not user:
        return RedirectResponse("/login", status_code=303)
    return profile_document_page(request, purpose='title')


@app.post("/account/professional-title/document")
@offload
def professional_title_document_upload(request: Request, credential_document: UploadFile = File(...)):
    user = get_current_user(request)
    if not user:
        return RedirectResponse("/login", status_code=303)
    suffix = Path(credential_document.filename or "").suffix.lower()
    allowed = {".pdf": "application/pdf", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png"}
    if suffix not in allowed:
        return HTMLResponse("Belge PDF, JPG veya PNG olmalıdır.", status_code=400)
    document_bytes = credential_document.file.read(EXPERT_CREDENTIAL_MAX_BYTES + 1)
    if not document_bytes or len(document_bytes) > EXPERT_CREDENTIAL_MAX_BYTES:
        return HTMLResponse("Belge boş olamaz ve 10 MB sınırını aşamaz.", status_code=400)
    # Uzantıya ek olarak içerik imzası doğrulaması: etiketi yanlış/polyglot dosya admin akışına giremez.
    content_signatures = {".pdf": b"%PDF-", ".jpg": b"\xff\xd8\xff", ".jpeg": b"\xff\xd8\xff", ".png": b"\x89PNG\r\n\x1a\n"}
    if not document_bytes.startswith(content_signatures[suffix]):
        return HTMLResponse("Belge içeriği seçilen dosya türüyle uyuşmuyor.", status_code=400)

    with Session(engine, expire_on_commit=False) as s:
        pending = s.exec(select(ExpertTitleChange).where(
            ExpertTitleChange.user_id == user.id,
            ExpertTitleChange.status.in_(["AWAITING_DOCUMENT", "REJECTED"]),
        ).order_by(ExpertTitleChange.created_at.desc())).first()
        if not pending:
            return HTMLResponse("Bekleyen bir unvan değişikliği bulunamadı.", status_code=409)
        destination = UPLOAD_DIR / "expert_title_changes" / f"user_{user.id}" / f"title_{uuid.uuid4().hex}{suffix}"
        destination.parent.mkdir(parents=True, exist_ok=True)
        previous_document_path = pending.credential_document_path
        try:
            storage_write_bytes(destination, document_bytes, content_type=allowed[suffix])
            pending.credential_document_path = str(destination)
            pending.credential_document_name = Path(credential_document.filename).name[:240]
            pending.credential_document_mime = allowed[suffix]
            pending.status = "PENDING_REVIEW"
            pending.submitted_at = _utcnow_naive()
            pending.updated_at = _utcnow_naive()
            s.add(pending)
            from app.work_jobs import enqueue_replaced_account_asset_cleanup
            enqueue_replaced_account_asset_cleanup(s, previous_document_path, str(destination))
            _, notice_event, _ = _notify_user(
                s, user_id=user.id, actor_user_id=user.id, notice_type="EXPERT_TITLE_CHANGE_SUBMITTED",
                title="Yeni unvan belgeniz incelemede",
                message=f"{pending.requested_title} için gönderdiğiniz belge incelemeye alındı. Mevcut doğrulanmış unvanınızla vaka almaya devam edebilirsiniz.",
                related_type="expert_title_change", related_id=pending.id,
                dedup_key=f"expert-title-change-submitted:{pending.id}:{pending.submitted_at.isoformat()}",
                target_url="/expert-support/profile",
            )
            s.commit()
        except Exception:
            s.rollback()
            _queue_uncommitted_account_asset_cleanup(str(destination))
            raise
    if notice_event:
        on_loop(_publish_realtime_event, notice_event)
    return RedirectResponse("/account?section=professional#professional-info", status_code=303)


@app.post("/account/username", response_class=HTMLResponse)
@offload
def change_username(request: Request, username: str = Form(...)):
    user = get_current_user(request)
    if not user:
        return RedirectResponse("/login", status_code=303)

    username = username.strip().lower()
    now = _utcnow_naive()

    with Session(engine, expire_on_commit=False) as s:
        db_user = s.get(User, user.id)
        doctor_profile = s.exec(
            select(DoctorProfile).where(DoctorProfile.user_id == user.id)
        ).first()
        account_meta = s.exec(
            select(UserAccountMeta).where(UserAccountMeta.user_id == user.id)
        ).first()

        def render_account(error=None, success=None, status_code=200):
            next_change = None
            if account_meta and account_meta.username_changed_at:
                next_change = account_meta.username_changed_at + timedelta(days=15)
            return templates.TemplateResponse(
                request=request, name="account.html",
                context={
                    "user": db_user or user,
                    "doctor_profile": doctor_profile,
                    "account_meta": account_meta,
                    "next_username_change_at": next_change,
                    "error": error, "success": success,
                },
                status_code=status_code,
            )

        if not db_user:
            return RedirectResponse("/login", status_code=303)
        if len(username) < 8:
            return render_account("Kullanıcı adı en az 8 karakter olmalıdır.", status_code=400)
        if username == db_user.username:
            return render_account("Yeni kullanıcı adı mevcut kullanıcı adınızla aynı.", status_code=400)

        if account_meta and account_meta.username_changed_at:
            next_change = account_meta.username_changed_at + timedelta(days=15)
            if now < next_change:
                return render_account(
                    f"Kullanıcı adınızı tekrar {next_change.strftime('%d.%m.%Y %H:%M')} tarihinden sonra değiştirebilirsiniz.",
                    status_code=429,
                )

        existing = s.exec(select(User).where(User.username == username)).first()
        if existing and existing.id != db_user.id:
            return render_account("Bu kullanıcı adı zaten kullanılıyor.", status_code=400)

        db_user.username = username
        s.add(db_user)
        if not account_meta:
            account_meta = UserAccountMeta(user_id=db_user.id)
        account_meta.username_changed_at = now
        s.add(account_meta)
        s.commit()
        s.refresh(db_user)
        s.refresh(account_meta)
        profile_event=_record_realtime_event(s,user.id,"PROFILE_UPDATED","user",user.id,
            {"user_id":user.id,"username":db_user.username})
        s.commit()
        on_loop(_publish_realtime_event, profile_event)
        return render_account(success="Kullanıcı adınız başarıyla değiştirildi. 15 gün boyunca tekrar değiştirilemez.")


@app.post("/account/display-name", response_class=HTMLResponse)
@offload
def change_display_name(request: Request, display_name: str = Form(...)):
    user = get_current_user(request)
    if not user:
        return RedirectResponse("/login", status_code=303)

    normalized = " ".join(display_name.split()).strip()
    if len(normalized) < 2:
        return HTMLResponse("Ad soyad en az 2 karakter olmalıdır.", status_code=400)
    if len(normalized) > 120:
        return HTMLResponse("Ad soyad en fazla 120 karakter olabilir.", status_code=400)

    with Session(engine, expire_on_commit=False) as s:
        db_user = s.get(User, user.id)
        if not db_user:
            return RedirectResponse("/login", status_code=303)
        if db_user.display_name == normalized:
            return RedirectResponse("/account?name_saved=1", status_code=303)
        db_user.display_name = normalized
        s.add(db_user)
        event = _record_realtime_event(s, user.id, "PROFILE_UPDATED", "user", user.id,
            {"user_id": user.id, "display_name": normalized})
        s.commit()
    on_loop(_publish_realtime_event, event)
    return RedirectResponse("/account?name_saved=1", status_code=303)


def _lock_email_changes(session, email):
    # Registration and email changes share a transaction lock across instances.
    if engine.dialect.name == "postgresql":
        key = int.from_bytes(hashlib.sha256(_canonical_registration_email(email).encode()).digest()[:8], "big", signed=True)
        session.exec(text("SELECT pg_advisory_xact_lock(:key)").bindparams(key=key))


def _email_change_taken(session, email, user_id):
    canonical = _canonical_registration_email(email)
    if canonical.endswith("@gmail.com"):
        query = select(User.email).where(User.id != user_id, func.lower(User.email).like("%@gmail.com") | func.lower(User.email).like("%@googlemail.com"))
        return any(_canonical_registration_email(row) == canonical for row in session.exec(query))
    return session.exec(select(User.id).where(User.id != user_id, func.lower(User.email) == email)).first() is not None


def _email_change_page(request, *, error=None, pending=None, status=200):
    return _account_page_response(request, error=error, pending=pending, status=status)


@app.post("/account/email", response_class=HTMLResponse)
@offload
def begin_email_change(request: Request, new_email: str = Form(...), password: str = Form(...), renew: str = Form("")):
    if request.headers.get("sec-fetch-site") == "cross-site" or not _push_request_same_origin(request):
        return HTMLResponse("İstek kaynağı doğrulanamadı.", status_code=403)
    user = get_current_user(request)
    if not user:
        return RedirectResponse("/login", status_code=303)
    if user.role == "ADMIN":
        return HTMLResponse("Yönetici e-posta adresi değiştirilemez.", status_code=403)
    _check_web_login_rate(request, "email-change:" + str(user.id))
    email = new_email.strip().lower()
    if len(email) > 254 or not re.fullmatch(r"[^\s@<>]+@[^\s@<>]+\.[^\s@<>]+", email):
        return _email_change_page(request, error="Geçerli bir e-posta adresi girin.", status=400)
    with Session(engine, expire_on_commit=False) as session:
        db_user = session.exec(select(User).where(User.id == user.id).with_for_update()).one()
        active_session = session.exec(select(SessionToken).where(SessionToken.user_id == user.id,
            SessionToken.token_hash == hash_session_token(request.cookies.get(SESSION_COOKIE, "")),
            SessionToken.expires_at > _utcnow_naive())).first()
        if not active_session:
            return RedirectResponse("/login", status_code=303)
        if not db_user.is_active or not verify_password(password, db_user.password_hash or ""):
            return _email_change_page(request, error="Mevcut şifreniz hatalı.", status=400)
        if _canonical_registration_email(email) == _canonical_registration_email(db_user.email or ""):
            return _email_change_page(request, error="Yeni adres mevcut adresinizden farklı olmalıdır.", status=400)
        if _email_change_taken(session, email, user.id) or _email_is_permanently_blocked(session, email):
            return _email_change_page(request, error="Bu e-posta adresi kullanılamıyor.", status=400)
        old = session.get(EmailChangeChallenge, user.id)
        now = _utcnow_naive()
        token_hash = hash_session_token(request.cookies.get(SESSION_COOKIE, ""))
        if old and old.new_email == email and old.expires_at > now and old.attempts < 5 and old.session_hash == token_hash and old.password_snapshot == hash_session_token(db_user.password_hash or "") and old.old_email == db_user.email and renew != "1":
            return _email_change_page(request, pending=email)
        # Explicit sends are bounded separately; correct passwords cannot spam mail.
        admit_auth_attempt(engine, "email-change-send", str(user.id), limit=3, window=600)
        code = f"{secrets.randbelow(1000000):06d}"
        if old:
            session.delete(old); session.flush()
        challenge = EmailChangeChallenge(user_id=user.id, new_email=email, old_email=db_user.email,
            password_snapshot=hash_session_token(db_user.password_hash or ""), session_hash=token_hash,
            code_hash=hash_session_token(code), expires_at=now + timedelta(minutes=10))
        session.add(challenge)
        try:
            send_email_verification_code(email, code)
        except Exception as exc:
            session.rollback()
            return _email_change_page(request, error="Kod gönderilemedi. " + turkish_email_send_error(exc) + " Mevcut e-posta adresiniz değişmedi; tekrar deneyebilirsiniz.", status=503)
        session.commit()
    return _email_change_page(request, pending=email)


@app.post("/account/email/confirm", response_class=HTMLResponse)
@offload
def confirm_email_change(request: Request, code: str = Form(...)):
    if request.headers.get("sec-fetch-site") == "cross-site" or not _push_request_same_origin(request):
        return HTMLResponse("İstek kaynağı doğrulanamadı.", status_code=403)
    user = get_current_user(request)
    if not user:
        return RedirectResponse("/login", status_code=303)
    if user.role == "ADMIN":
        return HTMLResponse("Yönetici e-posta adresi değiştirilemez.", status_code=403)
    _check_web_login_rate(request, "email-change-confirm:" + str(user.id))
    with Session(engine, expire_on_commit=False) as session:
        db_user = session.exec(select(User).where(User.id == user.id).with_for_update()).one()
        active_session = session.exec(select(SessionToken).where(SessionToken.user_id == user.id,
            SessionToken.token_hash == hash_session_token(request.cookies.get(SESSION_COOKIE, "")),
            SessionToken.expires_at > _utcnow_naive())).first()
        if not active_session:
            return RedirectResponse("/login", status_code=303)
        challenge = session.get(EmailChangeChallenge, user.id)
        now = _utcnow_naive()
        if (not challenge or not db_user.is_active or challenge.expires_at <= now or challenge.attempts >= 5
                or challenge.old_email != db_user.email or challenge.password_snapshot != hash_session_token(db_user.password_hash or "")
                or challenge.session_hash != hash_session_token(request.cookies.get(SESSION_COOKIE, ""))):
            return _email_change_page(request, error="İşlemin süresi dolmuş veya geçersiz. Yeni kod isteyebilirsiniz.", status=400)
        if not re.fullmatch(r"[0-9]{6}", code.strip()) or not secrets.compare_digest(challenge.code_hash, hash_session_token(code.strip())):
            challenge.attempts += 1
            session.add(challenge); session.commit()
            return _email_change_page(request, error="Kod hatalı. Lütfen kontrol edin.", pending=challenge.new_email, status=400)
        _lock_email_changes(session, challenge.new_email)
        if _email_change_taken(session, challenge.new_email, user.id) or _email_is_permanently_blocked(session, challenge.new_email):
            return _email_change_page(request, error="Bu e-posta adresi artık kullanılamıyor. Başka bir adres deneyin.", status=400)
        db_user.email = challenge.new_email
        db_user.email_verified_at = now
        session.add(db_user)
        session.delete(challenge)
        for token in session.exec(select(SessionToken).where(SessionToken.user_id == user.id)).all():
            session.delete(token)
        # Recovery links/device challenges sent to the previous address must
        # never retain authority over the newly verified account identity.
        for model in (PasswordResetToken, ExpertDeviceChallenge, ExpertTrustedDevice):
            for credential in session.exec(select(model).where(model.user_id == user.id)).all():
                session.delete(credential)
        event = _record_realtime_event(session, user.id, "PROFILE_UPDATED", "user", user.id, {"user_id": user.id})
        session.commit()
    on_loop(_publish_realtime_event, event)
    response = RedirectResponse("/login?email_changed=1", status_code=303)
    response.delete_cookie(SESSION_COOKIE, path="/")
    response.delete_cookie("dai_push_subscription_id", path="/")
    return response


@app.post("/account/password", response_class=HTMLResponse)
def change_password(
    request: Request,
    current_password: str = Form(...),
    new_password: str = Form(...),
    new_password_confirm: str = Form(...),
):
    user = get_current_user(request)
    if not user:
        return RedirectResponse("/login", status_code=303)

    def render_account(error=None, success=None, status_code=200):
        with Session(engine, expire_on_commit=False) as s:
            db_user = s.get(User, user.id) or user
            doctor_profile = s.exec(
                select(DoctorProfile).where(DoctorProfile.user_id == user.id)
            ).first()
            account_meta = s.exec(
                select(UserAccountMeta).where(UserAccountMeta.user_id == user.id)
            ).first()
        next_change = None
        if account_meta and account_meta.username_changed_at:
            next_change = account_meta.username_changed_at + timedelta(days=15)
        return templates.TemplateResponse(
            request=request,
            name="account.html",
            context={
                "user": db_user,
                "doctor_profile": doctor_profile,
                "account_meta": account_meta,
                "next_username_change_at": next_change,
                "error": error,
                "success": success,
            },
            status_code=status_code,
        )

    password_rate_key = _check_web_login_rate(request, user.username)
    if not user.password_hash or not verify_password(current_password, user.password_hash):
        _record_web_login_failure(password_rate_key)
        return render_account("Mevcut şifreniz hatalı.", status_code=400)
    if len(new_password) < 8:
        return render_account("Yeni şifre en az 8 karakter olmalıdır.", status_code=400)
    if new_password != new_password_confirm:
        return render_account("Yeni şifreler eşleşmiyor.", status_code=400)

    with Session(engine, expire_on_commit=False) as s:
        db_user = s.get(User, user.id)
        if not db_user:
            return RedirectResponse("/login", status_code=303)
        db_user.password_hash = hash_password(new_password)
        session_tokens = s.exec(select(SessionToken).where(SessionToken.user_id == user.id)).all()
        for session_token in session_tokens:
            s.delete(session_token)
        s.add(db_user)
        s.commit()
    _clear_web_login_failures(password_rate_key)

    response = render_account(success="Şifreniz başarıyla değiştirildi.")
    response.delete_cookie(SESSION_COOKIE, path="/")
    return response


def _safe_login_next(next_url: str) -> str:
    """Allow only same-site absolute paths as post-login destinations."""
    candidate = (next_url or "").strip()
    if not candidate.startswith("/") or candidate.startswith("//"):
        return "/"
    parsed = urlparse(candidate)
    if parsed.scheme or parsed.netloc:
        return "/"
    return candidate


@app.get("/login", response_class=HTMLResponse)
def login_page(
    request: Request,
    reset: str = "",
    account_deleted: str = "",
    email_changed: str = "",
    next: str = "",
    renew: str = "",
):
    message = (
        "Şifreniz başarıyla değiştirildi. Yeni şifrenizle giriş yapabilirsiniz."
        if reset == "success"
        else "Hesabınız silindi ve bu cihazdaki oturumunuz kapatıldı."
        if account_deleted == "1"
        else "E-posta adresiniz güncellendi. Yeni adresinizle giriş yapabilirsiniz."
        if email_changed == "1" else None
    )
    return templates.TemplateResponse(
        request=request,
        name="login.html",
        context={"error": None, "message": message, "next_url": _safe_login_next(next), "renewal_mode": renew == "1"},
    )


@app.post("/verify-email")
def verify_email(request: Request, challenge_token: str = Form(...), code: str = Form(...), next_url: str = Form("")):
    safe_next = _safe_login_next(next_url)
    with Session(engine, expire_on_commit=False) as s:
        challenge = s.exec(select(EmailVerificationChallenge).where(EmailVerificationChallenge.public_token == challenge_token)).first()
        if challenge is None:
            # E-posta doğrulama challenge'ı bulunamadıysa bu bir yeni cihaz
            # doğrulama challenge'ı olabilir (login akışı bu formu kullanır).
            device_challenge = s.exec(select(ExpertDeviceChallenge).where(ExpertDeviceChallenge.public_token == challenge_token)).first()
            if device_challenge is not None:
                return _complete_web_device_login(request, s, device_challenge, code, safe_next)
        user = s.get(User, challenge.user_id) if challenge else None
        if not challenge or not user or not _verify_email_code(s, user, challenge, code):
            if user:
                s.refresh(user)
                if user.is_active and user.email_verified_at:
                    return templates.TemplateResponse(request=request, name="login.html", context={"next_url": safe_next, "message": "E-postanız doğrulandı. Hesabınıza giriş yapabilirsiniz."}, status_code=200)
            return templates.TemplateResponse(request=request, name="login.html", context={"email": user.email if user else "", "challenge_token": challenge_token, "verification_mode": True, "next_url": safe_next, "error": "Kod hatalı, süresi dolmuş veya daha önce kullanılmış."}, status_code=400)
        response = RedirectResponse(url=safe_next, status_code=303)
        create_user_session(response, user.id)
        return response


def _complete_web_device_login(request: Request, s: Session, ch: ExpertDeviceChallenge, code: str, safe_next: str):
    now = _utcnow_naive()
    user = s.get(User, ch.user_id)
    if ch.used_at or ch.expires_at <= now or not user or not user.is_active:
        return templates.TemplateResponse(request=request, name="login.html", context={"verification_mode": False, "next_url": safe_next, "error": "Kod geçersiz, süresi dolmuş veya daha önce kullanılmış. Lütfen tekrar giriş yapın."}, status_code=400)
    if ch.attempts >= 5:
        return templates.TemplateResponse(request=request, name="login.html", context={"verification_mode": False, "next_url": safe_next, "error": "Çok fazla hatalı deneme. Lütfen tekrar giriş yapıp yeni kod isteyin."}, status_code=429)
    device_key = request.cookies.get(DAI_DEVICE_COOKIE, "")
    if ch.device_key_hash != _empty_device_hash() and (len(device_key) < 16 or _device_key_hash(device_key) != ch.device_key_hash):
        return templates.TemplateResponse(request=request, name="login.html", context={"verification_mode": False, "next_url": safe_next, "error": "Doğrulama bu cihazla eşleşmiyor. Lütfen tekrar giriş yapın."}, status_code=400)
    if not _verify_device_challenge_code(ch, code):
        ch.attempts += 1
        s.add(ch)
        s.commit()
        remaining = max(0, 5 - ch.attempts)
        return templates.TemplateResponse(request=request, name="login.html", context={"challenge_token": ch.public_token, "verification_mode": True, "next_url": safe_next, "error": f"Doğrulama kodu hatalı. {remaining} deneme hakkı kaldı."}, status_code=400)
    ch.used_at = now
    s.add(ch)
    if ch.device_key_hash != _empty_device_hash():
        _register_trusted_device(s, ch.user_id, ch.device_key_hash, ch.device_name or "", ch.platform or "web", ch.public_key)
    s.commit()
    response = RedirectResponse(url=safe_next, status_code=303)
    create_user_session(response, user.id)
    return response


@app.post("/login")
def login_user(
    request: Request,
    login: str = Form(...),
    password: str = Form(...),
    next_url: str = Form(""),
    renew_email_code: Optional[str] = Form(None),
):
    login = login.strip().lower()
    safe_next = _safe_login_next(next_url)
    login_key = _check_web_login_rate(request, login)

    with Session(engine, expire_on_commit=False) as s:
        user = s.exec(
            select(User).where(
                (User.username == login)
                | (User.email == login)
            )
        ).first()

        if (
            not user
            or not user.is_active
            or not user.password_hash
            or not verify_password(password, user.password_hash)
        ):
            _record_web_login_failure(login_key)
            return templates.TemplateResponse(
                request=request,
                name="login.html",
                context={
                    "error": "Kullanıcı adı/e-posta veya şifre hatalı.",
                    "next_url": safe_next, "renewal_mode": renew_email_code == "1",
                },
                status_code=401,
            )

        # All administrator logins must go through the dedicated two-factor gate.
        if user.role == "ADMIN":
            _clear_web_login_failures(login_key)
            return RedirectResponse(ADMIN_CENTER_PATH, status_code=303)
        _clear_web_login_failures(login_key)
        if needs_password_rehash(user.password_hash):
            user.password_hash = hash_password(password)
            s.add(user)
            s.flush()

        if not user.email:
            return templates.TemplateResponse(request=request, name="login.html", context={"error": "Hesabınızda e-posta adresi bulunmuyor.", "next_url": safe_next}, status_code=403)

        if not user.email_verified_at:
            try:
                challenge = _ensure_email_verification_challenge(s, user, renew=renew_email_code == "1")
            except Exception as exc:
                return templates.TemplateResponse(request=request, name="login.html", context={"error": "Doğrulama e-postası gönderilemedi. " + turkish_email_send_error(exc), "next_url": safe_next, "renewal_mode": renew_email_code == "1"}, status_code=503)
            return templates.TemplateResponse(request=request, name="login.html", context={"email": user.email, "challenge_token": challenge.public_token, "verification_mode": True, "next_url": safe_next}, status_code=200)

        # Tanıdık cihaz (dai_dev çerezi) → oturum doğrudan açılır. Tanımadığımız
        # cihazda e-postaya kod gider; kod hem bildirim hem doğrulamadır.
        device_key = request.cookies.get(DAI_DEVICE_COOKIE, "")
        if not device_key or len(device_key) < 16:
            device_key = secrets.token_urlsafe(32)
        device_hash = _device_key_hash(device_key)
        trusted = s.exec(
            select(ExpertTrustedDevice)
            .where(
                ExpertTrustedDevice.user_id == user.id,
                ExpertTrustedDevice.device_key_hash == device_hash,
                ExpertTrustedDevice.is_active == True,  # noqa: E712
            )
        ).first()
        if trusted:
            trusted.last_seen_at = _utcnow_naive()
            s.add(trusted)
            s.commit()
            response = RedirectResponse(
                url=safe_next,
                status_code=303,
            )
            create_user_session(response, user.id)
            _set_device_cookie(response, device_key)
            return response
        try:
            device_challenge = _create_device_challenge(s, user, device_key, request.headers.get("user-agent", ""), "web")
        except Exception as exc:
            return templates.TemplateResponse(request=request, name="login.html", context={"error": "Doğrulama kodu gönderilemedi. " + turkish_email_send_error(exc), "next_url": safe_next}, status_code=503)
        response = templates.TemplateResponse(request=request, name="login.html", context={"email": user.email, "challenge_token": device_challenge.public_token, "verification_mode": True, "next_url": safe_next}, status_code=200)
        _set_device_cookie(response, device_key)
        return response


@app.post("/api/mobile/expert/device/check")
def mobile_expert_device_check(request: Request, login: str = Form(...), password: str = Form(...), device_key: str = Form(...), device_name: str = Form("Mobil cihaz"), platform: str = Form("mobile"), public_key: str = Form("")):
    login=login.strip().lower(); device_key=device_key.strip()
    login_rate_key=_check_web_login_rate(request, login)
    if len(device_key)<24:return JSONResponse({"ok":False,"error":"Geçersiz cihaz anahtarı."},status_code=400)
    device_hash=hash_session_token(device_key)
    with Session(engine,expire_on_commit=False) as s:
        user=s.exec(select(User).where((User.username==login)|(User.email==login))).first()
        if not user or not user.is_active or not user.password_hash or not verify_password(password,user.password_hash):
            _record_web_login_failure(login_rate_key)
            return JSONResponse({"ok":False,"error":"Giriş bilgileri hatalı."},status_code=401)
        if not _is_verified_expert(s,user.id):
            _clear_web_login_failures(login_rate_key)
            return JSONResponse({"ok":True,"device_verification_required":False})
        trusted=s.exec(select(ExpertTrustedDevice).where(ExpertTrustedDevice.user_id==user.id,ExpertTrustedDevice.device_key_hash==device_hash,ExpertTrustedDevice.is_active==True)).first()
        if trusted:
            _clear_web_login_failures(login_rate_key)
            trusted.last_seen_at=_utcnow_naive();s.add(trusted);s.commit()
            return JSONResponse({"ok":True,"device_verification_required":False})
        if not user.email:return JSONResponse({"ok":False,"error":"Uzman hesabında doğrulanmış e-posta bulunamadı."},status_code=409)
        now=_utcnow_naive()
        recent=s.exec(select(ExpertDeviceChallenge).where(ExpertDeviceChallenge.user_id==user.id,ExpertDeviceChallenge.device_key_hash==device_hash,ExpertDeviceChallenge.used_at==None,ExpertDeviceChallenge.expires_at>now).order_by(ExpertDeviceChallenge.created_at.desc())).first()
        if recent and recent.created_at>now-timedelta(seconds=60):return JSONResponse({"ok":True,"device_verification_required":True,"challenge_id":recent.id,"code_sent":False})
        code=f"{secrets.randbelow(1000000):06d}"
        ch=ExpertDeviceChallenge(user_id=user.id,device_key_hash=device_hash,device_name=device_name.strip()[:120],platform=platform.strip()[:40],public_key=public_key.strip()[:8000] or None,code_hash=hash_session_token(code),expires_at=now+timedelta(minutes=10))
        s.add(ch);s.commit();s.refresh(ch)
        try:send_expert_device_code(user.email,code)
        except Exception as exc:return JSONResponse({"ok":False,"error":"Doğrulama kodu gönderilemedi. "+turkish_email_send_error(exc)},status_code=503)
        _clear_web_login_failures(login_rate_key)
        return JSONResponse({"ok":True,"device_verification_required":True,"challenge_id":ch.id,"code_sent":True})

@app.post("/api/mobile/expert/device/verify")
def mobile_expert_device_verify(challenge_id: int = Form(...), code: str = Form(...)):
    now=_utcnow_naive()
    with Session(engine,expire_on_commit=False) as s:
        ch=s.get(ExpertDeviceChallenge,challenge_id)
        if not ch or ch.used_at or ch.expires_at<=now:return JSONResponse({"ok":False,"error":"Kod geçersiz veya süresi dolmuş."},status_code=400)
        if ch.attempts>=5:return JSONResponse({"ok":False,"error":"Çok fazla hatalı deneme. Yeni kod isteyin."},status_code=429)
        if not secrets.compare_digest(ch.code_hash,hash_session_token(code.strip())):
            ch.attempts+=1;s.add(ch);s.commit();return JSONResponse({"ok":False,"error":"Doğrulama kodu hatalı.","attempts_left":max(0,5-ch.attempts)},status_code=400)
        ch.used_at=now;s.add(ch)
        old=s.exec(select(ExpertTrustedDevice).where(ExpertTrustedDevice.user_id==ch.user_id,ExpertTrustedDevice.device_key_hash==ch.device_key_hash)).first()
        if old:
            old.is_active=True;old.revoked_at=None;old.verified_at=now;old.last_seen_at=now;old.device_name=ch.device_name;old.platform=ch.platform;old.public_key=ch.public_key;s.add(old)
        else:s.add(ExpertTrustedDevice(user_id=ch.user_id,device_key_hash=ch.device_key_hash,device_name=ch.device_name,platform=ch.platform,public_key=ch.public_key))
        s.commit()
        return JSONResponse({"ok":True,"device_verified":True})

@app.get("/forgot-password", response_class=HTMLResponse)
def forgot_password_page(request: Request):
    return templates.TemplateResponse(
        request=request,
        name="forgot_password.html",
        context={"error": None, "message": None},
    )


@app.post("/forgot-password")
def forgot_password_request(
    request: Request,
    email: str = Form(...),
):
    email = email.strip().lower()
    reset_rate_key = _check_web_login_rate(request, "password-reset:" + email)

    generic_message = (
        "Eğer bu e-posta adresi kayıtlıysa, "
        "şifre sıfırlama bağlantısı gönderilecektir."
    )

    with Session(engine, expire_on_commit=False) as s:
        user = s.exec(
            select(User).where(User.email == email)
        ).first()

        if user and user.is_active and user.password_hash:
            now = _utcnow_naive()

            old_tokens = s.exec(
                select(PasswordResetToken).where(
                    PasswordResetToken.user_id == user.id,
                    PasswordResetToken.used_at == None,
                    PasswordResetToken.expires_at > now,
                )
            ).all()

            for old_token in old_tokens:
                old_token.used_at = now

            raw_token = secrets.token_urlsafe(32)
            token_hash = hash_session_token(raw_token)

            reset_token = PasswordResetToken(
                user_id=user.id,
                token_hash=token_hash,
                expires_at=now + __import__("datetime").timedelta(minutes=30),
            )

            s.add(reset_token)
            s.commit()

            public_base_url = (os.getenv("PUBLIC_BASE_URL") or "https://dentalai.tr").strip().rstrip("/")
            public_base = urlparse(public_base_url)
            if (
                public_base.scheme not in {"https", "http"}
                or not public_base.netloc
                or public_base.username
                or public_base.password
                or public_base.query
                or public_base.fragment
            ):
                raise RuntimeError("PUBLIC_BASE_URL güvenli bir mutlak URL olmalıdır.")

            reset_link = (
                f"{public_base_url}/reset-password"
                f"?token={raw_token}"
            )

            try:
                send_brevo_password_reset_email(
                    recipient_email=user.email,
                    reset_link=reset_link,
                )
            except Exception:
                # Token DB'de kalsa bile kullanıcıya bilgi sızdırmıyoruz.
                # Gerçek hata ayrıntısı kullanıcıya gösterilmez.
                pass

    _record_web_login_failure(reset_rate_key)
    return templates.TemplateResponse(
        request=request,
        name="forgot_password.html",
        context={
            "error": None,
            "message": generic_message,
        },
    )


@app.get("/reset-password", response_class=HTMLResponse)
def reset_password_page(
    request: Request,
    token: str = "",
):
    token_hash = hash_session_token(token) if token else ""

    valid_token = False

    if token_hash:
        with Session(engine, expire_on_commit=False) as s:
            reset_token = s.exec(
                select(PasswordResetToken).where(
                    PasswordResetToken.token_hash == token_hash,
                    PasswordResetToken.used_at == None,
                    PasswordResetToken.expires_at > _utcnow_naive(),
                )
            ).first()

            valid_token = reset_token is not None

    if not valid_token:
        return templates.TemplateResponse(
            request=request,
            name="reset_password.html",
            context={
                "token": None,
                "error": "Bu şifre sıfırlama bağlantısı geçersiz veya süresi dolmuş.",
                "message": None,
            },
            status_code=400,
        )

    return templates.TemplateResponse(
        request=request,
        name="reset_password.html",
        context={
            "token": token,
            "error": None,
            "message": None,
        },
    )


@app.post("/reset-password")
def reset_password(
    request: Request,
    token: str = Form(...),
    password: str = Form(...),
    password_confirm: str = Form(...),
):
    token_hash = hash_session_token(token)

    if len(password) < 8:
        return templates.TemplateResponse(
            request=request,
            name="reset_password.html",
            context={
                "token": token,
                "error": "Şifre en az 8 karakter olmalıdır.",
                "message": None,
            },
            status_code=400,
        )

    if password != password_confirm:
        return templates.TemplateResponse(
            request=request,
            name="reset_password.html",
            context={
                "token": token,
                "error": "Şifreler eşleşmiyor.",
                "message": None,
            },
            status_code=400,
        )

    with Session(engine, expire_on_commit=False) as s:
        reset_token = s.exec(
            select(PasswordResetToken).where(
                PasswordResetToken.token_hash == token_hash,
                PasswordResetToken.used_at == None,
                PasswordResetToken.expires_at > _utcnow_naive(),
            )
        ).first()

        if not reset_token:
            return templates.TemplateResponse(
                request=request,
                name="reset_password.html",
                context={
                    "token": None,
                    "error": "Bu şifre sıfırlama bağlantısı geçersiz veya süresi dolmuş.",
                    "message": None,
                },
                status_code=400,
            )

        user = s.get(User, reset_token.user_id)

        if not user or not user.is_active:
            return templates.TemplateResponse(
                request=request,
                name="reset_password.html",
                context={
                    "token": None,
                    "error": "Bu şifre sıfırlama bağlantısı geçersiz.",
                    "message": None,
                },
                status_code=400,
            )

        user.password_hash = hash_password(password)
        reset_token.used_at = _utcnow_naive()

        # Güvenlik: eski oturumları da sonlandır.
        session_tokens = s.exec(
            select(SessionToken).where(
                SessionToken.user_id == user.id
            )
        ).all()

        for session_token in session_tokens:
            s.delete(session_token)

        s.add(user)
        s.add(reset_token)
        s.commit()

    response = RedirectResponse(
        url="/login?reset=success",
        status_code=303,
    )
    # Password reset revokes every server-side session; expire the browser
    # cookie with the exact same root path as the login cookie as well.
    response.delete_cookie(SESSION_COOKIE, path="/")
    response.delete_cookie("dai_push_subscription_id", path="/")
    return response


@app.post("/logout")
def logout_user(request: Request):
    # A Web Push subscription belongs to this browser/device. Disable only this
    # device on logout so shared devices do not receive the account's later pushes.
    user = get_current_user(request)
    push_subscription_id = request.cookies.get("dai_push_subscription_id")
    if user and push_subscription_id:
        try:
            subscription_id = int(push_subscription_id)
        except (TypeError, ValueError):
            subscription_id = 0
        if subscription_id:
            with Session(engine) as s:
                subscription = s.get(WebPushSubscription, subscription_id)
                if subscription and subscription.user_id == user.id and subscription.disabled_at is None:
                    subscription.disabled_at = _utcnow_naive()
                    subscription.updated_at = subscription.disabled_at
                    s.add(subscription); s.commit()
    delete_user_session(request)

    response = RedirectResponse(url="/login", status_code=303)
    response.delete_cookie(SESSION_COOKIE, path="/")
    response.delete_cookie("dai_push_subscription_id", path="/")
    return response

app.mount("/static", GZipMiddleware(StaticFiles(directory=BASE/"static"), minimum_size=1000), name="static")


@app.get("/vision-ui/viewer", response_class=HTMLResponse)
def embedded_panorama_viewer():
    path = BASE.parent / "vision_service" / "templates" / "viewer_v3.html"
    return HTMLResponse(path.read_text(encoding="utf-8"), headers={"Cache-Control": "no-store"})


@app.get("/vision-ui/intraoral-viewer", response_class=HTMLResponse)
def embedded_regional_viewer():
    path = BASE.parent / "vision_service" / "templates" / "intraoral_viewer.html"
    return HTMLResponse(path.read_text(encoding="utf-8"), headers={"Cache-Control": "no-store"})


@app.get("/vision-ui/radiograph-viewer", response_class=HTMLResponse)
def embedded_radiograph_viewer():
    path = BASE.parent / "vision_service" / "templates" / "radiograph_viewer.html"
    return HTMLResponse(path.read_text(encoding="utf-8"), headers={"Cache-Control": "no-store"})


@app.get("/radiograph-viewer.js", response_class=FileResponse)
def embedded_radiograph_viewer_js():
    return FileResponse(BASE.parent / "vision_service" / "templates" / "radiograph_viewer.js", media_type="application/javascript", headers={"Cache-Control": "no-store"})


@app.get("/viewer-v3.js", response_class=FileResponse)
def embedded_viewer_js():
    return FileResponse(BASE.parent / "vision_service" / "templates" / "viewer_v3.js", media_type="application/javascript")


@app.get("/viewer-v3-patientmesh.js", response_class=FileResponse)
def embedded_viewer_patientmesh_js():
    return FileResponse(BASE.parent / "vision_service" / "templates" / "viewer_v3_patientmesh.js", media_type="application/javascript", headers={"Cache-Control": "no-store"})


@app.get("/viewer-v3-finalfix.js", response_class=FileResponse)
def embedded_viewer_finalfix_js():
    return FileResponse(BASE.parent / "vision_service" / "templates" / "viewer_v3_finalfix.js", media_type="application/javascript")


@app.get("/viewer-v3-postfix.js", response_class=FileResponse)
def embedded_viewer_postfix_js():
    return FileResponse(BASE.parent / "vision_service" / "templates" / "viewer_v3_postfix.js", media_type="application/javascript")


@app.get("/intraoral-viewer.js", response_class=FileResponse)
def embedded_intraoral_viewer_js():
    return FileResponse(BASE.parent / "vision_service" / "templates" / "intraoral_viewer.js", media_type="application/javascript")

@app.get("/uploads/{filename}")
def protected_upload(request: Request, filename: str):
    user = get_current_user(request)
    if not user:
        return HTMLResponse("Yetkisiz erişim.", status_code=401)

    safe_name = Path(filename).name
    if safe_name != filename:
        return HTMLResponse("Geçersiz dosya yolu.", status_code=400)

    with Session(engine, expire_on_commit=False) as s:
        asset = s.exec(select(ImageAsset).where(ImageAsset.stored_filename == safe_name)).first()
        if asset:
            analysis = s.get(Analysis, asset.analysis_id)
            patient = s.get(Patient, analysis.patient_id) if analysis else None
            if not analysis or not patient:
                return HTMLResponse("Dosya bulunamadı.", status_code=404)
            if user.role != "ADMIN" and patient.owner_user_id != user.id:
                return HTMLResponse("Bu dosyaya erişim yetkiniz yok.", status_code=403)
            reference = asset.file_path
        else:
            guest_asset = s.exec(
                select(GuestImageAsset).where(GuestImageAsset.stored_filename == safe_name)
            ).first()
            if guest_asset:
                analysis = s.get(GuestAnalysis, guest_asset.guest_analysis_id)
                if not analysis:
                    return HTMLResponse("Dosya bulunamadı.", status_code=404)
                if user.role != "ADMIN" and analysis.owner_user_id != user.id:
                    return HTMLResponse("Bu dosyaya erişim yetkiniz yok.", status_code=403)
                reference = guest_asset.file_path
            else:
                rel = f"uploads/{safe_name}"
                legacy_analysis = s.exec(
                    select(Analysis).where(
                        (Analysis.image_path == rel) | (Analysis.radiograph_path == rel)
                    )
                ).first()
                if not legacy_analysis:
                    return HTMLResponse("Dosya bulunamadı.", status_code=404)
                patient = s.get(Patient, legacy_analysis.patient_id)
                if not patient:
                    return HTMLResponse("Dosya bulunamadı.", status_code=404)
                if user.role != "ADMIN" and patient.owner_user_id != user.id:
                    return HTMLResponse("Bu dosyaya erişim yetkiniz yok.", status_code=403)
                reference = UPLOAD_DIR / safe_name

    try:
        path = storage_ensure_local(reference)
    except FileNotFoundError:
        return HTMLResponse("Dosya bulunamadı.", status_code=404)
    return FileResponse(path, headers={"Cache-Control":"private, no-store"})
def template_user_context(request: Request):
    if request.url.path == "/program" and request.headers.get("x-program-fragment") == "1":
        return {}
    user = get_current_user(request)
    expert_nav = {"eligible": False, "state": "NONE", "label": None, "href": None}
    profile_verified = False
    membership = {"status": "NONE"}
    account_expert = None
    account_title_change = None
    if user:
        meta_checked = getattr(request.state, "_dai_account_meta_checked", False)
        meta = getattr(request.state, "_dai_account_meta", None) if meta_checked else None
        with Session(engine, expire_on_commit=False) as s:
            if not meta_checked:
                meta = s.exec(select(UserAccountMeta).where(UserAccountMeta.user_id == user.id)).first()
            if request.url.path.startswith("/account"):
                membership = membership_state(s, user)
            profile = s.exec(select(ExpertProfile).where(ExpertProfile.user_id == user.id)).first()
            if request.url.path.startswith("/account"):
                account_expert = profile
                account_title_change = s.exec(select(ExpertTitleChange).where(
                    ExpertTitleChange.user_id == user.id,
                    ExpertTitleChange.status.in_(["AWAITING_DOCUMENT", "PENDING_REVIEW", "REJECTED"]),
                ).order_by(ExpertTitleChange.created_at.desc()).limit(1)).first()
            profile_verified = bool(
                profile
                and profile.application_status == "APPROVED"
                and profile.verification_status == "VERIFIED"
                and profile.specialty_verified
                and bool(profile.credential_document_path)
                and bool(profile.phone)
            )
        title = (meta.professional_title if meta else "") or ""
        eligible_titles = {"Uzman Diş Hekimi", "Dr. Öğr. Üyesi", "Doç. Dr.", "Prof. Dr."}
        if title in eligible_titles:
            expert_nav["eligible"] = True
            expert_nav["href"] = "/expert-support/profile"
            if profile and profile_verified:
                expert_nav["state"] = "VERIFIED"
                expert_nav["label"] = "Uzman Profilim"
            elif profile and profile.application_status == "APPROVED":
                expert_nav["state"] = "APPROVED"
                expert_nav["label"] = "Uzman Profilim"
            elif profile and profile.application_status == "SUBMITTED":
                expert_nav["state"] = "PENDING"
                expert_nav["label"] = "Uzman Profilim"
            else:
                expert_nav["state"] = "ELIGIBLE"
                expert_nav["label"] = "Uzman Profilim"
    return {
        "user": user,
        "expert_nav": expert_nav,
        "membership": membership,
        "account_expert": account_expert,
        "account_title_change": account_title_change,
        "expert_verified": profile_verified,
        "professional_name": _professional_display_name,
        "expert_display_name": expert_display_name,
        "profile_photo_url": _profile_photo_url,
    }

templates = Jinja2Templates(
    directory=BASE/"templates",
    context_processors=[template_user_context],
)

def _startup_database():
    from app.settings_cache import invalidate
    invalidate()
    logger.warning("startup.step begin=validate_configuration")
    validate_configuration()
    logger.warning("startup.step end=validate_configuration")
    logger.warning("startup.step begin=storage_check_connection")
    storage_check_connection()
    logger.warning("startup.step end=storage_check_connection")
    if os.getenv("RENDER"):
        from app.migrate import require_schema
        from app.expert_social_schema import require_schema as require_social_schema
        from app.clinic_network_schema import require_schema as require_clinic_network_schema
        if os.getenv("DENTAL_MIGRATE_ON_STARTUP", "0") == "1":
            # One-shot compatibility path for deployments that cannot run a
            # pre-deploy command yet. app.migrate serializes the release DDL
            # and records the required schema revision for colocated workers.
            try:
                require_schema(engine, require_study=True)
                require_social_schema(engine)
                require_clinic_network_schema(engine)
                logger.warning("startup.schema ready migration_skipped=true")
            except RuntimeError:
                from app.migrate import apply
                apply()
                require_schema(engine, require_study=True)
                require_social_schema(engine)
                require_clinic_network_schema(engine)
        else:
            logger.warning("startup.step begin=require_schema")
            require_schema(engine,require_study=True)
            require_social_schema(engine)
            require_clinic_network_schema(engine)
            logger.warning("startup.step end=require_schema")
    else:
        init_db()
        from app.clinic_network_schema import apply as _apply_clinic_network_schema
        _apply_clinic_network_schema(engine)
    # Academic V2 queue repair/backfill must not block ASGI startup. New uploads
    # enqueue transactionally in their request path; the durable index worker
    # owns queued work. Legacy/OCR repair is maintenance work, not a web-server
    # readiness requirement, and can contend with active index workers.
    if not os.getenv("RENDER"):
        _backfill_legacy_deadline_jobs_if_needed()
        _backfill_program_reminder_jobs()
    # Do not eagerly build the static clinical RAG cache during ASGI startup.
    # _search_chunks() is already lazy/cached and can be populated by the first
    # clinical search. Keeping it here delays port binding and can make Render
    # fail an otherwise healthy deploy with a port-scan timeout.


@app.on_event("startup")
async def startup():
    logger.warning("startup.trace entered")
    logger.warning("startup.trace begin=program_reminder_wakeup.bind")
    _program_reminder_wakeup.bind()
    logger.warning("startup.trace end=program_reminder_wakeup.bind")
    logger.warning("startup.trace begin=consultation_deadline_wakeup.bind")
    _consultation_deadline_wakeup.bind()
    logger.warning("startup.trace end=consultation_deadline_wakeup.bind")
    logger.warning("startup.trace begin=run_in_threadpool")
    await run_in_threadpool(_startup_database)
    logger.warning("startup.trace end=run_in_threadpool")
    logger.warning("startup.trace begin=start_colocated_worker_task")
    app.state.study_v2_worker_task = start_colocated_worker_task()
    from app.academic_study_runs import recover as recover_study_runs
    await run_in_threadpool(recover_study_runs,engine)
    logger.warning("startup.trace end=start_colocated_worker_task")
    from app.work_worker import embedded
    app.state.work_task = asyncio.create_task(embedded()) if os.getenv("DENTAL_WORK_EXECUTION", "external") == "embedded" else None
    run_embedded_deadline_worker = DEADLINE_EXECUTION_MODE != "external"
    app.state.consultation_deadline_task = asyncio.create_task(_consultation_deadline_worker()) if run_embedded_deadline_worker else None
    # Program reminders have no separate external executor. Keep their durable
    # worker embedded even when consultation deadlines are delegated externally.
    app.state.program_reminder_task = asyncio.create_task(_program_reminder_worker())
    app.state.postgres_event_listener_task = asyncio.create_task(_postgres_event_listener(
        listen_deadline=run_embedded_deadline_worker,
        listen_realtime=True,
        listen_program=True,
    ))


@app.on_event("shutdown")
async def shutdown_consultation_deadline_worker():
    work_task = getattr(app.state, "work_task", None)
    if work_task:
        work_task.cancel()
        try:
            await work_task
        except asyncio.CancelledError:
            pass

    tasks = [
        getattr(app.state, "consultation_deadline_task", None),
        getattr(app.state, "program_reminder_task", None),
        getattr(app.state, "postgres_event_listener_task", None),
        getattr(app.state, "study_v2_worker_task", None),
    ]
    for task in tasks:
        if task:
            task.cancel()
    for task in tasks:
        if task:
            try:
                await task
            except asyncio.CancelledError:
                pass


@app.get("/notes", response_class=HTMLResponse)
def study_notes_index(request: Request, q: str = ""):
    user = get_current_user(request)
    if not user:
        return RedirectResponse("/login", status_code=303)

    query_text = (q or "").strip()
    with Session(engine, expire_on_commit=False) as s:
        course_query = (
            select(StudyCourse)
            .where(StudyCourse.owner_user_id == user.id)
            .order_by(StudyCourse.updated_at.desc())
        )
        if query_text:
            course_query = course_query.where(StudyCourse.title.ilike(f"%{query_text}%"))
        courses = s.exec(course_query).all()
        cards = []
        for course in courses:
            materials = s.exec(
                select(StudyMaterial)
                .where(StudyMaterial.course_id == course.id)
                .where(StudyMaterial.owner_user_id == user.id)
                .order_by(StudyMaterial.created_at.desc())
            ).all()
            cards.append({"course": course, "material_count": len(materials)})

    return templates.TemplateResponse(
        request=request,
        name="notes.html",
        context={"course_cards": cards, "q": query_text},
    )


@app.post("/notes/courses")
def create_study_course(
    request: Request,
    title: str = Form(...),
    description: Optional[str] = Form(None),
):
    user = get_current_user(request)
    if not user:
        return RedirectResponse("/login", status_code=303)

    clean_title = " ".join((title or "").strip().split())
    clean_description = (description or "").strip()
    if len(clean_title) < 2 or len(clean_title) > 120:
        return HTMLResponse("Ders adı 2 ile 120 karakter arasında olmalıdır.", status_code=400)
    if len(clean_description) > 500:
        return HTMLResponse("Ders açıklaması en fazla 500 karakter olabilir.", status_code=400)

    course = StudyCourse(
        owner_user_id=user.id,
        title=clean_title,
        description=clean_description or None,
    )
    with Session(engine, expire_on_commit=False) as s:
        s.add(course)
        s.commit()
        s.refresh(course)
    return RedirectResponse(f"/notes/courses/{course.id}", status_code=303)


@app.get("/notes/courses/{course_id}", response_class=HTMLResponse)
def study_course_detail(request: Request, course_id: int):
    user = get_current_user(request)
    if not user:
        return RedirectResponse("/login", status_code=303)

    with Session(engine, expire_on_commit=False) as s:
        course = _owned_study_course(s, user, course_id)
        if not course:
            return HTMLResponse("Ders bulunamadı veya erişim yetkiniz yok.", status_code=404)
        materials = s.exec(
            select(StudyMaterial)
            .where(StudyMaterial.course_id == course_id)
            .where(StudyMaterial.owner_user_id == user.id)
            .order_by(StudyMaterial.created_at.desc())
        ).all()
        message_count = len(s.exec(
            select(StudyChatMessage)
            .where(StudyChatMessage.course_id == course_id)
            .where(StudyChatMessage.owner_user_id == user.id)
        ).all())

    return templates.TemplateResponse(
        request=request,
        name="notes_course.html",
        context={"course": course, "materials": materials, "message_count": message_count},
    )


@app.post("/notes/courses/{course_id}/rename")
def rename_study_course(request: Request, course_id: int, title: str = Form(...)):
    user = get_current_user(request)
    if not user:
        return RedirectResponse("/login", status_code=303)
    clean_title = " ".join((title or "").strip().split())
    if len(clean_title) < 2 or len(clean_title) > 120:
        return HTMLResponse("Ders adı 2 ile 120 karakter arasında olmalıdır.", status_code=400)
    with Session(engine, expire_on_commit=False) as s:
        course = _owned_study_course(s, user, course_id)
        if not course:
            return HTMLResponse("Ders bulunamadı veya erişim yetkiniz yok.", status_code=404)
        course.title = clean_title
        course.updated_at = _utcnow_naive()
        s.add(course)
        s.commit()
    return RedirectResponse(f"/notes/courses/{course_id}", status_code=303)


@app.post("/notes/courses/{course_id}/delete")
def delete_study_course(request: Request, course_id: int):
    user = get_current_user(request)
    if not user:
        return RedirectResponse("/login", status_code=303)

    stored_paths: list[str] = []
    gemini_names: list[str] = []
    with Session(engine, expire_on_commit=False) as s:
        course = _owned_study_course(s, user, course_id)
        if not course:
            return HTMLResponse("Ders bulunamadı veya erişim yetkiniz yok.", status_code=404)
        materials = s.exec(
            select(StudyMaterial)
            .where(StudyMaterial.course_id == course_id)
            .where(StudyMaterial.owner_user_id == user.id)
        ).all()
        messages = s.exec(
            select(StudyChatMessage)
            .where(StudyChatMessage.course_id == course_id)
            .where(StudyChatMessage.owner_user_id == user.id)
        ).all()
        for material in materials:
            stored_paths.append(material.file_path)
            if material.gemini_file_name:
                gemini_names.append(material.gemini_file_name)
            tombstone_material(
                s, material_id=material.id, owner_user_id=user.id,
            )
            enqueue_material_deletion(
                s,
                owner_user_id=user.id,
                material_id=material.id,
                storage_reference=material.file_path,
                provider_file_name=material.gemini_file_name,
            )
            s.delete(material)
        for message in messages:
            from app.academic_remote_pdf import queue_erasure
            queue_erasure(s,message)
            s.delete(message)
        from app.academic_learning import erase as erase_learning
        from app.academic_study_runs import erase as erase_runs
        erase_learning(s,user.id,course_id);erase_runs(s,user.id,course_id,purge=True)
        delete_course_rag_index(s, owner_user_id=user.id, course_id=course_id)
        s.delete(course)
        s.commit()
        invalidate_retrieval_caches(
            user.id, course_id, tuple(int(material.id) for material in materials),
        )

    return RedirectResponse("/notes?deleted=1", status_code=303)


def _wake_academic_modal_indexer() -> bool:
    """Wake after durable commit; upload survives an unavailable Modal endpoint."""
    from app.academic_modal_dispatch import wake_academic_modal_indexer
    return wake_academic_modal_indexer()


def _index_study_course_background(owner_user_id: int, course_id: int) -> None:
    # === TEMP_STUDY_TRACE_BG_START_BEGIN ===
    _trace_id = begin_trace(owner_user_id, "index")
    _trace_started = _study_trace_time.perf_counter()
    trace_event("index.background.start", trace_id=_trace_id, owner_user_id=owner_user_id, course_id=course_id)
    # === TEMP_STUDY_TRACE_BG_START_END ===
    try:
        with Session(engine, expire_on_commit=False) as session:
            materials = session.exec(
                select(StudyMaterial)
                .where(StudyMaterial.course_id == course_id)
                .where(StudyMaterial.owner_user_id == owner_user_id)
                .order_by(StudyMaterial.created_at.asc())
            ).all()
            if materials:
                # === TEMP_STUDY_TRACE_BG_RUN_BEFORE_BEGIN ===
                trace_event("index.course.begin", course_id=course_id, material_count=len(materials))
                # === TEMP_STUDY_TRACE_BG_RUN_BEFORE_END ===
                ensure_course_index(session, materials)
                # === TEMP_STUDY_TRACE_BG_RUN_AFTER_BEGIN ===
                trace_event(
                    "index.course.success",
                    course_id=course_id,
                    elapsed_ms=round((_study_trace_time.perf_counter() - _trace_started) * 1000, 1),
                )
                # === TEMP_STUDY_TRACE_BG_RUN_AFTER_END ===
    except Exception:
        # === TEMP_STUDY_TRACE_BG_ERROR_BEGIN ===
        _trace_exc = _study_trace_sys.exc_info()[1]
        trace_event(
            "index.background.error",
            course_id=course_id,
            error_type=type(_trace_exc).__name__ if _trace_exc else "Exception",
            error=str(_trace_exc)[:240] if _trace_exc else "",
            elapsed_ms=round((_study_trace_time.perf_counter() - _trace_started) * 1000, 1),
        )
        # === TEMP_STUDY_TRACE_BG_ERROR_END ===
        logger.exception("Background study indexing failed: course=%s", course_id)
        raise


@app.post("/notes/courses/{course_id}/materials")
@offload
def upload_study_materials(
    request: Request,
    course_id: int,
    background_tasks: BackgroundTasks,
    files: list[UploadFile] = File(default=[]),
    chat_upload: bool = Form(False),
    client_request_key: Optional[str] = None,
):
    user = get_current_user(request)
    if not user:
        return RedirectResponse("/login", status_code=303)

    chat_upload = chat_upload is True
    if chat_upload and os.getenv('STUDY_CHAT_ATTACHMENTS_ENABLED', '0').lower() not in {'1','true','yes'}:
        return JSONResponse({'ok': False, 'error': 'Sohbetten dosya ekleme şu anda açık değil.'}, status_code=403)

    # === TEMP_STUDY_TRACE_UPLOAD_START_BEGIN ===
    _upload_trace_id = begin_trace(user.id, "upload")
    _upload_trace_started = _study_trace_time.perf_counter()
    trace_event(
        "upload.request",
        trace_id=_upload_trace_id,
        owner_user_id=user.id,
        course_id=course_id,
        received_count=len(files or []),
    )
    # === TEMP_STUDY_TRACE_UPLOAD_START_END ===
    selected = [item for item in files if item and item.filename]
    if not selected:
        return HTMLResponse("Yüklenecek PDF veya görsel seçin.", status_code=400)
    if len(selected) > STUDY_MAX_UPLOAD_COUNT:
        return HTMLResponse(f"Tek seferde en fazla {STUDY_MAX_UPLOAD_COUNT} dosya yükleyebilirsiniz.", status_code=400)
    if client_request_key is not None and (
        not re.fullmatch(r"[A-Za-z0-9_-]{16,80}", client_request_key) or len(selected) != 1
    ):
        return JSONResponse({"ok": False, "error": "Geçersiz veya çoklu dosya aktarım anahtarı."}, status_code=422)

    from sqlalchemy.exc import IntegrityError
    from app.academic_material_upload_receipts import (
        material_upload_payload_hash,
        public_material_upload_receipt,
    )
    saved_paths: list[Path] = []
    pending_receipt_data = None
    new_receipt_payload = None
    replay_receipt_payload = None
    try:
        with Session(engine, expire_on_commit=False) as s:
            course = _owned_study_course(s, user, course_id)
            if not course:
                return HTMLResponse("Ders bulunamadı veya erişim yetkiniz yok.", status_code=404)

            destination_dir = UPLOAD_DIR / "study" / f"user_{user.id}" / f"course_{course_id}"
            destination_dir.mkdir(parents=True, exist_ok=True)
            s.close()
            pending_materials = []
            added = 0
            for upload in selected:
                original_name = Path(upload.filename).name
                extension = Path(original_name).suffix.lower()
                if extension not in STUDY_ALLOWED_EXTENSIONS:
                    continue
                mime_type = _study_mime_type(extension)
                if not mime_type:
                    continue
                stored_name = f"study_{course_id}_{uuid.uuid4().hex}{extension}"
                destination = destination_dir / stored_name
                saved_paths.append(destination)
                total = 0
                content_hasher = hashlib.sha256() if client_request_key else None
                with destination.open("wb") as output:
                    while True:
                        chunk = upload.file.read(1024 * 1024)
                        if not chunk:
                            break
                        total += len(chunk)
                        if total > STUDY_MAX_FILE_BYTES:
                            raise ValueError("Bir ders notu dosyası en fazla 150 MB olabilir.")
                        output.write(chunk)
                        if content_hasher is not None:
                            content_hasher.update(chunk)
                if not _study_file_has_valid_signature(destination, extension):
                    raise ValueError("Seçilen dosyalardan biri geçerli PDF, JPG, PNG veya WEBP değil.")
                storage_persist_file(destination, content_type=mime_type)

                # === TEMP_STUDY_TRACE_UPLOAD_FILE_BEGIN ===
                trace_event(
                    "upload.file.saved",
                    course_id=course_id,
                    extension=extension,
                    mime_type=mime_type,
                    size_bytes=total,
                )
                # === TEMP_STUDY_TRACE_UPLOAD_FILE_END ===

                material_type = "PDF" if extension == ".pdf" else "IMAGE"
                material = StudyMaterial(
                    course_id=course_id,
                    owner_user_id=user.id,
                    original_filename=original_name,
                    display_name=original_name,
                    stored_filename=stored_name,
                    file_path=str(destination),
                    material_type=material_type,
                    mime_type=mime_type,
                    size_bytes=total,
                )
                pending_materials.append(material)
                if client_request_key:
                    content_sha256 = content_hasher.hexdigest()
                    pending_receipt_data = {
                        "content_sha256": content_sha256,
                        "payload_hash": material_upload_payload_hash(
                            owner_user_id=user.id,
                            course_id=course_id,
                            filename=original_name,
                            mime_type=mime_type,
                            size_bytes=total,
                            content_sha256=content_sha256,
                        ),
                    }
                # Default-off shadow build. It never changes the live V1 ask
                # path; enabling it only prepares a V2 generation for later
                # benchmark/canary comparison.
                added += 1

            if added == 0:
                return HTMLResponse("Kaydedilecek geçerli PDF veya görsel bulunamadı.", status_code=400)
            course = s.exec(select(StudyCourse).where(StudyCourse.id == course_id,
                StudyCourse.owner_user_id == user.id).with_for_update()).first()
            live_user = s.get(User, user.id)
            if not course or not live_user or not live_user.is_active:
                raise ValueError("Ders silindi veya erişim yetkiniz değişti.")
            if client_request_key:
                receipt = s.exec(select(StudyMaterialUploadReceipt).where(
                    StudyMaterialUploadReceipt.owner_user_id == user.id,
                    StudyMaterialUploadReceipt.course_id == course_id,
                    StudyMaterialUploadReceipt.request_key == client_request_key,
                )).first()
                if receipt is not None:
                    if not hmac.compare_digest(receipt.payload_hash, pending_receipt_data["payload_hash"]):
                        raise HTTPException(409, "İstek anahtarı farklı dosya içeriği için kullanılmış.")
                    existing_material = s.exec(select(StudyMaterial).where(
                        StudyMaterial.id == receipt.material_id,
                        StudyMaterial.course_id == course_id,
                        StudyMaterial.owner_user_id == user.id,
                    )).first()
                    if existing_material is None:
                        raise HTTPException(410, "Bu istekle yüklenen kaynak daha sonra silinmiş.")
                    replay_receipt_payload = public_material_upload_receipt(receipt, existing_material)
                    added = 0
                else:
                    material = pending_materials[0]
                    s.add(material)
                    s.flush()
                    receipt = StudyMaterialUploadReceipt(
                        owner_user_id=user.id,
                        course_id=course_id,
                        request_key=client_request_key,
                        payload_hash=pending_receipt_data["payload_hash"],
                        content_sha256=pending_receipt_data["content_sha256"],
                        material_id=material.id,
                    )
                    s.add(receipt)
                    s.flush()
                    new_receipt_payload = public_material_upload_receipt(receipt, material)
                    enqueue_material_v2(s, material)
            else:
                for material in pending_materials:
                    s.add(material)
                    s.flush()
                    enqueue_material_v2(s, material)
            if not replay_receipt_payload:
                if legacy_indexing_required():
                    work_jobs.enqueue(s, kind="LEGACY_INDEX", resource_type="COURSE", resource_id=course_id)
                course.updated_at = _utcnow_naive()
                s.add(course)
            s.commit()
            # === TEMP_STUDY_TRACE_UPLOAD_COMMIT_BEGIN ===
            trace_event(
                "upload.commit.success",
                course_id=course_id,
                added_count=added,
                elapsed_ms=round((_study_trace_time.perf_counter() - _upload_trace_started) * 1000, 1),
            )
            # === TEMP_STUDY_TRACE_UPLOAD_COMMIT_END ===
    except IntegrityError:
        for path in saved_paths:
            try:
                storage_delete(path)
            except Exception:
                logger.warning("Duplicate Academic upload object cleanup failed", exc_info=True)
        if client_request_key and pending_receipt_data:
            with Session(engine) as replay_session:
                receipt = replay_session.exec(select(StudyMaterialUploadReceipt).where(
                    StudyMaterialUploadReceipt.owner_user_id == user.id,
                    StudyMaterialUploadReceipt.course_id == course_id,
                    StudyMaterialUploadReceipt.request_key == client_request_key,
                )).first()
                if receipt is not None:
                    if not hmac.compare_digest(receipt.payload_hash, pending_receipt_data["payload_hash"]):
                        raise HTTPException(409, "İstek anahtarı farklı dosya içeriği için kullanılmış.")
                    material = replay_session.exec(select(StudyMaterial).where(
                        StudyMaterial.id == receipt.material_id,
                        StudyMaterial.course_id == course_id,
                        StudyMaterial.owner_user_id == user.id,
                    )).first()
                    if material is None:
                        raise HTTPException(410, "Bu istekle yüklenen kaynak daha sonra silinmiş.")
                    replay_receipt_payload = public_material_upload_receipt(receipt, material)
            if replay_receipt_payload:
                return JSONResponse({"ok": True, "receipt": replay_receipt_payload})
        raise
    except ValueError as exc:
        # === TEMP_STUDY_TRACE_UPLOAD_VALUE_ERROR_BEGIN ===
        trace_event(
            "upload.error",
            course_id=course_id,
            error_type=type(exc).__name__,
            error=str(exc)[:240],
            elapsed_ms=round((_study_trace_time.perf_counter() - _upload_trace_started) * 1000, 1),
        )
        # === TEMP_STUDY_TRACE_UPLOAD_VALUE_ERROR_END ===
        for path in saved_paths:
            storage_delete(path)
        return HTMLResponse(str(exc), status_code=400)
    except Exception:
        # === TEMP_STUDY_TRACE_UPLOAD_ERROR_BEGIN ===
        _upload_exc = _study_trace_sys.exc_info()[1]
        trace_event(
            "upload.error",
            course_id=course_id,
            error_type=type(_upload_exc).__name__ if _upload_exc else "Exception",
            error=str(_upload_exc)[:240] if _upload_exc else "",
            elapsed_ms=round((_study_trace_time.perf_counter() - _upload_trace_started) * 1000, 1),
        )
        # === TEMP_STUDY_TRACE_UPLOAD_ERROR_END ===
        for path in saved_paths:
            storage_delete(path)
        raise

    if replay_receipt_payload:
        for path in saved_paths:
            try:
                storage_delete(path)
            except Exception:
                logger.warning("Replayed Academic upload object cleanup failed", exc_info=True)
        return JSONResponse({"ok": True, "receipt": replay_receipt_payload})

    # Index once after upload; the user does not wait for embedding work.
    # === TEMP_STUDY_TRACE_UPLOAD_SCHEDULE_BEGIN ===
    trace_event("upload.index.scheduled", course_id=course_id)
    background_tasks.add_task(_wake_academic_modal_indexer)
    # === TEMP_STUDY_TRACE_UPLOAD_SCHEDULE_END ===
    if client_request_key:
        return JSONResponse({"ok": True, "receipt": new_receipt_payload})
    if chat_upload:
        return JSONResponse({'ok': True, 'added': added, 'ready': False})
    return RedirectResponse(f"/notes/courses/{course_id}", status_code=303)


@app.get("/notes/courses/{course_id}/materials/{material_id}/file")
def study_material_file(request: Request, course_id: int, material_id: int):
    user = get_current_user(request)
    if not user:
        return HTMLResponse("Yetkisiz erişim.", status_code=401)
    with Session(engine, expire_on_commit=False) as s:
        material = _owned_study_material(s, user, course_id, material_id)
        if not material:
            return HTMLResponse("Not dosyası bulunamadı veya erişim yetkiniz yok.", status_code=404)
        reference = material.file_path
        filename = material.original_filename
        mime_type = material.mime_type
    try:
        path = storage_ensure_local(reference)
    except FileNotFoundError:
        return HTMLResponse("Not dosyası sunucuda bulunamadı.", status_code=404)
    return FileResponse(path, media_type=mime_type, headers={"Cache-Control": "private, no-store"})


@app.get("/notes/courses/{course_id}/materials/{material_id}/pages/{page_number}/text")
def study_material_page_text(request: Request, course_id: int, material_id: int, page_number: int):
    """Owner-only inspection of the published OCR checkpoint and its chunks.

    This reads saved extraction results; it performs no OCR or provider call.
    """
    user = get_current_user(request)
    if not user:
        return JSONResponse({'error': 'Yetkisiz erişim.'}, status_code=401)
    with Session(engine, expire_on_commit=False) as s:
        material = _owned_study_material(s, user, course_id, material_id)
        if not material or material.deleted_at is not None or material.index_status != 'READY' or not material.active_index_version:
            return JSONResponse({'error': 'Yayımlanmış not bulunamadı.'}, status_code=404)
        version = material.active_index_version
        page = s.exec(select(StudyIndexPage).where(
            StudyIndexPage.owner_user_id == user.id,
            StudyIndexPage.course_id == course_id,
            StudyIndexPage.material_id == material_id,
            StudyIndexPage.index_version == version,
            StudyIndexPage.page_number == page_number)).first()
        if page is None:
            return JSONResponse({'error': 'Sayfa bulunamadı.'}, status_code=404)
        chunks = s.exec(select(StudyIndexChunk).where(
            StudyIndexChunk.owner_user_id == user.id,
            StudyIndexChunk.course_id == course_id,
            StudyIndexChunk.material_id == material_id,
            StudyIndexChunk.index_version == version,
            StudyIndexChunk.page_start <= page_number,
            StudyIndexChunk.page_end >= page_number
        ).order_by(StudyIndexChunk.chunk_index)).all()
        data = {'filename': material.original_filename, 'page': page_number,
                'status': page.status, 'extraction_method': page.extraction_method,
                'ocr_text': page.text_content or '',
                'chunks': [{'id': c.id, 'kind': c.content_kind,
                            'title': c.section_title, 'text': c.text_content} for c in chunks]}
    headers={'Cache-Control': 'private, no-store'}
    if request.query_params.get('format') == 'json':
        return JSONResponse(data, headers=headers)
    # A normal, escaped HTML document is readable in browsers and never treats
    # OCR or a chunk as executable markup. JSON remains available for clients.
    chunks=''.join('<h3>'+html.escape(str(c['title'] or 'Kaynak metni'))+'</h3><pre>'
        +html.escape(c['text'])+'</pre>' for c in data['chunks'])
    body=('<!doctype html><html lang="tr"><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1">'
        '<title>İndekslenen sayfa metni</title><style>'
        'body{font:16px system-ui;max-width:960px;margin:24px auto;padding:0 16px}'
        'pre{white-space:pre-wrap;overflow-wrap:anywhere;background:#f4f6f9;padding:16px;border-radius:8px}'
        '</style><h1>İndekslenen sayfa metni</h1><p>'
        +html.escape(data['filename'])+' · Sayfa '+str(page_number)+'</p><p>'
        +html.escape(str(data['status']))+' · '+html.escape(str(data['extraction_method'] or ''))
        +'</p><p>Bu metin kaydedilmiş çıkarım sonucudur; orijinal sayfa ile doğrulanmalıdır. '
        'Bu ekran yeniden OCR veya yapay zekâ çağrısı yapmaz.</p>'
        '<h2>Kaydedilmiş OCR metni</h2><pre>'+html.escape(data['ocr_text'])
        +'</pre><h2>Arama için düzenlenmiş metin</h2>'+chunks+'</html>')
    return HTMLResponse(body,headers=headers)


@app.post("/notes/courses/{course_id}/materials/{material_id}/delete")
def delete_study_material(request: Request, course_id: int, material_id: int):
    user = get_current_user(request)
    if not user:
        return RedirectResponse("/login", status_code=303)
    local_path = None
    gemini_name = None
    with Session(engine, expire_on_commit=False) as s:
        material = _owned_study_material(s, user, course_id, material_id)
        if not material:
            return HTMLResponse("Not dosyası bulunamadı veya erişim yetkiniz yok.", status_code=404)
        local_path = material.file_path
        gemini_name = material.gemini_file_name
        tombstone_material(
            s, material_id=material.id, owner_user_id=user.id,
        )
        enqueue_material_deletion(
            s,
            owner_user_id=user.id,
            material_id=material.id,
            storage_reference=material.file_path,
            provider_file_name=material.gemini_file_name,
        )
        delete_material_rag_index(
            s,
            owner_user_id=user.id,
            course_id=course_id,
            material_id=material_id,
        )
        s.delete(material)
        course = _owned_study_course(s, user, course_id)
        if course:
            course.updated_at = _utcnow_naive()
            s.add(course)
        s.commit()
        invalidate_retrieval_caches(user.id, course_id, (material_id,))
    return RedirectResponse(f"/notes/courses/{course_id}", status_code=303)


@app.get("/notes/courses/{course_id}/ai", response_class=HTMLResponse)
def study_ai_page(request: Request, course_id: int, background_tasks: BackgroundTasks):
    from app.academic_pdf_tools import output_files
    user = get_current_user(request)
    if not user:
        return RedirectResponse("/login", status_code=303)
    with Session(engine, expire_on_commit=False) as s:
        course = _owned_study_course(s, user, course_id)
        if not course:
            return HTMLResponse("Ders bulunamadı veya erişim yetkiniz yok.", status_code=404)
        materials = s.exec(
            select(StudyMaterial)
            .where(StudyMaterial.course_id == course_id)
            .where(StudyMaterial.owner_user_id == user.id)
            .order_by(StudyMaterial.created_at.asc())
        ).all()
        messages = s.exec(
            select(StudyChatMessage)
            .where(StudyChatMessage.course_id == course_id)
            .where(StudyChatMessage.owner_user_id == user.id)
            .order_by(StudyChatMessage.id)
        ).all()
        v2_ready = (
            course_v2_ready(
                s,allow_partial=True,  material_model=StudyMaterial,
                owner_user_id=user.id, course_id=course_id, upgrade_profile=True,
                background_tasks=background_tasks, wake_existing=True,
            )
        )

        from app.academic_material_status import owned_material_status
        index_state = owned_material_status(s, owner_user_id=user.id, course_id=course_id)

    return templates.TemplateResponse(
        request=request,
        name="notes_ai.html",
        headers={"Cache-Control": "private, no-store"},
        context={
            "course": course,
            "material_count": len(materials),
            "messages": messages[-40:],
            "pdf_files": {msg.id: output_files(
                msg.content, course_id, msg.id) for msg in messages[-40:]
                if msg.role == 'ASSISTANT' and (msg.content.startswith('<!--ACADEMIC_PDF_TOOL_V1-->')
                    or msg.content.startswith('<!--ACADEMIC_REMOTE_PDF_V1-->'))},
            "v2_streaming": study_v2_streaming_enabled(),
            "v2_ready": v2_ready,
            "index_state": index_state,
            "chat_upload_enabled": os.getenv('STUDY_CHAT_ATTACHMENTS_ENABLED', '0').lower() in {'1','true','yes'},
        },
    )


@app.get('/notes/courses/{course_id}/ai/messages/{message_id}/pdf')
def study_answer_pdf(request: Request, course_id: int, message_id: int, part: int = 0):
    from fastapi.responses import Response
    from urllib.parse import quote
    from app.academic_pdf import render_pdf, pdf_filename
    user = get_current_user(request)
    if not user:
        return HTMLResponse('Oturumunuz sona ermiş.', status_code=401)
    with Session(engine, expire_on_commit=False) as session:
        course = _owned_study_course(session, user, course_id)
        answer = session.exec(select(StudyChatMessage).where(
            StudyChatMessage.id == message_id, StudyChatMessage.course_id == course_id,
            StudyChatMessage.owner_user_id == user.id, StudyChatMessage.role == 'ASSISTANT',
        )).first() if course else None
        if not answer or not answer.mode.endswith('_PDF'):
            return HTMLResponse('PDF bulunamadı veya erişim yetkiniz yok.', status_code=404)
        title, content = course.title, answer.content
        revision_images = {}
        from app.academic_remote_pdf import is_remote as _pdf_is_remote
        from app.academic_pdf_tools import is_recipe as _pdf_is_recipe
        if not _pdf_is_recipe(content):
            revision = session.exec(select(AcademicPdfRevision).where(
                AcademicPdfRevision.owner_user_id == user.id,
                AcademicPdfRevision.course_id == course_id,
                AcademicPdfRevision.message_id == message_id,
            )).first()
            from app.academic_pdf_workspace import structure_current as _pdf_structure_current
            if revision and not _pdf_structure_current(revision.content):
                revision = None  # eski yapı revizyonu indirmede de kullanılmaz
            if revision:
                content = revision.content
                for entry in json.loads(revision.images_json or '[]'):
                    try:
                        revision_images[entry['token']] = storage_ensure_local(Path(entry['path'])).read_bytes()
                    except Exception:
                        continue
    download_title = title
    try:
        from app.academic_remote_pdf import is_remote,manifest,read,check_dependencies
        from app.academic_pdf_tools import is_recipe, render_owned_recipe, recipe_data
        if is_remote(content):
            files=manifest(content,user.id,course_id)['files']
            if not 0<=part<len(files):
                return HTMLResponse('PDF çıktısı bulunamadı.',status_code=404)
            download_title=files[part]['name']
            with Session(engine,expire_on_commit=False) as dependency_session:
                check_dependencies(dependency_session,content,owner=user.id,course=course_id,
                    message_model=StudyChatMessage,material_model=StudyMaterial)
            data=read(content,owner=user.id,course=course_id,part=part)
        elif is_recipe(content):
            outputs = recipe_data(content)['outputs']
            if not 0 <= part < len(outputs):
                return HTMLResponse('PDF çıktısı bulunamadı.', status_code=404)
            download_title = outputs[part]['name']
            with Session(engine, expire_on_commit=False) as tool_session:
                data = render_owned_recipe(tool_session, message_model=StudyChatMessage,
                    material_model=StudyMaterial, owner_user_id=user.id, course_id=course_id,
                    content=content, part=part, title=title)
        else:
            if part:
                return HTMLResponse('PDF çıktısı bulunamadı.', status_code=404)
            data = render_pdf(title, content, images=revision_images)
    except Exception as exc:
        logger.warning('Academic PDF download failed type=%s', type(exc).__name__)
        return HTMLResponse('PDF şu anda hazırlanamadı. Lütfen tekrar deneyin.', status_code=503)
    return Response(data, media_type='application/pdf', headers={
        'Content-Disposition': "attachment; filename=ders-notlari.pdf; filename*=UTF-8''" + quote(pdf_filename(download_title), safe=''),
        'Cache-Control': 'no-store', 'X-Content-Type-Options': 'nosniff',
    })


def _prepare_study_pdf(course_title, answer, understanding, retrieval):
    from app.academic_pdf import pdf_requested, render_pdf
    if not pdf_requested(understanding, retrieval, answer):
        return False
    if retrieval.study_task.get('pdf_tool_validated'):
        # The owned PDF tool already rendered and verified every output.
        return True
    from app.academic_remote_pdf import enabled,generate
    if enabled():
        context=retrieval.study_task.get('remote_context')
        factory=retrieval.study_task.get('remote_session_factory')
        if not context or factory is None:
            raise StudyAIError('PDF erişim bağlamı doğrulanamadı.')
        from app.academic_long_answer import automatic_pdf
        retrieval.study_task['remote_pdf_automatic']=automatic_pdf(answer,retrieval)
        try:
            content=generate(**context,instructions=understanding.plan.resolved_query if understanding.plan else '',
                session_factory=factory,markdown=answer,preserve_quiz=getattr(retrieval,'generated_quiz',None))
        except Exception as exc:
            # Sağlayıcı kotası/erişimi dolduğunda kullanıcı PDF'siz kalmasın:
            # cevap metni yerel STİLİZ renderer ile doğrulanır ve düz akar
            # (manifest yazılmaz; GET pdf yerel render eder, düzenlenebilir kalır).
            logger.warning('Academic remote PDF generation failed type=%s; styled local fallback', type(exc).__name__)
            try:
                render_pdf(course_title, answer)
            except Exception as render_exc:
                raise StudyAIError('Claude PDF dosyasını tamamlayamadı; eksik dosya kaydedilmedi.') from render_exc
            retrieval.study_task['remote_pdf_fallback']=True
            return True
        retrieval.study_task.update(remote_pdf_manifest=content,pdf_tool_validated=True)
        return True
    from app.academic_pdf_tools import is_recipe
    if is_recipe(answer):
        raise StudyAIError('PDF işlem kaydı bu işlemde doğrulanamadı.')
    try:
        # Validate a real file before advertising its owned download resource.
        # Later downloads render the immutable saved answer without an AI call.
        render_pdf(course_title, answer)
    except Exception as exc:
        logger.warning('Academic PDF creation failed type=%s', type(exc).__name__)
        raise StudyAIError('PDF hazırlanamadı. Mesajını yeniden gönderebilirsin.') from exc
    return True


@app.get("/notes/courses/{course_id}/ai/index-status")
def study_ai_index_status(request: Request, course_id: int, background_tasks: BackgroundTasks):
    """Small authenticated readiness probe used only while this page is open."""
    user = get_current_user(request)
    if not user:
        return JSONResponse({"ok": False}, status_code=401)
    with Session(engine, expire_on_commit=False) as s:
        if not _owned_study_course(s, user, course_id):
            return JSONResponse({"ok": False}, status_code=404)
        ready = course_v2_ready(
            s,allow_partial=True,  material_model=StudyMaterial,
            owner_user_id=user.id, course_id=course_id, upgrade_profile=True,
            background_tasks=background_tasks, wake_existing=True, recovery_poll=True,
        )
        from app.academic_material_status import owned_material_status
        index_state = owned_material_status(s, owner_user_id=user.id, course_id=course_id)
        outline=None
        last_source_request=None
        if request.query_params.get('outline')=='1':
            from app.academic_chunk_links import planner_source_outline
            outline=planner_source_outline(s,owner_user_id=user.id,course_id=course_id)
            last=s.exec(select(StudyChatMessage).where(StudyChatMessage.owner_user_id==user.id)
                .where(StudyChatMessage.course_id==course_id).where(StudyChatMessage.role=='ASSISTANT')
                .order_by(StudyChatMessage.id.desc()).limit(1)).first()
            if last:
                from app.academic_direct_request import previous_source_request
                last_source_request=previous_source_request([{'role':'ASSISTANT','content':last.content}])
    return JSONResponse(
        {"ok": True, **index_state,
         **({"outline":outline,"last_source_request":last_source_request} if outline is not None else {})},
        headers={"Cache-Control": "no-store"},
    )


def _remember_study_exchange_background(
    owner_user_id: int,
    course_id: int,
    user_text: str,
    assistant_text: str,
) -> None:
    """Persist semantic chat memory after the HTTP answer is sent."""
    try:
        with Session(engine, expire_on_commit=False) as session:
            remember_exchange(
                session,
                owner_user_id=owner_user_id,
                course_id=course_id,
                user_text=user_text,
                assistant_text=assistant_text,
            )
    except Exception:
        # Chat rows are already persisted; semantic memory is an optimization.
        return


def _study_source_versions(session, owner_user_id, course_id, *, lock=False):
    query = select(StudyMaterial).where(StudyMaterial.owner_user_id == owner_user_id,
        StudyMaterial.course_id == course_id, StudyMaterial.deleted_at == None,
        StudyMaterial.index_status == 'READY', StudyMaterial.active_index_version != None).order_by(StudyMaterial.id)
    if lock: query = query.with_for_update()
    return [(row.id, row.file_path, row.size_bytes, row.active_index_version, row.building_index_version)
            for row in session.exec(query.execution_options(populate_existing=True)).all()]


def _source_versions_conflict(old_versions, live_versions):
    """Kaynak kümesi kullanıcı tarafından değişti mi? Arka plandaki indeks
    profili yükseltmesi (worker aynı dosyaları yeniden indeksler, sürüm
    yazarken hazır olma yoklamaları kuyruğa alır) yalnızca sürüm alanlarını
    değiştirir; tamamlanmış bir yanıtı geçersiz kılmaz. Yeni/silinen/değişen
    dosya gerçek çakışmadır."""
    old_versions = list(old_versions or [])
    live_versions = list(live_versions or [])
    if live_versions == old_versions:
        return False
    identity = [(row[0], row[1], row[2]) for row in old_versions]
    live_identity = [(row[0], row[1], row[2]) for row in live_versions]
    return live_identity != identity


def _study_learning_context(session,owner,course,versions,history):
    from app.academic_learning import context,quiz_anchor
    anchor=quiz_anchor(session,owner,course,versions)
    if anchor and not any(item.get('id')==anchor['id'] for item in history):history.insert(0,anchor)
    result=context(session,owner,course,versions)
    # Expose the exact active set outside the sliding dialogue window. Database
    # IDs stay server-side; the planner needs question content and saved keys.
    if anchor:result['active_quiz']=anchor['quiz']
    return result


@app.post("/notes/courses/{course_id}/ai/ask")
def study_ai_ask(
    request: Request,
    course_id: int,
    background_tasks: BackgroundTasks,
    message: str = Form(...),
):
    return _run_owned_study_request(request,course_id,background_tasks,message,user=get_current_user(request))


def _smalltalk_exchange(user, course_id, clean_message, reply, *, run_id):
    """Kısa sohbet hızlı yolunun kalıcı kaydı: soru+yanıt çiftini sohbete yazar,
    varsa kuyruktaki çalışmayı aynı işlem içinde 'Tamamlandı' yapar ve yanıtı
    döndürür. Kaynak kanıtı yoktur (kaynak iddiası taşımayan bir selamlamadır);
    quiz/öğrenme durumu güncellenmez; beğeni ve geri bildirim normal mesaj gibi
    çalışır."""
    with Session(engine, expire_on_commit=False) as save_session:
        live_course = save_session.exec(select(StudyCourse).where(
            StudyCourse.id == course_id, StudyCourse.owner_user_id == user.id,
        ).with_for_update()).first()
        live_user = save_session.get(User, user.id)
        if live_course is None or not live_user or not live_user.is_active:
            return JSONResponse({"ok": False, "error": "Ders artık mevcut değil veya erişim değişti."}, status_code=409)
        save_session.add(StudyChatMessage(
            course_id=course_id,
            owner_user_id=user.id,
            role="USER",
            content=clean_message,
            source_ids_json="[]",
            source_evidence_json="[]",
            mode="SMALLTALK",
        ))
        assistant_message = StudyChatMessage(
            course_id=course_id,
            owner_user_id=user.id,
            role="ASSISTANT",
            content=reply,
            source_ids_json="[]",
            source_evidence_json="[]",
            mode="SMALLTALK",
        )
        save_session.add(assistant_message)
        live_course.updated_at = _utcnow_naive()
        save_session.add(live_course)
        save_session.flush()
        if run_id:
            from app.academic_study_runs import complete_in_transaction
            complete_in_transaction(save_session, run_id=run_id, owner=user.id,
                                    course=course_id, message_id=assistant_message.id)
        save_session.commit()
    return JSONResponse({"ok": True, "answer": reply})


def _run_owned_study_request(request,course_id,background_tasks,message,*,user):
    if not user:
        return JSONResponse({"ok": False, "error": "Oturumunuz sona ermiş."}, status_code=401)

    # === TEMP_STUDY_TRACE_ASK_START_BEGIN ===
    _ask_trace_id = begin_trace(user.id, "ask")
    _ask_trace_started = _study_trace_time.perf_counter()
    trace_event(
        "ask.request",
        trace_id=_ask_trace_id,
        owner_user_id=user.id,
        course_id=course_id,
        query_chars=len(message or ""),
    )
    # === TEMP_STUDY_TRACE_ASK_START_END ===
    clean_message = (message or "").strip()
    if not clean_message:
        return JSONResponse({"ok": False, "error": "Bir soru veya çalışma isteği yazın."}, status_code=400)
    if len(clean_message) > 8000:
        return JSONResponse({"ok": False, "error": "Mesaj en fazla 8000 karakter olabilir."}, status_code=400)

    try:
        with Session(engine, expire_on_commit=False) as s:
            course = _owned_study_course(s, user, course_id)
            if not course:
                return JSONResponse({"ok": False, "error": "Ders bulunamadı veya erişim yetkiniz yok."}, status_code=404)

            materials = s.exec(
                select(StudyMaterial)
                .where(StudyMaterial.course_id == course_id)
                .where(StudyMaterial.owner_user_id == user.id)
                .order_by(StudyMaterial.created_at.asc())
            ).all()
            # === V51 SMALLTALK FAST PATH BEGIN ===
            # 'selam' gibi kısa sohbet mesajları kaynak taraması gerektirmez: ne
            # yorumlama (Gemini), ne gömme, ne tarama, ne uzun üretim. Yanıt
            # anında hazırlanır; aşama etiketi de 'Yanıt hazırlanıyor'dur.
            from app.academic_smalltalk import smalltalk_reply
            _smalltalk = smalltalk_reply(clean_message, has_notes=bool(materials))
            if _smalltalk is not None:
                trace_event("ask.smalltalk", course_id=course_id,
                            elapsed_ms=round((_study_trace_time.perf_counter() - _ask_trace_started) * 1000, 1))
                return _smalltalk_exchange(user, course_id, clean_message, _smalltalk,
                                           run_id=getattr(request.state, 'academic_run_id', None))
            # === V51 SMALLTALK FAST PATH END ===
            if not materials:
                return JSONResponse({
                    "ok": False,
                    "error": "Bu derste henüz not bulunmuyor. Önce PDF veya fotoğraf ekleyin.",
                }, status_code=400)

            # === TEMP_STUDY_TRACE_ASK_MATERIALS_BEGIN ===
            trace_event("ask.materials.ready", course_id=course_id, material_count=len(materials))
            # === TEMP_STUDY_TRACE_ASK_MATERIALS_END ===

            scope = classify_course_scope(
                course.title,
                [item.original_filename for item in materials],
            )
            if scope == "NON_DENTAL":
                return JSONResponse({
                    "ok": False,
                    "error": "Bu ders Dental AI Akademik'in diş hekimliği çalışma alanı dışında görünüyor.",
                }, status_code=400)

            # Upload normally prepares the index in background. Existing courses
            # get one lazy migration only when no usable index exists yet.
            # === TEMP_STUDY_TRACE_ASK_INDEX_STATE_BEGIN ===
            _trace_index_ready = (
                course_v2_ready(
                    s,allow_partial=True,  material_model=StudyMaterial,
                    owner_user_id=user.id, course_id=course_id, upgrade_profile=True,
                    background_tasks=background_tasks,
                )
            )
            trace_event("ask.index.state", course_id=course_id, ready=_trace_index_ready)
            # === TEMP_STUDY_TRACE_ASK_INDEX_STATE_END ===
            history_rows = s.exec(
                select(StudyChatMessage)
                .where(StudyChatMessage.course_id == course_id)
                .where(StudyChatMessage.owner_user_id == user.id)
                .order_by(StudyChatMessage.id.desc()).limit(8)
            ).all()
            history = [
                {"role": row.role, "content": row.content, "id": row.id, "mode": row.mode}
                for row in reversed(history_rows)
            ]

            # === TEMP_STUDY_TRACE_ASK_HISTORY_BEGIN ===
            trace_event("ask.history.ready", course_id=course_id, history_count=len(history))
            _rag_started = _study_trace_time.perf_counter()
            trace_event("ask.rag.begin", course_id=course_id)
            # === TEMP_STUDY_TRACE_ASK_HISTORY_END ===

            if not _trace_index_ready:
                return JSONResponse({
                    "ok": False,
                    "error": "Ders notlarının yeni akademik indeksi henüz hazır değil.",
                    "code": "ACADEMIC_V2_INDEX_NOT_READY",
                }, status_code=409)
            # Snapshot authorization/source state, then end the initial read
            # transaction. Retrieval gets its own short-lived session instead of
            # silently reopening this closed request session.
            materials = [item for item in materials if item.index_status == 'READY' and item.active_index_version and not item.deleted_at]
            source_versions = _study_source_versions(s, user.id, course_id)
            from app.academic_quiz import restore_quizzes, pack_evidence
            restore_quizzes(history, list(reversed(history_rows)), source_versions)
            learner=_study_learning_context(s,user.id,course_id,source_versions,history)
            course_title = course.title
            from app.academic_chunk_links import planner_source_outline
            from app.academic_quick_actions import is_quick_action
            source_outline = {} if is_quick_action(clean_message) else planner_source_outline(s, owner_user_id=user.id,
                course_id=course_id, query=clean_message, history=history)
            if not is_quick_action(clean_message):
                from app.academic_pdf_revision import planner_pdf_outline
                source_outline = planner_pdf_outline(s, StudyChatMessage, user.id, course_id, source_outline)
                source_outline['pdf_files'] = [item.original_filename for item in materials
                    if item.mime_type == 'application/pdf' and not getattr(item, 'deleted_at', None)][:64]
            s.close()
            # Language interpretation runs outside a DB transaction. It never
            # receives source documents, credentials or ownership identifiers.
            from app.academic_request_understanding import understand_study_request, retrieve_understood_course_context
            source_outline['learning']=learner
            understanding = understand_study_request(clean_message, history, source_outline=source_outline)
            from app.academic_dense_retrieval import prepare_query_embedding
            query_embedding = prepare_query_embedding(understanding,
                session_factory=lambda: Session(engine, expire_on_commit=False),
                owner_user_id=user.id, course_id=course_id)
            with Session(engine, expire_on_commit=False) as retrieval_session:
                rag_result = retrieve_understood_course_context(
                    retrieval_session,
                    understanding=understanding,
                    message_model=StudyChatMessage, material_model=StudyMaterial, pdf_title=course_title,
                    pdf_session_factory=lambda: Session(engine,expire_on_commit=False),
                    pdf_snapshot=(source_outline.get('editable_pdf') or {}).get('revision'),
                    query_embedding=query_embedding,
                    owner_user_id=user.id,
                    course_id=course_id,
                    query=clean_message,
                    recent_history=history,
                )
                rag_result.study_task['learning']={key:value for key,value in learner.items() if key!='active_quiz'}
                if rag_result.visual_sources and rag_result.evidence_sufficient:
                    materialize_visual_sources(lambda: Session(engine, expire_on_commit=False), rag_result)
            if rag_result.source_batches:
                rag_result.batch_materializer = lambda child: materialize_visual_sources(
                    lambda: Session(engine, expire_on_commit=False), child)
            # === TEMP_STUDY_TRACE_ASK_RAG_DONE_BEGIN ===
            trace_event(
                "ask.rag.success",
                course_id=course_id,
                note_sections=len(rag_result.note_context),
                attachment_count=len(rag_result.attachments),
                source_material_count=len(rag_result.source_material_ids),
                used_semantic_search=rag_result.used_semantic_search,
                elapsed_ms=round((_study_trace_time.perf_counter() - _rag_started) * 1000, 1),
            )
            _generation_started = _study_trace_time.perf_counter()
            trace_event("ask.generation.begin", course_id=course_id)
            # === TEMP_STUDY_TRACE_ASK_RAG_DONE_END ===

            # Generation may take minutes; it must not occupy a DB connection.
            s.close()
            if rag_result.visual_sources and rag_result.evidence_sufficient and not rag_result.attachments:
                materialize_visual_sources(
                    lambda: Session(engine, expire_on_commit=False), rag_result,
                )
            run_id=getattr(request.state,'academic_run_id',None)
            if run_id:
                from app.academic_study_runs import generation
                answer=''.join(generation(engine,run_id,stream_study_ai_v2(course_title,clean_message,history,rag_result),
                    pdf=bool(understanding.plan and understanding.plan.output_format=='pdf')))
            else:
                answer=ask_study_ai_v2(course_title,clean_message,history,rag_result)
            from app.academic_long_answer import automatic_pdf
            export_pdf = _prepare_study_pdf(course_title, answer, understanding, rag_result)
            answer=rag_result.study_task.get('remote_pdf_manifest',answer)
            # === TEMP_STUDY_TRACE_ASK_GENERATION_DONE_BEGIN ===
            trace_event(
                "ask.generation.success",
                course_id=course_id,
                answer_chars=len(answer or ""),
                elapsed_ms=round((_study_trace_time.perf_counter() - _generation_started) * 1000, 1),
            )
            # === TEMP_STUDY_TRACE_ASK_GENERATION_DONE_END ===
            source_json = json.dumps(rag_result.source_material_ids, ensure_ascii=False)
            evidence_json = (
                json.dumps([
                    {
                        "material_id": item.material_id,
                        "display_name": item.display_name,
                        "page_start": item.page_start,
                        "page_end": item.page_end,
                        "section_title": item.section_title,
                        "content_kind": item.content_kind,
                    }
                    for item in rag_result.evidence
                ], ensure_ascii=False)
            )

            # Re-authorize and persist in a fresh short transaction after the
            # provider call. Never rely on a previously closed request Session
            # silently reopening a connection.
            with Session(engine, expire_on_commit=False) as save_session:
                live_course = save_session.exec(select(StudyCourse).where(
                    StudyCourse.id == course_id, StudyCourse.owner_user_id == user.id,
                ).with_for_update()).first()
                live_user = save_session.get(User, user.id)
                if live_course is None or not live_user or not live_user.is_active:
                    return JSONResponse({"ok": False, "error": "Ders artık mevcut değil veya erişim değişti."}, status_code=409)

                live_versions = _study_source_versions(save_session, user.id, course_id, lock=True)
                if _source_versions_conflict(source_versions, live_versions):
                    return JSONResponse({"ok": False, "error": "Ders kaynakları değişti. Lütfen yeniden sorun."}, status_code=409)
                if live_versions != source_versions:
                    # Worker bu yanıt hazırlanırken aynı dosyaları yeniden
                    # indeksledi (arka plan profili yükseltmesi). Kanıt sayfa
                    # aralıklarına bağlıdır ve geçerli kalır; quiz çıpaları
                    # canlı sürümlere bağlanır ki sonraki turda bayat görünmesin.
                    source_versions = live_versions
                save_session.add(StudyChatMessage(
                    course_id=course_id,
                    owner_user_id=user.id,
                    role="USER",
                    content=clean_message,
                    source_ids_json=source_json,
                    source_evidence_json=evidence_json,
                    mode="RAG_V2_HYBRID",
                ))
                assistant_message = StudyChatMessage(
                    course_id=course_id,
                    owner_user_id=user.id,
                    role="ASSISTANT",
                    content=answer,
                    source_ids_json=source_json,
                    source_evidence_json=pack_evidence(
                        evidence_json, getattr(rag_result,'generated_quiz',None), answer, source_versions),
                    mode=("RAG_V2_HYBRID_EDITED_PDF" if rag_result.study_task.get('pdf_revision_applied') else "RAG_V2_HYBRID_LONG_PDF" if automatic_pdf(answer, rag_result) else "RAG_V2_HYBRID_PDF") if export_pdf else "RAG_V2_HYBRID",
                )
                save_session.add(assistant_message)
                live_course.updated_at = _utcnow_naive()
                save_session.add(live_course)
                save_session.flush()
                from app.academic_learning import remember
                remember(save_session,owner=user.id,course=course_id,assistant_id=assistant_message.id,
                    plan=understanding.plan,quiz=rag_result.generated_quiz,history=history,versions=source_versions)
                if run_id:
                    from app.academic_study_runs import complete_in_transaction
                    complete_in_transaction(save_session,run_id=run_id,owner=user.id,course=course_id,
                        message_id=assistant_message.id)
                save_session.commit()
                rag_result.study_task['remote_pdf_committed']=True
                if export_pdf:
                    from app.academic_pdf import pdf_artifact
                    artifact = pdf_artifact(course_id, assistant_message.id, course_title, content=answer, automatic=automatic_pdf(answer, rag_result), updated=bool(rag_result.study_task.get('pdf_revision_applied')))

            # === TEMP_STUDY_TRACE_ASK_COMPLETE_BEGIN ===
            trace_event(
                "ask.complete",
                course_id=course_id,
                elapsed_ms=round((_study_trace_time.perf_counter() - _ask_trace_started) * 1000, 1),
            )
            # === TEMP_STUDY_TRACE_ASK_COMPLETE_END ===

            # Recent chat rows provide continuity; no extra semantic-memory embedding call.
    except StudyRAGError as exc:
        # === TEMP_STUDY_TRACE_ASK_RAG_ERROR_BEGIN ===
        trace_event(
            "ask.error",
            course_id=course_id,
            layer="rag",
            error_type=type(exc).__name__,
            elapsed_ms=round((_study_trace_time.perf_counter() - _ask_trace_started) * 1000, 1),
        )
        # === TEMP_STUDY_TRACE_ASK_RAG_ERROR_END ===
        return JSONResponse({"ok": False, "error": "Akademik AI yanıtı oluşturulamadı. Lütfen daha sonra tekrar deneyin."}, status_code=502)
    except StudyAIError as exc:
        # === TEMP_STUDY_TRACE_ASK_AI_ERROR_BEGIN ===
        trace_event(
            "ask.error",
            course_id=course_id,
            layer="generation",
            error_type=type(exc).__name__,
            elapsed_ms=round((_study_trace_time.perf_counter() - _ask_trace_started) * 1000, 1),
        )
        # === TEMP_STUDY_TRACE_ASK_AI_ERROR_END ===
        return JSONResponse({"ok": False, "error": "Akademik AI yanıtı oluşturulamadı. Lütfen daha sonra tekrar deneyin."}, status_code=502)
    finally:
        from app.academic_remote_pdf import discard
        if 'rag_result' in locals():
            discard(rag_result.study_task)
    public_answer = 'İstediğin PDF hazır.' if rag_result.study_task.get('pdf_tool_validated') else answer
    return JSONResponse({"ok": True, "answer": public_answer, **({'artifact': artifact} if export_pdf else {})})


@app.post('/notes/courses/{course_id}/ai/runs')
def study_run_create(request:Request,course_id:int,background_tasks:BackgroundTasks,
                     message:str=Form(...),request_key:str=Form(...)):
    from app.academic_study_runs import enqueue,payload,wake
    user=get_current_user(request)
    if not user:return JSONResponse({'ok':False,'error':'Oturumunuz sona ermiş.'},status_code=401)
    question=message.strip()
    if not 1<=len(question)<=8000 or not re.fullmatch(r'[A-Za-z0-9_-]{16,80}',request_key):
        return JSONResponse({'ok':False,'error':'Geçerli bir çalışma isteği gönder.'},status_code=400)
    try:
        with Session(engine,expire_on_commit=False) as session:
            course=session.exec(select(StudyCourse).where(StudyCourse.id==course_id,
                StudyCourse.owner_user_id==user.id).with_for_update()).first()
            if course is None:return JSONResponse({'ok':False,'error':'Ders bulunamadı.'},status_code=404)
            if not course_v2_ready(session,allow_partial=True, material_model=StudyMaterial,owner_user_id=user.id,course_id=course_id):
                return JSONResponse({'ok':False,'error':'Ders notları henüz hazır değil.'},status_code=409)
            row=enqueue(session,owner=user.id,course=course_id,question=question,key=request_key)
            session.commit();result=payload(session,row)
        background_tasks.add_task(wake,engine)
        return JSONResponse({'ok':True,'run':result},status_code=202)
    except ValueError as exc:
        return JSONResponse({'ok':False,'error':str(exc)},status_code=409)


@app.get('/notes/courses/{course_id}/ai/runs/active')
def study_run_active(request:Request,course_id:int,background_tasks:BackgroundTasks):
    from app.academic_study_runs import payload,wake
    user=get_current_user(request)
    if not user:return JSONResponse({'ok':False},status_code=401)
    with Session(engine) as session:
        if not _owned_study_course(session,user,course_id):return JSONResponse({'ok':False},status_code=404)
        # Sadece sürmekte olan çalışma döner: sonuçlanan (FAILED/INTERRUPTED/
        # CANCELLED) çalışma artık zaman çizelgesinde kronolojik yerinde durur
        # ve sohbete her girişte listenin sonuna sabitlenmez.
        row=session.exec(select(StudyRun).where(StudyRun.owner_user_id==user.id,StudyRun.course_id==course_id,
            StudyRun.status.in_(['QUEUED','RUNNING']))
            .order_by(StudyRun.id.desc()).limit(1)).first()
        result=payload(session,row) if row else None
    if row and row.status=='QUEUED':background_tasks.add_task(wake,engine)
    # Çalışma beklenirken ekran açıktır; boş bekleyen sağlayıcı yolu
    # sonraki soru için ısıtılmış olur (olay-tetikli, 20 dk'da bir).
    from app.academic_provider_warmup import warm_from_user_event
    background_tasks.add_task(warm_from_user_event)
    return JSONResponse({'ok':True,'run':result},headers={'Cache-Control':'no-store'})


@app.get('/notes/courses/{course_id}/ai/runs/{run_id}')
def study_run_status(request:Request,course_id:int,run_id:int):
    from app.academic_study_runs import payload
    user=get_current_user(request)
    if not user:return JSONResponse({'ok':False},status_code=401)
    with Session(engine) as session:
        row=session.exec(select(StudyRun).where(StudyRun.id==run_id,
            StudyRun.owner_user_id==user.id,StudyRun.course_id==course_id)).first()
        if row is None or not _owned_study_course(session,user,course_id):
            return JSONResponse({'ok':False},status_code=404)
        result=payload(session,row)
    return JSONResponse({'ok':True,'run':result},headers={'Cache-Control':'no-store'})



@app.post('/notes/courses/{course_id}/ai/runs/{run_id}/cancel')
def study_run_cancel(request:Request,course_id:int,run_id:int):
    from app.academic_study_runs import cancel_run,payload
    user=get_current_user(request)
    if not user:return JSONResponse({'ok':False},status_code=401)
    with Session(engine) as session:
        if not _owned_study_course(session,user,course_id):
            return JSONResponse({'ok':False},status_code=404)
        row=cancel_run(session,run_id=run_id,owner=user.id,course=course_id)
        if row is None:return JSONResponse({'ok':False},status_code=404)
        if row.status not in ('CANCELLED',):
            return JSONResponse({'ok':False,'error':'Çalışma zaten tamamlandı veya artık iptal edilemiyor.','run':payload(session,row)},status_code=409)
        session.commit()
        result=payload(session,row)
    return JSONResponse({'ok':True,'run':result},headers={'Cache-Control':'no-store'})


@app.get('/notes/courses/{course_id}/ai/learning')
def study_learning_status(request:Request,course_id:int):
    from app.academic_learning import context
    user=get_current_user(request)
    if not user:return JSONResponse({'ok':False},status_code=401)
    with Session(engine) as session:
        if not _owned_study_course(session,user,course_id):return JSONResponse({'ok':False},status_code=404)
        result=context(session,user.id,course_id,_study_source_versions(session,user.id,course_id))
    return JSONResponse({'ok':True,'learning':result},headers={'Cache-Control':'no-store'})


@app.post("/notes/courses/{course_id}/ai/ask-stream")
def study_ai_ask_stream(request: Request, course_id: int, background_tasks: BackgroundTasks, message: str = Form(...)):
    """Default-off NDJSON stream for the fully prepared V2 course index."""
    user = get_current_user(request)
    if not user:
        return JSONResponse({"ok": False, "error": "Oturumunuz sona ermiş."}, status_code=401)
    if not study_v2_streaming_enabled():
        return JSONResponse({"ok": False, "error": "Akademik V2 akışı etkin değil."}, status_code=404)
    clean_message = (message or "").strip()
    if not clean_message or len(clean_message) > 8000:
        return JSONResponse({"ok": False, "error": "Geçerli bir mesaj yazın."}, status_code=400)

    with Session(engine, expire_on_commit=False) as s:
        course = _owned_study_course(s, user, course_id)
        if not course:
            return JSONResponse({"ok": False, "error": "Ders bulunamadı veya erişim yetkiniz yok."}, status_code=404)
        materials = list(s.exec(
            select(StudyMaterial)
            .where(StudyMaterial.course_id == course_id)
            .where(StudyMaterial.owner_user_id == user.id)
        ).all())
        if not materials:
            return JSONResponse({"ok": False, "error": "Bu derste henüz not bulunmuyor."}, status_code=400)
        if classify_course_scope(course.title, [item.original_filename for item in materials]) == "NON_DENTAL":
            return JSONResponse({"ok": False, "error": "Bu ders diş hekimliği çalışma alanı dışında."}, status_code=400)
        if not course_v2_ready(
            s,allow_partial=True,  material_model=StudyMaterial,
            owner_user_id=user.id, course_id=course_id, upgrade_profile=True,
            background_tasks=background_tasks,
        ):
            return JSONResponse({
                "ok": False,
                "error": "Ders notlarının yeni akademik indeksi henüz hazır değil.",
                "code": "ACADEMIC_V2_INDEX_NOT_READY",
            }, status_code=409)
        history_rows = list(s.exec(
            select(StudyChatMessage)
            .where(StudyChatMessage.course_id == course_id)
            .where(StudyChatMessage.owner_user_id == user.id)
            .order_by(StudyChatMessage.id.desc()).limit(8)
        ).all())
        history = [{"role": row.role, "content": row.content, "id": row.id, "mode": row.mode} for row in reversed(history_rows)]
        materials = [item for item in materials if item.index_status == 'READY' and item.active_index_version and not item.deleted_at]
        source_versions = _study_source_versions(s, user.id, course_id)
        from app.academic_quiz import restore_quizzes, pack_evidence
        restore_quizzes(history, list(reversed(history_rows)), source_versions)
        learner=_study_learning_context(s,user.id,course_id,source_versions,history)
        course_title = course.title
        from app.academic_chunk_links import planner_source_outline
        from app.academic_quick_actions import is_quick_action
        source_outline = {} if is_quick_action(clean_message) else planner_source_outline(s, owner_user_id=user.id,
            course_id=course_id, query=clean_message, history=history)
        if not is_quick_action(clean_message):
            from app.academic_pdf_revision import planner_pdf_outline
            source_outline = planner_pdf_outline(s, StudyChatMessage, user.id, course_id, source_outline)
            source_outline['pdf_files'] = [item.original_filename for item in materials
                if item.mime_type == 'application/pdf' and not getattr(item, 'deleted_at', None)][:64]
        s.close()
        from app.academic_request_understanding import understand_study_request, retrieve_understood_course_context
        source_outline['learning']=learner
        understanding = understand_study_request(clean_message, history, source_outline=source_outline)
        from app.academic_dense_retrieval import prepare_query_embedding
        query_embedding = prepare_query_embedding(understanding,
            session_factory=lambda: Session(engine, expire_on_commit=False),
            owner_user_id=user.id, course_id=course_id)
        try:
            with Session(engine, expire_on_commit=False) as retrieval_session:
                retrieval = retrieve_understood_course_context(
                    retrieval_session, understanding=understanding, message_model=StudyChatMessage,
                    material_model=StudyMaterial, pdf_title=course_title,
                    pdf_session_factory=lambda: Session(engine,expire_on_commit=False),
                    pdf_snapshot=(source_outline.get('editable_pdf') or {}).get('revision'),
                    query_embedding=query_embedding,
                    owner_user_id=user.id, course_id=course_id,
                    query=clean_message, recent_history=history,
                )
                retrieval.study_task['learning']={key:value for key,value in learner.items() if key!='active_quiz'}
        except Exception as exc:
            logger.exception("Academic V2 streaming retrieval failed")
            return JSONResponse({"ok": False, "error": "Akademik bağlam hazırlanamadı."}, status_code=502)
        course_title = course.title
        source_json = json.dumps(retrieval.source_material_ids, ensure_ascii=False)
        evidence_json = json.dumps([
            {
                "material_id": item.material_id,
                "display_name": item.display_name,
                "page_start": item.page_start,
                "page_end": item.page_end,
                "section_title": item.section_title,
                "content_kind": item.content_kind,
            }
            for item in retrieval.evidence
        ], ensure_ascii=False)

    # Retrieval has finished, so release its request Session before any
    # potentially slow R2/PDF visual materialization. materialize_visual_sources
    # owns short read/write Sessions itself; normal text questions skip this.
    if retrieval.visual_sources and retrieval.evidence_sufficient:
        try:
            materialize_visual_sources(
                lambda: Session(engine, expire_on_commit=False), retrieval,
            )
        except Exception:
            logger.exception("Academic V2 visual materialization failed")
            return JSONResponse(
                {"ok": False, "error": "Görsel kaynak hazırlanamadı."},
                status_code=502,
            )

    owner_user_id = user.id
    if retrieval.source_batches:
        retrieval.batch_materializer = lambda child: materialize_visual_sources(
            lambda: Session(engine, expire_on_commit=False), child)

    def generate_stream():
        pieces: list[str] = []
        try:
            prepared = retrieval
            from app.academic_pdf import pdf_requested, pdf_artifact
            pdf_announced = pdf_requested(understanding, prepared)
            answer_chars = 0
            if pdf_announced:
                yield json.dumps({'type': 'format', 'format': 'pdf'}) + '\n'
            if prepared.visual_sources and prepared.evidence_sufficient and not prepared.attachments:
                materialize_visual_sources(
                    lambda: Session(engine, expire_on_commit=False), prepared,
                )
            recovered_source_json = json.dumps(prepared.source_material_ids, ensure_ascii=False)
            recovered_evidence_json = json.dumps([
                {"material_id": item.material_id, "display_name": item.display_name,
                 "page_start": item.page_start, "page_end": item.page_end,
                 "section_title": item.section_title, "content_kind": item.content_kind}
                for item in prepared.evidence
            ], ensure_ascii=False)
            for piece in stream_study_ai_v2(
                course_title, clean_message, history, prepared,
            ):
                pieces.append(piece)
                answer_chars += len(piece)
                from app.academic_long_answer import AUTO_PDF_CHARS
                if not pdf_announced and prepared.evidence_sufficient and (
                        answer_chars >= AUTO_PDF_CHARS or prepared.study_task.get('auto_pdf')):
                    pdf_announced = True
                    yield json.dumps({'type': 'format', 'format': 'pdf'}) + '\n'
                if not prepared.study_task.get('pdf_tool_validated'):
                    yield json.dumps({"type": "delta", "text": piece}, ensure_ascii=False) + "\n"
            answer = "".join(pieces).strip()
            if not answer:
                raise StudyAIError("Akademik AI boş yanıt döndürdü.")
            from app.academic_long_answer import automatic_pdf
            export_pdf = _prepare_study_pdf(course_title, answer, understanding, prepared)
            answer=prepared.study_task.get('remote_pdf_manifest',answer)
            with Session(engine, expire_on_commit=False) as save_session:
                live_course = save_session.exec(
                    select(StudyCourse)
                    .where(StudyCourse.id == course_id)
                    .where(StudyCourse.owner_user_id == owner_user_id).with_for_update()
                ).first()
                live_user = save_session.get(User, owner_user_id)
                if not live_course or not live_user or not live_user.is_active:
                    raise StudyAIError("Ders akış sırasında silindi veya erişim değişti.")
                if _study_source_versions(save_session, owner_user_id, course_id, lock=True) != source_versions:
                    raise StudyAIError("Ders kaynakları akış sırasında değişti. Lütfen yeniden sorun.")
                save_session.add(StudyChatMessage(
                    course_id=course_id, owner_user_id=owner_user_id,
                    role="USER", content=clean_message,
                    source_ids_json=recovered_source_json, mode="RAG_V2_HYBRID_STREAM",
                    source_evidence_json=recovered_evidence_json,
                ))
                assistant_message = StudyChatMessage(
                    course_id=course_id, owner_user_id=owner_user_id,
                    role="ASSISTANT", content=answer,
                    source_ids_json=recovered_source_json,
                    mode=("RAG_V2_HYBRID_STREAM_EDITED_PDF" if prepared.study_task.get('pdf_revision_applied') else "RAG_V2_HYBRID_STREAM_LONG_PDF" if automatic_pdf(answer, prepared) else "RAG_V2_HYBRID_STREAM_PDF") if export_pdf else "RAG_V2_HYBRID_STREAM",
                    source_evidence_json=pack_evidence(
                        recovered_evidence_json, getattr(prepared,'generated_quiz',None), answer, source_versions),
                )
                save_session.add(assistant_message)
                live_course.updated_at = _utcnow_naive()
                save_session.add(live_course)
                save_session.flush()
                from app.academic_learning import remember
                remember(save_session,owner=user.id,course=course_id,assistant_id=assistant_message.id,
                    plan=understanding.plan,quiz=prepared.generated_quiz,history=history,versions=source_versions)
                save_session.commit()
                prepared.study_task['remote_pdf_committed']=True
                artifact = pdf_artifact(course_id, assistant_message.id, course_title, content=answer, automatic=automatic_pdf(answer, prepared), updated=bool(prepared.study_task.get('pdf_revision_applied'))) if export_pdf else None
            yield json.dumps({'type': 'done', **({'artifact': artifact} if artifact else {})}, ensure_ascii=False) + '\n'
        except GeneratorExit:
            # Client disconnected: incomplete answers are never persisted.
            return
        except Exception as exc:
            logger.warning("Academic V2 streaming generation failed (%s)", type(exc).__name__)
            safe_error = (str(exc) if isinstance(exc, StudyAIError) else
                          "Yanıt tamamlanamadı. Lütfen kısa süre sonra tekrar deneyin.")
            yield json.dumps({"type": "error", "error": safe_error}, ensure_ascii=False) + "\n"
        finally:
            from app.academic_remote_pdf import discard
            discard(retrieval.study_task)

    return StreamingResponse(
        generate_stream(),
        media_type="application/x-ndjson",
        headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"},
    )


# === TEMP_STUDY_TRACE_ENDPOINT_BEGIN ===
@app.get("/notes/diagnostics/trace")
def study_trace_diagnostics(request: Request, limit: int = 150):
    user = get_current_user(request)
    if not user:
        return JSONResponse({"ok": False, "error": "Oturumunuz sona ermiş."}, status_code=401)
    return JSONResponse(
        {"ok": True, "events": get_trace_events(user.id, limit=limit)},
        headers={"Cache-Control": "no-store"},
    )
# === TEMP_STUDY_TRACE_ENDPOINT_END ===


@app.post("/notes/courses/{course_id}/ai/clear")
def clear_study_ai_chat(request: Request, course_id: int):
    user = get_current_user(request)
    if not user:
        return RedirectResponse("/login", status_code=303)
    with Session(engine, expire_on_commit=False) as s:
        course = s.exec(select(StudyCourse).where(StudyCourse.id==course_id,
            StudyCourse.owner_user_id==user.id).with_for_update()).first()
        if not course:
            return HTMLResponse("Ders bulunamadı veya erişim yetkiniz yok.", status_code=404)
        messages = s.exec(
            select(StudyChatMessage)
            .where(StudyChatMessage.course_id == course_id)
            .where(StudyChatMessage.owner_user_id == user.id)
        ).all()
        for item in messages:
            from app.academic_remote_pdf import queue_erasure
            queue_erasure(s,item)
            s.delete(item)
        from app.academic_learning import erase as erase_learning
        from app.academic_study_runs import erase as erase_runs
        erase_learning(s,user.id,course_id,keep_reviews=True);erase_runs(s,user.id,course_id)
        delete_course_rag_memory(s, owner_user_id=user.id, course_id=course_id)
        s.commit()
    return RedirectResponse(f"/notes/courses/{course_id}/ai", status_code=303)


@app.get("/features", response_class=HTMLResponse)
def features_page(request: Request):
    user = get_current_user(request)
    if not user:
        return RedirectResponse("/login", status_code=303)
    return templates.TemplateResponse(
        request=request,
        name="features.html",
        context={},
    )


@app.get("/program", response_class=HTMLResponse)
def program_page(
    request: Request,
    view: str = "week",
    day: str = "",
):
    user = get_current_user(request)
    if not user:
        return RedirectResponse("/login", status_code=303)

    today_local = datetime.now(APP_TIMEZONE).date()
    try:
        focus_date = date.fromisoformat(day) if day else today_local
    except ValueError:
        focus_date = today_local

    view, range_start, range_end, previous, following = _program_range(view, focus_date)

    occurrence_range_start = range_start
    occurrence_range_end = range_end
    if view == "month":
        month_start = focus_date.replace(day=1)
        grid_start_date = month_start - timedelta(days=month_start.weekday())
        occurrence_range_start = _date_to_local_start(grid_start_date)
        occurrence_range_end = _date_to_local_end(grid_start_date + timedelta(days=41))

    with Session(engine, expire_on_commit=False) as s:
        occurrences = _user_schedule_occurrences(
            s, user.id, occurrence_range_start, occurrence_range_end
        )

    all_occurrences = occurrences
    if view == "week":
        occurrences = [
            item for item in occurrences
            if item["start_local"].date() == focus_date
        ]

    month_days = []
    if view == "month":
        by_date = {}
        for item in all_occurrences:
            by_date.setdefault(item["start_local"].date(), []).append(item)
        month_start = focus_date.replace(day=1)
        grid_start = month_start - timedelta(days=month_start.weekday())
        for offset in range(42):
            grid_date = grid_start + timedelta(days=offset)
            day_events = by_date.get(grid_date, [])
            month_days.append({
                "date": grid_date,
                "in_month": grid_date.month == month_start.month,
                "events": day_events[:3],
                "has_more": len(day_events) > 3,
            })
        occurrences = by_date.get(focus_date, [])

    return templates.TemplateResponse(
        request=request,
        name="program.html",
        context={
            "program_fragment": request.headers.get("x-program-fragment") == "1",
            "view": view,
            "focus_date": focus_date,
            "today_date": today_local,
            "previous_day": previous.isoformat(),
            "next_day": following.isoformat(),
            "groups": _group_program_occurrences(occurrences),
            "week_days": _program_week_days(focus_date),
            "month_days": month_days,
            "month_title": f"{PROGRAM_MONTH_NAMES[focus_date.month - 1]} {focus_date.year}",
            "selected_date_title": _program_date_label(focus_date, include_year=True),
            "event_type_labels": PROGRAM_EVENT_TYPES,
            "saved": request.query_params.get("saved") == "1",
            "deleted": request.query_params.get("deleted") == "1",
            "completed": request.query_params.get("completed") == "1",
        },
    )


@app.get("/program/new", response_class=HTMLResponse)
def program_new_page(
    request: Request,
    type: str = "",
    patient_id: str = "",
    day: str = "",
):
    user = get_current_user(request)
    if not user:
        return RedirectResponse("/login", status_code=303)

    local_now = datetime.now(APP_TIMEZONE).replace(second=0, microsecond=0)
    rounded_minute = 0 if local_now.minute < 30 else 30
    suggested = local_now.replace(minute=rounded_minute)
    if suggested < local_now:
        suggested += timedelta(minutes=30)
    if day:
        try:
            selected_date = date.fromisoformat(day)
            suggested = datetime.combine(selected_date, suggested.time())
        except ValueError:
            pass

    with Session(engine, expire_on_commit=False) as s:
        patient_query = (
            select(Patient)
            .where(Patient.owner_user_id == user.id)
            .order_by(Patient.first_name, Patient.last_name)
        )
        patients = s.exec(patient_query).all()

    initial_type = type.upper() if type.upper() in PROGRAM_EVENT_TYPES else "APPOINTMENT"
    return templates.TemplateResponse(
        request=request,
        name="program_form.html",
        context={
            "mode": "new",
            "event": None,
            "patients": patients,
            "event_types": PROGRAM_EVENT_TYPES,
            "initial_type": initial_type,
            "initial_patient_id": patient_id,
            "initial_start": suggested.strftime("%Y-%m-%dT%H:%M"),
            "initial_end": (suggested + timedelta(minutes=30)).strftime("%Y-%m-%dT%H:%M"),
            "initial_title": "",
            "initial_location": "",
            "initial_notes": "",
            "initial_reminder": "30",
            "initial_notification": True,
            "initial_recurrence": "NONE",
            "initial_recurrence_until": "",
            "error": None,
        },
    )


@app.post("/program/new")
@offload
def program_create(
    request: Request,
    event_type: str = Form(...),
    title: str = Form(...),
    start_at: str = Form(...),
    end_at: str = Form(""),
    patient_id: str = Form(""),
    location: str = Form(""),
    notes: str = Form(""),
    reminder_minutes: str = Form("30"),
    notification_enabled: Optional[str] = Form(None),
    recurrence_rule: str = Form("NONE"),
    recurrence_until: str = Form(""),
):
    user = get_current_user(request)
    if not user:
        return RedirectResponse("/login", status_code=303)

    with Session(engine, expire_on_commit=False) as s:
        payload, error = _validate_schedule_input(
            s, user, event_type, title, start_at, end_at, patient_id,
            location, notes, reminder_minutes, notification_enabled,
            recurrence_rule, recurrence_until,
        )
        if error:
            patient_query = (
                select(Patient)
                .where(Patient.owner_user_id == user.id)
                .order_by(Patient.first_name, Patient.last_name)
            )
            patients = s.exec(patient_query).all()
            return templates.TemplateResponse(
                request=request,
                name="program_form.html",
                context={
                    "mode": "new",
                    "event": None,
                    "patients": patients,
                    "event_types": PROGRAM_EVENT_TYPES,
                    "initial_type": event_type,
                    "initial_patient_id": patient_id,
                    "initial_start": start_at,
                    "initial_end": end_at,
                    "initial_title": title,
                    "initial_location": location,
                    "initial_notes": notes,
                    "initial_reminder": reminder_minutes,
                    "initial_notification": (reminder_minutes or "").strip().upper() != "NONE",
                    "initial_recurrence": recurrence_rule,
                    "initial_recurrence_until": recurrence_until,
                    "error": error,
                },
                status_code=400,
            )

        event = ScheduleEvent(owner_user_id=user.id, **payload)
        s.add(event)
        s.flush()
        _sync_program_reminder(s, event)
        realtime_events = _resolve_notifications(
            s, user_id=user.id, notice_type="PROGRAM_REMINDER",
            related_type="schedule_event", related_id=event.id,
        )
        realtime_events.append(_record_program_realtime_event(s, user.id, "PROGRAM_CREATED", event.id))
        s.commit()
    _wake_program_reminder_worker()
    for realtime_event in realtime_events:
        on_loop(_publish_realtime_event, realtime_event)

    return RedirectResponse("/program?saved=1", status_code=303)


def _schedule_event_revision(event: ScheduleEvent) -> str:
    """Opaque optimistic-concurrency token for one owned Program event version."""
    updated_at = event.updated_at
    if updated_at.tzinfo is not None:
        updated_at = updated_at.astimezone(timezone.utc).replace(tzinfo=None)
    source = (
        f"dental-ai:program-event-revision:v1:{event.owner_user_id}:"
        f"{event.id}:{updated_at.isoformat(timespec='microseconds')}"
    )
    return hashlib.sha256(source.encode("utf-8")).hexdigest()


def _touch_schedule_event(event: ScheduleEvent) -> None:
    """Advance the event version monotonically even for same-clock-tick writes."""
    now = _utcnow_naive()
    current = event.updated_at
    if current.tzinfo is not None:
        current = current.astimezone(timezone.utc).replace(tzinfo=None)
    if now <= current:
        now = current + timedelta(microseconds=1)
    event.updated_at = now


def _lock_schedule_event_for_edit(session, owner_user_id: int, event_id: int, expected_revision: str):
    """Lock an owned, active event and compare its submitted optimistic revision."""
    event = session.exec(
        select(ScheduleEvent)
        .where(ScheduleEvent.id == event_id)
        .with_for_update()
    ).first()
    if not event or event.owner_user_id != owner_user_id or event.status == "DELETED":
        return None, 404
    if (
        not re.fullmatch(r"[0-9a-f]{64}", expected_revision or "")
        or not hmac.compare_digest(expected_revision, _schedule_event_revision(event))
    ):
        return event, 409
    return event, None


@app.get("/program/{event_id}/edit", response_class=HTMLResponse)
def program_edit_page(request: Request, event_id: int):
    user = get_current_user(request)
    if not user:
        return RedirectResponse("/login", status_code=303)

    with Session(engine, expire_on_commit=False) as s:
        event = s.get(ScheduleEvent, event_id)
        if not event or event.owner_user_id != user.id or event.status == "DELETED":
            return HTMLResponse("Program kaydı bulunamadı.", status_code=404)
        patient_query = (
            select(Patient)
            .where(Patient.owner_user_id == user.id)
            .order_by(Patient.first_name, Patient.last_name)
        )
        patients = s.exec(patient_query).all()
        start_local = _utc_to_local(event.start_at)
        end_local = _utc_to_local(event.end_at)

    return templates.TemplateResponse(
        request=request,
        name="program_form.html",
        context={
            "mode": "edit",
            "event": event,
            "patients": patients,
            "event_types": PROGRAM_EVENT_TYPES,
            "initial_type": event.event_type,
            "initial_patient_id": str(event.patient_id or ""),
            "initial_start": start_local.strftime("%Y-%m-%dT%H:%M") if start_local else "",
            "initial_end": end_local.strftime("%Y-%m-%dT%H:%M") if end_local else "",
            "initial_title": event.title,
            "initial_location": event.location or "",
            "initial_notes": event.notes or "",
            "initial_reminder": (
                str(event.reminder_minutes)
                if event.notification_enabled and event.reminder_minutes is not None
                else "NONE"
            ),
            "initial_notification": event.notification_enabled,
            "initial_recurrence": event.recurrence_rule,
            "initial_recurrence_until": event.recurrence_until or "",
            "expected_revision": _schedule_event_revision(event),
            "revision_conflict": False,
            "error": None,
        },
    )


@app.post("/program/{event_id}/edit")
@offload
def program_edit(
    request: Request,
    event_id: int,
    event_type: str = Form(...),
    title: str = Form(...),
    start_at: str = Form(...),
    end_at: str = Form(""),
    patient_id: str = Form(""),
    location: str = Form(""),
    notes: str = Form(""),
    reminder_minutes: str = Form("30"),
    notification_enabled: Optional[str] = Form(None),
    recurrence_rule: str = Form("NONE"),
    recurrence_until: str = Form(""),
    expected_revision: str = Form(""),
):
    user = get_current_user(request)
    if not user:
        return RedirectResponse("/login", status_code=303)

    with Session(engine, expire_on_commit=False) as s:
        event, revision_status = _lock_schedule_event_for_edit(
            s, user.id, event_id, expected_revision
        )
        if event is None:
            return HTMLResponse("Program kaydı bulunamadı.", status_code=404)

        def render_form(error: str, status_code: int, revision_conflict: bool = False):
            patient_query = (
                select(Patient)
                .where(Patient.owner_user_id == user.id)
                .order_by(Patient.first_name, Patient.last_name)
            )
            patients = s.exec(patient_query).all()
            return templates.TemplateResponse(
                request=request,
                name="program_form.html",
                context={
                    "mode": "edit",
                    "event": event,
                    "patients": patients,
                    "event_types": PROGRAM_EVENT_TYPES,
                    "initial_type": event_type,
                    "initial_patient_id": patient_id,
                    "initial_start": start_at,
                    "initial_end": end_at,
                    "initial_title": title,
                    "initial_location": location,
                    "initial_notes": notes,
                    "initial_reminder": reminder_minutes,
                    "initial_notification": (reminder_minutes or "").strip().upper() != "NONE",
                    "initial_recurrence": recurrence_rule,
                    "initial_recurrence_until": recurrence_until,
                    "expected_revision": expected_revision,
                    "revision_conflict": revision_conflict,
                    "error": error,
                },
                status_code=status_code,
            )

        if revision_status == 409:
            return render_form(
                "Bu program kaydı başka bir oturumda değiştirildi. Yerel taslağınız korundu; kaydetmeden önce güncel kaydı yeniden yükleyin.",
                409,
                True,
            )

        payload, error = _validate_schedule_input(
            s, user, event_type, title, start_at, end_at, patient_id,
            location, notes, reminder_minutes, notification_enabled,
            recurrence_rule, recurrence_until,
        )
        if error:
            return render_form(error, 400)

        for key, value in payload.items():
            setattr(event, key, value)
        _touch_schedule_event(event)
        s.add(event)
        s.flush()
        _sync_program_reminder(s, event)
        realtime_events = _resolve_notifications(
            s, user_id=user.id, notice_type="PROGRAM_REMINDER",
            related_type="schedule_event", related_id=event.id,
        )
        realtime_events.append(_record_program_realtime_event(s, user.id, "PROGRAM_UPDATED", event.id))
        s.commit()
    _wake_program_reminder_worker()
    for realtime_event in realtime_events:
        on_loop(_publish_realtime_event, realtime_event)

    return RedirectResponse("/program?saved=1", status_code=303)


@app.post("/program/{event_id}/copy")
@offload
def program_copy_to_days(
    request: Request,
    event_id: int,
    target_days: str = Form(...),
):
    user = get_current_user(request)
    if not user:
        return RedirectResponse("/login", status_code=303)

    raw_days = [value.strip() for value in target_days.split(",") if value.strip()]
    if not raw_days or len(raw_days) > 7:
        return HTMLResponse("Kopyalanacak günleri kontrol edin.", status_code=400)

    target_dates = []
    for raw in raw_days:
        try:
            parsed = date.fromisoformat(raw)
        except ValueError:
            return HTMLResponse("Kopyalanacak günleri kontrol edin.", status_code=400)
        if parsed not in target_dates:
            target_dates.append(parsed)

    with Session(engine, expire_on_commit=False) as s:
        # Serialize copies of the same source event on PostgreSQL. A second
        # device must see the first copy transaction's committed target rows
        # before deciding whether another copy is needed.
        source = s.exec(
            select(ScheduleEvent)
            .where(ScheduleEvent.id == event_id)
            .where(ScheduleEvent.owner_user_id == user.id)
            .with_for_update()
        ).first()
        if not source or source.status == "DELETED":
            return HTMLResponse("Program kaydı bulunamadı.", status_code=404)
        if source.recurrence_rule != "NONE":
            return HTMLResponse(
                "Haftalık kayıt zaten sonraki haftalara uygulanıyor; yalnız tek kayıtlar başka günlere kopyalanabilir.",
                status_code=400,
            )

        source_start = _utc_to_local(source.start_at)
        source_end = _utc_to_local(source.end_at)
        if not source_start:
            return HTMLResponse("Program saati okunamadı.", status_code=400)
        source_date = source_start.date()
        target_dates = [target_date for target_date in target_dates if target_date != source_date]
        if not target_dates:
            return HTMLResponse("Kaydın bulunduğu günden farklı en az bir gün seçin.", status_code=400)
        duration = source_end - source_start if source_end else None
        copied_patient_id = None
        if source.event_type in {"APPOINTMENT", "CLINIC"} and source.patient_id:
            owned_patient = _owned_program_patient(s, user, source.patient_id)
            copied_patient_id = owned_patient.id if owned_patient else None

        copied_event_ids = []
        for target_date in target_dates:
            local_start = datetime.combine(target_date, source_start.time())
            local_end = local_start + duration if duration else None
            start_utc = local_start.replace(tzinfo=APP_TIMEZONE).astimezone(timezone.utc).replace(tzinfo=None)
            end_utc = local_end.replace(tzinfo=APP_TIMEZONE).astimezone(timezone.utc).replace(tzinfo=None) if local_end else None

            # A copy retry is a durable mutation, not a new appointment. Use the
            # existing owner-scoped Program receipt columns (schema revision 15)
            # so a lost HTTP response cannot duplicate the same source/day copy.
            # The source row is locked above, serializing concurrent copies on
            # PostgreSQL; the unique owner/key index is the final race fence.
            copy_request_hash = hashlib.sha256(
                f"dental-ai:program-copy:v1:{user.id}:{source.id}:{target_date.isoformat()}".encode("utf-8")
            ).hexdigest()
            copy_payload = {
                "source_event_id": source.id,
                "target_date": target_date.isoformat(),
                "event_type": source.event_type,
                "title": source.title,
                "start_at": start_utc.isoformat(),
                "end_at": end_utc.isoformat() if end_utc else None,
                "patient_id": copied_patient_id,
                "location": source.location,
                "notes": source.notes,
                "reminder_minutes": source.reminder_minutes,
                "notification_enabled": source.notification_enabled,
                "timezone_name": source.timezone_name or "Europe/Istanbul",
            }
            copy_payload_hash = hashlib.sha256(
                json.dumps(
                    copy_payload, ensure_ascii=False, sort_keys=True, separators=(",", ":")
                ).encode("utf-8")
            ).hexdigest()
            copy_receipt = s.exec(
                select(ScheduleEvent)
                .where(ScheduleEvent.owner_user_id == user.id)
                .where(ScheduleEvent.client_request_hash == copy_request_hash)
                .with_for_update()
            ).first()
            if copy_receipt:
                if copy_receipt.client_payload_hash != copy_payload_hash:
                    return HTMLResponse(
                        "Bu gün için daha önce oluşturulan kopyanın içeriği değişti. Mevcut kaydı düzenleyin.",
                        status_code=409,
                    )
                continue

            # A matching title/time alone is not a duplicate: clinics often
            # have different patients or event types with the same label.
            # Match the copied event's complete scheduling identity so a
            # different appointment is never silently suppressed.
            duplicate = s.exec(
                select(ScheduleEvent)
                .where(ScheduleEvent.owner_user_id == user.id)
                .where(ScheduleEvent.status != "DELETED")
                .where(ScheduleEvent.event_type == source.event_type)
                .where(ScheduleEvent.title == source.title)
                .where(ScheduleEvent.start_at == start_utc)
                .where(ScheduleEvent.end_at == end_utc)
                .where(ScheduleEvent.patient_id == copied_patient_id)
                .where(ScheduleEvent.location == source.location)
                .where(ScheduleEvent.notes == source.notes)
                .where(ScheduleEvent.reminder_minutes == source.reminder_minutes)
                .where(ScheduleEvent.notification_enabled == source.notification_enabled)
            ).first()
            if duplicate:
                continue
            copied_event = ScheduleEvent(
                owner_user_id=user.id,
                event_type=source.event_type,
                title=source.title,
                start_at=start_utc,
                end_at=end_utc,
                patient_id=copied_patient_id,
                location=source.location,
                notes=source.notes,
                reminder_minutes=source.reminder_minutes,
                notification_enabled=source.notification_enabled,
                recurrence_rule="NONE",
                recurrence_until=None,
                timezone_name=source.timezone_name or "Europe/Istanbul",
                client_request_hash=copy_request_hash,
                client_payload_hash=copy_payload_hash,
            )
            s.add(copied_event)
            s.flush()
            _sync_program_reminder(s, copied_event)
            copied_event_ids.append(copied_event.id)
        program_realtime_event = (
            _record_program_realtime_event(s, user.id, "PROGRAM_CREATED", copied_event_ids[0])
            if copied_event_ids else None
        )
        s.commit()
    _wake_program_reminder_worker()
    if program_realtime_event:
        on_loop(_publish_realtime_event, program_realtime_event)

    return RedirectResponse("/program?view=week&day=" + target_dates[0].isoformat(), status_code=303)


@app.post("/program/{event_id}/complete")
@offload
def program_complete(request: Request, event_id: int):
    user = get_current_user(request)
    if not user:
        return RedirectResponse("/login", status_code=303)

    with Session(engine, expire_on_commit=False) as s:
        event = s.exec(
            select(ScheduleEvent)
            .where(ScheduleEvent.id == event_id)
            .with_for_update()
        ).first()
        if not event or event.owner_user_id != user.id or event.status == "DELETED":
            return HTMLResponse("Program kaydı bulunamadı.", status_code=404)
        if event.recurrence_rule != "NONE":
            return HTMLResponse(
                "Tekrarlanan programın tamamını tamamlandı olarak işaretlemek yerine düzenleyebilirsiniz.",
                status_code=400,
            )
        # A repeated completion must not advance the revision or emit duplicate
        # reminders/realtime events after a client retries an uncertain response.
        if event.status == "COMPLETED":
            return RedirectResponse("/program?completed=1", status_code=303)
        event.status = "COMPLETED"
        _touch_schedule_event(event)
        s.add(event)
        _cancel_pending_program_reminders(s, event.id)
        realtime_events = _resolve_notifications(
            s, user_id=user.id, notice_type="PROGRAM_REMINDER",
            related_type="schedule_event", related_id=event.id,
        )
        realtime_events.append(_record_program_realtime_event(s, user.id, "PROGRAM_COMPLETED", event.id))
        s.commit()
    for realtime_event in realtime_events:
        on_loop(_publish_realtime_event, realtime_event)

    return RedirectResponse("/program?completed=1", status_code=303)


@app.post("/program/{event_id}/delete")
@offload
def program_delete(request: Request, event_id: int):
    user = get_current_user(request)
    if not user:
        return RedirectResponse("/login", status_code=303)

    with Session(engine, expire_on_commit=False) as s:
        event = s.exec(
            select(ScheduleEvent)
            .where(ScheduleEvent.id == event_id)
            .with_for_update()
        ).first()
        if not event or event.owner_user_id != user.id or event.status == "DELETED":
            return HTMLResponse("Program kaydı bulunamadı.", status_code=404)
        event.status = "DELETED"
        _touch_schedule_event(event)
        s.add(event)
        _cancel_pending_program_reminders(s, event.id)
        realtime_events = _resolve_notifications(
            s, user_id=user.id, notice_type="PROGRAM_REMINDER",
            related_type="schedule_event", related_id=event.id,
        )
        realtime_events.append(_record_program_realtime_event(s, user.id, "PROGRAM_DELETED", event.id))
        s.commit()
    for realtime_event in realtime_events:
        on_loop(_publish_realtime_event, realtime_event)

    return RedirectResponse("/program?deleted=1", status_code=303)


@app.get("/", response_class=HTMLResponse)
def home(request: Request):
    user = get_current_user(request)
    if not user:
        return RedirectResponse("/login", status_code=303)

    local_now = datetime.now(APP_TIMEZONE).replace(tzinfo=None)
    upcoming_end = _date_to_local_end(local_now.date())

    with Session(engine, expire_on_commit=False) as s:
        patient_query = select(Patient).order_by(Patient.id.desc())
        if user.role != "ADMIN":
            patient_query = patient_query.where(Patient.owner_user_id == user.id)
        # Dashboard renders only the three most recent patients. Keep the
        # initial query bounded instead of loading the user's full patient list.
        patients = s.exec(patient_query.limit(3)).all()

        # Dashboard only renders the three most recent guest analyses. Normal
        # Analysis/ClinicalRecord collections are not consumed by dashboard.html.
        guest_analyses = s.exec(
            select(GuestAnalysis)
            .where(GuestAnalysis.owner_user_id == user.id)
            .order_by(GuestAnalysis.id.desc())
            .limit(3)
        ).all()

        account_meta = s.exec(
            select(UserAccountMeta).where(UserAccountMeta.user_id == user.id)
        ).first()

        # Dashboard needs only one active occurrence. Keep this path separate
        # from the full Program page so opening the home screen does not load
        # the user's complete schedule history and patient map.
        dashboard_event = _dashboard_next_schedule_occurrence(
            s, user.id, _date_to_local_start(local_now.date()), upcoming_end
        )

    professional_title = (
        account_meta.professional_title
        if account_meta and account_meta.professional_title
        else "Diş Hekimi"
    )
    # Reuse the account metadata already loaded for the dashboard when the
    # shared template context builds the expert navigation.
    request.state._dai_account_meta = account_meta
    request.state._dai_account_meta_checked = True
    dashboard_event_label = "Bugün"

    return templates.TemplateResponse(
        request=request,
        name="dashboard.html",
        context={
            "patients": patients,
            "guest_analyses": guest_analyses,
            "professional_title": professional_title,
            "dashboard_greeting": _dashboard_greeting(local_now),
            "dashboard_event": dashboard_event,
            "dashboard_event_label": dashboard_event_label,
            "local_now": local_now,
        }
    )


# === Uzmandan Destek Al / V1 temel akış ===
EXPERT_SPECIALTIES = (
    "Endodonti", "Ortodonti", "Pedodonti", "Periodontoloji",
    "Protetik Diş Tedavisi", "Restoratif Diş Tedavisi",
    "Ağız, Diş ve Çene Cerrahisi", "Ağız, Diş ve Çene Radyolojisi",
)
EXPERT_AVAILABILITY = {"AVAILABLE", "BUSY", "SCHEDULED", "PASSIVE"}
EXPERT_START_OPTIONS = {
    "NOW": (0, "Şimdi"),
    "30M": (30, "30 dakika içinde"),
    "1H": (60, "1 saat içinde"),
    "3H": (180, "3 saat içinde"),
    "TODAY": (0, "Bugün içinde"),
}
CONSULTATION_URGENCIES = {
    "ASAP": "Acil / en kısa sürede",
    "1H": "1 saat içinde",
    "TODAY": "Bugün",
    "NORMAL": "Acil değil",
}
CONSULTATION_UPLOAD_MAX_BYTES = 25 * 1024 * 1024
EXPERT_CREDENTIAL_MAX_BYTES = 10 * 1024 * 1024
PAYMENT_FUNDED_STATUSES = {"AUTHORIZED", "PAID", "CAPTURED", "ON_HOLD"}


def _professional_display_name(title: Optional[str], name: Optional[str]) -> str:
    """Kullanıcı adının önüne Türkiye'deki diş hekimliği unvanını tek kez ekler."""
    clean_name = (name or "").strip()
    prefixes = {
        "Diş Hekimi": "Dt.",
        "Uzman Diş Hekimi": "Uzm. Dt.",
        "Asistan / Araştırma Görevlisi": "Arş. Gör. Dt.",
        "Dr. Öğr. Üyesi": "Dr. Öğr. Üyesi",
        "Doç. Dr.": "Doç. Dr.",
        "Prof. Dr.": "Prof. Dr.",
    }
    prefix = prefixes.get(title or "", "")
    return f"{prefix} {clean_name}".strip()


def _normalize_expert_phone(value: Optional[str]) -> Optional[str]:
    digits = re.sub(r"\D", "", value or "")
    if digits.startswith("90") and len(digits) == 12:
        digits = "0" + digits[2:]
    return digits if len(digits) == 11 and digits.startswith("05") else None


def _sms_provider_enabled() -> bool:
    return bool(os.getenv("SMS_PROVIDER_ENABLED", "0") == "1" and os.getenv("SMS_API_KEY"))


# Sağlayıcı bağlandığında yalnız kritik olaylar SMS üretir. Günlük mesaj, fotoğraf,
# yanıt ve değerlendirme bildirimleri push + uygulama içi bildirim olarak kalır.
SMS_CRITICAL_EVENTS = {
    "PHONE_VERIFICATION",
    "ACCOUNT_SECURITY",
    "PAID_CASE_PUSH_UNANSWERED_2M",
    "EXPERT_NOT_STARTED_15M_BEFORE_DEADLINE",
}
SMS_EXCLUDED_EVENTS = {"CHAT_MESSAGE", "PHOTO", "REPLY", "REVIEW", "SHORT_OFFER_WINDOW"}


def _save_profile_photo(user_id: int, encoded: str) -> str:
    if not encoded or "," not in encoded:
        raise ValueError("Profil fotoğrafı seçilmedi.")
    header, payload = encoded.split(",", 1)
    if header not in {"data:image/jpeg;base64", "data:image/png;base64", "data:image/webp;base64"}:
        raise ValueError("Profil fotoğrafı JPG, PNG veya WEBP olmalıdır.")
    try:
        raw = base64.b64decode(payload, validate=True)
    except (ValueError, binascii.Error) as exc:
        raise ValueError("Profil fotoğrafı okunamadı.") from exc
    if not raw or len(raw) > 8 * 1024 * 1024:
        raise ValueError("Profil fotoğrafı en fazla 8 MB olabilir.")
    destination = None
    try:
        with Image.open(io.BytesIO(raw)) as source:
            source.verify()
        with Image.open(io.BytesIO(raw)) as source:
            image = ImageOps.exif_transpose(source).convert("RGB")
            image = ImageOps.fit(image, (512, 512), method=Image.Resampling.LANCZOS)
            photo_dir = UPLOAD_DIR / "profile_photos"
            photo_dir.mkdir(parents=True, exist_ok=True)
            destination = photo_dir / ("user_" + str(user_id) + "_" + uuid.uuid4().hex[:16] + ".jpg")
            image.save(destination, "JPEG", quality=90, optimize=True)
            storage_persist_file(destination, content_type="image/jpeg")
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError) as exc:
        if destination is not None:
            _queue_uncommitted_account_asset_cleanup(str(destination))
        raise ValueError("Geçerli bir profil fotoğrafı yükleyin.") from exc
    except Exception:
        if destination is not None:
            _queue_uncommitted_account_asset_cleanup(str(destination))
        raise
    return str(destination)


def _iyzico_enabled() -> bool:
    """Kart verisi uygulamaya gelmez; sağlayıcı akışı yalnız anahtarlar tanımlıysa canlı sayılır."""
    return bool(
        os.getenv("IYZICO_PAYMENTS_ENABLED", "0") == "1"
        and os.getenv("IYZICO_API_KEY")
        and os.getenv("IYZICO_SECRET_KEY")
    )


def _payment_cancel_or_refund(payment: Optional[ConsultationPayment], now: datetime) -> None:
    if not payment:
        return
    payment.status = "REFUND_REQUIRED" if payment.status in PAYMENT_FUNDED_STATUSES else "CANCELLED"
    payment.updated_at = now


def _expert_minimum_price(title: Optional[str]) -> int:
    return {
        "Asistan / Araştırma Görevlisi": 100,
        "Diş Hekimi": 100,
        "Uzman Diş Hekimi": 200,
        "Dr. Öğr. Üyesi": 250,
        "Doç. Dr.": 300,
        "Prof. Dr.": 400,
    }.get(title or "", 100)


def _consultation_event(session: Session, case_id: int, event_type: str, actor_user_id: Optional[int] = None, metadata: Optional[dict] = None):
    session.add(ConsultationEvent(
        case_id=case_id,
        actor_user_id=actor_user_id,
        event_type=event_type,
        metadata_json=json.dumps(metadata, ensure_ascii=False) if metadata else None,
    ))


EXPERT_RULES_VERSION = "2026-09-v1"


def _expert_policy_state(session: Session, expert_user_id: int) -> ExpertPolicyState:
    state = session.exec(select(ExpertPolicyState).where(ExpertPolicyState.expert_user_id == expert_user_id)).first()
    if not state:
        state = ExpertPolicyState(expert_user_id=expert_user_id, rules_version=EXPERT_RULES_VERSION)
        session.add(state)
        session.flush()
    return state


def _expert_is_blocked(state: ExpertPolicyState, now: Optional[datetime] = None) -> bool:
    now = now or _utcnow_naive()
    return bool(state.new_case_blocked_until and state.new_case_blocked_until > now)


def _apply_expert_timeout(session: Session, case: ConsultationCase, now: Optional[datetime] = None, notification_events: Optional[list[RealtimeEvent]] = None) -> bool:
    """10 dk yanıtsız talebi bir kez işler; aynı yerel günde 3. kaçırmada 24 saat yeni vaka engeli verir."""
    now = now or _utcnow_naive()
    if case.status != "REQUESTED" or now <= case.expert_response_deadline:
        return False
    existing = session.exec(select(ConsultationEvent).where(
        ConsultationEvent.case_id == case.id,
        ConsultationEvent.event_type == "EXPERT_TIMEOUT",
    )).first()
    case.status = "EXPERT_TIMEOUT"
    session.add(case)
    if existing:
        return False
    expert_profile = session.exec(select(ExpertProfile).where(ExpertProfile.user_id == case.expert_user_id)).first()
    if expert_profile and expert_profile.availability == "AVAILABLE":
        expert_profile.availability = "BUSY"
        expert_profile.capacity_auto_busy = False  # timeout/policy BUSY is never capacity-managed
        expert_profile.updated_at = now
        session.add(expert_profile)
        session.flush()
        if notification_events is not None:
            notification_events.extend(_record_expert_profile_realtime_events(session, expert_profile))
    _consultation_event(session, case.id, "EXPERT_TIMEOUT", case.expert_user_id, {"deadline": case.expert_response_deadline.isoformat()})
    local_now = _utc_to_local(now) or now
    day_start_local = datetime.combine(local_now.date(), time.min)
    day_end_local = datetime.combine(local_now.date(), time.max)
    day_start_utc = day_start_local.replace(tzinfo=APP_TIMEZONE).astimezone(timezone.utc).replace(tzinfo=None)
    day_end_utc = day_end_local.replace(tzinfo=APP_TIMEZONE).astimezone(timezone.utc).replace(tzinfo=None)
    missed_today = int(session.exec(select(func.count(ConsultationCase.id)).where(
        ConsultationCase.expert_user_id == case.expert_user_id,
        ConsultationCase.status == "EXPERT_TIMEOUT",
        ConsultationCase.requested_at >= day_start_utc,
        ConsultationCase.requested_at <= day_end_utc,
    )).one() or 0)
    _consultation_event(session, case.id, "MISSED_REQUEST_COUNTED", case.expert_user_id, {"missed_today": missed_today})
    if missed_today == 3:
        state = _expert_policy_state(session, case.expert_user_id)
        blocked_until = now + timedelta(hours=24)
        if not state.new_case_blocked_until or state.new_case_blocked_until < blocked_until:
            state.new_case_blocked_until = blocked_until
            state.block_reason = "Aynı gün içinde 3 vaka talebinin 10 dakika boyunca yanıtsız bırakılması"
            state.updated_at = now
            session.add(state)
            _consultation_event(session, case.id, "NEW_CASE_BLOCKED_24H", case.expert_user_id, {"blocked_until": blocked_until.isoformat(), "missed_today": missed_today})
    payment = session.exec(select(ConsultationPayment).where(ConsultationPayment.case_id == case.id)).first()
    if payment:
        _payment_cancel_or_refund(payment, now)
        session.add(payment)
    resolved_events = _resolve_notifications(
        session, user_id=case.expert_user_id, notice_type="CONSULTATION_REQUEST",
        related_type="consultation_case", related_id=case.id,
    )
    if notification_events is not None:
        notification_events.extend(resolved_events)
    _, expert_timeout_notice, _ = _notify_user(
        session, user_id=case.expert_user_id, actor_user_id=None,
        notice_type="CONSULTATION_REQUEST_EXPIRED", title="Danışmanlık talebinin süresi doldu",
        message="Yanıt süresi dolduğu için danışmanlık talebi kapatıldı.",
        related_type="consultation_case", related_id=case.id,
        dedup_key=f"consultation:{case.id}:expert-timeout", target_url=f"/expert-support/cases/{case.id}",
    )
    if notification_events is not None and expert_timeout_notice:
        notification_events.append(expert_timeout_notice)
    _, requester_timeout_notice, _ = _notify_user(
        session, user_id=case.requester_user_id, actor_user_id=None,
        notice_type="CONSULTATION_REQUEST_EXPIRED", title="Danışmanlık talebinin süresi doldu",
        message="Uzman yanıt süresi içinde işlem yapmadığı için danışmanlık talebi kapatıldı.",
        related_type="consultation_case", related_id=case.id,
        dedup_key=f"consultation:{case.id}:expert-timeout", target_url=f"/expert-support/cases/{case.id}",
    )
    if notification_events is not None and requester_timeout_notice:
        notification_events.append(requester_timeout_notice)
    return True


def _expert_performance(session: Session, expert_user_id: int) -> dict:
    """Return fixed-size aggregate rows rather than hydrating case/review histories."""
    return _expert_performance_map(session, [expert_user_id])[expert_user_id]


def _expert_performance_map(session: Session, expert_user_ids) -> dict:
    """One pair of grouped queries serves all expert cards on a directory page."""
    from sqlalchemy import BigInteger, extract

    ids = list(set(expert_user_ids))
    if not ids:
        return {}
    first_response = func.coalesce(
        ConsultationCase.proposed_at, ConsultationCase.requester_accepted_at,
        ConsultationCase.expert_started_at,
    )
    if session.get_bind().dialect.name == "postgresql":
        elapsed_microseconds = extract("epoch", first_response - ConsultationCase.requested_at) * 1_000_000
    else:
        def sqlite_epoch_microseconds(value):
            # SQLite julianday subtraction loses microsecond precision, which can
            # change rounding at a 0.1-minute boundary. Subtract integer units.
            timestamp = cast(value, String)
            seconds = cast(func.strftime("%s", func.substr(timestamp, 1, 19)), BigInteger)
            fraction = cast(func.substr(
                cast(func.substr(timestamp, 21, 6), String) + "000000", 1, 6,
            ), BigInteger)
            return seconds * 1_000_000 + fraction

        elapsed_microseconds = (
            sqlite_epoch_microseconds(first_response)
            - sqlite_epoch_microseconds(ConsultationCase.requested_at)
        )
    valid_response = first_response >= ConsultationCase.requested_at
    missed_30_since = _utcnow_naive() - timedelta(days=30)
    case_rows = session.exec(select(
        ConsultationCase.expert_user_id,
        func.count(ConsultationCase.id).filter(ConsultationCase.status == "COMPLETED"),
        func.count(ConsultationCase.id).filter(
            ConsultationCase.status == "EXPERT_TIMEOUT", ConsultationCase.requested_at >= missed_30_since,
        ),
        func.count(ConsultationCase.id).filter(valid_response),
        func.sum(elapsed_microseconds).filter(valid_response),
    ).where(ConsultationCase.expert_user_id.in_(ids)).group_by(ConsultationCase.expert_user_id)).all()
    case_stats = {row[0]: row[1:] for row in case_rows}
    review_rows = session.exec(select(
        ExpertReview.expert_user_id,
        func.count(ExpertReview.id), func.sum(ExpertReview.rating),
    ).where(ExpertReview.expert_user_id.in_(ids)).group_by(ExpertReview.expert_user_id)).all()
    review_stats = {row[0]: row[1:] for row in review_rows}
    result = {}
    for ident in ids:
        completed_count, missed_30, response_count, response_microseconds = case_stats.get(ident, (0, 0, 0, None))
        review_count, rating_sum = review_stats.get(ident, (0, None))
        result[ident] = {
            "rating_avg": round(rating_sum / review_count, 1) if review_count else None,
            "review_count": review_count, "completed_count": completed_count,
            "avg_response_minutes": round(float(response_microseconds) / 1_000_000 / response_count / 60, 1) if response_count else None,
            "missed_30": missed_30,
        }
    return result


_consultation_deadline_wakeup = LoopWakeup()
CONSULTATION_DEADLINE_RECOVERY_SECONDS = 300
CONSULTATION_DEADLINE_BATCH_SIZE = 100
CONSULTATION_DEADLINE_RETENTION_DAYS = 30
_consultation_deadline_last_cleanup: Optional[datetime] = None
PG_DEADLINE_CHANNEL = "dentalai_deadline_jobs"
PG_REALTIME_CHANNEL = "dentalai_realtime_events"
DEADLINE_EXECUTION_MODE = os.getenv("DENTALAI_DEADLINE_EXECUTION", "embedded").strip().lower()


def _wake_consultation_deadline_worker() -> None:
    """Fast path only; durable queue rows remain the source of truth."""
    _consultation_deadline_wakeup.set()


def _enqueue_deadline_job(session: Session, case_id: int, job_type: str, run_at: datetime, cycle: str) -> None:
    """Enqueue inside the caller's domain transaction; unique dedup makes retries safe."""
    key = f"consultation-deadline:{case_id}:{job_type}:{cycle}"
    if session.exec(select(ConsultationDeadlineJob.id).where(ConsultationDeadlineJob.dedup_key == key)).first():
        return
    try:
        with session.begin_nested():
            session.add(ConsultationDeadlineJob(case_id=case_id, job_type=job_type, run_at=run_at, dedup_key=key))
            session.flush()
            if engine.dialect.name == "postgresql":
                # Transactional NOTIFY is delivered only after the outer domain transaction commits.
                session.exec(text("SELECT pg_notify(:channel, :payload)").bindparams(channel=PG_DEADLINE_CHANNEL, payload=str(case_id)))
    except IntegrityError:
        # Another process enqueued the same cycle first. The savepoint keeps the
        # caller's case/payment transaction intact.
        if session.exec(select(ConsultationDeadlineJob.id).where(ConsultationDeadlineJob.dedup_key == key)).first():
            return
        raise


def _enqueue_deadline_pair(session: Session, case_id: int, kind: str, deadline: datetime) -> None:
    cycle = deadline.isoformat()
    warning_at = max(_utcnow_naive(), deadline - timedelta(minutes=2))
    _enqueue_deadline_job(session, case_id, f"{kind}_WARNING", warning_at, cycle)
    _enqueue_deadline_job(session, case_id, f"{kind}_DUE", deadline, cycle)


CONSULTATION_REPORT_DAYS = 3
CONSULTATION_CHAT_RETENTION_DAYS = 7


def _locked_consultation_case(session: Session, case_id: int):
    stmt = select(ConsultationCase).where(ConsultationCase.id == case_id)
    if engine.dialect.name == "postgresql": stmt = stmt.with_for_update()
    return session.exec(stmt).first()


def _consultation_has_report(session: Session, case: ConsultationCase) -> bool:
    # Even a resolved report preserves the evidence until an administrator deletes it.
    return bool(case.dispute_opened_at or case.status == "DISPUTE"
                or session.exec(select(UserReport.id).where(UserReport.case_id == case.id).limit(1)).first()
                or session.exec(select(SupportTicket.id).where(SupportTicket.case_id == case.id).limit(1)).first())


def _consultation_retention_start(case: ConsultationCase):
    return case.chat_retention_started_at or case.completed_at


def _enqueue_chat_retention(session: Session, case: ConsultationCase) -> None:
    if case.status == "COMPLETED" and case.completed_at and not case.messages_deleted_at:
        if not case.chat_retention_started_at:
            case.chat_retention_started_at = case.completed_at
            session.add(case)
        _enqueue_deadline_job(session, case.id, "CHAT_PURGE", case.chat_retention_started_at + timedelta(days=CONSULTATION_CHAT_RETENTION_DAYS), case.chat_retention_started_at.isoformat())


def _purge_consultation_messages(session: Session, case: ConsultationCase, now: datetime, actor_id=None) -> list[RealtimeEvent]:
    if case.messages_deleted_at:
        return []
    messages = session.exec(select(ConsultationMessage).where(ConsultationMessage.case_id == case.id)).all()
    references = {ref for message in messages for ref in (message.media_path, message.original_media_path) if ref}
    for reference in references:
        session.add(ConsultationMediaDeletion(case_id=case.id, reference=reference))
    message_ids = [str(message.id) for message in messages]
    if message_ids:
        event_ids = select(RealtimeEvent.id).where(RealtimeEvent.entity_type == "consultation_message", RealtimeEvent.entity_id.in_(message_ids))
        session.exec(delete(WebPushMessageDelivery).where(WebPushMessageDelivery.realtime_event_id.in_(event_ids)))
        session.exec(delete(RealtimeEvent).where(RealtimeEvent.entity_type == "consultation_message", RealtimeEvent.entity_id.in_(message_ids)))
    session.exec(delete(ConsultationMessage).where(ConsultationMessage.case_id == case.id))
    session.exec(delete(ConsultationMessageReceipt).where(ConsultationMessageReceipt.case_id == case.id))
    # Patient originals belong to the patient record, not to the chat.
    session.exec(delete(ConsultationCaseMedia).where(ConsultationCaseMedia.case_id == case.id))
    case.messages_deleted_at = now
    session.add(case)
    _consultation_event(session, case.id, "CHAT_PERMANENTLY_DELETED", actor_id)
    if references:
        _enqueue_deadline_job(session, case.id, "CHAT_MEDIA_PURGE", now, now.isoformat())
    return [_record_realtime_event(session, uid, "CASE_MESSAGES_DELETED", "consultation_case", case.id, {"case_id": case.id})
            for uid in {case.requester_user_id, case.expert_user_id}]


def _backfill_legacy_deadline_jobs_if_needed(*, bind=None) -> None:
    """One-time bridge for active cases created before the durable queue existed."""
    database = bind if bind is not None else engine
    with Session(database) as s:
        # Multiple ASGI workers may start together. Serialize the one-time legacy
        # bridge on PostgreSQL so two processes cannot race the unique job keys.
        if database.dialect.name == "postgresql":
            s.exec(text("SELECT pg_advisory_xact_lock(824260926)"))
        specs = (
            ("REQUESTED", "EXPERT_RESPONSE", ConsultationCase.expert_response_deadline),
            ("PROPOSED", "PROPOSAL", ConsultationCase.requester_decision_deadline),
            ("WAITING_START", "START", ConsultationCase.consultation_start_deadline),
            ("EXPERT_COMPLETED", "COMPLETION", ConsultationCase.completion_confirmation_deadline),
        )
        for status, kind, column in specs:
            cases = s.exec(select(ConsultationCase).where(ConsultationCase.status == status, column != None)).all()
            for case in cases:
                deadline = getattr(case, column.key)
                if deadline:
                    if kind == "COMPLETION" and deadline <= _utcnow_naive() and not case.chat_retention_started_at:
                        case.chat_retention_started_at = _utcnow_naive()
                        s.add(case)
                    _enqueue_deadline_pair(s, case.id, kind, deadline)
        for case in s.exec(select(ConsultationCase).where(ConsultationCase.status == "COMPLETED", ConsultationCase.completed_at != None, ConsultationCase.messages_deleted_at == None)).all():
            if not case.chat_retention_started_at:
                # Previously completed conversations never received this policy.
                # Give their participants a fresh report/deletion window once.
                case.chat_retention_started_at = _utcnow_naive()
                s.add(case)
            _enqueue_chat_retention(s, case)
        # Correct legacy auto-busy profiles using the new active-only capacity definition.
        for profile in s.exec(select(ExpertProfile).where(ExpertProfile.capacity_auto_busy == True)).all():
            _sync_expert_capacity(s, profile.user_id)
        s.commit()


def _cleanup_consultation_deadline_jobs(now: datetime) -> None:
    """Keep queue storage bounded; only terminal jobs older than retention are removed."""
    cutoff = now - timedelta(days=CONSULTATION_DEADLINE_RETENTION_DAYS)
    with Session(engine) as s:
        s.exec(delete(ConsultationDeadlineJob).where(
            ConsultationDeadlineJob.status.in_({"DONE", "FAILED"}),
            ConsultationDeadlineJob.completed_at != None,
            ConsultationDeadlineJob.completed_at < cutoff,
        ))
        s.commit()


def _next_consultation_job_at() -> Optional[datetime]:
    with Session(engine) as s:
        return s.exec(select(ConsultationDeadlineJob.run_at).where(
            ConsultationDeadlineJob.status == "PENDING"
        ).order_by(ConsultationDeadlineJob.run_at.asc()).limit(1)).first()


def _resolve_deadline_warning(session: Session, case: ConsultationCase) -> list[RealtimeEvent]:
    return _resolve_notifications(
        session, user_id=case.expert_user_id if case.status in {"REQUESTED", "WAITING_START"} else case.requester_user_id,
        notice_type="CONSULTATION_DEADLINE_WARNING", related_type="consultation_case", related_id=case.id,
    )


def _deadline_job_is_current(case: ConsultationCase, job: ConsultationDeadlineJob) -> bool:
    jt = job.job_type
    if jt.startswith("EXPERT_RESPONSE_"):
        deadline, status = case.expert_response_deadline, "REQUESTED"
    elif jt.startswith("PROPOSAL_"):
        deadline, status = case.requester_decision_deadline, "PROPOSED"
    elif jt.startswith("START_"):
        deadline, status = case.consultation_start_deadline, "WAITING_START"
    elif jt.startswith("COMPLETION_"):
        deadline, status = case.completion_confirmation_deadline, "EXPERT_COMPLETED"
    else:
        return False
    return bool(case.status == status and deadline and deadline.isoformat() in job.dedup_key)


def _process_deadline_job(session: Session, job: ConsultationDeadlineJob, now: datetime) -> tuple[list[RealtimeEvent], list[RealtimeEvent]]:
    notices: list[RealtimeEvent] = []
    case_events: list[RealtimeEvent] = []
    case_stmt = select(ConsultationCase).where(ConsultationCase.id == job.case_id)
    if engine.dialect.name == "postgresql":
        case_stmt = case_stmt.with_for_update()
    case = session.exec(case_stmt).first()
    if job.job_type == "CHAT_MEDIA_PURGE":
        for item in session.exec(select(ConsultationMediaDeletion).where(ConsultationMediaDeletion.case_id == job.case_id)).all():
            storage_delete(item.reference)
            session.delete(item)
        return notices, case_events
    if job.job_type == "CHAT_PURGE":
        if (case and case.status == "COMPLETED" and case.completed_at and not case.messages_deleted_at
                and _consultation_retention_start(case).isoformat() in job.dedup_key
                and now >= _consultation_retention_start(case) + timedelta(days=CONSULTATION_CHAT_RETENTION_DAYS)
                and not _consultation_has_report(session, case)):
            case_events.extend(_purge_consultation_messages(session, case, now))
        return notices, case_events
    if not case or not _deadline_job_is_current(case, job):
        return notices, case_events
    jt = job.job_type
    deadline = (case.expert_response_deadline if jt.startswith("EXPERT_RESPONSE_") else
                case.requester_decision_deadline if jt.startswith("PROPOSAL_") else
                case.consultation_start_deadline if jt.startswith("START_") else
                case.completion_confirmation_deadline)
    if not deadline:
        return notices, case_events
    if jt.endswith("_WARNING"):
        if now >= deadline:
            return notices, case_events
        if jt.startswith("EXPERT_RESPONSE_"):
            recipient, title, message, key = case.expert_user_id, "Danışmanlık talebi için süre azalıyor", "Yeni danışmanlık talebini yanıtlamak için yaklaşık 2 dakikanız kaldı.", "expert-response"
        elif jt.startswith("PROPOSAL_"):
            recipient, title, message, key = case.requester_user_id, "Başlangıç önerisi için süre azalıyor", "Uzmanın başlangıç önerisini yanıtlamak için yaklaşık 2 dakikanız kaldı.", "proposal"
        elif jt.startswith("START_"):
            recipient, title, message, key = case.expert_user_id, "Danışmanlık başlangıç süresi yaklaşıyor", "Kabul edilen danışmanlığı başlatmak için yaklaşık 2 dakikanız kaldı.", "start"
        else:
            recipient, title, message, key = case.requester_user_id, "Tamamlama onayı için süre azalıyor", "Danışmanlık tamamlama kararınızı vermek için yaklaşık 2 dakikanız kaldı.", "completion"
        _, event, _ = _notify_user(session, user_id=recipient, actor_user_id=None,
            notice_type="CONSULTATION_DEADLINE_WARNING", title=title, message=message,
            related_type="consultation_case", related_id=case.id,
            dedup_key=f"deadline-warning:{key}:{case.id}:{deadline.isoformat()}", target_url=f"/expert-support/cases/{case.id}")
        if event: notices.append(event)
        return notices, case_events
    if now < deadline:
        return notices, case_events
    notices.extend(_resolve_deadline_warning(session, case))
    if jt == "EXPERT_RESPONSE_DUE":
        if _apply_expert_timeout(session, case, now, notices):
            case_events.extend(_record_case_status_realtime_events(session, case))
    elif jt == "PROPOSAL_DUE":
        case.status = "PROPOSAL_EXPIRED"; session.add(case)
        _consultation_event(session, case.id, "PROPOSAL_EXPIRED")
        payment = session.exec(select(ConsultationPayment).where(ConsultationPayment.case_id == case.id)).first()
        if payment: _payment_cancel_or_refund(payment, now); session.add(payment)
        notices.extend(_resolve_notifications(session, user_id=case.requester_user_id, notice_type="CONSULTATION_PROPOSAL", related_type="consultation_case", related_id=case.id))
        for recipient_id, message in ((case.requester_user_id, "Başlangıç önerisi karar süresi içinde yanıtlanmadığı için kapatıldı."),(case.expert_user_id, "Talep sahibi başlangıç önerisine karar süresi içinde yanıt vermedi.")):
            _, event, _ = _notify_user(session, user_id=recipient_id, actor_user_id=None, notice_type="CONSULTATION_PROPOSAL_EXPIRED", title="Başlangıç önerisinin süresi doldu", message=message, related_type="consultation_case", related_id=case.id, dedup_key=f"consultation:{case.id}:proposal-expired", target_url=f"/expert-support/cases/{case.id}")
            if event: notices.append(event)
        notices.extend(_sync_expert_capacity(session, case.expert_user_id, actor_user_id=None))
        case_events.extend(_record_case_status_realtime_events(session, case))
    elif jt == "START_DUE" and not case.expert_started_at:
        existing = session.exec(select(ConsultationEvent).where(ConsultationEvent.case_id == case.id, ConsultationEvent.event_type == "START_DEADLINE_MISSED")).first()
        if not existing: _consultation_event(session, case.id, "START_DEADLINE_MISSED", case.expert_user_id, {"deadline": deadline.isoformat()})
    elif jt == "COMPLETION_DUE":
        # No requester decision within 24h: finalize exactly like requester confirmation.
        case.status = "COMPLETED"
        case.completed_at = deadline
        case.chat_retention_started_at = case.chat_retention_started_at or deadline
        _enqueue_chat_retention(session, case)
        case.completion_confirmation_deadline = None
        session.add(case)
        payment = session.exec(select(ConsultationPayment).where(ConsultationPayment.case_id == case.id)).first()
        if payment and payment.status in PAYMENT_FUNDED_STATUSES:
            payment.status = "PAYOUT_ELIGIBLE"
            payment.updated_at = now
            session.add(payment)
        _consultation_event(session, case.id, "COMPLETION_AUTO_CONFIRMED", None, {"deadline": deadline.isoformat()})
        notices.extend(_resolve_notifications(
            session, user_id=case.requester_user_id, notice_type="CONSULTATION_COMPLETION_CONFIRMATION",
            related_type="consultation_case", related_id=case.id,
        ))
        for stale_type in ("CONSULTATION_ACCEPTED", "CONSULTATION_PROPOSAL_ACCEPTED", "CONSULTATION_CONTINUE"):
            notices.extend(_resolve_notifications(
                session,
                user_id=case.expert_user_id if stale_type != "CONSULTATION_ACCEPTED" else case.requester_user_id,
                notice_type=stale_type, related_type="consultation_case", related_id=case.id,
            ))
        _, event, _ = _notify_user(
            session, user_id=case.requester_user_id, actor_user_id=None,
            notice_type="CONSULTATION_COMPLETED", title="Danışmanlık tamamlandı",
            message="24 saatlik onay süresi dolduğu için danışmanlık otomatik olarak tamamlandı.",
            related_type="consultation_case", related_id=case.id,
            dedup_key=f"consultation:{case.id}:completion-auto:{deadline.isoformat()}",
            target_url=f"/expert-support/cases/{case.id}",
        )
        if event: notices.append(event)
        _, event, _ = _notify_user(
            session, user_id=case.expert_user_id, actor_user_id=None,
            notice_type="CONSULTATION_COMPLETED", title="Danışmanlık tamamlandı",
            message="Hekim 24 saat içinde farklı bir karar vermediği için danışmanlık otomatik olarak tamamlandı.",
            related_type="consultation_case", related_id=case.id,
            dedup_key=f"consultation:{case.id}:completion-auto-expert:{deadline.isoformat()}",
            target_url=f"/expert-support/cases/{case.id}",
        )
        if event: notices.append(event)
        notices.extend(_sync_expert_capacity(session, case.expert_user_id, actor_user_id=None))
        case_events.extend(_record_case_status_realtime_events(session, case))
    return notices, case_events


@offload
def _process_consultation_deadline_jobs() -> bool:
    """Drain one bounded due batch. PostgreSQL workers skip rows locked elsewhere."""
    now = _utcnow_naive(); publish_events: list[RealtimeEvent] = []; case_events: list[RealtimeEvent] = []
    with Session(engine, expire_on_commit=False) as s:
        stmt = select(ConsultationDeadlineJob).where(
            ConsultationDeadlineJob.status == "PENDING", ConsultationDeadlineJob.run_at <= now
        ).order_by(ConsultationDeadlineJob.run_at.asc()).limit(CONSULTATION_DEADLINE_BATCH_SIZE)
        if engine.dialect.name == "postgresql": stmt = stmt.with_for_update(skip_locked=True)
        jobs = s.exec(stmt).all()
        for job in jobs:
            try:
                with s.begin_nested():
                    notices, events = _process_deadline_job(s, job, now)
                    job.status = "DONE"; job.completed_at = now; job.last_error = None; s.add(job)
                    s.flush()
                publish_events.extend(notices); case_events.extend(events)
            except Exception as exc:
                # begin_nested() rolled back every partial domain/notice/event
                # mutation for this job; only retry metadata is committed here.
                job.attempts += 1; job.last_error = str(exc)[:1000]
                if job.attempts >= 5:
                    job.status = "FAILED"; job.completed_at = now
                else:
                    job.run_at = now + timedelta(seconds=min(300, 5 * (2 ** (job.attempts - 1))))
                s.add(job)
                logger.exception("Consultation deadline job failed: %s", job.id)
        s.commit()
    for event in case_events: on_loop(_publish_realtime_event, event)
    for event in publish_events: on_loop(_publish_realtime_event, event)
    return len(jobs) >= CONSULTATION_DEADLINE_BATCH_SIZE


async def _consultation_deadline_worker() -> None:
    """Hybrid scheduler: local wake-up for speed, durable DB queue for correctness."""
    global _consultation_deadline_last_cleanup
    while True:
        try:
            now = _utcnow_naive()
            if _consultation_deadline_last_cleanup is None or now - _consultation_deadline_last_cleanup >= timedelta(hours=24):
                await run_in_threadpool(_cleanup_consultation_deadline_jobs, now)
                _consultation_deadline_last_cleanup = now
            while await _process_consultation_deadline_jobs():
                await asyncio.sleep(0)
            _consultation_deadline_wakeup.clear()
            # Re-read after clear: if enqueue raced with clear, DB truth still
            # shortens the sleep even when the in-process wake signal was lost.
            next_at = await run_in_threadpool(_next_consultation_job_at)
            wait_seconds = CONSULTATION_DEADLINE_RECOVERY_SECONDS if next_at is None else max(0.05, min((next_at - _utcnow_naive()).total_seconds(), CONSULTATION_DEADLINE_RECOVERY_SECONDS))
            if next_at and next_at <= _utcnow_naive():
                continue
            try: await asyncio.wait_for(_consultation_deadline_wakeup.wait(), timeout=wait_seconds)
            except asyncio.TimeoutError: pass
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.exception("Consultation deadline worker iteration failed")
            await asyncio.sleep(5)



def _realtime_listener_rows(after_id, user_ids, event_ids=None):
    with Session(engine, expire_on_commit=False) as session:
        query = select(RealtimeEvent).where(RealtimeEvent.user_id.in_(user_ids))
        query = query.where(RealtimeEvent.id.in_(event_ids)) if event_ids else query.where(RealtimeEvent.id > after_id)
        return list(session.exec(query.order_by(RealtimeEvent.id).limit(500)).all())


def _postgres_notice_state(notices):
    return None in notices, {item[0] for item in notices if item is not None}


async def _postgres_event_listener(*, listen_deadline: bool = True, listen_realtime: bool = True, listen_program: bool = True) -> None:
    if engine.dialect.name != "postgresql" or not DATABASE_URL:
        return
    channels = []
    if listen_deadline: channels.append(PG_DEADLINE_CHANNEL)
    if listen_realtime: channels.append(PG_REALTIME_CHANNEL)
    if listen_program: channels.append(PG_PROGRAM_REMINDER_CHANNEL)
    listener = PostgresNotices(engine.url.set(drivername="postgresql").render_as_string(hide_password=False), channels)
    listener.start()
    try:
        while True:
            notices = await listener.batch()
            reconnect_or_overflow, notice_channels = _postgres_notice_state(notices)
            if listen_deadline and (reconnect_or_overflow or PG_DEADLINE_CHANNEL in notice_channels):
                _wake_consultation_deadline_worker()
            if listen_program and (reconnect_or_overflow or PG_PROGRAM_REMINDER_CHANNEL in notice_channels):
                _wake_program_reminder_worker()
            users = tuple(user_realtime_socket_hub.users)
            if not users or not listen_realtime:
                continue
            # Sequence IDs are allocated before commit. Deliver explicit IDs:
            # a transaction committing late may have an ID below our cursor.
            ids = sorted({int(payload) for item in notices if item is not None
                          for channel, payload in [item]
                          if channel == PG_REALTIME_CHANNEL and payload.isdecimal()})
            for offset in range(0, len(ids), 500):
                events = await run_in_threadpool(_realtime_listener_rows, 0, users, ids[offset:offset + 500])
                for event in events:
                    await user_realtime_socket_hub.send(event.user_id, _realtime_event_payload(event))
            if None in notices:
                # On reconnect/overflow ask clients to replay durable state.
                # Their bounded HTTP catchup also covers out-of-order commits.
                await asyncio.gather(*(user_realtime_socket_hub.send(uid, {"type": "resync"}) for uid in users))
    finally:
        await listener.close()


def _expire_pending_expert_requests(session: Session, expert_user_id: Optional[int] = None) -> None:
    """Legacy route hook retained for compatibility.

    Deadline mutation now belongs to the server-side deadline worker so a
    request-render path cannot consume a timeout and strand its realtime event
    before the worker can publish it.
    """
    return None


@app.get("/expert-support/rules", response_class=HTMLResponse)
def expert_support_rules(request: Request, next: str = "/expert-support/profile"):
    user = get_current_user(request)
    if not user:
        return RedirectResponse("/login", status_code=303)
    with Session(engine, expire_on_commit=False) as s:
        state = _expert_policy_state(s, user.id)
        s.commit()
    safe_next = next if next.startswith("/") and not next.startswith("//") else "/expert-support/profile"
    return templates.TemplateResponse(request=request, name="expert_rules.html", context={
        "user": user, "state": state, "rules_version": EXPERT_RULES_VERSION, "next_url": safe_next, "now": _utcnow_naive(),
    })


@app.post("/expert-support/rules/accept")
def expert_support_rules_accept(request: Request, rules_version: str = Form(...), next_url: str = Form("/expert-support/profile")):
    user = get_current_user(request)
    if not user:
        return RedirectResponse("/login", status_code=303)
    if rules_version != EXPERT_RULES_VERSION:
        return HTMLResponse("Kurallar güncellendi. Lütfen güncel metni yeniden okuyun.", status_code=409)
    with Session(engine, expire_on_commit=False) as s:
        state = _expert_policy_state(s, user.id)
        state.rules_version = EXPERT_RULES_VERSION
        state.rules_accepted_at = _utcnow_naive()
        state.updated_at = _utcnow_naive()
        s.add(state); s.commit()
    safe_next = next_url if next_url.startswith("/") and not next_url.startswith("//") else "/expert-support/profile"
    return RedirectResponse(safe_next, status_code=303)


@app.get("/expert-support/performance", response_class=HTMLResponse)
def expert_support_performance(request: Request):
    user = get_current_user(request)
    if not user:
        return RedirectResponse("/login", status_code=303)
    with Session(engine, expire_on_commit=False) as s:
        _expire_pending_expert_requests(s, user.id)
        profile = s.exec(select(ExpertProfile).where(ExpertProfile.user_id == user.id)).first()
        if not profile:
            return RedirectResponse("/expert-support/profile", status_code=303)
        performance = _expert_performance(s, user.id)
        policy_state = _expert_policy_state(s, user.id)
        events = s.exec(select(ConsultationEvent).where(
            ConsultationEvent.actor_user_id == user.id,
            ConsultationEvent.event_type.in_(["EXPERT_TIMEOUT", "MISSED_REQUEST_COUNTED", "NEW_CASE_BLOCKED_24H", "START_DEADLINE_MISSED"]),
        ).order_by(ConsultationEvent.created_at.desc())).all()[:30]
        s.commit()
    return templates.TemplateResponse(request=request, name="expert_performance.html", context={
        "user": user, "profile": profile, "performance": performance, "policy_state": policy_state, "events": events, "now": _utcnow_naive(),
    })


@app.get("/expert-support/performance-info", response_class=HTMLResponse)
def expert_support_performance_info(request: Request):
    user = get_current_user(request)
    if not user:
        return RedirectResponse("/login", status_code=303)
    return templates.TemplateResponse(request=request, name="expert_performance_info.html", context={"user": user})


@app.get("/admin/consultation-review/{case_id}", response_class=HTMLResponse)
def admin_consultation_report_review(request: Request, case_id: int):
    user=get_current_user(request)
    if not user or user.role!="ADMIN":return HTMLResponse("Yetkisiz işlem.",status_code=403)
    with Session(engine, expire_on_commit=False) as s:
        case=s.get(ConsultationCase,case_id)
        report=s.exec(select(UserReport).where(UserReport.case_id==case_id)).first()
        ticket=s.exec(select(SupportTicket).where(SupportTicket.case_id==case_id,SupportTicket.source_type=="SUPPORT")).first()
        if not case or (not report and not ticket):return HTMLResponse("Bu konuşmaya bağlı bir bildirim veya destek talebi bulunamadı.",status_code=403)
        messages=s.exec(select(ConsultationMessage).where(ConsultationMessage.case_id==case.id).order_by(ConsultationMessage.created_at)).all()
        s.add(DisputeAccessAudit(case_id=case.id,admin_user_id=user.id,action="REPORT_REVIEW"))
        _consultation_event(s,case.id,"REPORT_ADMIN_ACCESSED",user.id)
        s.commit()
    participant_ids={case.requester_user_id,case.expert_user_id}
    with Session(engine, expire_on_commit=False) as s:
        participants={u.id:u for u in s.exec(select(User).where(User.id.in_(participant_ids))).all()}
    return templates.TemplateResponse(request=request,name="admin_consultation_dispute.html",context={"user":user,"case":case,"messages":messages,"participants":participants,"review_mode":"REPORT"})

@app.post("/admin/consultation-review/{case_id}/delete-messages")
@offload
def admin_delete_consultation_messages(request: Request, case_id: int):
    user = get_current_user(request)
    if not user or user.role != "ADMIN":
        return HTMLResponse("Yetkisiz işlem.", status_code=403)
    with Session(engine, expire_on_commit=False) as s:
        stmt = select(ConsultationCase).where(ConsultationCase.id == case_id)
        if engine.dialect.name == "postgresql": stmt = stmt.with_for_update()
        case = s.exec(stmt).first()
        if not case or not _consultation_has_report(s, case):
            return HTMLResponse("Bu sohbet için bildirim veya inceleme bulunamadı.", status_code=403)
        events = _purge_consultation_messages(s, case, _utcnow_naive(), user.id)
        s.add(DisputeAccessAudit(case_id=case.id, admin_user_id=user.id, action="DELETE_MESSAGES"))
        s.commit()
    _wake_consultation_deadline_worker()
    for event in events: on_loop(_publish_realtime_event, event)
    target = "consultation-disputes" if case.status == "DISPUTE" else "consultation-review"
    return RedirectResponse(f"/admin/{target}/{case_id}", status_code=303)


@app.get("/admin/consultation-review/{case_id}/message-media/{message_id}")
def admin_consultation_report_media(request: Request, case_id: int, message_id: int):
    user=get_current_user(request)
    if not user or user.role!="ADMIN":return HTMLResponse("Yetkisiz işlem.",status_code=403)
    with Session(engine, expire_on_commit=False) as s:
        case=s.get(ConsultationCase,case_id);message=s.get(ConsultationMessage,message_id)
        report=s.exec(select(UserReport).where(UserReport.case_id==case_id)).first()
        ticket=s.exec(select(SupportTicket).where(SupportTicket.case_id==case_id,SupportTicket.source_type=="SUPPORT")).first()
        if not case or (not report and not ticket) or not message or message.case_id!=case.id or not message.media_path:
            return HTMLResponse("Bu inceleme kapsamında erişilebilir medya bulunamadı.",status_code=403)
        reference = message.media_path
        s.add(DisputeAccessAudit(case_id=case.id,admin_user_id=user.id,action="REPORT_VIEW_MEDIA"));s.commit()
    try:
        path=storage_ensure_local(reference)
    except FileNotFoundError:
        return HTMLResponse("Dosya bulunamadı.",status_code=404)
    return FileResponse(path, headers={"Cache-Control":"private, no-store"})


@app.get("/admin/consultation-disputes/{case_id}", response_class=HTMLResponse)
def admin_consultation_dispute_review(request: Request, case_id: int):
    user = get_current_user(request)
    if not user or user.role != "ADMIN":
        return HTMLResponse("Yetkisiz işlem.", status_code=403)
    with Session(engine, expire_on_commit=False) as s:
        case = s.get(ConsultationCase, case_id)
        if not case or case.status != "DISPUTE" or not case.dispute_opened_at:
            return HTMLResponse("Aktif bir sorun/itiraz incelemesi bulunamadı.", status_code=403)
        messages = s.exec(select(ConsultationMessage).where(ConsultationMessage.case_id == case.id).order_by(ConsultationMessage.created_at)).all()
        participants={u.id:u for u in s.exec(select(User).where(User.id.in_({case.requester_user_id,case.expert_user_id}))).all()}
        s.add(DisputeAccessAudit(case_id=case.id, admin_user_id=user.id, action="VIEW"))
        _consultation_event(s, case.id, "DISPUTE_ADMIN_ACCESSED", user.id)
        s.commit()
    return templates.TemplateResponse(request=request, name="admin_consultation_dispute.html", context={
        "user": user, "case": case, "messages": messages, "participants": participants,
        "review_mode": "DISPUTE",
    })


@app.get("/admin/consultation-disputes/{case_id}/message-media/{message_id}")
def admin_consultation_dispute_media(request: Request, case_id: int, message_id: int):
    user = get_current_user(request)
    if not user or user.role != "ADMIN":
        return HTMLResponse("Yetkisiz işlem.", status_code=403)
    with Session(engine, expire_on_commit=False) as s:
        case = s.get(ConsultationCase, case_id)
        message = s.get(ConsultationMessage, message_id)
        if not case or case.status != "DISPUTE" or not case.dispute_opened_at or not message or message.case_id != case.id or not message.media_path:
            return HTMLResponse("Aktif itiraz kapsamında erişilebilir medya bulunamadı.", status_code=403)
        reference = message.media_path
        s.add(DisputeAccessAudit(case_id=case.id, admin_user_id=user.id, action="VIEW_MEDIA"))
        _consultation_event(s, case.id, "DISPUTE_ADMIN_MEDIA_ACCESSED", user.id, {"message_id": message.id})
        s.commit()
    try:
        path = storage_ensure_local(reference)
    except FileNotFoundError:
        return HTMLResponse("Dosya bulunamadı.", status_code=404)
    return FileResponse(path, headers={"Cache-Control":"private, no-store"})


@app.get("/admin/expert-verifications", response_class=HTMLResponse)
def admin_expert_verifications(request: Request):
    user = _admin_only(request)
    if not user:
        return HTMLResponse("Yetkisiz işlem.", status_code=403)
    return RedirectResponse(f"{ADMIN_CENTER_PATH}?section=approvals", status_code=303)


@app.post("/admin/expert-verifications/{profile_id}")
def admin_expert_verification_update(request: Request, profile_id: int, decision: str = Form(...)):
    user = _admin_only(request)
    if not user:
        return HTMLResponse("Yetkisiz işlem.", status_code=403)
    # Legacy mutation endpoint is intentionally retired. All decisions are made
    # by the single management-center verification endpoint.
    return RedirectResponse(f"{ADMIN_CENTER_PATH}?section=approvals", status_code=303)


@app.get("/admin/expert-verifications/{profile_id}/document")
def admin_expert_credential_document(request: Request, profile_id: int):
    user = get_current_user(request)
    if not user or user.role != "ADMIN":
        return HTMLResponse("Yetkisiz işlem.", status_code=403)
    with Session(engine, expire_on_commit=False) as s:
        profile = s.get(ExpertProfile, profile_id)
        if not profile or not profile.credential_document_path:
            return HTMLResponse("Belge bulunamadı.", status_code=404)
        reference = profile.credential_document_path
        filename = profile.credential_document_name or Path(reference).name
        media_type = profile.credential_document_mime or "application/octet-stream"
    try:
        path = storage_ensure_local(reference)
    except FileNotFoundError:
        return HTMLResponse("Belge dosyası bulunamadı.", status_code=404)
    except Exception:
        logger.exception("Admin expert credential could not be loaded from storage: profile_id=%s", profile_id)
        return HTMLResponse("Belge depodan yüklenemedi.", status_code=503)
    return FileResponse(path, media_type=media_type, filename=filename, content_disposition_type="inline", headers={"Cache-Control": "private, no-store"})


@app.get("/expert-support/expert/{expert_user_id}", response_class=HTMLResponse)
def expert_support_public_profile(request: Request, expert_user_id: int, patient_id: Optional[int] = None):
    user = get_current_user(request)
    if not user:
        return RedirectResponse("/login", status_code=303)
    with Session(engine, expire_on_commit=False) as s:
        profile = s.exec(select(ExpertProfile).where(ExpertProfile.user_id == expert_user_id)).first()
        expert = s.get(User, expert_user_id)
        if not consultation_expert_is_verified(expert, profile) or (
            user.id != expert_user_id and _users_blocked(s, user.id, expert_user_id)
        ):
            return HTMLResponse("Doğrulanmış uzman profili bulunamadı.", status_code=404)
        active_count = _expert_open_case_count(s, expert_user_id)
        performance = _expert_performance(s, expert_user_id)
        policy_state = _expert_policy_state(s, expert_user_id)
        rating_avg = performance["rating_avg"]
        support_available = bool(
            user.id != expert_user_id and profile.availability == "AVAILABLE"
            and not _expert_is_blocked(policy_state)
            and active_count < consultation_capacity_limit(profile)
        )
    return templates.TemplateResponse(request=request, name="expert_public_profile.html", context={
        "user": user, "profile": profile, "expert": expert, "active_count": active_count,
        "completed_count": performance["completed_count"], "rating_avg": rating_avg, "review_count": performance["review_count"],
        "patient_id": patient_id, "performance": performance, "policy_state": policy_state, "now": _utcnow_naive(),
        "support_available": support_available,
    })


@app.get("/expert-support", response_class=HTMLResponse)
def expert_support_directory(request: Request, specialty: str = "", available: str = "", title: str = "", q: str = "", patient_id: Optional[int] = None):
    user = get_current_user(request)
    if not user:
        return RedirectResponse("/login", status_code=303)
    with Session(engine, expire_on_commit=False) as s:
        _expire_pending_expert_requests(s)
        query = select(ExpertProfile).where(
            ExpertProfile.user_id != user.id,
            ExpertProfile.application_status == "APPROVED",
            ExpertProfile.verification_status == "VERIFIED",
            ExpertProfile.specialty_verified == True,
            ExpertProfile.credential_document_path != None,
            ExpertProfile.phone != None,
        )
        if specialty in EXPERT_SPECIALTIES:
            query = query.where(ExpertProfile.specialty == specialty)
        if available == "1":
            query = query.where(ExpertProfile.availability == "AVAILABLE")
        if title:
            if title == "Uzman Diş Hekimi":
                query = query.where(ExpertProfile.academic_title == None)
            else:
                query = query.where(ExpertProfile.academic_title == title)
        profiles = s.exec(query.order_by(ExpertProfile.updated_at.desc())).all()
        expert_ids = [p.user_id for p in profiles]
        expert_users = {u.id: u for u in s.exec(select(User).where(User.id.in_(expert_ids))).all()} if expert_ids else {}
        policies = {p.expert_user_id: p for p in s.exec(select(ExpertPolicyState).where(ExpertPolicyState.expert_user_id.in_(expert_ids))).all()} if expert_ids else {}
        active_counts = dict(s.exec(select(ConsultationCase.expert_user_id, func.count(ConsultationCase.id)).where(
            ConsultationCase.expert_user_id.in_(expert_ids),
            ConsultationCase.status.in_(CONSULTATION_CAPACITY_STATUSES),
        ).group_by(ConsultationCase.expert_user_id)).all()) if expert_ids else {}
        performances = _expert_performance_map(s, expert_ids)
        cards = []
        for p in profiles:
            expert_user = expert_users.get(p.user_id)
            if not expert_user:
                continue
            if q.strip():
                needle = q.strip().casefold()
                haystack = " ".join(filter(None, [expert_user.display_name, p.specialty, p.institution, p.academic_title])).casefold()
                if needle not in haystack:
                    continue
            active_count = active_counts.get(p.user_id, 0)
            policy = policies.get(p.user_id) or ExpertPolicyState(expert_user_id=p.user_id, rules_version=EXPERT_RULES_VERSION)
            perf = performances[p.user_id]
            cards.append({"profile": p, "expert": expert_user, "active_count": active_count, "policy": policy, "performance": perf})
        own_profile = s.exec(select(ExpertProfile).where(ExpertProfile.user_id == user.id)).first()
    return templates.TemplateResponse(request=request, name="expert_support.html", context={
        "user": user, "experts": cards, "specialties": EXPERT_SPECIALTIES,
        "selected_specialty": specialty, "available_only": available == "1", "selected_title": title, "search_query": q,
        "expert_titles": ["Uzman Diş Hekimi", "Dr. Öğr. Üyesi", "Doç. Dr.", "Prof. Dr."],
        "own_profile": own_profile, "selected_patient_id": patient_id,
    })


@app.post("/expert-support/availability-watch")
def expert_support_availability_watch(request: Request, specialty: str = Form(...)):
    user = get_current_user(request)
    if not user:
        return RedirectResponse("/login", status_code=303)
    if specialty not in EXPERT_SPECIALTIES:
        return HTMLResponse("Geçersiz branş.", status_code=400)
    with Session(engine, expire_on_commit=False) as s:
        existing = s.exec(select(ExpertAvailabilityWatch).where(
            ExpertAvailabilityWatch.user_id == user.id,
            ExpertAvailabilityWatch.specialty == specialty,
            ExpertAvailabilityWatch.is_active == True,
        )).first()
        if not existing:
            s.add(ExpertAvailabilityWatch(user_id=user.id, specialty=specialty))
            s.commit()
    return RedirectResponse(f"/expert-support?specialty={specialty}&watch=1", status_code=303)


@app.post("/expert-support/availability")
@offload
def expert_support_availability_update(request: Request):
    user = get_current_user(request)
    if not user:
        return JSONResponse({"ok": False, "detail": "Oturum gerekli."}, status_code=401)
    try:
        body = on_loop(request.json)
    except Exception:
        body = {}
    availability = str(body.get("availability") or "").upper()
    if availability not in {"AVAILABLE", "BUSY"}:
        return JSONResponse({"ok": False, "detail": "Geçersiz müsaitlik durumu."}, status_code=400)
    notice_events: list[RealtimeEvent] = []
    with Session(engine, expire_on_commit=False) as s:
        profile = s.exec(select(ExpertProfile).where(ExpertProfile.user_id == user.id)).first()
        if not profile:
            return JSONResponse({"ok": False, "detail": "Uzman profili bulunamadı."}, status_code=404)
        if availability == "AVAILABLE":
            if not _is_verified_expert(s, user.id):
                return JSONResponse({"ok": False, "detail": "Uzman doğrulaması tamamlanmadan müsait duruma geçilemez."}, status_code=409)
            policy_state = _expert_policy_state(s, user.id)
            if policy_state.rules_version != EXPERT_RULES_VERSION or not policy_state.rules_accepted_at:
                return JSONResponse({"ok": False, "detail": "Önce güncel vaka kabul kurallarını onaylayın.", "rules_url": "/expert-support/rules?next=/expert-support/profile"}, status_code=409)
            if _expert_is_blocked(policy_state):
                return JSONResponse({"ok": False, "detail": "Hesabınız şu anda yeni vaka kabul edemiyor."}, status_code=409)
            active_count = _expert_open_case_count(s, user.id)
            if active_count >= max(1, min(int(profile.max_active_cases or 5), 5)):
                return JSONResponse({"ok": False, "detail": "Devam eden danışmanlık sayınız sınıra ulaştığı için şu anda yeni danışmanlık kabul edemezsiniz."}, status_code=409)
        became_available = availability == "AVAILABLE" and profile.availability != "AVAILABLE"
        profile.availability = availability
        # This endpoint is an explicit user choice. Never let a later capacity reopen
        # override a manual BUSY (or treat a manual AVAILABLE as an old auto-BUSY).
        profile.capacity_auto_busy = False
        profile.updated_at = _utcnow_naive()
        s.add(profile)
        profile_events = _record_expert_profile_realtime_events(s, profile)
        if became_available:
            watches = s.exec(select(ExpertAvailabilityWatch).where(
                ExpertAvailabilityWatch.specialty == profile.specialty,
                ExpertAvailabilityWatch.is_active == True,
            )).all()
            for watch in watches:
                if watch.user_id != user.id:
                    _, event, _ = _notify_user(
                        s,
                        user_id=watch.user_id,
                        actor_user_id=user.id,
                        notice_type="EXPERT_AVAILABLE",
                        title="Uzman müsait",
                        message=f"{profile.specialty} alanında bir uzman şu anda yeni vaka kabul ediyor.",
                        related_type="expert_profile",
                        related_id=profile.id,
                        dedup_key=f"availability-watch:{watch.id}",
                        target_url="/expert-support",
                    )
                    if event:
                        notice_events.append(event)
                    watch.is_active = False
                    s.add(watch)
        s.commit()
    for event in profile_events:
        on_loop(_publish_realtime_event, event)
    for event in notice_events:
        on_loop(_publish_realtime_event, event)
    return JSONResponse({"ok": True, "availability": availability})


@app.get("/expert-support/profile", response_class=HTMLResponse)
def expert_support_profile_page(request: Request):
    user = get_current_user(request)
    if not user:
        return RedirectResponse("/login", status_code=303)
    with Session(engine, expire_on_commit=False) as eligibility_session:
        eligibility_meta = eligibility_session.exec(select(UserAccountMeta).where(UserAccountMeta.user_id == user.id)).first()
    eligible_titles = {"Uzman Diş Hekimi", "Dr. Öğr. Üyesi", "Doç. Dr.", "Prof. Dr."}
    if not eligibility_meta or eligibility_meta.professional_title not in eligible_titles:
        return HTMLResponse("Yalnızca uzmanlık hizmeti verebilecek ve bunu e-Devlet belgesiyle doğrulayabilecek hesaplar başvurabilir.", status_code=403)
    with Session(engine, expire_on_commit=False) as s:
        profile = s.exec(select(ExpertProfile).where(ExpertProfile.user_id == user.id)).first()
        meta = s.exec(select(UserAccountMeta).where(UserAccountMeta.user_id == user.id)).first()
        doctor = s.exec(select(DoctorProfile).where(DoctorProfile.user_id == user.id)).first()
        policy_state = _expert_policy_state(s, user.id)
        pending_title_change = s.exec(select(ExpertTitleChange).where(
            ExpertTitleChange.user_id == user.id,
            ExpertTitleChange.status.in_(["AWAITING_DOCUMENT", "PENDING_REVIEW", "REJECTED"]),
        ).order_by(ExpertTitleChange.created_at.desc())).first()
        s.commit()
    title = meta.professional_title if meta else "Diş Hekimi"
    return templates.TemplateResponse(request=request, name="expert_profile_edit.html", context={
        "user": user, "profile": profile, "doctor": doctor, "professional_title": title,
        "specialties": EXPERT_SPECIALTIES, "minimum_price": _expert_minimum_price(title),
        "policy_state": policy_state, "rules_version": EXPERT_RULES_VERSION, "now": _utcnow_naive(),
        "sms_provider_enabled": _sms_provider_enabled(), "pending_title_change": pending_title_change,
    })


@app.post("/expert-support/profile")
@offload
def expert_support_profile_save(
    request: Request,
    specialty: str = Form(...),
    phone: str = Form(...),
    institution: str = Form(""),
    bio: str = Form(""),
    orcid_url: str = Form(""),
    publications_text: str = Form(""),
    consultation_price: int = Form(...),
    availability: str = Form("PASSIVE"),
    profile_photo_data: str = Form(""),
    credential_document: Optional[UploadFile] = File(None),
):
    user = get_current_user(request)
    if not user:
        return RedirectResponse("/login", status_code=303)
    if specialty not in EXPERT_SPECIALTIES or availability not in EXPERT_AVAILABILITY:
        return HTMLResponse("Geçersiz uzman profili bilgisi.", status_code=400)
    photo_event = None
    profile_events: list[RealtimeEvent] = []
    previous_photo_path = None
    new_photo_path = None
    with Session(engine, expire_on_commit=False) as s:
        meta = s.exec(select(UserAccountMeta).where(UserAccountMeta.user_id == user.id)).first()
        title = meta.professional_title if meta else "Diş Hekimi"
        eligible_titles = {"Uzman Diş Hekimi", "Dr. Öğr. Üyesi", "Doç. Dr.", "Prof. Dr."}
        if title not in eligible_titles:
            return HTMLResponse("Bu mesleki unvan uzman danışman başvurusu yapamaz.", status_code=403)
        normalized_phone = _normalize_expert_phone(phone)
        if not normalized_phone:
            return HTMLResponse("Telefon numarası 05 ile başlayan 11 haneli bir cep telefonu olmalıdır.", status_code=400)
        minimum = _expert_minimum_price(title)
        if consultation_price < minimum:
            return HTMLResponse(f"Bu mesleki unvan için minimum danışmanlık ücreti {minimum} TL.", status_code=400)
        profile = s.exec(select(ExpertProfile).where(ExpertProfile.user_id == user.id)).first()
        if not profile:
            profile = ExpertProfile(user_id=user.id, specialty=specialty, application_status="SUBMITTED")
        db_user = s.get(User, user.id)
        if not db_user.profile_photo_path and not profile_photo_data:
            return HTMLResponse("Uzman başvurusu için yüzünüzün net göründüğü profil fotoğrafı zorunludur.", status_code=400)
        document_changed = False
        credential_upload = None
        previous_credential_path = profile.credential_document_path
        if credential_document and credential_document.filename:
            suffix = Path(credential_document.filename).suffix.lower()
            allowed = {".pdf": "application/pdf", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png"}
            if suffix not in allowed:
                return HTMLResponse("e-Devlet belgesi PDF, JPG veya PNG olmalıdır.", status_code=400)
            document_bytes = credential_document.file.read(EXPERT_CREDENTIAL_MAX_BYTES + 1)
            if not document_bytes or len(document_bytes) > EXPERT_CREDENTIAL_MAX_BYTES:
                return HTMLResponse("Belge boş olamaz ve 10 MB sınırını aşamaz.", status_code=400)
            document_dir = UPLOAD_DIR / "expert_credentials" / f"user_{user.id}"
            document_dir.mkdir(parents=True, exist_ok=True)
            destination = document_dir / f"credential_{uuid.uuid4().hex}{suffix}"
            credential_upload = (
                destination,
                document_bytes,
                allowed[suffix],
                Path(credential_document.filename).name[:240],
            )
            document_changed = True
        if not profile.credential_document_path and credential_upload is None:
            return HTMLResponse("Unvan ve branşınızı gösteren e-Devlet belgesi zorunludur.", status_code=400)
        next_academic_title = title if title in {"Dr. Öğr. Üyesi", "Doç. Dr.", "Prof. Dr."} else None
        verification_sensitive_change = bool(
            profile.id and (profile.specialty != specialty or profile.academic_title != next_academic_title or document_changed)
        )
        profile.specialty = specialty
        profile.academic_title = next_academic_title
        profile.institution = institution.strip() or None
        profile.bio = bio.strip() or None
        raw_orcid = orcid_url.strip()
        if raw_orcid:
            raw_orcid = re.sub(r"^https?://(?:www\.)?orcid\.org/", "", raw_orcid, flags=re.IGNORECASE).strip().strip("/")
            compact_orcid = raw_orcid.replace("-", "")
            if not re.fullmatch(r"\d{15}[\dXx]", compact_orcid):
                return HTMLResponse("ORCID iD geçersiz. Örnek: 0000-0002-1825-0097", status_code=400)
            total = 0
            for digit in compact_orcid[:15]:
                total = (total + int(digit)) * 2
            remainder = total % 11
            result = (12 - remainder) % 11
            check_digit = "X" if result == 10 else str(result)
            if compact_orcid[-1].upper() != check_digit:
                return HTMLResponse("ORCID iD doğrulama hanesi geçersiz.", status_code=400)
            normalized_orcid = "-".join([compact_orcid[0:4], compact_orcid[4:8], compact_orcid[8:12], compact_orcid[12:16].upper()])
            profile.orcid_url = f"https://orcid.org/{normalized_orcid}"
        else:
            profile.orcid_url = None
        profile.publications_text = publications_text.strip() or None
        profile.consultation_price = consultation_price
        if profile.phone != normalized_phone:
            profile.phone_verified = False
        profile.phone = normalized_phone
        policy_state = _expert_policy_state(s, user.id)
        # Availability is managed independently by the live status endpoint.
        # Profile edits must not overwrite a newer status from another page/tab.
        if not profile.id:
            profile.availability = "PASSIVE"
        profile.max_active_cases = 5
        profile.updated_at = _utcnow_naive()
        if verification_sensitive_change:
            profile.specialty_verified = False
            profile.academic_title_verified = False
            profile.verification_status = "PENDING"
            profile.application_status = "SUBMITTED"
            profile.application_reviewed_at = None
            profile.verified_at = None
            profile.availability = "PASSIVE"
            profile.capacity_auto_busy = False
        # Profil değişiklikleri doğrulamayı otomatik olarak geçemez.
        if profile.verification_status != "VERIFIED":
            profile.verification_status = "PENDING"
        new_credential_path = None
        try:
            if profile_photo_data:
                try:
                    new_photo_path = _save_profile_photo(user.id, profile_photo_data)
                except ValueError as exc:
                    return HTMLResponse(str(exc), status_code=400)
                previous_photo_path = db_user.profile_photo_path
                db_user.profile_photo_path = new_photo_path
                s.add(db_user)
                photo_version = _profile_photo_version(new_photo_path)
                photo_event = _record_realtime_event(
                    s, user.id, "PROFILE_PHOTO_UPDATED", "user", user.id,
                    {"user_id": user.id, "photo_url": f"/profile-photo/{user.id}?v={photo_version}", "version": photo_version},
                )
            if credential_upload is not None:
                destination, document_bytes, document_mime, document_name = credential_upload
                new_credential_path = str(destination)
                storage_write_bytes(destination, document_bytes, content_type=document_mime)
                profile.credential_document_path = new_credential_path
                profile.credential_document_name = document_name
                profile.credential_document_mime = document_mime
            from app.work_jobs import enqueue_replaced_account_asset_cleanup
            enqueue_replaced_account_asset_cleanup(s, previous_photo_path, new_photo_path)
            enqueue_replaced_account_asset_cleanup(s, previous_credential_path, new_credential_path)
            s.add(profile)
            s.flush()
            profile_events = _record_expert_profile_realtime_events(s, profile)
            s.commit()
        except Exception:
            s.rollback()
            _queue_uncommitted_account_asset_cleanup(new_photo_path)
            _queue_uncommitted_account_asset_cleanup(new_credential_path)
            raise
    if new_photo_path:
        _remove_replaced_profile_photo(previous_photo_path, new_photo_path)
    if photo_event:
        on_loop(_publish_realtime_event, photo_event)
    for profile_event in profile_events:
        on_loop(_publish_realtime_event, profile_event)
    return RedirectResponse("/expert-support/profile?saved=1", status_code=303)


@app.get("/expert-support/request/{expert_user_id}", response_class=HTMLResponse)
def expert_support_request_page(request: Request, expert_user_id: int, patient_id: Optional[int] = None):
    user = get_current_user(request)
    if not user:
        return RedirectResponse("/login", status_code=303)
    if expert_user_id == user.id:
        return HTMLResponse("Kendi uzman profilinize vaka gönderemezsiniz.", status_code=400)
    with Session(engine, expire_on_commit=False) as s:
        _expire_pending_expert_requests(s, expert_user_id)
        profile = s.exec(select(ExpertProfile).where(ExpertProfile.user_id == expert_user_id)).first()
        expert = s.get(User, expert_user_id)
        if not consultation_expert_is_verified(expert, profile) or _users_blocked(s, user.id, expert_user_id):
            return HTMLResponse("Uzman şu anda yeni vaka kabul etmiyor.", status_code=409)
        policy_state = _expert_policy_state(s, expert_user_id)
        if (
            profile.availability != "AVAILABLE" or _expert_is_blocked(policy_state)
            or _expert_open_case_count(s, expert_user_id) >= consultation_capacity_limit(profile)
        ):
            return HTMLResponse("Uzman şu anda yeni vaka kabul etmiyor.", status_code=409)
        patient = s.get(Patient, patient_id) if patient_id else None
        if patient and patient.owner_user_id != user.id:
            patient = None
        patient_media = s.exec(select(PatientMedia).where(
            PatientMedia.patient_id == patient.id,
            PatientMedia.owner_user_id == user.id,
        ).order_by(PatientMedia.uploaded_at.desc())).all() if patient else []
    return templates.TemplateResponse(request=request, name="expert_request.html", context={
        "user": user, "expert": expert, "profile": profile, "patient": patient, "patient_media": patient_media,
        "request_key": str(uuid.uuid4()),
    })


@app.post("/expert-support/request/{expert_user_id}")
@offload
def expert_support_request_create(
    request: Request,
    expert_user_id: int,
    clinical_summary: str = Form(...),
    requester_opinion: str = Form(""),
    question: str = Form(...),
    tooth_region: str = Form(""),
    patient_id: Optional[int] = Form(None),
    media_ids: str = Form(""),
    urgency: str = Form("NORMAL"),
    request_key: str = Form(""),
):
    user = get_current_user(request)
    if not user:
        return RedirectResponse("/login", status_code=303)
    if urgency not in CONSULTATION_URGENCIES:
        urgency = "NORMAL"
    if expert_user_id == user.id:
        return HTMLResponse("Kendinize vaka gönderemezsiniz.", status_code=400)
    supplied_request_key = bool(request_key.strip())
    try:
        normalized_request_key = normalize_request_key(request_key) if supplied_request_key else str(uuid.uuid4())
    except (ValueError, TypeError, AttributeError):
        return HTMLResponse("Geçersiz talep anahtarı. Lütfen sayfayı yenileyip tekrar deneyin.", status_code=400)
    selected_media_ids = []
    for raw_media_id in media_ids.split(","):
        try:
            selected_media_ids.append(int(raw_media_id.strip()))
        except (TypeError, ValueError):
            continue
    selected_media_ids = sorted(set(selected_media_ids))
    payload_hash = request_payload_hash(
        clinical_summary=clinical_summary, requester_opinion=requester_opinion, question=question,
        tooth_region=tooth_region, patient_id=patient_id, media_ids=selected_media_ids, urgency=urgency,
    )
    now = _utcnow_naive()
    with Session(engine, expire_on_commit=False) as s:
        participant_stmt = select(User).where(
            User.id.in_(sorted({user.id, expert_user_id})),
        ).order_by(User.id.asc())
        if engine.dialect.name == "postgresql":
            # Erasure locks User before ExpertProfile. Acquire compatible account
            # key locks first: block erasure while allowing social-write FK locks.
            participant_stmt = participant_stmt.with_for_update(read=True, key_share=True)
        participants = {participant.id: participant for participant in s.exec(
            participant_stmt.execution_options(populate_existing=True)
        ).all()}
        user = participants.get(user.id)
        if not user or not user.is_active or not user.email_verified_at:
            return RedirectResponse("/login", status_code=303)
        expert = participants.get(expert_user_id)
        _expire_pending_expert_requests(s, expert_user_id)
        profile_stmt = select(ExpertProfile).where(ExpertProfile.user_id == expert_user_id)
        if engine.dialect.name == "postgresql":
            # A single expert lock serializes receipt lookup and capacity allocation.
            profile_stmt = profile_stmt.with_for_update()
        profile = s.exec(profile_stmt).first()
        if not consultation_expert_is_verified(expert, profile) or _users_blocked(s, user.id, expert_user_id):
            return HTMLResponse("Uzman şu anda yeni vaka kabul etmiyor.", status_code=409)
        receipt = s.exec(select(ConsultationRequestReceipt).where(
            ConsultationRequestReceipt.requester_user_id == user.id,
            ConsultationRequestReceipt.expert_user_id == expert_user_id,
            ConsultationRequestReceipt.request_key == normalized_request_key,
        )).first() if supplied_request_key else None
        if receipt:
            if receipt.payload_hash != payload_hash:
                return HTMLResponse("Bu talep anahtarı farklı bir vaka bilgisiyle kullanılmış. Lütfen yeni bir talep formu açın.", status_code=409)
            existing_case = s.get(ConsultationCase, receipt.case_id)
            if not existing_case or existing_case.requester_user_id != user.id or existing_case.expert_user_id != expert_user_id:
                return HTMLResponse("Bu talep kaydı kullanılamıyor. Lütfen yeni bir talep formu açın.", status_code=409)
            return RedirectResponse(f"/expert-support/cases/{existing_case.id}", status_code=303)
        if not supplied_request_key:
            # Older cached clients have no key. Match a short-lived, still-pending
            # receipt by hash under the same expert lock, using the compound index.
            receipt = s.exec(select(ConsultationRequestReceipt).join(
                ConsultationCase, ConsultationCase.id == ConsultationRequestReceipt.case_id,
            ).where(
                ConsultationRequestReceipt.requester_user_id == user.id,
                ConsultationRequestReceipt.expert_user_id == expert_user_id,
                ConsultationRequestReceipt.payload_hash == payload_hash,
                ConsultationRequestReceipt.created_at >= now - timedelta(minutes=2),
                ConsultationCase.requester_user_id == user.id,
                ConsultationCase.expert_user_id == expert_user_id,
                ConsultationCase.status == "REQUESTED",
                ConsultationCase.expert_response_deadline > now,
            ).order_by(ConsultationRequestReceipt.created_at.desc()).limit(1)).first()
            if receipt:
                return RedirectResponse(f"/expert-support/cases/{receipt.case_id}", status_code=303)
        policy_state = _expert_policy_state(s, expert_user_id)
        if _expert_is_blocked(policy_state):
            return HTMLResponse("Uzmanın yeni vaka kabulü geçici olarak kısıtlı.", status_code=409)
        if profile.availability != "AVAILABLE":
            return HTMLResponse("Uzman şu anda yeni vaka kabul etmiyor.", status_code=409)
        active_count = _expert_open_case_count(s, expert_user_id)
        capacity_limit = consultation_capacity_limit(profile)
        if active_count >= capacity_limit:
            return HTMLResponse("Uzman şu anda eş zamanlı danışmanlık sınırına ulaştığı için yeni danışmanlık talebi kabul edemiyor. Lütfen daha sonra tekrar deneyin.", status_code=409)
        if patient_id:
            patient = s.get(Patient, patient_id)
            if not patient or patient.owner_user_id != user.id:
                return HTMLResponse("Hasta kaydına erişim yok.", status_code=403)
        case = ConsultationCase(
            requester_user_id=user.id, expert_user_id=expert_user_id, patient_id=patient_id,
            specialty=profile.specialty, tooth_region=tooth_region.strip() or None,
            clinical_summary=clinical_summary.strip(), requester_opinion=requester_opinion.strip() or None,
            question=question.strip(), price_amount=profile.consultation_price,
            expert_response_deadline=now + timedelta(minutes=10),
            urgency=urgency,
        )
        s.add(case); s.flush(); s.refresh(case)
        s.add(ConsultationRequestReceipt(
            requester_user_id=user.id, expert_user_id=expert_user_id,
            request_key=normalized_request_key, payload_hash=payload_hash, case_id=case.id, created_at=now,
        ))
        _enqueue_deadline_pair(s, case.id, "EXPERT_RESPONSE", case.expert_response_deadline)
        if patient_id and selected_media_ids:
            allowed_media = s.exec(select(PatientMedia).where(
                PatientMedia.patient_id == patient_id,
                PatientMedia.owner_user_id == user.id,
                PatientMedia.id.in_(selected_media_ids),
            )).all()
            for media in allowed_media:
                s.add(ConsultationCaseMedia(case_id=case.id, patient_media_id=media.id, added_by_user_id=user.id))
        s.add(ConsultationPayment(
            case_id=case.id,
            provider="iyzico",
            amount=profile.consultation_price,
            status="NOT_STARTED" if _iyzico_enabled() else "INTEGRATION_PENDING",
        ))
        _consultation_event(s, case.id, "REQUESTED", user.id, {"deadline": case.expert_response_deadline.isoformat(), "shared_media_count": len(selected_media_ids)})
        expert_event=_record_realtime_event(s, expert_user_id, "CASE_CREATED", "consultation_case", case.id,
            {"case_id":case.id,"requester_user_id":user.id,"status":case.status,"urgency":case.urgency})
        _, notice_event, _ = _notify_user(
            s, user_id=expert_user_id, actor_user_id=user.id,
            notice_type="CONSULTATION_REQUEST", title="Yeni danışmanlık talebi",
            message=f"{user.display_name} size yeni bir danışmanlık talebi gönderdi. Yanıt süresi dolmadan talebi inceleyin.",
            related_type="consultation_case", related_id=case.id,
            dedup_key=f"consultation:{case.id}:request", target_url=f"/expert-support/cases/{case.id}",
        )
        s.commit()
    _wake_consultation_deadline_worker()
    on_loop(_publish_realtime_event, expert_event)
    if notice_event:
        on_loop(_publish_realtime_event, notice_event)
    return RedirectResponse(f"/expert-support/cases/{case.id}", status_code=303)


def _consultation_inbox_state(session: Session, case_id: int, user_id: int) -> ConsultationInboxState:
    """Return the canonical per-user case state.

    Historical deployments could create duplicate rows because the pair was not
    unique. Prefer the furthest read cursor and merge duplicate lifecycle state
    deterministically until the startup migration has consolidated old rows.
    """
    states = session.exec(select(ConsultationInboxState).where(
        ConsultationInboxState.case_id == case_id,
        ConsultationInboxState.user_id == user_id,
    ).order_by(ConsultationInboxState.id.asc())).all()
    if not states:
        state = ConsultationInboxState(case_id=case_id, user_id=user_id)
        session.add(state)
        session.flush()
        return state

    state = states[0]
    if len(states) > 1:
        read_values = [row.last_read_at for row in states if row.last_read_at]
        state.last_read_at = max(read_values) if read_values else None
        newest_state = states[-1]
        state.deleted_at = newest_state.deleted_at
        state.recover_until = newest_state.recover_until
        session.add(state)
        for duplicate in states[1:]:
            session.delete(duplicate)
        session.flush()
    return state


def _consultation_display_status(case: ConsultationCase, user_id: int, now: datetime) -> tuple[str, str]:
    if case.status == "REQUESTED":
        if now > case.expert_response_deadline:
            return "MISSED", "Kaçırılan Talep"
        return ("NEW_REQUEST", "Yeni Talep") if user_id == case.expert_user_id else ("WAITING", "Uzman Yanıtı Bekleniyor")
    if case.status == "PROPOSED":
        return ("ACTION_REQUIRED", "Süre Onayınız Bekleniyor") if user_id == case.requester_user_id else ("WAITING", "Süre Onayı Bekleniyor")
    if case.status in {"EXPERT_TIMEOUT", "PROPOSAL_EXPIRED"}:
        return "MISSED", "Kaçırılan"
    if case.status == "PROPOSAL_REJECTED":
        return "CLOSED", "Süre Onaylanmadı"
    if case.status == "REJECTED":
        return "CLOSED", "Reddedildi"
    if case.status == "WAITING_START":
        if case.consultation_start_deadline and now > case.consultation_start_deadline and not case.expert_started_at:
            return "DELAYED", "Gecikmiş"
        return "WAITING", "Başlangıç Bekleniyor"
    if case.status == "ACTIVE":
        return "ACTIVE", "Aktif"
    if case.status == "EXPERT_COMPLETED":
        return ("ACTION_REQUIRED", "Onayınız Bekleniyor") if user_id == case.requester_user_id else ("WAITING", "Hekim Onayı Bekleniyor")
    if case.status == "DISPUTE":
        return "ACTIVE", "Sorun Bildirildi"
    if case.status == "COMPLETED":
        return "HISTORY", "Tamamlandı"
    return "HISTORY", case.status.replace("_", " ").title()


def _consultation_inbox_rows(session: Session, cases: list[ConsultationCase], user_id: int, now: datetime) -> list[dict]:
    """Build inbox rows with bounded bulk queries while preserving existing display semantics."""
    if not cases:
        return []

    case_ids = [case.id for case in cases if case.id is not None]
    # Load every per-case inbox state in one query. Historical duplicate rows are
    # merged with the exact same semantics as _consultation_inbox_state(), but
    # without one SELECT per conversation.
    state_rows = session.exec(
        select(ConsultationInboxState).where(
            ConsultationInboxState.user_id == user_id,
            ConsultationInboxState.case_id.in_(case_ids),
        ).order_by(ConsultationInboxState.case_id.asc(), ConsultationInboxState.id.asc())
    ).all()
    states_by_case: dict[int, list[ConsultationInboxState]] = {}
    for state in state_rows:
        states_by_case.setdefault(state.case_id, []).append(state)

    state_by_case: dict[int, ConsultationInboxState] = {}
    state_changed = False
    for case_id in case_ids:
        states = states_by_case.get(case_id, [])
        if not states:
            state = ConsultationInboxState(case_id=case_id, user_id=user_id)
            session.add(state)
            state_by_case[case_id] = state
            state_changed = True
            continue
        state = states[0]
        if len(states) > 1:
            read_values = [row.last_read_at for row in states if row.last_read_at]
            state.last_read_at = max(read_values) if read_values else None
            newest_state = states[-1]
            state.deleted_at = newest_state.deleted_at
            state.recover_until = newest_state.recover_until
            session.add(state)
            for duplicate in states[1:]:
                session.delete(duplicate)
            state_changed = True
        state_by_case[case_id] = state
    if state_changed:
        session.flush()

    visible_cases = [case for case in cases if not state_by_case[case.id].deleted_at]
    if not visible_cases:
        return []

    visible_ids = [case.id for case in visible_cases]
    last_created_subquery = (
        select(
            ConsultationMessage.case_id.label("case_id"),
            func.max(ConsultationMessage.created_at).label("max_created_at"),
        )
        .where(ConsultationMessage.case_id.in_(visible_ids))
        .group_by(ConsultationMessage.case_id)
        .subquery()
    )
    last_message_candidates = session.exec(
        select(ConsultationMessage)
        .join(
            last_created_subquery,
            (ConsultationMessage.case_id == last_created_subquery.c.case_id)
            & (ConsultationMessage.created_at == last_created_subquery.c.max_created_at),
        )
        .where(ConsultationMessage.case_id.in_(visible_ids))
    ).all()
    last_message_by_case = {}
    for message in last_message_candidates:
        current = last_message_by_case.get(message.case_id)
        if current is None or (message.id or 0) > (current.id or 0):
            last_message_by_case[message.case_id] = message

    unread_by_case = {}
    unread_conditions = []
    for case in visible_cases:
        state = state_by_case[case.id]
        condition = (
            (ConsultationMessage.case_id == case.id)
            & (ConsultationMessage.sender_user_id != user_id)
        )
        if state.last_read_at:
            condition = condition & (ConsultationMessage.created_at > state.last_read_at)
        unread_conditions.append(condition)
    if unread_conditions:
        unread_rows = session.exec(
            select(ConsultationMessage.case_id, func.count(ConsultationMessage.id))
            .where(sa_or(*unread_conditions))
            .group_by(ConsultationMessage.case_id)
        ).all()
        unread_by_case = {case_id: int(count or 0) for case_id, count in unread_rows}
    # A fresh expert request is itself an unread inbox item even before the
    # first chat message exists. Opening that case sets last_read_at.
    for case in visible_cases:
        state = state_by_case[case.id]
        if case.status == "REQUESTED" and user_id == case.expert_user_id and not state.last_read_at:
            unread_by_case[case.id] = max(1, unread_by_case.get(case.id, 0))

    other_ids = {
        case.expert_user_id if user_id == case.requester_user_id else case.requester_user_id
        for case in visible_cases
    }
    others = session.exec(select(User).where(User.id.in_(list(other_ids)))).all() if other_ids else []
    other_by_id = {other.id: other for other in others}

    rows = []
    for case in visible_cases:
        status_key, status_label = _consultation_display_status(case, user_id, now)
        other_id = case.expert_user_id if user_id == case.requester_user_id else case.requester_user_id
        rows.append({
            "case": case,
            "state": state_by_case[case.id],
            "last_message": last_message_by_case.get(case.id),
            "unread": unread_by_case.get(case.id, 0),
            "status_key": status_key,
            "status_label": status_label,
            "other": other_by_id.get(other_id),
        })
    return rows


@app.get("/messages", response_class=HTMLResponse)
def consultation_messages_inbox(request: Request, filter: str = "all"):
    user = get_current_user(request)
    if not user:
        return RedirectResponse("/login", status_code=303)
    now = _utcnow_naive()
    with Session(engine, expire_on_commit=False) as s:
        cases = s.exec(select(ConsultationCase).where(
            (ConsultationCase.requester_user_id == user.id) | (ConsultationCase.expert_user_id == user.id)
        ).order_by(ConsultationCase.requested_at.desc())).all()
        rows = _consultation_inbox_rows(s, cases, user.id, now)
        # GET remains side-effect free; missed-event persistence belongs to
        # consultation state-transition paths.
        if filter == "unread":
            rows = [row for row in rows if row["unread"] > 0]
        elif filter == "waiting":
            rows = [row for row in rows if row["status_key"] in {"WAITING", "ACTION_REQUIRED", "NEW_REQUEST"}]
        elif filter == "missed":
            rows = [row for row in rows if row["status_key"] in {"MISSED", "DELAYED"}]
        elif filter == "history":
            rows = [row for row in rows if row["status_key"] in {"HISTORY", "CLOSED"}]
        rows.sort(key=lambda row: (
            row["status_key"] != "NEW_REQUEST",
            -(row["last_message"].created_at if row["last_message"] else row["case"].requested_at).timestamp(),
        ))
    return templates.TemplateResponse(request=request, name="messages.html", context={
        "user": user, "rows": rows, "selected_filter": filter, "now": now,
    })

@app.get("/messages/{case_id}/row", response_class=HTMLResponse)
def consultation_message_row(request: Request, case_id: int):
    """Return one inbox card for realtime insertion without reloading the inbox."""
    user = get_current_user(request)
    if not user:
        return HTMLResponse("Oturum gerekli.", status_code=401)
    now = _utcnow_naive()
    with Session(engine, expire_on_commit=False) as s:
        case = s.get(ConsultationCase, case_id)
        notification_events: list[RealtimeEvent] = []
        status_events: list[RealtimeEvent] = []
        if not case or user.id not in {case.requester_user_id, case.expert_user_id}:
            return HTMLResponse("Sohbet bulunamadı.", status_code=404)
        state = _consultation_inbox_state(s, case.id, user.id)
        if state.deleted_at:
            return HTMLResponse("Sohbet bulunamadı.", status_code=404)
        last_message = s.exec(select(ConsultationMessage).where(
            ConsultationMessage.case_id == case.id
        ).order_by(ConsultationMessage.created_at.desc(), ConsultationMessage.id.desc()).limit(1)).first()
        unread_stmt = select(func.count(ConsultationMessage.id)).where(
            ConsultationMessage.case_id == case.id,
            ConsultationMessage.sender_user_id != user.id,
        )
        if state.last_read_at:
            unread_stmt = unread_stmt.where(ConsultationMessage.created_at > state.last_read_at)
        unread = int(s.exec(unread_stmt).one() or 0)
        if case.status == "REQUESTED" and user.id == case.expert_user_id and not state.last_read_at:
            unread = max(1, unread)
        status_key, status_label = _consultation_display_status(case, user.id, now)
        other_id = case.expert_user_id if user.id == case.requester_user_id else case.requester_user_id
        row = {"case": case, "state": state, "last_message": last_message, "unread": unread,
               "status_key": status_key, "status_label": status_label, "other": s.get(User, other_id)}
        s.commit()
    return templates.TemplateResponse(request=request, name="_message_row.html", context={
        "user": user, "row": row, "now": now,
    })


@app.get("/messages/deleted", response_class=HTMLResponse)
def consultation_deleted_messages(request: Request):
    user = get_current_user(request)
    if not user:
        return RedirectResponse("/login", status_code=303)
    now = _utcnow_naive()
    with Session(engine, expire_on_commit=False) as s:
        states = s.exec(select(ConsultationInboxState).where(
            ConsultationInboxState.user_id == user.id,
            ConsultationInboxState.deleted_at != None,
        ).order_by(ConsultationInboxState.deleted_at.desc())).all()
        rows = []
        for state in states:
            if state.recover_until and state.recover_until >= now:
                case = s.get(ConsultationCase, state.case_id)
                if case:
                    other_id = case.expert_user_id if user.id == case.requester_user_id else case.requester_user_id
                    rows.append({"case": case, "state": state, "other": s.get(User, other_id)})
    return templates.TemplateResponse(request=request, name="messages_deleted.html", context={"user": user, "rows": rows, "now": now})


@app.post("/messages/{case_id}/delete")
def consultation_message_delete_for_user(request: Request, case_id: int):
    wants_json = "application/json" in request.headers.get("accept", "")
    user = get_current_user(request)
    if not user:
        return RedirectResponse("/login", status_code=303)
    now = _utcnow_naive()
    with Session(engine, expire_on_commit=False) as s:
        case = s.get(ConsultationCase, case_id)
        if not case or user.id not in {case.requester_user_id, case.expert_user_id}:
            return JSONResponse({"ok": False, "error": "Bu danışmanlık için işlem yetkiniz yok."}, status_code=403) if wants_json else HTMLResponse("Yetkisiz işlem.", status_code=403)
        state = _consultation_inbox_state(s, case.id, user.id)
        state.deleted_at = now
        state.recover_until = now + timedelta(days=7)
        s.add(state)
        _consultation_event(s, case.id, "INBOX_DELETED", user.id, {"recover_until": state.recover_until.isoformat()})
        s.commit()
    return RedirectResponse("/messages", status_code=303)


@app.post("/messages/{case_id}/restore")
def consultation_message_restore_for_user(request: Request, case_id: int):
    user = get_current_user(request)
    if not user:
        return RedirectResponse("/login", status_code=303)
    now = _utcnow_naive()
    with Session(engine, expire_on_commit=False) as s:
        case = s.get(ConsultationCase, case_id)
        if not case or user.id not in {case.requester_user_id, case.expert_user_id}:
            return HTMLResponse("Yetkisiz işlem.", status_code=403)
        if case.messages_deleted_at:
            return HTMLResponse("Bu sohbet kalıcı olarak silinmiş.", status_code=410)
        state = _consultation_inbox_state(s, case_id, user.id)
        if not state or not state.deleted_at or not state.recover_until or state.recover_until < now:
            return HTMLResponse("Bu sohbet artık geri yüklenemez.", status_code=410)
        state.deleted_at = None
        state.recover_until = None
        s.add(state)
        _consultation_event(s, case_id, "INBOX_RESTORED", user.id)
        s.commit()
    return RedirectResponse("/messages", status_code=303)


def _push_request_same_origin(request: Request) -> bool:
    origin = (request.headers.get("origin") or "").strip()
    if not origin:
        return True
    try:
        return urlparse(origin).netloc.lower() == (request.headers.get("host") or "").lower()
    except Exception:
        return False


def _valid_web_push_endpoint(endpoint: str) -> bool:
    """Reject arbitrary outbound targets; browser push capability URLs are provider-owned."""
    try:
        parsed = urlparse(endpoint)
        host = (parsed.hostname or "").lower().rstrip(".")
    except Exception:
        return False
    if parsed.scheme != "https" or not host or parsed.username or parsed.password or len(endpoint) > 4000:
        return False
    return (
        host == "fcm.googleapis.com"
        or host == "push.services.mozilla.com"
        or host.endswith(".push.services.mozilla.com")
        or host == "push.apple.com"
        or host.endswith(".push.apple.com")
    )


@app.get("/push-sw.js")
def web_push_service_worker():
    return FileResponse(
        BASE / "static" / "push-sw.js",
        media_type="application/javascript",
        headers={"Cache-Control": "no-cache", "Service-Worker-Allowed": "/"},
    )


@app.get("/account/push/config")
def account_push_config(request: Request):
    user = get_current_user(request)
    if not user:
        return JSONResponse({"ok": False}, status_code=401)
    with Session(engine) as session:
        active_count = int(session.exec(select(func.count(WebPushSubscription.id)).where(
            WebPushSubscription.user_id == user.id,
            WebPushSubscription.disabled_at == None,
        )).one() or 0)
    return {"ok": True, "configured": _web_push_configured(), "public_key": WEB_PUSH_VAPID_PUBLIC_KEY if _web_push_configured() else "", "active_count": active_count}


@app.post("/account/push/subscribe")
@offload
def account_push_subscribe(request: Request):
    user = get_current_user(request)
    if not user:
        return JSONResponse({"ok": False}, status_code=401)
    if not _push_request_same_origin(request):
        return JSONResponse({"ok": False, "error": "Geçersiz istek kaynağı."}, status_code=403)
    if not _web_push_configured():
        return JSONResponse({"ok": False, "error": "Cihaz bildirimleri henüz yapılandırılmamış."}, status_code=503)
    try:
        body = on_loop(request.json)
        endpoint = str(body.get("endpoint") or "").strip()
        keys = body.get("keys") or {}
        p256dh = str(keys.get("p256dh") or "").strip()
        auth = str(keys.get("auth") or "").strip()
    except Exception:
        return JSONResponse({"ok": False, "error": "Geçersiz abonelik verisi."}, status_code=400)
    if not _valid_web_push_endpoint(endpoint) or not p256dh or not auth:
        return JSONResponse({"ok": False, "error": "Geçersiz abonelik verisi."}, status_code=400)
    with Session(engine, expire_on_commit=False) as session:
        subscription = session.exec(select(WebPushSubscription).where(WebPushSubscription.endpoint == endpoint)).first()
        if subscription and subscription.user_id != user.id:
            # A browser can retain its PushSubscription after the previous account
            # logs out. Reuse it only when that old account/device binding is already
            # disabled; an active binding must never be silently stolen.
            if subscription.disabled_at is None:
                return JSONResponse({"ok": False, "error": "Bu cihaz aboneliği başka bir hesaba bağlı."}, status_code=409)
            subscription.user_id = user.id
        now = _utcnow_naive()
        if not subscription:
            subscription = WebPushSubscription(user_id=user.id, endpoint=endpoint, p256dh=p256dh, auth=auth)
        subscription.p256dh = p256dh
        subscription.auth = auth
        subscription.user_agent = (request.headers.get("user-agent") or "")[:500] or None
        subscription.disabled_at = None
        subscription.updated_at = now
        session.add(subscription); session.commit(); session.refresh(subscription)
        subscription_id = subscription.id
    response = JSONResponse({"ok": True})
    response.set_cookie("dai_push_subscription_id", str(subscription_id), httponly=True, secure=True, samesite="lax", max_age=31536000)
    return response


@app.post("/account/push/unsubscribe")
@offload
def account_push_unsubscribe(request: Request):
    user = get_current_user(request)
    if not user:
        return JSONResponse({"ok": False}, status_code=401)
    if not _push_request_same_origin(request):
        return JSONResponse({"ok": False}, status_code=403)
    try:
        body = on_loop(request.json); endpoint = str(body.get("endpoint") or "").strip()
    except Exception:
        endpoint = ""
    if not endpoint:
        return JSONResponse({"ok": False}, status_code=400)
    with Session(engine) as session:
        subscription = session.exec(select(WebPushSubscription).where(
            WebPushSubscription.endpoint == endpoint,
            WebPushSubscription.user_id == user.id,
        )).first()
        if subscription:
            subscription.disabled_at = _utcnow_naive(); subscription.updated_at = subscription.disabled_at
            session.add(subscription); session.commit()
    response = JSONResponse({"ok": True})
    response.delete_cookie("dai_push_subscription_id")
    return response


def _expire_seen_notifications(session: Session, user_id: int, now: Optional[datetime] = None) -> int:
    """Remove seen notification-center items from the active UI 24h after they were read."""
    current = now or _utcnow_naive()
    cutoff = current - timedelta(hours=24)
    rows = session.exec(select(AdminNotice).where(
        AdminNotice.user_id == user_id,
        AdminNotice.status == "ACTIVE",
        AdminNotice.is_read == True,
        AdminNotice.read_at != None,
        AdminNotice.read_at <= cutoff,
    )).all()
    for notice in rows:
        notice.status = "RESOLVED"
        notice.resolved_at = current
        session.add(notice)
    return len(rows)


@app.get("/account/notifications")
def account_notifications(request: Request):
    """Compact notification-center payload; messages intentionally stay separate."""
    user = get_current_user(request)
    if not user:
        return {"notifications": [], "unread_count": 0}
    with Session(engine, expire_on_commit=False) as s:
        if _expire_seen_notifications(s, user.id):
            s.commit()
        unread_count = s.exec(
            select(func.count(AdminNotice.id)).where(
                AdminNotice.user_id == user.id,
                AdminNotice.status == "ACTIVE",
                AdminNotice.is_read == False,
            )
        ).one()
        rows = s.exec(
            select(AdminNotice).where(
                AdminNotice.user_id == user.id,
                AdminNotice.status == "ACTIVE",
            ).order_by(AdminNotice.created_at.desc()).limit(20)
        ).all()
        return {
            "unread_count": unread_count,
            "notifications": [{
                "id": n.id,
                "title": n.title,
                "message": n.message,
                "notice_type": n.notice_type,
                "target_url": n.target_url,
                "is_read": bool(n.is_read),
                "created_at": n.created_at.isoformat(),
            } for n in rows],
        }


@app.post("/account/notifications/read-all")
@offload
def account_notifications_read_all(request: Request):
    """Opening the notification center marks only notices already visible at open time as seen."""
    user = get_current_user(request)
    if not user:
        return JSONResponse({"ok": False}, status_code=401)
    now = _utcnow_naive()
    try:
        body = on_loop(request.json)
    except Exception:
        body = {}
    try:
        seen_before = datetime.fromisoformat(str(body.get("seen_before") or ""))
        if seen_before.tzinfo is not None:
            seen_before = seen_before.astimezone(timezone.utc).replace(tzinfo=None)
        seen_before = min(seen_before, now)
    except (TypeError, ValueError):
        seen_before = now
    realtime_event = None
    with Session(engine, expire_on_commit=False) as s:
        rows = s.exec(select(AdminNotice).where(
            AdminNotice.user_id == user.id,
            AdminNotice.status == "ACTIVE",
            AdminNotice.is_read == False,
            AdminNotice.created_at <= seen_before,
        )).all()
        for notice in rows:
            notice.is_read = True
            if not notice.read_at:
                notice.read_at = now
            s.add(notice)
        if rows:
            realtime_event = _record_realtime_event(
                s, user.id, "NOTIFICATIONS_READ", "notification", None,
                {"unread_count": 0},
            )
        s.commit()
    if realtime_event:
        on_loop(_publish_realtime_event, realtime_event)
    return {"ok": True, "read_count": len(rows)}


@app.post("/account/notifications/{notice_id}/read")
def account_notification_read(request: Request, notice_id: int):
    user = get_current_user(request)
    if not user:
        return JSONResponse({"ok": False}, status_code=401)
    with Session(engine, expire_on_commit=False) as s:
        notice = s.get(AdminNotice, notice_id)
        if not notice or notice.user_id != user.id or notice.status != "ACTIVE":
            return JSONResponse({"ok": False}, status_code=404)
        notice.is_read = True
        if not notice.read_at:
            notice.read_at = _utcnow_naive()
        s.add(notice)
        s.commit()
    return {"ok": True}


@app.get("/account/admin-notices")
def account_admin_notices(request: Request):
    user=get_current_user(request)
    if not user: return {"notices":[]}
    with Session(engine, expire_on_commit=False) as s:
        rows=s.exec(select(AdminNotice).where(
            AdminNotice.user_id==user.id,
            AdminNotice.status=="ACTIVE",
            AdminNotice.is_read==False,
        ).order_by(AdminNotice.created_at.desc()).limit(5)).all()
        return {"notices":[{
            "id":n.id,"title":n.title,"message":n.message,
            "notice_type":n.notice_type,"target_url":n.target_url,
            "created_at":n.created_at.isoformat(),
        } for n in rows]}


@app.post("/account/admin-notices/{notice_id}/read")
def account_admin_notice_read(request: Request, notice_id: int):
    user=get_current_user(request)
    if not user: return JSONResponse({"ok":False},status_code=401)
    with Session(engine, expire_on_commit=False) as s:
        n=s.get(AdminNotice,notice_id)
        if not n or n.user_id!=user.id: return JSONResponse({"ok":False},status_code=404)
        n.is_read=True
        if not n.read_at:
            n.read_at=_utcnow_naive()
        s.add(n);s.commit()
    return {"ok":True}


@app.get("/messages/live-status")
def consultation_live_status(request: Request):
    """Lightweight polling endpoint for near-real-time inbox updates."""
    user = get_current_user(request)
    if not user:
        return {"count": 0, "latest": None}
    with Session(engine, expire_on_commit=False) as s:
        cases = s.exec(select(ConsultationCase).where(
            (ConsultationCase.requester_user_id == user.id) | (ConsultationCase.expert_user_id == user.id)
        )).all()
        total = 0
        latest = None
        latest_dt = None
        for case in cases:
            state = _consultation_inbox_state(s, case.id, user.id)
            if state.deleted_at:
                continue
            incoming = s.exec(select(ConsultationMessage).where(
                ConsultationMessage.case_id == case.id,
                ConsultationMessage.sender_user_id != user.id,
            ).order_by(ConsultationMessage.created_at.desc())).all()
            unread = [m for m in incoming if not state.last_read_at or m.created_at > state.last_read_at]
            total += len(unread)
            if unread:
                m = unread[0]
                if latest_dt is None or m.created_at > latest_dt:
                    sender = s.get(User, m.sender_user_id)
                    preview = (m.content or ("Görsel gönderildi" if m.message_type == "IMAGE" else "Yeni mesaj")).strip()
                    latest = {
                        "id": m.id, "case_id": case.id,
                        "sender": sender.display_name if sender else "Yeni mesaj",
                        "preview": preview[:90],
                        "created_at": m.created_at.isoformat(),
                    }
                    latest_dt = m.created_at
        s.commit()
    return {"count": total, "latest": latest}


def _consultation_unread_total(session: Session, user_id: int) -> int:
    """Count inbox unread items without hydrating conversation rows, users or last messages."""
    cases = session.exec(select(
        ConsultationCase.id, ConsultationCase.status, ConsultationCase.expert_user_id
    ).where(
        (ConsultationCase.requester_user_id == user_id) | (ConsultationCase.expert_user_id == user_id)
    )).all()
    if not cases:
        return 0
    case_ids = [case_id for case_id, _, _ in cases]
    state_rows = session.exec(select(ConsultationInboxState).where(
        ConsultationInboxState.user_id == user_id,
        ConsultationInboxState.case_id.in_(case_ids),
    ).order_by(ConsultationInboxState.case_id.asc(), ConsultationInboxState.id.asc())).all()
    states_by_case: dict[int, list[ConsultationInboxState]] = {}
    for state in state_rows:
        states_by_case.setdefault(state.case_id, []).append(state)

    visible_ids: list[int] = []
    last_read_by_case: dict[int, Optional[datetime]] = {}
    fresh_request_ids: set[int] = set()
    for case_id, status, expert_user_id in cases:
        states = states_by_case.get(case_id, [])
        newest = states[-1] if states else None
        if newest and newest.deleted_at:
            continue
        visible_ids.append(case_id)
        read_values = [row.last_read_at for row in states if row.last_read_at]
        last_read = max(read_values) if read_values else None
        last_read_by_case[case_id] = last_read
        if status == "REQUESTED" and expert_user_id == user_id and last_read is None:
            fresh_request_ids.add(case_id)
    if not visible_ids:
        return 0

    unread_conditions = []
    for case_id in visible_ids:
        condition = (
            (ConsultationMessage.case_id == case_id)
            & (ConsultationMessage.sender_user_id != user_id)
        )
        last_read = last_read_by_case.get(case_id)
        if last_read:
            condition = condition & (ConsultationMessage.created_at > last_read)
        unread_conditions.append(condition)
    unread_by_case: dict[int, int] = {}
    if unread_conditions:
        unread_rows = session.exec(select(
            ConsultationMessage.case_id, func.count(ConsultationMessage.id)
        ).where(sa_or(*unread_conditions)).group_by(ConsultationMessage.case_id)).all()
        unread_by_case = {case_id: int(count or 0) for case_id, count in unread_rows}
    for case_id in fresh_request_ids:
        unread_by_case[case_id] = max(1, unread_by_case.get(case_id, 0))
    return sum(unread_by_case.values())


@app.get("/messages/unread-count")
def consultation_unread_count(request: Request):
    user = get_current_user(request)
    if not user:
        return {"count": 0}
    with Session(engine, expire_on_commit=False) as s:
        total = _consultation_unread_total(s, user.id)
    return {"count": total}


@app.get("/expert-support/cases", response_class=HTMLResponse)
def expert_support_cases(request: Request):
    user = get_current_user(request)
    if not user:
        return RedirectResponse("/login", status_code=303)
    with Session(engine, expire_on_commit=False) as s:
        cases = s.exec(select(ConsultationCase).where(
            (ConsultationCase.requester_user_id == user.id) | (ConsultationCase.expert_user_id == user.id)
        ).order_by(ConsultationCase.requested_at.desc())).all()
    return templates.TemplateResponse(request=request, name="expert_cases.html", context={"user": user, "cases": cases})


def _consultation_reply_preview(message):
    labels = {"IMAGE": "Görsel", "VOICE": "Sesli mesaj", "ANNOTATION": "İşaretlenmiş görüntü"}
    return labels.get(message.message_type) or " ".join((message.content or "Mesaj").split())[:4000]


@app.get("/expert-support/cases/{case_id}", response_class=HTMLResponse)
@offload
def expert_support_case_room(request: Request, case_id: int):
    user = get_current_user(request)
    if not user:
        return RedirectResponse("/login", status_code=303)
    now = _utcnow_naive()
    with Session(engine, expire_on_commit=False) as s:
        case = s.get(ConsultationCase, case_id)
        if not case or user.id not in {case.requester_user_id, case.expert_user_id}:
            return HTMLResponse("Vaka bulunamadı.", status_code=404)
        state = _consultation_inbox_state(s, case.id, user.id)
        if state.deleted_at:
            return RedirectResponse("/messages/deleted", status_code=303)
        # Deadline mutations are owned exclusively by the durable deadline worker.
        # Rendering/prefetching a room does not prove the user viewed it.
        # The visible, focused client acknowledges its rendered message cursor.
        s.commit()
        messages = s.exec(select(ConsultationMessage).where(ConsultationMessage.case_id == case.id).order_by(ConsultationMessage.created_at)).all()
        case_media_links = s.exec(select(ConsultationCaseMedia).where(ConsultationCaseMedia.case_id == case.id).order_by(ConsultationCaseMedia.id)).all()
        shared_media = []
        if case_media_links:
            media_ids = [link.patient_media_id for link in case_media_links]
            media_by_id = {
                media.id: media
                for media in s.exec(select(PatientMedia).where(PatientMedia.id.in_(media_ids))).all()
            }
            shared_media = [
                {"link": link, "media": media_by_id[link.patient_media_id]}
                for link in case_media_links
                if link.patient_media_id in media_by_id
            ]
        patient = s.get(Patient, case.patient_id) if case.patient_id else None
        requester = s.get(User, case.requester_user_id)
        expert = s.get(User, case.expert_user_id)
        other_id = case.expert_user_id if user.id == case.requester_user_id else case.requester_user_id
        other_state = _consultation_inbox_state(s, case.id, other_id)
        other_read_at = other_state.last_read_at
        payment = s.exec(select(ConsultationPayment).where(ConsultationPayment.case_id == case.id)).first()
        review = s.exec(select(ExpertReview).where(ExpertReview.case_id == case.id)).first()
        blocked_by_me = s.exec(select(UserBlock).where(UserBlock.blocker_user_id==user.id, UserBlock.blocked_user_id==other_id)).first() is not None
        blocked_either = _users_blocked(s, user.id, other_id)
        chat_reported = _consultation_has_report(s, case)
        visible_report = s.exec(select(UserReport).where(
            UserReport.case_id==case.id,
            UserReport.reporter_user_id==other_id,
            UserReport.reported_user_id==user.id,
            UserReport.status!="CLOSED",
        ).order_by(UserReport.created_at.desc())).first()
    return templates.TemplateResponse(request=request, name="expert_case_room.html", context={
        "user": user, "case": case, "messages": messages, "requester": requester, "expert": expert, "patient": patient,
        "reply_previews": {m.id: _consultation_reply_preview(m) for m in messages},
        "start_options": EXPERT_START_OPTIONS, "now": now, "shared_media": shared_media,
        "blocked_by_me": blocked_by_me, "blocked_either": blocked_either,
        "other_read_at": other_read_at, "payment": payment, "iyzico_enabled": _iyzico_enabled(),
        "review": review, "visible_report": visible_report,
        "chat_reported": chat_reported,
        "chat_report_deadline": _utc_to_local(_consultation_retention_start(case) + timedelta(days=3)) if case.completed_at else None,
        "chat_delete_deadline": _utc_to_local(_consultation_retention_start(case) + timedelta(days=7)) if case.completed_at else None,
        "can_report_completed": bool(user.id == case.requester_user_id and case.completed_at and now <= _consultation_retention_start(case) + timedelta(days=CONSULTATION_REPORT_DAYS) and not case.messages_deleted_at),
        "upload_max_mb": CONSULTATION_UPLOAD_MAX_BYTES // (1024 * 1024),
    })


@app.get("/expert-support/cases/{case_id}/media/{case_media_id}")
def expert_support_case_media(request: Request, case_id: int, case_media_id: int):
    user = get_current_user(request)
    if not user:
        return RedirectResponse("/login", status_code=303)
    with Session(engine, expire_on_commit=False) as s:
        case = s.get(ConsultationCase, case_id)
        if not case or user.id not in {case.requester_user_id, case.expert_user_id}:
            return HTMLResponse("Yetkisiz işlem.", status_code=403)
        link = s.get(ConsultationCaseMedia, case_media_id)
        if not link or link.case_id != case.id:
            return HTMLResponse("Görsel bulunamadı.", status_code=404)
        media = s.get(PatientMedia, link.patient_media_id)
        if not media:
            return HTMLResponse("Görsel bulunamadı.", status_code=404)
        reference = media.file_path
    try:
        path = storage_ensure_local(reference)
    except FileNotFoundError:
        return HTMLResponse("Dosya bulunamadı.", status_code=404)
    return FileResponse(path, headers={"Cache-Control": "private, max-age=31536000, immutable"})


@app.post("/expert-support/cases/{case_id}/expert-response")
@offload
def expert_support_expert_response(request: Request, case_id: int, decision: str = Form(...), start_option: str = Form("NOW"), proposal_note: str = Form("")):
    wants_json = request.headers.get("x-requested-with") == "XMLHttpRequest" or "application/json" in request.headers.get("accept", "")
    user = get_current_user(request)
    if not user: return JSONResponse({"ok": False, "error": "Oturum süresi doldu."}, status_code=401) if wants_json else RedirectResponse("/login", status_code=303)
    now = _utcnow_naive()
    with Session(engine, expire_on_commit=False) as s:
        case_stmt = select(ConsultationCase).where(ConsultationCase.id == case_id)
        if engine.dialect.name == "postgresql":
            case_stmt = case_stmt.with_for_update()
        case = s.exec(case_stmt).first()
        if not case or case.expert_user_id != user.id: return JSONResponse({"ok": False, "error": "Yetkisiz işlem."}, status_code=403) if wants_json else HTMLResponse("Yetkisiz işlem.", status_code=403)
        if case.status != "REQUESTED" or now > case.expert_response_deadline: return JSONResponse({"ok": False, "error": "Talebin yanıt süresi dolmuş.", "status": case.status}, status_code=409) if wants_json else HTMLResponse("Talebin yanıt süresi dolmuş.", status_code=409)
        if decision == "REJECT":
            case.status = "REJECTED"; _consultation_event(s, case.id, "REJECTED", user.id)
            payment = s.exec(select(ConsultationPayment).where(ConsultationPayment.case_id == case.id)).first()
            if payment: _payment_cancel_or_refund(payment, now); s.add(payment)
        elif decision == "ACCEPT" and start_option in EXPERT_START_OPTIONS:
            minutes, label = EXPERT_START_OPTIONS[start_option]
            if start_option == "TODAY":
                end_of_day = now.replace(hour=23, minute=59, second=59, microsecond=0)
                minutes = max(1, int(((end_of_day - now).total_seconds() + 59) // 60))
            if start_option == "NOW":
                if _consultation_capacity_full(s, case.expert_user_id):
                    return JSONResponse({"ok": False, "error": "Uzmanın 5 aktif vaka sınırı dolu. Bir vaka tamamlandıktan sonra yeniden deneyin."}, status_code=409)
                case.status = "ACTIVE"; case.requester_accepted_at = now; case.expert_started_at = now
                payment = s.exec(select(ConsultationPayment).where(ConsultationPayment.case_id == case.id)).first()
                if payment: payment.status = "AUTHORIZATION_REQUIRED" if _iyzico_enabled() else "INTEGRATION_PENDING"; payment.updated_at = now; s.add(payment)
                _consultation_event(s, case.id, "ACCEPTED_NOW", user.id)
            else:
                case.status = "PROPOSED"; case.proposed_start_minutes = minutes; case.proposed_start_label = label
                case.proposed_at = now; case.requester_decision_deadline = now + timedelta(minutes=3)
                case.expert_proposal_note = proposal_note.strip()[:500] or None
                _consultation_event(s, case.id, "START_TIME_PROPOSED", user.id, {"minutes": minutes, "note": case.expert_proposal_note})
        else: return JSONResponse({"ok": False, "error": "Geçersiz karar.", "status": case.status}, status_code=400) if wants_json else HTMLResponse("Geçersiz karar.", status_code=400)
        s.add(case)
        notification_events = _resolve_notifications(s, user_id=case.expert_user_id, notice_type="CONSULTATION_REQUEST", related_type="consultation_case", related_id=case.id)
        notification_events.extend(_resolve_notifications(s, user_id=case.expert_user_id, notice_type="CONSULTATION_DEADLINE_WARNING", related_type="consultation_case", related_id=case.id))
        if case.status == "REJECTED":
            _, notice_event, _ = _notify_user(
                s, user_id=case.requester_user_id, actor_user_id=user.id,
                notice_type="CONSULTATION_REJECTED", title="Danışmanlık talebi yanıtlandı",
                message=f"{user.display_name} danışmanlık talebinizi kabul etmedi.",
                related_type="consultation_case", related_id=case.id,
                dedup_key=f"consultation:{case.id}:rejected", target_url=f"/expert-support/cases/{case.id}",
            )
        elif case.status == "ACTIVE":
            _, notice_event, _ = _notify_user(
                s, user_id=case.requester_user_id, actor_user_id=user.id,
                notice_type="CONSULTATION_ACCEPTED", title="Danışmanlık talebiniz kabul edildi",
                message=f"{user.display_name} danışmanlık talebinizi kabul etti. Görüşme başlatıldı.",
                related_type="consultation_case", related_id=case.id,
                dedup_key=f"consultation:{case.id}:accepted-now", target_url=f"/expert-support/cases/{case.id}",
            )
        else:
            _, notice_event, _ = _notify_user(
                s, user_id=case.requester_user_id, actor_user_id=user.id,
                notice_type="CONSULTATION_PROPOSAL", title="Uzman başlangıç süresi önerdi",
                message=f"{user.display_name} danışmanlık için {case.proposed_start_label or 'bir başlangıç süresi'} önerdi. Onayınız bekleniyor.",
                related_type="consultation_case", related_id=case.id,
                dedup_key=f"consultation:{case.id}:proposal:{case.proposed_at.isoformat() if case.proposed_at else ''}", target_url=f"/expert-support/cases/{case.id}",
            )
        if notice_event:
            notification_events.append(notice_event)
        notification_events.extend(_sync_expert_capacity(s, case.expert_user_id, actor_user_id=user.id))
        realtime_events = _record_case_status_realtime_events(s, case)
        if case.status == "PROPOSED" and case.requester_decision_deadline:
            _enqueue_deadline_pair(s, case.id, "PROPOSAL", case.requester_decision_deadline)
        s.commit()
        status = case.status
        response_state = _case_status_realtime_payload(case, user.id)
        socket_state = _case_status_socket_payload(case)
    if status == "PROPOSED":
        _wake_consultation_deadline_worker()
    on_loop(consultation_socket_hub.broadcast, case_id, socket_state)
    for realtime_event in realtime_events:
        on_loop(_publish_realtime_event, realtime_event)
    for notification_event in notification_events:
        on_loop(_publish_realtime_event, notification_event)
    if wants_json:
        return JSONResponse({"ok": True, **response_state})
    return RedirectResponse(f"/expert-support/cases/{case_id}", status_code=303)


@app.post("/expert-support/cases/{case_id}/proposal")
@offload
def expert_support_proposal_decision(request: Request, case_id: int, decision: str = Form(...)):
    wants_json = request.headers.get("x-requested-with") == "XMLHttpRequest" or "application/json" in request.headers.get("accept", "")
    user = get_current_user(request)
    if not user: return JSONResponse({"ok": False, "error": "Oturum süresi doldu."}, status_code=401) if wants_json else RedirectResponse("/login", status_code=303)
    now = _utcnow_naive()
    with Session(engine, expire_on_commit=False) as s:
        case_stmt = select(ConsultationCase).where(ConsultationCase.id == case_id)
        if engine.dialect.name == "postgresql":
            case_stmt = case_stmt.with_for_update()
        case = s.exec(case_stmt).first()
        if not case or case.requester_user_id != user.id: return JSONResponse({"ok": False, "error": "Yetkisiz işlem."}, status_code=403) if wants_json else HTMLResponse("Yetkisiz işlem.", status_code=403)
        if case.status != "PROPOSED" or not case.requester_decision_deadline or now > case.requester_decision_deadline: return JSONResponse({"ok": False, "error": "Süre önerisinin onay süresi dolmuş.", "status": case.status}, status_code=409) if wants_json else HTMLResponse("Süre önerisinin onay süresi dolmuş.", status_code=409)
        rejected = decision != "ACCEPT"
        if not rejected:
            if _consultation_capacity_full(s, case.expert_user_id):
                return JSONResponse({"ok": False, "error": "Uzmanın 5 aktif vaka sınırı dolu. Bir vaka tamamlandıktan sonra yeniden deneyin."}, status_code=409)
            case.status = "WAITING_START"; case.requester_accepted_at = now
            case.consultation_start_deadline = now + timedelta(minutes=case.proposed_start_minutes or 0)
            payment = s.exec(select(ConsultationPayment).where(ConsultationPayment.case_id == case.id)).first()
            if payment: payment.status = "AUTHORIZATION_REQUIRED" if _iyzico_enabled() else "INTEGRATION_PENDING"; payment.updated_at = now; s.add(payment)
            _consultation_event(s, case.id, "PROPOSAL_ACCEPTED", user.id, {"start_deadline": case.consultation_start_deadline.isoformat()})
        else:
            case.status = "PROPOSAL_REJECTED"; _consultation_event(s, case.id, "PROPOSAL_REJECTED", user.id)
            payment = s.exec(select(ConsultationPayment).where(ConsultationPayment.case_id == case.id)).first()
            if payment: _payment_cancel_or_refund(payment, now); s.add(payment)
        s.add(case)
        notification_events = _resolve_notifications(s, user_id=case.requester_user_id, notice_type="CONSULTATION_PROPOSAL", related_type="consultation_case", related_id=case.id)
        notification_events.extend(_resolve_notifications(s, user_id=case.requester_user_id, notice_type="CONSULTATION_DEADLINE_WARNING", related_type="consultation_case", related_id=case.id))
        if rejected:
            notice_type, notice_title, notice_message = "CONSULTATION_PROPOSAL_REJECTED", "Başlangıç önerisi reddedildi", f"{user.display_name} önerdiğiniz başlangıç süresini kabul etmedi."
        else:
            notice_type, notice_title, notice_message = "CONSULTATION_PROPOSAL_ACCEPTED", "Başlangıç önerisi kabul edildi", f"{user.display_name} önerdiğiniz başlangıç süresini kabul etti."
        _, notice_event, _ = _notify_user(
            s, user_id=case.expert_user_id, actor_user_id=user.id,
            notice_type=notice_type, title=notice_title, message=notice_message,
            related_type="consultation_case", related_id=case.id,
            dedup_key=f"consultation:{case.id}:proposal-decision:{case.status}", target_url=f"/expert-support/cases/{case.id}",
        )
        if notice_event:
            notification_events.append(notice_event)
        notification_events.extend(_sync_expert_capacity(s, case.expert_user_id, actor_user_id=user.id))
        realtime_events = _record_case_status_realtime_events(s, case)
        if not rejected and case.consultation_start_deadline:
            _enqueue_deadline_pair(s, case.id, "START", case.consultation_start_deadline)
        s.commit(); status=case.status; patient_id=case.patient_id; response_state=_case_status_realtime_payload(case, user.id); socket_state=_case_status_socket_payload(case)
    if not rejected:
        _wake_consultation_deadline_worker()
    on_loop(consultation_socket_hub.broadcast, case_id, {**socket_state, 'rejected_by_requester': rejected})
    for realtime_event in realtime_events:
        on_loop(_publish_realtime_event, realtime_event)
    for notification_event in notification_events:
        on_loop(_publish_realtime_event, notification_event)
    if wants_json:
        return JSONResponse({"ok": True, **response_state, "redirect_url": (f"/expert-support?patient_id={patient_id}" if patient_id else "/expert-support") if rejected else None})
    if rejected: return RedirectResponse(f"/expert-support?patient_id={patient_id}" if patient_id else "/expert-support", status_code=303)
    return RedirectResponse(f"/expert-support/cases/{case_id}", status_code=303)


def _prepare_consultation_attachment(raw: bytes, filename: str, *, max_bytes: int, max_pixels: int):
    """Shared web/native file signature check and clinical-image metadata sanitizer."""
    suffix = Path(filename or "").suffix.lower()
    content_types = {
        ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png", ".webp": "image/webp",
        ".pdf": "application/pdf", ".m4a": "audio/mp4", ".mp3": "audio/mpeg",
        ".wav": "audio/wav", ".ogg": "audio/ogg",
    }
    content_type = content_types.get(suffix)
    if content_type is None:
        raise HTTPException(status_code=415, detail="Desteklenmeyen ek türü.")
    if not raw:
        raise HTTPException(status_code=400, detail="Dosya boş.")
    if len(raw) > max_bytes:
        raise HTTPException(status_code=413, detail="Dosya boyut sınırını aşıyor.")
    if suffix in {".jpg", ".jpeg", ".png", ".webp"}:
        try:
            with tempfile.TemporaryDirectory(prefix="dai-consultation-") as directory:
                staged = Path(directory) / ("attachment" + suffix)
                staged.write_bytes(raw)
                sanitize_clinical_media_image(staged, suffix, max_pixels)
                clean = staged.read_bytes()
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        if not clean or len(clean) > max_bytes:
            raise HTTPException(status_code=413, detail="Temizlenmiş görüntü dosyası boyut sınırını aşıyor.")
        return clean, suffix, content_type
    signatures = {
        ".pdf": raw.startswith(b"%PDF-"),
        ".wav": len(raw) >= 12 and raw.startswith(b"RIFF") and raw[8:12] == b"WAVE",
        ".ogg": raw.startswith(b"OggS"),
        ".m4a": len(raw) >= 12 and raw[4:8] == b"ftyp",
        ".mp3": raw.startswith(b"ID3") or (len(raw) >= 2 and raw[0] == 0xFF and raw[1] & 0xE0 == 0xE0),
    }
    if not signatures.get(suffix, False):
        raise HTTPException(status_code=422, detail="Dosya içeriği seçilen ek türüyle eşleşmiyor.")
    return raw, suffix, content_type


@app.post("/expert-support/cases/{case_id}/media-message")
@offload
def expert_support_media_message(request: Request, case_id: int, file: UploadFile = File(...), reply_to_message_id: Optional[int] = Form(None), client_message_id: str = Form(""), content: Optional[str] = Form(None)):
    wants_json = request.headers.get("x-requested-with") == "fetch" or "application/json" in request.headers.get("accept", "")
    def upload_error(message: str, status_code: int = 400):
        return JSONResponse({"ok": False, "error": message}, status_code=status_code) if wants_json else RedirectResponse(f"/expert-support/cases/{case_id}?upload_error={quote_plus(message)}", status_code=303)
    user = get_current_user(request)
    if not user:
        return JSONResponse({"ok": False, "error": "Oturum gerekli."}, status_code=401) if wants_json else RedirectResponse("/login", status_code=303)
    status_events: list[RealtimeEvent] = []
    notification_events: list[RealtimeEvent] = []
    try:
        client_key = _normalize_consultation_client_message_id(client_message_id)
    except HTTPException as exc:
        return upload_error(str(exc.detail), exc.status_code)
    # Optional native caption: text and attachment travel as one message.
    # Empty/absent keeps the legacy filename-content behavior untouched.
    caption_text = (content or "").strip()
    if len(caption_text) > 4000:
        return upload_error("Ek mesajı 4000 karakteri aşamaz.", 400)
    if caption_text and _contains_profanity(caption_text):
        return upload_error("Mesaj içerik filtresine takıldı.", 422)
    with Session(engine, expire_on_commit=False) as s:
        case = _locked_consultation_case(s, case_id)
        if not case or user.id not in {case.requester_user_id, case.expert_user_id} or case.messages_deleted_at:
            return upload_error("Bu vakaya dosya gönderilemez.", 404)
        latest_inbox_state = s.exec(
            select(ConsultationInboxState)
            .where(ConsultationInboxState.case_id == case.id, ConsultationInboxState.user_id == user.id)
            .order_by(ConsultationInboxState.id.desc())
        ).first()
        if latest_inbox_state and latest_inbox_state.deleted_at:
            return upload_error("Önce görüşmeyi geri yükleyin.", 404)
        other_id = case.expert_user_id if user.id == case.requester_user_id else case.requester_user_id
        if _users_blocked(s, user.id, other_id):
            return upload_error("Bu kullanıcıyla mesajlaşma engellenmiş.", 403)
        # Uploads can take seconds on R2. Do not reserve a PostgreSQL pool slot
        # while reading or publishing the payload; revalidate under a row lock
        # immediately before recording the message.
        s.close()
        raw = file.file.read(CONSULTATION_UPLOAD_MAX_BYTES + 1)
        max_pixels = getattr(
            getattr(request, "state", None),
            "_dai_consultation_attachment_max_pixels",
            MAX_CLINICAL_IMAGE_PIXELS,
        )
        try:
            raw, suffix, content_type = _prepare_consultation_attachment(
                raw, file.filename or "", max_bytes=CONSULTATION_UPLOAD_MAX_BYTES,
                max_pixels=max_pixels,
            )
        except HTTPException as exc:
            return upload_error(str(exc.detail), exc.status_code)
        safe_filename = Path(file.filename or "").name[:180] or ("attachment" + suffix)
        kind = "VOICE" if suffix in {".m4a", ".mp3", ".wav", ".ogg"} else ("IMAGE" if suffix in {".jpg", ".jpeg", ".png", ".webp"} else "FILE")
        # Check a completed upload before writing another object. The second
        # check below closes the race with another request using the same key.
        case_query = select(ConsultationCase).where(ConsultationCase.id == case_id)
        if engine.dialect.name == "postgresql":
            case_query = case_query.with_for_update()
        case = s.exec(case_query).first()
        if not case or user.id not in {case.requester_user_id, case.expert_user_id} or case.messages_deleted_at:
            return upload_error("Bu vakaya dosya gönderilemez.", 404)
        other_id = case.expert_user_id if user.id == case.requester_user_id else case.requester_user_id
        if _users_blocked(s, user.id, other_id):
            return upload_error("Bu kullanıcıyla mesajlaşma engellenmiş.", 403)
        if reply_to_message_id:
            replied = s.get(ConsultationMessage, reply_to_message_id)
            if not replied or replied.case_id != case.id:
                reply_to_message_id = None
        payload_hash = _consultation_message_payload_hash(
            case.id, user.id, kind, safe_filename, reply_to_message_id, raw,
            caption=caption_text,
        )
        if client_key:
            replay, replay_error = _consultation_message_receipt_replay(
                s, case, user.id, client_key, payload_hash,
            )
            if replay_error:
                message, status_code = replay_error
                return upload_error(message, status_code)
            if replay:
                return JSONResponse({"ok": True, "message": replay, "replayed": True}) if wants_json else RedirectResponse(f"/expert-support/cases/{case_id}", status_code=303)
        if case.status not in {"ACTIVE", "WAITING_START", "EXPERT_COMPLETED", "DISPUTE"}:
            return upload_error("Bu vakaya dosya gönderilemez.", 409)
        now = _utcnow_naive()
        if case.status == "WAITING_START" and user.id == case.requester_user_id and case.consultation_start_deadline and now < case.consultation_start_deadline:
            return upload_error("Uzmanın belirttiği başlangıç süresi henüz dolmadı.", 423)
        s.close()
        case_dir = UPLOAD_DIR / "consultations" / str(case.id)
        case_dir.mkdir(parents=True, exist_ok=True)
        stored = f"{secrets.token_hex(16)}{suffix}"
        path = case_dir / stored
        try:
            storage_write_bytes(path, raw, content_type=content_type)
        except (OSError, ObjectStorageError):
            path.unlink(missing_ok=True)
            return upload_error("Dosya yüklenemedi. Lütfen tekrar deneyin.")
        try:
            case_query = select(ConsultationCase).where(ConsultationCase.id == case_id)
            if engine.dialect.name == "postgresql":
                case_query = case_query.with_for_update()
            case = s.exec(case_query).first()
            now = _utcnow_naive()
            if not case or user.id not in {case.requester_user_id, case.expert_user_id} or case.messages_deleted_at:
                s.rollback(); s.close()
                storage_delete(path)
                return upload_error("Bu vakaya dosya gönderilemez.", 404)
            latest_inbox_state = s.exec(
                select(ConsultationInboxState)
                .where(ConsultationInboxState.case_id == case.id, ConsultationInboxState.user_id == user.id)
                .order_by(ConsultationInboxState.id.desc())
            ).first()
            if latest_inbox_state and latest_inbox_state.deleted_at:
                s.rollback(); s.close()
                storage_delete(path)
                return upload_error("Önce görüşmeyi geri yükleyin.", 404)
            other_id = case.expert_user_id if user.id == case.requester_user_id else case.requester_user_id
            if _users_blocked(s, user.id, other_id):
                s.rollback(); s.close()
                storage_delete(path)
                return upload_error("Bu kullanıcıyla mesajlaşma engellenmiş.", 403)
            if reply_to_message_id:
                replied = s.get(ConsultationMessage, reply_to_message_id)
                if not replied or replied.case_id != case.id:
                    reply_to_message_id = None
            payload_hash = _consultation_message_payload_hash(
                case.id, user.id, kind, safe_filename, reply_to_message_id, raw,
                caption=caption_text,
            )
            if client_key:
                replay, replay_error = _consultation_message_receipt_replay(
                    s, case, user.id, client_key, payload_hash,
                )
                if replay_error:
                    message, status_code = replay_error
                    s.rollback(); s.close()
                    storage_delete(path)
                    return upload_error(message, status_code)
                if replay:
                    s.rollback(); s.close()
                    storage_delete(path)
                    return JSONResponse({"ok": True, "message": replay, "replayed": True}) if wants_json else RedirectResponse(f"/expert-support/cases/{case_id}", status_code=303)
            if case.status not in {"ACTIVE", "WAITING_START", "EXPERT_COMPLETED", "DISPUTE"}:
                s.rollback(); s.close()
                storage_delete(path)
                return upload_error("Bu vakaya dosya gönderilemez.", 409)
            if case.status == "WAITING_START" and user.id == case.requester_user_id and case.consultation_start_deadline and now < case.consultation_start_deadline:
                s.rollback(); s.close()
                storage_delete(path)
                return upload_error("Uzmanın belirttiği başlangıç süresi henüz dolmadı.", 423)
            if case.status == "WAITING_START" and user.id == case.requester_user_id:
                case.status = "ACTIVE"; _consultation_event(s, case.id, "REQUESTER_STARTED_AFTER_DEADLINE", user.id); s.add(case)
                notification_events.extend(_resolve_notifications(s, user_id=case.expert_user_id, notice_type="CONSULTATION_DEADLINE_WARNING", related_type="consultation_case", related_id=case.id))
                status_events.extend(_record_case_status_realtime_events(s, case))
            message = ConsultationMessage(case_id=case.id, sender_user_id=user.id, message_type=kind, content=caption_text or safe_filename, media_path=str(path), reply_to_message_id=reply_to_message_id)
            s.add(message)
            if user.id == case.expert_user_id and case.expert_started_at is None:
                case.expert_started_at = now
                if case.status == "WAITING_START":
                    case.status = "ACTIVE"
                    notification_events.extend(_resolve_notifications(s, user_id=case.expert_user_id, notice_type="CONSULTATION_DEADLINE_WARNING", related_type="consultation_case", related_id=case.id))
                    status_events.extend(_record_case_status_realtime_events(s, case))
                _consultation_event(s, case.id, "EXPERT_FIRST_RESPONSE", user.id); s.add(case)
            _consultation_event(s, case.id, "MEDIA_SENT", user.id, {"type": kind})
            s.flush()
            if client_key:
                s.add(ConsultationMessageReceipt(
                    case_id=case.id, sender_user_id=user.id, client_message_id=client_key,
                    payload_hash=payload_hash, message_id=message.id,
                ))
            sender=s.get(User,user.id)
            realtime_events=_record_message_realtime_events(s,case,message,sender)
            s.commit(); s.refresh(message)
            payload={"type":"message","message":_consultation_message_payload(case,message,client_key)}
        except Exception:
            s.rollback(); s.close()
            storage_delete(path)
            raise
    on_loop(consultation_socket_hub.broadcast, case_id, payload)
    for realtime_event in status_events + realtime_events:
        on_loop(_publish_realtime_event, realtime_event)
    for notification_event in notification_events:
        on_loop(_publish_realtime_event, notification_event)
    return JSONResponse({"ok": True, "message": payload["message"]}) if wants_json else RedirectResponse(f"/expert-support/cases/{case_id}", status_code=303)


@app.get("/expert-support/cases/{case_id}/message-media/{message_id}")
def expert_support_message_media(request: Request, case_id: int, message_id: int):
    user = get_current_user(request)
    if not user:
        return RedirectResponse("/login", status_code=303)
    with Session(engine, expire_on_commit=False) as s:
        case = s.get(ConsultationCase, case_id)
        msg = s.get(ConsultationMessage, message_id)
        if (
            not case or not msg or msg.case_id != case.id
            or user.id not in {case.requester_user_id, case.expert_user_id}
            or case.messages_deleted_at or not msg.media_path
        ):
            return HTMLResponse("Dosya bulunamadı.", status_code=404)
        inbox_state = s.exec(
            select(ConsultationInboxState)
            .where(ConsultationInboxState.case_id == case.id, ConsultationInboxState.user_id == user.id)
            .order_by(ConsultationInboxState.id.desc())
        ).first()
        if inbox_state and inbox_state.deleted_at:
            return HTMLResponse("Dosya bulunamadı.", status_code=404)
        reference = msg.media_path
    try:
        path = storage_ensure_local(reference)
    except FileNotFoundError:
        return HTMLResponse("Dosya bulunamadı.", status_code=404)
    return FileResponse(path, headers={
        "Cache-Control": "private, no-store", "Pragma": "no-cache",
        "Vary": "Cookie", "X-Content-Type-Options": "nosniff",
    })


@app.post("/expert-support/cases/{case_id}/annotate/{message_id}")
def expert_support_annotate_message(request: Request, case_id: int, message_id: int, annotation_json: str = Form(...)):
    user = get_current_user(request)
    if not user:
        return RedirectResponse("/login", status_code=303)
    if len(annotation_json) > 100000:
        return HTMLResponse("İşaretleme verisi çok büyük.", status_code=400)
    with Session(engine, expire_on_commit=False) as s:
        case = _locked_consultation_case(s, case_id)
        original = s.get(ConsultationMessage, message_id)
        if not case or not original or original.case_id != case.id or user.id not in {case.requester_user_id, case.expert_user_id} or original.message_type != "IMAGE":
            return HTMLResponse("Bu görüntü işaretlenemez.", status_code=403)
        if case.messages_deleted_at or case.status not in {"ACTIVE", "WAITING_START", "EXPERT_COMPLETED", "DISPUTE"}:
            return HTMLResponse("Bu danışmanlık mesajlaşmaya kapalı.", status_code=409)
        s.add(ConsultationMessage(case_id=case.id, sender_user_id=user.id, message_type="ANNOTATION", content="Görüntü işaretlemesi", original_media_path=original.media_path, annotation_json=annotation_json, reply_to_message_id=original.id))
        _consultation_event(s, case.id, "IMAGE_ANNOTATED", user.id)
        s.commit()
    return RedirectResponse(f"/expert-support/cases/{case_id}", status_code=303)


PROFANITY_PATTERNS = [
    r"\bam+k\b", r"\ba[mn]ına\s*koy", r"\bsik(?:er|eyim|iyim|ik|iş|mek)?\b",
    r"\bsiktir\b", r"\borospu\b", r"\bpiç\b", r"\bgöt\b", r"\byarrak\b",
    r"\bam(?:cık|cik)\b", r"\bpezevenk\b", r"\bkahpe\b",
]

def _contains_profanity(value: str) -> bool:
    normalized=value.casefold().replace("ı","i")
    return any(re.search(pattern, normalized, flags=re.IGNORECASE) for pattern in PROFANITY_PATTERNS)

def _users_blocked(session: Session, a: int, b: int) -> bool:
    return session.exec(select(UserBlock).where(
        ((UserBlock.blocker_user_id==a)&(UserBlock.blocked_user_id==b)) |
        ((UserBlock.blocker_user_id==b)&(UserBlock.blocked_user_id==a))
    )).first() is not None

@app.post("/expert-support/cases/{case_id}/block")
def consultation_block_user(request: Request, case_id: int):
    user=get_current_user(request)
    if not user:return RedirectResponse("/login",status_code=303)
    with Session(engine, expire_on_commit=False) as s:
        case=s.get(ConsultationCase,case_id)
        if not case or not _support_case_is_selectable(s,case,user.id):return HTMLResponse("Bu görüşme henüz bildirim yapılabilecek bir mesajlaşma içermiyor.",status_code=403)
        other=case.expert_user_id if user.id==case.requester_user_id else case.requester_user_id
        existing=s.exec(select(UserBlock).where(UserBlock.blocker_user_id==user.id,UserBlock.blocked_user_id==other)).first()
        if not existing:s.add(UserBlock(blocker_user_id=user.id,blocked_user_id=other))
        _consultation_event(s,case.id,"USER_BLOCKED",user.id,{"blocked_user_id":other});s.commit()
    return RedirectResponse(f"/expert-support/cases/{case_id}?blocked=1",status_code=303)

@app.post("/expert-support/cases/{case_id}/unblock")
def consultation_unblock_user(request: Request, case_id: int):
    user=get_current_user(request)
    if not user:return RedirectResponse("/login",status_code=303)
    with Session(engine, expire_on_commit=False) as s:
        case=s.get(ConsultationCase,case_id)
        if not case or user.id not in {case.requester_user_id,case.expert_user_id}:return HTMLResponse("Yetkisiz işlem.",status_code=403)
        other=case.expert_user_id if user.id==case.requester_user_id else case.requester_user_id
        row=s.exec(select(UserBlock).where(UserBlock.blocker_user_id==user.id,UserBlock.blocked_user_id==other)).first()
        if row:s.delete(row)
        _consultation_event(s,case.id,"USER_UNBLOCKED",user.id,{"blocked_user_id":other});s.commit()
    return RedirectResponse(f"/expert-support/cases/{case_id}",status_code=303)

@app.post("/expert-support/cases/{case_id}/report")
@offload
def consultation_report_user(request: Request, case_id: int, reason: str = Form(...), detail: str = Form("")):
    user=get_current_user(request)
    if not user:return RedirectResponse("/login",status_code=303)
    allowed={"HARASSMENT","PROFANITY","SPAM","INAPPROPRIATE","OTHER"}
    if reason not in allowed:return HTMLResponse("Geçersiz bildirim nedeni.",status_code=400)
    realtime_event=None;admin_events=[]
    wants_json=request.headers.get("x-requested-with")=="XMLHttpRequest" or "application/json" in request.headers.get("accept","")
    with Session(engine, expire_on_commit=False) as s:
        stmt=select(ConsultationCase).where(ConsultationCase.id==case_id)
        if engine.dialect.name=="postgresql":stmt=stmt.with_for_update()
        case=s.exec(stmt).first()
        if not case or not _support_case_is_selectable(s,case,user.id):return HTMLResponse("Bu görüşme henüz bildirim yapılabilecek bir mesajlaşma içermiyor.",status_code=403)
        if case.messages_deleted_at:return HTMLResponse("Bu sohbet kalıcı olarak silinmiş.",status_code=410)
        if case.status=="COMPLETED" and (user.id!=case.requester_user_id or not case.completed_at or _utcnow_naive() > _consultation_retention_start(case) + timedelta(days=CONSULTATION_REPORT_DAYS)):
            return HTMLResponse("Tamamlanan danışmanlık için sorun bildirme süresi 3 gündür ve yalnız gönderen hekime açıktır.",status_code=409)
        other=case.expert_user_id if user.id==case.requester_user_id else case.requester_user_id
        existing=s.exec(select(UserReport).where(UserReport.case_id==case.id,UserReport.reporter_user_id==user.id,UserReport.status!="CLOSED")).first()
        if existing:
            if wants_json:return JSONResponse({"ok":True,"report_id":existing.id,"case_id":case.id,"already_reported":True})
            return RedirectResponse(f"/expert-support/cases/{case_id}?reported=1",status_code=303)
        report=UserReport(reporter_user_id=user.id,reported_user_id=other,case_id=case.id,reason=reason,detail=detail.strip()[:1000] or None)
        s.add(report);s.flush()
        report_ticket=SupportTicket(user_id=user.id,subject=f"Uzman bildiriminiz · Vaka #{case.id}",message=report.detail or "Ek açıklama yok.",case_id=case.id,source_type="REPORT",source_id=report.id,status="OPEN",created_at=report.created_at,updated_at=report.created_at)
        s.add(report_ticket);s.flush()
        _consultation_event(s,case.id,"USER_REPORTED",user.id,{"reported_user_id":other,"reason":reason})
        # In-chat reports are visible to the other participant, but the private
        # reason/detail stays admin-only. Menu support tickets never create this event.
        realtime_event=_record_realtime_event(s,other,"CASE_REPORT_CREATED","consultation_case",case.id,{"case_id":case.id,"report_id":report.id,"message":"Karşı taraf bu görüşmeyle ilgili bir sorun bildirdi."})
        admins=s.exec(select(User).where(User.role=="ADMIN",User.is_active==True)).all()
        for admin in admins:admin_events.append(_record_realtime_event(s,admin.id,"USER_REPORT_CREATED","user_report",report.id,{"report_id":report.id,"case_id":case.id,"reporter_user_id":user.id,"status":"OPEN","requires_fragment":True}))
        s.commit()
    if realtime_event:on_loop(_publish_realtime_event, realtime_event)
    for event in admin_events:on_loop(_publish_realtime_event, event)
    if wants_json:return JSONResponse({"ok":True,"report_id":report.id,"case_id":case.id})
    return RedirectResponse(f"/expert-support/cases/{case_id}?reported=1",status_code=303)

@app.post("/expert-support/cases/{case_id}/message")
@offload
def expert_support_message(request: Request, case_id: int, content: str = Form(...), reply_to_message_id: Optional[int] = Form(None), client_message_id: str = Form("")):
    wants_json = "application/json" in request.headers.get("accept", "") or request.headers.get("x-requested-with") == "XMLHttpRequest"
    user = get_current_user(request)
    if not user:
        return RedirectResponse("/login", status_code=303)
    text_value = content.strip()
    if not text_value:
        if wants_json: return JSONResponse({"ok": False, "error": "Boş mesaj gönderilemez."}, status_code=400)
        return RedirectResponse(f"/expert-support/cases/{case_id}?send_error={quote_plus('Boş mesaj gönderilemez.')}", status_code=303)
    if len(text_value) > 4000:
        if wants_json: return JSONResponse({"ok": False, "error": "Mesaj 4000 karakteri aşamaz."}, status_code=400)
        return RedirectResponse(f"/expert-support/cases/{case_id}?send_error={quote_plus('Mesaj 4000 karakteri aşamaz.')}", status_code=303)
    try:
        client_key = _normalize_consultation_client_message_id(client_message_id)
    except HTTPException as exc:
        if wants_json: return JSONResponse({"ok": False, "error": str(exc.detail)}, status_code=exc.status_code)
        return RedirectResponse(f"/expert-support/cases/{case_id}?send_error={quote_plus(str(exc.detail))}", status_code=303)
    payload_hash = _consultation_message_payload_hash(
        case_id, user.id, "TEXT", text_value, reply_to_message_id,
    )
    now = _utcnow_naive()
    with Session(engine, expire_on_commit=False) as s:
        case = _locked_consultation_case(s, case_id)
        notification_events: list[RealtimeEvent] = []
        status_events: list[RealtimeEvent] = []
        if not case or user.id not in {case.requester_user_id, case.expert_user_id}:
            return HTMLResponse("Yetkisiz işlem.", status_code=403)
        if case.messages_deleted_at:
            if wants_json: return JSONResponse({"ok": False, "error": "Bu görüşmenin mesajları artık saklanmıyor."}, status_code=410)
            return RedirectResponse(f"/expert-support/cases/{case_id}?send_error={quote_plus('Bu görüşmenin mesajları artık saklanmıyor.')}", status_code=303)
        if client_key:
            replay, replay_error = _consultation_message_receipt_replay(
                s, case, user.id, client_key, payload_hash,
            )
            if replay_error:
                message, status_code = replay_error
                if wants_json: return JSONResponse({"ok": False, "error": message}, status_code=status_code)
                return RedirectResponse(f"/expert-support/cases/{case_id}?send_error={quote_plus(message)}", status_code=303)
            if replay:
                return JSONResponse({"ok": True, "message": replay, "replayed": True}) if wants_json else RedirectResponse(f"/expert-support/cases/{case_id}", status_code=303)
        if case.status not in {"ACTIVE", "WAITING_START", "EXPERT_COMPLETED", "DISPUTE"}:
            if wants_json: return JSONResponse({"ok": False, "error": "Bu danışmanlık şu anda mesajlaşmaya açık değil."}, status_code=409)
            return RedirectResponse(f"/expert-support/cases/{case_id}?send_error={quote_plus('Bu vaka mesajlaşmaya açık değil.')}", status_code=303)
        # Bekleme süresinde uzman görüşmeyi erken başlatabilir; gönderen hekim süre dolmadan yazamaz.
        if case.status == "WAITING_START" and user.id == case.requester_user_id and case.consultation_start_deadline and now < case.consultation_start_deadline:
            remaining = max(1, int((case.consultation_start_deadline - now).total_seconds()))
            if wants_json: return JSONResponse({"ok": False, "error": "Uzmanın belirttiği başlangıç süresi henüz dolmadı.", "remaining_seconds": remaining}, status_code=423)
            return RedirectResponse(f"/expert-support/cases/{case_id}?send_error={quote_plus('Uzmanın belirttiği başlangıç süresi henüz dolmadı.')}", status_code=303)
        if case.status == "WAITING_START" and user.id == case.requester_user_id and (not case.consultation_start_deadline or now >= case.consultation_start_deadline):
            case.status = "ACTIVE"
            _consultation_event(s, case.id, "REQUESTER_STARTED_AFTER_DEADLINE", user.id)
            s.add(case)
            notification_events.extend(_resolve_notifications(s, user_id=case.expert_user_id, notice_type="CONSULTATION_DEADLINE_WARNING", related_type="consultation_case", related_id=case.id))
            status_events.extend(_record_case_status_realtime_events(s, case))
        other_id = case.expert_user_id if user.id == case.requester_user_id else case.requester_user_id
        if _users_blocked(s, user.id, other_id):
            if wants_json: return JSONResponse({"ok": False, "error": "Bu kullanıcıyla mesajlaşma engellenmiş."}, status_code=403)
            return RedirectResponse(f"/expert-support/cases/{case_id}?send_error={quote_plus('Bu kullanıcıyla mesajlaşma engellenmiş.')}", status_code=303)
        if _contains_profanity(text_value):
            _consultation_event(s, case.id, "PROFANITY_BLOCKED", user.id)
            s.commit()
            if wants_json: return JSONResponse({"ok": False, "error": "Mesaj içerik filtresine takıldı."}, status_code=422)
            return RedirectResponse(f"/expert-support/cases/{case_id}?moderation=profanity", status_code=303)
        if reply_to_message_id:
            replied = s.get(ConsultationMessage, reply_to_message_id)
            if not replied or replied.case_id != case.id:
                reply_to_message_id = None
        message = ConsultationMessage(case_id=case.id, sender_user_id=user.id, content=text_value, reply_to_message_id=reply_to_message_id)
        s.add(message)
        s.flush()
        if client_key:
            s.add(ConsultationMessageReceipt(
                case_id=case.id, sender_user_id=user.id, client_message_id=client_key,
                payload_hash=payload_hash, message_id=message.id,
            ))
        if user.id == case.expert_user_id and case.expert_started_at is None:
            case.expert_started_at = now
            if case.status == "WAITING_START":
                case.status = "ACTIVE"
                notification_events.extend(_resolve_notifications(s, user_id=case.expert_user_id, notice_type="CONSULTATION_DEADLINE_WARNING", related_type="consultation_case", related_id=case.id))
                status_events.extend(_record_case_status_realtime_events(s, case))
            _consultation_event(s, case.id, "EXPERT_FIRST_RESPONSE", user.id)
            s.add(case)
        _consultation_event(s, case.id, "MESSAGE_SENT", user.id)
        sender=s.get(User,user.id)
        realtime_events=_record_message_realtime_events(s,case,message,sender)
        s.commit()
        s.refresh(message)
        payload = {"ok": True, "message": _consultation_message_payload(case, message, client_key), "replayed": False}
    on_loop(consultation_socket_hub.broadcast, case_id, {'type': 'message', 'message': payload['message']})
    for realtime_event in status_events + realtime_events:
        on_loop(_publish_realtime_event, realtime_event)
    for notification_event in notification_events:
        on_loop(_publish_realtime_event, notification_event)
    if wants_json: return JSONResponse(payload)
    return RedirectResponse(f"/expert-support/cases/{case_id}", status_code=303)



@app.get("/expert-support/cases/{case_id}/messages-live")
def expert_support_messages_live(request: Request, case_id: int, after_id: int = 0):
    user = get_current_user(request)
    if not user: return JSONResponse({"ok":False},status_code=401)
    with Session(engine, expire_on_commit=False) as s:
        case=s.get(ConsultationCase,case_id)
        if not case or user.id not in {case.requester_user_id,case.expert_user_id}: return JSONResponse({"ok":False},status_code=403)
        rows=s.exec(select(ConsultationMessage).where(ConsultationMessage.case_id==case.id,ConsultationMessage.id>after_id).order_by(ConsultationMessage.id).limit(500)).all()
        return {"ok":True,"has_more":len(rows)==500,"messages":[{"id":m.id,"sender_user_id":m.sender_user_id,"message_type":m.message_type,"content":m.content,"reply_to_message_id":m.reply_to_message_id,"created_at":m.created_at.isoformat()} for m in rows],"status":case.status,"messages_deleted_at":case.messages_deleted_at.isoformat() if case.messages_deleted_at else None,"start_deadline":case.consultation_start_deadline.isoformat() if case.consultation_start_deadline else None}

class UserRealtimeSocketHub:
    """Authenticated per-user realtime channel backed by a durable event log."""
    def __init__(self):
        self.users: dict[int, set[WebSocket]] = {}
        self.visible_sockets: set[WebSocket] = set()

    async def connect(self, user_id: int, websocket: WebSocket):
        if len(self.users.get(user_id, ())) >= 4:
            await websocket.close(code=1013)
            return False
        # SocketWrites owns the global-capacity rejection and closes exactly
        # once. Closing the same rejected ASGI socket again can raise.
        if not await socket_writes.accept(websocket):
            return False
        self.users.setdefault(user_id, set()).add(websocket)
        return True

    def disconnect(self, user_id: int, websocket: WebSocket):
        sockets = self.users.get(user_id)
        if not sockets:
            return
        socket_writes.discard(websocket)
        sockets.discard(websocket)
        self.visible_sockets.discard(websocket)
        if not sockets:
            self.users.pop(user_id, None)

    def set_visibility(self, websocket: WebSocket, visible: bool) -> None:
        if visible:
            self.visible_sockets.add(websocket)
        else:
            self.visible_sockets.discard(websocket)

    def has_visible_session(self, user_id: int) -> bool:
        return any(socket in self.visible_sockets for socket in self.users.get(user_id, set()))

    async def send(self, user_id: int, payload: dict):
        sockets = list(self.users.get(user_id, set()))
        results = await asyncio.gather(*(socket_writes.send(socket, payload) for socket in sockets))
        for socket, sent in zip(sockets, results):
            if not sent:
                self.disconnect(user_id, socket)


user_realtime_socket_hub = UserRealtimeSocketHub()


def _realtime_event_payload(event: RealtimeEvent) -> dict:
    try:
        data = json.loads(event.payload_json) if event.payload_json else {}
    except Exception:
        data = {}
    return {"type":"event","event_id":event.id,"event_type":event.event_type,
            "entity_type":event.entity_type,"entity_id":event.entity_id,
            "payload":data,"created_at":event.created_at.isoformat()}


def _record_realtime_event(session: Session, user_id: int, event_type: str,
                           entity_type: Optional[str] = None, entity_id: Optional[object] = None,
                           payload: Optional[dict] = None) -> RealtimeEvent:
    event = RealtimeEvent(user_id=user_id,event_type=event_type,entity_type=entity_type,
                          entity_id=str(entity_id) if entity_id is not None else None,
                          payload_json=json.dumps(payload or {},ensure_ascii=False,default=str))
    session.add(event)
    session.flush()
    if engine.dialect.name == "postgresql":
        # Cross-process signal only; RealtimeEvent remains the durable source of truth.
        session.exec(text("SELECT pg_notify(:channel, :payload)").bindparams(channel=PG_REALTIME_CHANNEL, payload=str(event.id)))
    return event


WEB_PUSH_VAPID_PUBLIC_KEY = (os.getenv("WEB_PUSH_VAPID_PUBLIC_KEY") or "").strip()
WEB_PUSH_VAPID_PRIVATE_KEY = (os.getenv("WEB_PUSH_VAPID_PRIVATE_KEY") or "").strip()
WEB_PUSH_VAPID_SUBJECT = (os.getenv("WEB_PUSH_VAPID_SUBJECT") or "mailto:admin@dentalai.tr").strip()


def _web_push_configured() -> bool:
    return bool(webpush and WEB_PUSH_VAPID_PUBLIC_KEY and WEB_PUSH_VAPID_PRIVATE_KEY)


def _web_push_copy(notice_type: str) -> str:
    kind = (notice_type or "").upper()
    if kind == "PROGRAM_REMINDER": return "Programınızdaki yaklaşan kayıt için hatırlatmanız var."
    if kind == "SUPPORT_MESSAGE": return "Destek talebinizde yeni bir mesaj var."
    if kind == "SUPPORT_TICKET_UPDATE": return "Destek talebinizin durumu güncellendi."
    if kind == "REPORT_UPDATE": return "Gönderdiğiniz bildirimin durumu güncellendi."
    if kind == "CONSULTATION_REQUEST": return "Yeni danışmanlık talebiniz var."
    if kind == "CONSULTATION_PROPOSAL": return "Başlangıç öneriniz için onay bekleniyor."
    if "DEADLINE" in kind or "EXPIRED" in kind: return "Danışmanlık işleminiz için süreyle ilgili yeni bir bildiriminiz var."
    if kind == "EXPERT_CAPACITY_FULL": return "Yeni danışmanlık kabul durumunuz güncellendi."
    if kind == "EXPERT_CAPACITY_AVAILABLE": return "Yeni danışmanlık kabul durumunuz yeniden müsait."
    if kind == "EXPERT_TITLE_CHANGE_SUBMITTED": return "Yeni unvan belgeniz incelemeye alındı."
    if kind == "EXPERT_TITLE_CHANGE_APPROVE": return "Yeni unvanınız doğrulandı ve profiliniz güncellendi."
    if kind == "EXPERT_TITLE_CHANGE_REJECT": return "Yeni unvan belgeniz doğrulanamadı; mevcut unvanınız değişmedi."
    if "COMPLET" in kind: return "Danışmanlık tamamlanma süreciyle ilgili yeni bir bildiriminiz var."
    # V96: cihaz bildirimleri web push ile AYNI sabit metinleri kullanır
    # ('Instagram gibi' gerçek tür bilgisi; ad/klinik içerik asla taşınmaz).
    if kind == "SOCIAL_POST_LIKE": return "Gönderiniz beğenildi."
    if kind == "SOCIAL_COMMENT": return "Gönderinize yeni bir yorum yapıldı."
    if kind == "SOCIAL_COMMENT_LIKE": return "Yorumunuza yeni bir beğeni geldi."
    if kind.startswith("SOCIAL_MODERATION_"): return "İçerik moderasyon durumunuz güncellendi."
    if kind == "SOCIAL_REVIEW_REQUIRED": return "Yeni bir içerik inceleme bildirimi var."
    if kind == "CLINIC_NETWORK": return "KlinikArkadaşım akışınızda yeni bir bildirim var."
    if kind == "CONSULTATION_ACCEPTED": return "Danışmanlık talebiniz kabul edildi."
    if kind == "CONSULTATION_REJECTED": return "Danışmanlık talebiniz reddedildi."
    if kind == "EXPERT_AVAILABLE": return "Takip ettiğiniz uzman artık yeni danışmanlık kabul ediyor."
    return "Dental AI'da yeni bir bildiriminiz var."


def _web_push_status_code(exc: Exception) -> Optional[int]:
    response = getattr(exc, "response", None)
    try:
        return int(getattr(response, "status_code", 0) or 0) or None
    except (TypeError, ValueError):
        return None


def _send_web_push_sync(notice_id: int) -> None:
    """Best-effort delivery after the domain transaction committed."""
    if not _web_push_configured():
        return
    with Session(engine, expire_on_commit=False) as session:
        notice = session.get(AdminNotice, notice_id)
        if not notice:
            return
        if notice.notice_type == "PROGRAM_REMINDER":
            owner = session.get(User, notice.user_id)
            if not owner or not owner.is_active:
                return
        subscriptions = session.exec(select(WebPushSubscription).where(
            WebPushSubscription.user_id == notice.user_id,
            WebPushSubscription.disabled_at == None,
        )).all()
        payload = json.dumps({
            "notice_id": notice.id,
            "body": _web_push_copy(notice.notice_type),
            "target_url": notice.target_url if notice.target_url and notice.target_url.startswith("/") and not notice.target_url.startswith("//") else "/",
        }, ensure_ascii=False)
        for subscription in subscriptions:
            delivery_key = f"notice:{notice.id}:subscription:{subscription.id}"
            delivery = WebPushDelivery(
                notice_id=notice.id, subscription_id=subscription.id,
                delivery_key=delivery_key, status="PENDING", attempt_count=1,
            )
            try:
                with session.begin_nested():
                    session.add(delivery); session.flush()
            except IntegrityError:
                continue
            session.commit()  # Claim delivery independently before external I/O.
            try:
                webpush(
                    subscription_info={"endpoint": subscription.endpoint, "keys": {"p256dh": subscription.p256dh, "auth": subscription.auth}},
                    data=payload,
                    vapid_private_key=WEB_PUSH_VAPID_PRIVATE_KEY,
                    vapid_claims={"sub": WEB_PUSH_VAPID_SUBJECT},
                    ttl=3600,
                )
                delivery.status = "SENT"
                delivery.last_error = None
            except Exception as exc:
                code = _web_push_status_code(exc)
                delivery.status = "EXPIRED" if code in {404, 410} else "FAILED"
                delivery.last_error = (f"HTTP {code}" if code else type(exc).__name__)[:200]
                if code in {404, 410}:
                    subscription.disabled_at = _utcnow_naive()
                    subscription.updated_at = subscription.disabled_at
                    session.add(subscription)
            delivery.updated_at = _utcnow_naive()
            session.add(delivery)
            session.commit()


def _send_web_push_message_sync(event_id: int) -> None:
    """Best-effort message push. Message unread/inbox state remains independent."""
    if not _web_push_configured():
        return
    with Session(engine, expire_on_commit=False) as session:
        event = session.get(RealtimeEvent, event_id)
        if not event or event.event_type != "MESSAGE_CREATED":
            return
        try:
            data = json.loads(event.payload_json) if event.payload_json else {}
        except Exception:
            data = {}
        if bool(data.get("is_outgoing")):
            return
        case_id = int(data.get("case_id") or 0)
        if not case_id:
            return
        subscriptions = session.exec(select(WebPushSubscription).where(
            WebPushSubscription.user_id == event.user_id,
            WebPushSubscription.disabled_at == None,
        )).all()
        payload = json.dumps({
            "message_event_id": event.id,
            "body": "Yeni bir mesajınız var.",
            "target_url": f"/expert-support/cases/{case_id}",
        }, ensure_ascii=False)
        for subscription in subscriptions:
            delivery_key = f"message-event:{event.id}:subscription:{subscription.id}"
            delivery = WebPushMessageDelivery(
                realtime_event_id=event.id, subscription_id=subscription.id,
                delivery_key=delivery_key, status="PENDING",
            )
            try:
                with session.begin_nested():
                    session.add(delivery); session.flush()
            except IntegrityError:
                continue
            session.commit()
            try:
                webpush(
                    subscription_info={"endpoint": subscription.endpoint, "keys": {"p256dh": subscription.p256dh, "auth": subscription.auth}},
                    data=payload,
                    vapid_private_key=WEB_PUSH_VAPID_PRIVATE_KEY,
                    vapid_claims={"sub": WEB_PUSH_VAPID_SUBJECT},
                    ttl=3600,
                )
                delivery.status = "SENT"; delivery.last_error = None
            except Exception as exc:
                code = _web_push_status_code(exc)
                delivery.status = "EXPIRED" if code in {404, 410} else "FAILED"
                delivery.last_error = (f"HTTP {code}" if code else type(exc).__name__)[:200]
                if code in {404, 410}:
                    subscription.disabled_at = _utcnow_naive()
                    subscription.updated_at = subscription.disabled_at
                    session.add(subscription)
            delivery.updated_at = _utcnow_naive()
            session.add(delivery); session.commit()


async def _deliver_web_push_for_message(event: RealtimeEvent) -> None:
    if event.event_type != "MESSAGE_CREATED" or not event.id or not _web_push_configured():
        return
    try:
        data = json.loads(event.payload_json) if event.payload_json else {}
    except Exception:
        data = {}
    if bool(data.get("is_outgoing")):
        return
    try:
        await asyncio.to_thread(_send_web_push_message_sync, int(event.id))
    except Exception:
        logger.exception("Web Push message delivery failed for event %s", event.id)


async def _deliver_web_push_for_notice(event: RealtimeEvent) -> None:
    if event.event_type != "NOTICE_CREATED" or not event.entity_id or not _web_push_configured():
        return
    # Delivery is process-independent. The service worker suppresses display when
    # this origin already has a visible window, avoiding cross-process presence guesses.
    try:
        await asyncio.to_thread(_send_web_push_sync, int(event.entity_id))
    except Exception:
        logger.exception("Web Push delivery failed for notice %s", event.entity_id)


def _send_reserved_mobile_pushes(reserved, *, title: str, body: str, data) -> dict:
    """Route each reserved device through its chosen transport (worker thread).

    V96: Android devices that registered a raw FCM token while a service
    account (FCM_SERVICE_ACCOUNT_JSON) is configured go DIRECT to FCM v1 —
    Expo's per-project FCM credentials are absent, so the Expo hop would
    reject every Android push with InvalidCredentials. Everything else keeps
    the bounded Expo transport. Both transports return the same ticket shape,
    so receipt bookkeeping stays transport-agnostic.
    """
    result: dict = {"enabled": True, "sent": 0, "tickets": [], "errors": []}
    fcm_items = [item for item in reserved if item.get("transport") == "fcm"]
    expo_items = [item for item in reserved if item.get("transport") != "fcm"]
    if fcm_items:
        from app.mobile_fcm import send_fcm_tokens
        fcm_result = send_fcm_tokens(
            [item["token"] for item in fcm_items], title=title, body=body, data=data,
        )
        result["sent"] += fcm_result.get("sent", 0)
        result["tickets"].extend(fcm_result.get("tickets", []))
        if not fcm_result.get("enabled"):
            result["enabled"] = False
    if expo_items:
        from app.mobile_push import send_push_tokens
        expo_result = send_push_tokens(
            [item["token"] for item in expo_items], title=title, body=body, data=data,
        )
        result["sent"] += expo_result.get("sent", 0)
        result["tickets"].extend(expo_result.get("tickets", []))
        result["errors"].extend(expo_result.get("errors", []))
        if not expo_result.get("enabled"):
            # Mixed results: keep enabled=True so accepted tickets are honored.
            if not fcm_items:
                result["enabled"] = False
    return result


async def _deliver_mobile_push_for_event(event: RealtimeEvent) -> None:
    """Mirror web event policy while recording only owner/device-scoped Expo receipts."""
    if event.event_type not in {"NOTICE_CREATED", "MESSAGE_CREATED"} or not event.id:
        return
    try:
        payload = json.loads(event.payload_json or "{}")
    except (ValueError, TypeError):
        payload = {}
    if event.event_type == "MESSAGE_CREATED" and payload.get("is_outgoing"):
        return
    try:
        from app.mobile_push import is_enabled, send_push_tokens
        from app.mobile_push_receipts import (
            complete_mobile_push_deliveries,
            reserve_mobile_push_deliveries,
        )
        # V97 (kullanıcı: 'jsonu env'e ekledim deploy ettim hala bildirim
        # gelmiyor'): MOBILE_PUSH_ENABLED yalnızca EXPO kolunu denetler. Doğrudan
        # FCM (hizmet hesabı yapılandırılmışsa) kendi başına yeterlidir — bayrak
        # unutulursa bile Android cihazlara bildirim gider. Expo göndericinin
        # kendi iç is_enabled() denetimi korunur (bayrak yoksa Expo koluna
        # 'enabled:false' döner, receipt defteri tutarlı kalır).
        from app.mobile_fcm import is_configured as fcm_direct_configured
        if not is_enabled() and not fcm_direct_configured():
            return
        with Session(engine, expire_on_commit=False) as session:
            if event.event_type == "NOTICE_CREATED":
                notice = session.get(AdminNotice, int(event.entity_id)) if event.entity_id else None
                if not notice or notice.user_id != event.user_id or notice.status != "ACTIVE":
                    return
                # V96 ('Instagram gibi'): gövde, notice_type sabit sözlüğünden gelir —
                # web push ile AYNI metin; ad/klinik içerik/mesaj metni asla taşınmaz.
                title, body = "Dental AI", _web_push_copy(notice.notice_type)
                route = {"kind": "notification", "notice_id": notice.id}
            else:
                title, body = "Dental AI", "Yeni bir uzman mesajınız var."
                route = {"kind": "consultation", "case_id": payload.get("case_id")}
            devices = session.exec(select(MobilePushDevice).where(
                MobilePushDevice.user_id == event.user_id,
                MobilePushDevice.enabled == True,
            ).order_by(MobilePushDevice.id).limit(10)).all()
        if not devices:
            return
        reserved = reserve_mobile_push_deliveries(
            engine, event_id=int(event.id), user_id=int(event.user_id), devices=devices,
        )
        if not reserved:
            return
        result = await asyncio.to_thread(
            _send_reserved_mobile_pushes, reserved,
            title=title, body=body, data=route,
        )
        complete_mobile_push_deliveries(engine, reserved, result)
    except Exception:
        logger.exception("Mobile push delivery failed for event %s", event.id)


async def _publish_realtime_event(event: RealtimeEvent) -> None:
    """Publish committed realtime state on the socket first, then detach push.

    Socket delivery stays awaited: the recipient's live path is immediate.
    Web/mobile push moves to a detached task so send endpoints, per-case
    socket loops and worker schedulers return right after durable socket
    delivery instead of waiting on Expo/VAPID HTTP (up to the 8 s push
    timeout per call). Push remains best-effort and exactly-once per
    (event, subscription) through the existing delivery-claim tables; only
    its scheduling changes. Tasks are pinned in a set so shutdown-time GC
    cannot cancel mid-flight deliveries silently.
    """
    await user_realtime_socket_hub.send(event.user_id, _realtime_event_payload(event))
    task = asyncio.create_task(_push_delivery_task(event))
    _push_delivery_tasks.add(task)
    task.add_done_callback(_push_delivery_tasks.discard)


_push_delivery_tasks: set = set()


async def _push_delivery_task(event: RealtimeEvent) -> None:
    """Detached best-effort push delivery; never affects the caller's latency."""
    try:
        if event.event_type == "NOTICE_CREATED":
            await _deliver_web_push_for_notice(event)
        elif event.event_type == "MESSAGE_CREATED":
            await _deliver_web_push_for_message(event)
        await _deliver_mobile_push_for_event(event)
    except Exception:
        logger.exception("Detached push delivery failed for event %s", event.id)


def _notify_user(
    session: Session,
    *,
    user_id: int,
    notice_type: str,
    title: str,
    message: str,
    actor_user_id: Optional[int] = None,
    related_type: Optional[str] = None,
    related_id: Optional[object] = None,
    dedup_key: Optional[str] = None,
    target_url: Optional[str] = None,
) -> tuple[Optional[AdminNotice], Optional[RealtimeEvent], bool]:
    """Create one durable non-message notification and its realtime event.

    Business endpoints decide *when* a notification is warranted.  This helper
    centralizes storage, actor/self suppression and idempotency.  The caller
    commits first and publishes the returned realtime event afterwards.
    """
    if actor_user_id is not None and actor_user_id == user_id:
        return None, None, False

    normalized_dedup = (dedup_key or "").strip() or None
    if normalized_dedup:
        # Dedup keys are scoped to the recipient.  This lets the same domain
        # event notify multiple affected users without cross-user collisions.
        raw_dedup = f"u{user_id}:{normalized_dedup}"
        normalized_dedup = (
            raw_dedup if len(raw_dedup) <= 240
            else raw_dedup[:191] + ":" + hashlib.sha256(raw_dedup.encode("utf-8")).hexdigest()[:48]
        )
        existing = session.exec(
            select(AdminNotice).where(
                AdminNotice.user_id == user_id,
                AdminNotice.dedup_key == normalized_dedup,
            )
        ).first()
        if existing:
            return existing, None, False

    safe_target_url = (target_url or "").strip()
    if safe_target_url and (not safe_target_url.startswith("/") or safe_target_url.startswith("//")):
        safe_target_url = ""

    notice = AdminNotice(
        user_id=user_id,
        title=(title or "").strip()[:120],
        message=(message or "").strip()[:2000],
        notice_type=(notice_type or "SYSTEM").strip().upper()[:80],
        related_type=(related_type or "").strip()[:80] or None,
        related_id=str(related_id)[:120] if related_id is not None else None,
        dedup_key=normalized_dedup,
        target_url=safe_target_url[:1000] or None,
        status="ACTIVE",
    )
    # The SELECT above is the cheap common path; the unique index is the final
    # authority under concurrent web workers. Isolate a duplicate INSERT in a
    # savepoint so it cannot roll back unrelated domain changes in the caller.
    try:
        with session.begin_nested():
            session.add(notice)
            session.flush()
    except IntegrityError:
        if not normalized_dedup:
            raise
        existing = session.exec(
            select(AdminNotice).where(
                AdminNotice.user_id == user_id,
                AdminNotice.dedup_key == normalized_dedup,
            )
        ).first()
        if existing:
            return existing, None, False
        raise
    event = _record_realtime_event(
        session,
        user_id,
        "NOTICE_CREATED",
        "notification",
        notice.id,
        {
            "notice_id": notice.id,
            "notice_type": notice.notice_type,
            "title": notice.title,
            "message": notice.message,
            "target_url": notice.target_url,
            "related_type": notice.related_type,
            "related_id": notice.related_id,
        },
    )
    return notice, event, True


def _resolve_notifications(
    session: Session,
    *,
    user_id: int,
    notice_type: Optional[str] = None,
    related_type: Optional[str] = None,
    related_id: Optional[object] = None,
) -> list[RealtimeEvent]:
    """Resolve matching active notices; resolved notices disappear from active UI."""
    query = select(AdminNotice).where(
        AdminNotice.user_id == user_id,
        AdminNotice.status == "ACTIVE",
    )
    if notice_type:
        query = query.where(AdminNotice.notice_type == notice_type.strip().upper())
    if related_type:
        query = query.where(AdminNotice.related_type == related_type)
    if related_id is not None:
        query = query.where(AdminNotice.related_id == str(related_id))

    now = _utcnow_naive()
    events: list[RealtimeEvent] = []
    for notice in session.exec(query).all():
        notice.status = "RESOLVED"
        notice.resolved_at = now
        session.add(notice)
        events.append(_record_realtime_event(
            session,
            user_id,
            "NOTICE_RESOLVED",
            "notification",
            notice.id,
            {"notice_id": notice.id, "notice_type": notice.notice_type},
        ))
    return events


CONSULTATION_CAPACITY_STATUSES = ("ACTIVE", "WAITING_START")


def _expert_open_case_count(session: Session, expert_user_id: int) -> int:
    """Count capacity-consuming cases in SQL; never load every open case just to count."""
    return int(session.exec(
        select(func.count(ConsultationCase.id)).where(
            ConsultationCase.expert_user_id == expert_user_id,
            ConsultationCase.status.in_(CONSULTATION_CAPACITY_STATUSES),
        )
    ).one() or 0)


def _consultation_capacity_full(session: Session, expert_user_id: int) -> bool:
    # All transitions that acquire a slot serialize on the same expert profile.
    stmt = select(ExpertProfile).where(ExpertProfile.user_id == expert_user_id)
    if engine.dialect.name == "postgresql": stmt = stmt.with_for_update()
    profile = session.exec(stmt).first()
    limit = max(1, min(int(profile.max_active_cases or 5), 5)) if profile else 5
    return _expert_open_case_count(session, expert_user_id) >= limit


def _sync_expert_capacity(
    session: Session,
    expert_user_id: int,
    *,
    actor_user_id: Optional[int] = None,
) -> list[RealtimeEvent]:
    """Keep intake availability aligned with capacity in both directions."""
    profile = session.exec(select(ExpertProfile).where(ExpertProfile.user_id == expert_user_id)).first()
    if not profile:
        return []
    limit = max(1, min(int(profile.max_active_cases or 5), 5))
    open_count = _expert_open_case_count(session, expert_user_id)
    now = _utcnow_naive()

    if open_count >= limit and profile.availability == "AVAILABLE":
        profile.availability = "BUSY"
        profile.capacity_auto_busy = True
        profile.updated_at = now
        s_notice_type = "EXPERT_CAPACITY_FULL"
        title = "Müsaitlik durumunuz güncellendi"
        message = "Açık vaka sınırınıza ulaştığınız için müsaitlik durumunuz otomatik olarak Meşgul olarak değiştirildi. Yeni vaka kabul edebilmek için açık vaka sayınızın azalması gerekir."
        cycle = "full"
    elif open_count < limit and profile.availability == "BUSY":
        # Reopen only the BUSY state that this helper itself created for capacity.
        # Notification lifecycle is deliberately not used as state storage.
        if not profile.capacity_auto_busy:
            return []
        policy_state = _expert_policy_state(session, expert_user_id)
        if not _is_verified_expert(session, expert_user_id) or _expert_is_blocked(policy_state, now):
            return []
        if policy_state.rules_version != EXPERT_RULES_VERSION or not policy_state.rules_accepted_at:
            return []
        profile.availability = "AVAILABLE"
        profile.capacity_auto_busy = False
        profile.updated_at = now
        s_notice_type = "EXPERT_CAPACITY_AVAILABLE"
        title = "Müsaitlik durumunuz güncellendi"
        message = "Açık vaka sayınız sınırın altına düştüğü için müsaitlik durumunuz otomatik olarak Müsait olarak değiştirildi. Yeni danışmanlık talepleri alabilirsiniz."
        cycle = "available"
    else:
        return []

    session.add(profile)
    session.flush()
    events = _record_expert_profile_realtime_events(session, profile)
    events.extend(_resolve_notifications(
        session,
        user_id=expert_user_id,
        notice_type="EXPERT_CAPACITY_AVAILABLE" if cycle == "full" else "EXPERT_CAPACITY_FULL",
        related_type="expert_profile",
        related_id=profile.id,
    ))
    _, event, _ = _notify_user(
        session,
        user_id=expert_user_id,
        actor_user_id=None,
        notice_type=s_notice_type,
        title=title,
        message=message,
        related_type="expert_profile",
        related_id=profile.id,
        dedup_key=f"expert-capacity:{expert_user_id}:{cycle}:{now.isoformat()}",
        target_url="/expert-support/profile",
    )
    if event:
        events.append(event)
    return events


def _message_realtime_payload(case: ConsultationCase, message: ConsultationMessage, sender: Optional[User],
                              viewer_user_id: Optional[int] = None) -> dict:
    preview=(message.content or ("Görsel gönderildi" if message.message_type=="IMAGE" else "Yeni mesaj")).strip()
    status_key, status_label = _consultation_display_status(case, viewer_user_id, _utcnow_naive()) if viewer_user_id else (None, None)
    return {"case_id":case.id,"message_id":message.id,"sender_user_id":message.sender_user_id,
            "sender":sender.display_name if sender else "Yeni mesaj","preview":preview[:90],
            "message_type":message.message_type,"created_at":message.created_at.isoformat(),"case_status":case.status,
            "status_key":status_key,"status_label":status_label,
            "is_outgoing":bool(viewer_user_id and viewer_user_id==message.sender_user_id)}


def _record_message_realtime_events(session: Session, case: ConsultationCase,
                                    message: ConsultationMessage, sender: Optional[User]) -> list[RealtimeEvent]:
    """Persist one durable event per participant so every open session stays in sync."""
    events = []
    for viewer_user_id in {case.requester_user_id, case.expert_user_id}:
        events.append(_record_realtime_event(
            session, viewer_user_id, "MESSAGE_CREATED", "consultation_message", message.id,
            _message_realtime_payload(case, message, sender, viewer_user_id),
        ))
    return events


def _case_status_socket_payload(case: ConsultationCase) -> dict:
    """Role-neutral state sent immediately to both sockets."""
    return {
        "type": "case_status",
        "case_id": case.id,
        "patient_id": case.patient_id,
        "status": case.status,
        "messages_deleted_at": case.messages_deleted_at.isoformat() if case.messages_deleted_at else None,
        "proposed_start_label": case.proposed_start_label,
        "proposal_note": case.expert_proposal_note,
        "requester_decision_deadline": case.requester_decision_deadline.isoformat() if case.requester_decision_deadline else None,
        "consultation_start_deadline": case.consultation_start_deadline.isoformat() if case.consultation_start_deadline else None,
        "completion_confirmation_deadline": case.completion_confirmation_deadline.isoformat() if case.completion_confirmation_deadline else None,
    }


def _case_status_realtime_payload(case: ConsultationCase, viewer_user_id: int) -> dict:
    """Viewer-specific durable state for instant consultation UI updates."""
    status_key, status_label = _consultation_display_status(case, viewer_user_id, _utcnow_naive())
    payload = _case_status_socket_payload(case)
    payload.pop("type", None)
    payload.update({
        "status_key": status_key,
        "status_label": status_label,
        "viewer_role": "REQUESTER" if viewer_user_id == case.requester_user_id else "EXPERT",
    })
    return payload


def _record_case_status_realtime_events(session: Session, case: ConsultationCase) -> list[RealtimeEvent]:
    """Persist viewer-specific state for both participants and all their open tabs."""
    return [
        _record_realtime_event(
            session, viewer_user_id, "CASE_STATUS_UPDATED", "consultation_case", case.id,
            _case_status_realtime_payload(case, viewer_user_id),
        )
        for viewer_user_id in {case.requester_user_id, case.expert_user_id}
    ]


def _expert_profile_realtime_recipient_ids(session: Session, expert_user_id: int) -> set[int]:
    """Users already related to the expert may have the public profile open in another tab."""
    recipients = {int(expert_user_id)}
    cases = session.exec(
        select(ConsultationCase.requester_user_id).where(ConsultationCase.expert_user_id == expert_user_id).distinct()
    ).all()
    recipients.update(int(user_id) for user_id in cases if user_id)
    return recipients


def _record_expert_profile_realtime_events(session: Session, profile: ExpertProfile) -> list[RealtimeEvent]:
    payload = {
        "user_id": profile.user_id,
        "expert_profile_id": profile.id,
        "specialty": profile.specialty,
        "institution": profile.institution,
        "bio": profile.bio,
        "orcid_url": profile.orcid_url,
        "publications_text": profile.publications_text,
        "consultation_price": profile.consultation_price,
        "availability": profile.availability,
        "application_status": profile.application_status,
        "verification_status": profile.verification_status,
        "specialty_verified": bool(profile.specialty_verified),
        "academic_title": profile.academic_title,
        "academic_title_verified": bool(profile.academic_title_verified),
        "updated_at": profile.updated_at.isoformat() if profile.updated_at else None,
        "requires_fragment": True,
    }
    return [
        _record_realtime_event(session, recipient_id, "PROFILE_UPDATED", "expert_profile", profile.id, payload)
        for recipient_id in _expert_profile_realtime_recipient_ids(session, profile.user_id)
    ]


def _patient_realtime_recipient_ids(session: Session, patient: Patient) -> set[int]:
    """Only the owner and users already authorized through a shared case receive the event."""
    recipients = {patient.owner_user_id} if patient.owner_user_id else set()
    cases = session.exec(
        select(ConsultationCase).where(ConsultationCase.patient_id == patient.id)
    ).all()
    for case in cases:
        recipients.update({case.requester_user_id, case.expert_user_id})
    return {int(user_id) for user_id in recipients if user_id}


def _patient_realtime_version(patient: Patient) -> str:
    value = "|".join(str(value or "") for value in (
        patient.id, patient.first_name, patient.last_name, patient.phone,
        patient.birth_date, patient.age, patient.chief_complaint,
    ))
    return hashlib.sha256(value.encode("utf-8")).hexdigest()[:16]


def _record_patient_realtime_events(
    session: Session, patient: Patient, event_type: str, profile: Optional[PatientProfile] = None
) -> list[RealtimeEvent]:
    """Persist privacy-scoped patient snapshots so normal realtime updates need no follow-up GET."""
    events = []
    for recipient_id in _patient_realtime_recipient_ids(session, patient):
        include_private = recipient_id == patient.owner_user_id
        payload = {
            "patient_id": patient.id,
            "version": _patient_realtime_version(patient),
            "payload_version": 1,
        }
        if event_type != "PATIENT_DELETED":
            payload["patient"] = _patient_realtime_snapshot(
                patient, profile, include_private=include_private
            )
        events.append(
            _record_realtime_event(
                session, recipient_id, event_type, "patient", patient.id, payload
            )
        )
    return events


def _patient_realtime_access(session: Session, user: User, patient: Patient) -> tuple[bool, bool]:
    is_owner = patient.owner_user_id == user.id
    if is_owner or (user.role == "ADMIN" and patient.owner_user_id in {None, user.id}):
        return True, True
    shared_case = session.exec(
        select(ConsultationCase).where(
            ConsultationCase.patient_id == patient.id,
            ((ConsultationCase.requester_user_id == user.id) | (ConsultationCase.expert_user_id == user.id)),
        )
    ).first()
    return shared_case is not None, False


def _patient_realtime_snapshot(
    patient: Patient, profile: Optional[PatientProfile], *, include_private: bool
) -> dict:
    data = {
        "id": patient.id,
        "first_name": patient.first_name or "",
        "last_name": patient.last_name or "",
        "display_name": f"{patient.first_name or ''} {patient.last_name or ''}".strip(),
        "initials": f"{(patient.first_name or '?')[:1]}{(patient.last_name or '')[:1]}".upper(),
        "anonymous_id": patient.anonymous_id,
        "age": patient.age,
        "chief_complaint": patient.chief_complaint or "",
        "version": _patient_realtime_version(patient),
    }
    if include_private:
        data.update({
            "phone": patient.phone or "",
            "tc_kimlik_no": patient.tc_kimlik_no or "",
            "birth_date": patient.birth_date or "",
            "address": profile.address if profile and profile.address else "",
        })
    return data


@app.get("/sync/events")
def realtime_sync_events(request: Request, after_id: int = 0, limit: int = 200):
    user = get_current_user(request)
    if not user:
        return JSONResponse({"ok":False,"error":"Oturum gerekli."},status_code=401)
    after_id=max(0,int(after_id or 0)); limit=min(max(int(limit or 200),1),500)
    with Session(engine,expire_on_commit=False) as s:
        events=s.exec(select(RealtimeEvent).where(RealtimeEvent.user_id==user.id,RealtimeEvent.id>after_id)
                      .order_by(RealtimeEvent.id.asc()).limit(limit)).all()
    return {"ok":True,"events":[_realtime_event_payload(e) for e in events],
            "last_event_id":events[-1].id if events else after_id,"has_more":len(events)==limit}


def _socket_origin_allowed(websocket) -> bool:
    origin = (websocket.headers.get("origin") or "").strip()
    authorization = (websocket.headers.get("authorization") or "").strip()
    if not origin:
        # Native clients authenticate with an explicit Bearer token and do not
        # need browser Origin semantics. Cookie-authenticated browser sockets
        # must always provide Origin so cross-site WebSocket hijacking is blocked.
        return bool(authorization.lower().startswith("bearer "))
    try:
        parsed = urlparse(origin)
    except Exception:
        return False
    if parsed.scheme not in {"https", "http"} or not parsed.netloc:
        return False
    configured = {
        item.strip().rstrip("/")
        for item in os.getenv(
            "WEB_ALLOWED_ORIGINS",
            "https://dentalai.tr,https://www.dentalai.tr,http://localhost,http://127.0.0.1",
        ).split(",")
        if item.strip()
    }
    return origin.rstrip("/") in configured


def _socket_current_user(websocket):
    websocket.state._dai_current_user_checked = False
    token = websocket.cookies.get(SESSION_COOKIE)
    if not token:
        auth = websocket.headers.get("authorization", "")
        if auth.lower().startswith("bearer "):
            token = auth[7:].strip()
    if token:
        token_hash = hash_session_token(token)
        with Session(engine, expire_on_commit=False) as s:
            session_token = s.exec(select(SessionToken).where(SessionToken.token_hash == token_hash)).first()
            if session_token and session_token.expires_at > _utcnow_naive():
                user = s.get(User, session_token.user_id)
                if user and user.is_active and user.email_verified_at:
                    websocket.state._dai_current_user_checked = True
                    websocket.state._dai_current_user = user
                    return user
    return get_current_user(websocket)


def _socket_replay(user_id, after_id):
    with Session(engine, expire_on_commit=False) as session:
        return list(session.exec(select(RealtimeEvent).where(
            RealtimeEvent.user_id == user_id, RealtimeEvent.id > after_id,
        ).order_by(RealtimeEvent.id).limit(500)).all())


def _socket_case_authorized(user_id, case_id, *, mark_read=False, through_id=None):
    with Session(engine, expire_on_commit=False) as session:
        case = session.get(ConsultationCase, case_id)
        if not case or user_id not in {case.requester_user_id, case.expert_user_id}:
            return False
        if mark_read:
            state = _consultation_inbox_state(session, case_id, user_id)
            query = select(ConsultationMessage).where(ConsultationMessage.case_id == case_id)
            if through_id is not None:
                try:
                    through_id = int(through_id)
                except (TypeError, ValueError):
                    return False
                if through_id <= 0:
                    return False
                query = query.where(ConsultationMessage.id <= through_id)
            latest = session.exec(query.order_by(ConsultationMessage.id.desc()).limit(1)).first()
            events = []
            read_at = latest.created_at if latest else _utcnow_naive()
            through = latest.id if latest else 0
            if latest and (state.last_read_at is None or latest.created_at > state.last_read_at):
                state.last_read_at = read_at
                session.add(state)
                events = [_record_realtime_event(session, recipient, "CASE_READ", "consultation_case", case_id,
                    {"case_id": case_id, "user_id": user_id, "through_id": through, "at": read_at.isoformat()})
                    for recipient in {case.requester_user_id, case.expert_user_id}]
                session.commit()
            return {"events": events, "through_id": through, "at": read_at.isoformat()}
        return True


@app.post("/expert-support/cases/{case_id}/read")
@offload
def consultation_mark_read(request: Request, case_id: int, background_tasks: BackgroundTasks,
                           through_id: int = Form(...)):
    user = get_current_user(request)
    if not user:
        return JSONResponse({"ok": False, "error": "Oturumunuz sona ermiş."}, status_code=401)
    if not _socket_origin_allowed(request):
        return JSONResponse({"ok": False, "error": "İstek kaynağı doğrulanamadı."}, status_code=403)
    receipt = _socket_case_authorized(user.id, case_id, mark_read=True, through_id=through_id)
    if not receipt:
        return JSONResponse({"ok": False, "error": "Okundu bilgisi kaydedilemedi."}, status_code=403)
    for event in receipt['events']:
        background_tasks.add_task(_publish_realtime_event, event)
    return {"ok": True, "case_id": case_id, "user_id": user.id,
            "through_id": receipt['through_id'], "at": receipt['at']}


@app.websocket("/ws/sync")
async def realtime_sync_socket(websocket: WebSocket):
    if not _socket_origin_allowed(websocket):
        await websocket.close(code=4403); return
    user=await run_in_threadpool(_socket_current_user, websocket)
    if not user:
        await websocket.close(code=4401); return
    connected_user_id = user.id
    if not await user_realtime_socket_hub.connect(connected_user_id,websocket):
        return
    try:
        await socket_writes.send(websocket, {"type":"ready","user_id":user.id})
        while True:
            data=await websocket.receive_json(); kind=str(data.get("type") or "")
            if kind=="ping":
                await socket_writes.send(websocket, {"type":"pong"})
            elif kind=="visibility":
                user_realtime_socket_hub.set_visibility(websocket, bool(data.get("visible")))
            elif kind=="resume":
                try: after_id=max(0,int(data.get("after_id") or 0))
                except (TypeError,ValueError): after_id=0
                user = await run_in_threadpool(_socket_current_user, websocket)
                if not user:
                    await websocket.close(code=4401)
                    break
                events = await run_in_threadpool(_socket_replay, user.id, after_id)
                for event in events:
                    payload = _realtime_event_payload(event)
                    payload["replay"] = True
                    await socket_writes.send(websocket, payload)
                await socket_writes.send(websocket, {"type":"resume_complete","last_event_id":events[-1].id if events else after_id,
                                           "has_more":len(events)==500})
    except WebSocketDisconnect:
        pass
    except Exception:
        pass
    finally:
        # Resume re-authentication can set ``user`` to None after session
        # expiry. Clean up with the identity that originally connected.
        user_realtime_socket_hub.disconnect(connected_user_id,websocket)


class ConsultationSocketHub:
    def __init__(self):
        self.rooms: dict[int, set[WebSocket]] = {}

    async def connect(self, case_id: int, websocket: WebSocket):
        if len(self.rooms.get(case_id, ())) >= 16:
            await websocket.close(code=1013)
            return False
        if not await socket_writes.accept(websocket):
            return False
        self.rooms.setdefault(case_id, set()).add(websocket)
        return True

    def disconnect(self, case_id: int, websocket: WebSocket):
        room = self.rooms.get(case_id)
        if not room: return
        socket_writes.discard(websocket)
        room.discard(websocket)
        if not room: self.rooms.pop(case_id, None)

    async def broadcast(self, case_id: int, payload: dict):
        sockets = list(self.rooms.get(case_id, set()))
        results = await asyncio.gather(*(socket_writes.send(socket, payload) for socket in sockets))
        for socket, sent in zip(sockets, results):
            if not sent:
                self.disconnect(case_id, socket)

consultation_socket_hub = ConsultationSocketHub()

def _socket_message_sync(user, case_id, data, text_value):
    now = _utcnow_naive()
    with Session(engine, expire_on_commit=False) as s:
        case = s.exec(select(ConsultationCase).where(ConsultationCase.id == case_id).with_for_update()).first()
        notification_events: list[RealtimeEvent] = []
        status_events: list[RealtimeEvent] = []
        if not case or user.id not in {case.requester_user_id, case.expert_user_id}:
            return {"type":"error","error":"Yetkisiz işlem."}, [], []
        if case.messages_deleted_at or case.status not in {"ACTIVE","WAITING_START","EXPERT_COMPLETED","DISPUTE"}:
            return {"type":"error","error":"Bu vaka mesajlaşmaya açık değil."}, [], []
        if case.status == "WAITING_START" and user.id == case.requester_user_id and case.consultation_start_deadline and now < case.consultation_start_deadline:
            return {"type":"error","error":"Uzmanın belirttiği başlangıç süresi henüz dolmadı."}, [], []
        if case.status == "WAITING_START" and user.id == case.requester_user_id and (not case.consultation_start_deadline or now >= case.consultation_start_deadline):
            case.status = "ACTIVE"; _consultation_event(s,case.id,"REQUESTER_STARTED_AFTER_DEADLINE",user.id); s.add(case)
            notification_events.extend(_resolve_notifications(s, user_id=case.expert_user_id, notice_type="CONSULTATION_DEADLINE_WARNING", related_type="consultation_case", related_id=case.id))
            status_events.extend(_record_case_status_realtime_events(s, case))
        other_id = case.expert_user_id if user.id == case.requester_user_id else case.requester_user_id
        if _users_blocked(s,user.id,other_id):
            return {"type":"error","error":"Bu kullanıcıyla mesajlaşma engellenmiş."}, [], []
        if _contains_profanity(text_value):
            _consultation_event(s,case.id,"PROFANITY_BLOCKED",user.id); s.commit()
            return {"type":"error","error":"Bu mesaj gönderilmedi. Hakaret/küfür içeren mesajlara izin verilmez."}, [], []
        reply_id = data.get("reply_to_message_id")
        try: reply_id = int(reply_id) if reply_id else None
        except (TypeError,ValueError): reply_id = None
        if reply_id:
            replied=s.get(ConsultationMessage,reply_id)
            if not replied or replied.case_id != case.id: reply_id=None
        message=ConsultationMessage(case_id=case.id,sender_user_id=user.id,content=text_value,reply_to_message_id=reply_id)
        s.add(message)
        if user.id == case.expert_user_id and case.expert_started_at is None:
            case.expert_started_at=now
            if case.status=="WAITING_START":
                case.status="ACTIVE"
                notification_events.extend(_resolve_notifications(s, user_id=case.expert_user_id, notice_type="CONSULTATION_DEADLINE_WARNING", related_type="consultation_case", related_id=case.id))
                status_events.extend(_record_case_status_realtime_events(s, case))
            _consultation_event(s,case.id,"EXPERT_FIRST_RESPONSE",user.id); s.add(case)
        _consultation_event(s,case.id,"MESSAGE_SENT",user.id); s.flush()
        sender=s.get(User,user.id)
        realtime_events=_record_message_realtime_events(s,case,message,sender)
        s.commit()
        payload={"type":"message","message":{"id":message.id,"sender_user_id":message.sender_user_id,"message_type":message.message_type,"content":message.content,"media_url":f"/expert-support/cases/{case.id}/message-media/{message.id}" if message.media_path else None,"reply_to_message_id":message.reply_to_message_id,"created_at":message.created_at.isoformat()}}

    return payload, status_events + realtime_events, notification_events


@app.websocket("/ws/expert-support/cases/{case_id}")
async def expert_support_case_socket(websocket: WebSocket, case_id: int):
    if not _socket_origin_allowed(websocket):
        await websocket.close(code=4403); return
    user = await run_in_threadpool(_socket_current_user, websocket)
    if not user:
        await websocket.close(code=4401); return
    if not await run_in_threadpool(_socket_case_authorized, user.id, case_id):
        await websocket.close(code=4403); return
    if not await consultation_socket_hub.connect(case_id, websocket):
        return
    try:
        await socket_writes.send(websocket, {"type":"ready","case_id":case_id})
        while True:
            data = await websocket.receive_json()
            kind = str(data.get("type") or "")
            if kind == "ping":
                await socket_writes.send(websocket, {"type":"pong"}); continue
            if kind in {"read", "send"}:
                user = await run_in_threadpool(_socket_current_user, websocket)
                if not user:
                    await websocket.close(code=4401)
                    break
            if kind == "read":
                receipt = await run_in_threadpool(_socket_case_authorized, user.id, case_id, mark_read=True, through_id=data.get("through_id"))
                if not receipt:
                    await websocket.close(code=4403)
                    break
                await consultation_socket_hub.broadcast(case_id, {"type":"read","user_id":user.id,"at":receipt["at"],"through_id":receipt["through_id"]})
                for event in receipt["events"]:
                    await _publish_realtime_event(event)
                continue
            if kind != "send": continue
            text_value = str(data.get("content") or "").strip()
            if not text_value or len(text_value) > 4000:
                await socket_writes.send(websocket, {"type":"error","error":"Mesaj boş olamaz ve 4000 karakteri aşamaz."}); continue
            payload, realtime_events, notification_events = await run_in_threadpool(
                _socket_message_sync, user, case_id, data, text_value,
            )
            if payload.get("type") == "error":
                await socket_writes.send(websocket, payload)
                continue
            await consultation_socket_hub.broadcast(case_id,payload)
            for realtime_event in realtime_events:
                await _publish_realtime_event(realtime_event)
            for notification_event in notification_events:
                await _publish_realtime_event(notification_event)
    except WebSocketDisconnect:
        consultation_socket_hub.disconnect(case_id,websocket)
    except Exception:
        consultation_socket_hub.disconnect(case_id,websocket)
        try: await websocket.close(code=1011)
        except Exception: pass

    finally:
        consultation_socket_hub.disconnect(case_id,websocket)


@app.post("/expert-support/cases/{case_id}/review")
def expert_support_review(request: Request, case_id: int, rating: int = Form(...), comment: str = Form("")):
    user = get_current_user(request)
    wants_json = request.headers.get("x-requested-with") == "XMLHttpRequest" or "application/json" in request.headers.get("accept", "")
    if not user:
        return JSONResponse({"ok": False, "error": "Oturum süresi doldu."}, status_code=401) if wants_json else RedirectResponse("/login", status_code=303)
    if rating < 1 or rating > 5:
        return JSONResponse({"ok": False, "error": "Puan 1 ile 5 arasında olmalıdır."}, status_code=400) if wants_json else HTMLResponse("Puan 1 ile 5 arasında olmalıdır.", status_code=400)
    with Session(engine, expire_on_commit=False) as s:
        case = s.get(ConsultationCase, case_id)
        if not case or case.requester_user_id != user.id or case.status != "COMPLETED":
            return JSONResponse({"ok": False, "error": "Bu danışmanlık için değerlendirme yapılamaz."}, status_code=403) if wants_json else HTMLResponse("Bu danışmanlık için değerlendirme yapılamaz.", status_code=403)
        existing = s.exec(select(ExpertReview).where(ExpertReview.case_id == case.id)).first()
        if existing:
            return JSONResponse({"ok": False, "error": "Bu danışmanlık daha önce değerlendirildi."}, status_code=409) if wants_json else HTMLResponse("Bu danışmanlık daha önce değerlendirildi.", status_code=409)
        s.add(ExpertReview(case_id=case.id, reviewer_user_id=user.id, expert_user_id=case.expert_user_id, rating=rating, comment=comment.strip() or None))
        _consultation_event(s, case.id, "REVIEW_CREATED", user.id, {"rating": rating})
        try:
            s.commit()
        except IntegrityError:
            s.rollback()
            return JSONResponse({"ok": False, "error": "Bu danışmanlık daha önce değerlendirildi."}, status_code=409) if wants_json else HTMLResponse("Bu danışmanlık daha önce değerlendirildi.", status_code=409)
    if wants_json:
        return JSONResponse({"ok": True})
    return RedirectResponse(f"/expert-support/cases/{case_id}", status_code=303)


@app.post("/expert-support/cases/{case_id}/complete")
@offload
def expert_support_complete(request: Request, case_id: int, action: str = Form("COMPLETE")):
    user = get_current_user(request)
    wants_json = request.headers.get("x-requested-with") == "XMLHttpRequest" or "application/json" in request.headers.get("accept", "")
    if not user:
        return JSONResponse({"ok": False, "error": "Oturum süresi doldu."}, status_code=401) if wants_json else RedirectResponse("/login", status_code=303)
    now = _utcnow_naive()
    with Session(engine, expire_on_commit=False) as s:
        case_stmt = select(ConsultationCase).where(ConsultationCase.id == case_id)
        if engine.dialect.name == "postgresql":
            case_stmt = case_stmt.with_for_update()
        case = s.exec(case_stmt).first()
        if not case or user.id not in {case.requester_user_id, case.expert_user_id}:
            return HTMLResponse("Yetkisiz işlem.", status_code=403)
        if user.id == case.requester_user_id and case.status in {"ACTIVE", "EXPERT_COMPLETED"} and action == "COMPLETE":
            case.requester_completed_at = now; case.completed_at = now; case.completion_confirmation_deadline = None; case.status = "COMPLETED"
            case.chat_retention_started_at = now
            payment = s.exec(select(ConsultationPayment).where(ConsultationPayment.case_id == case.id)).first()
            if payment and payment.status in PAYMENT_FUNDED_STATUSES:
                payment.status = "PAYOUT_ELIGIBLE"; payment.updated_at = now; s.add(payment)
            _consultation_event(s, case.id, "REQUESTER_COMPLETED", user.id)
        elif user.id == case.expert_user_id and case.status == "ACTIVE" and action == "COMPLETE":
            case.expert_completed_at = now; case.completion_confirmation_deadline = now + timedelta(hours=24); case.status = "EXPERT_COMPLETED"
            _consultation_event(s, case.id, "EXPERT_MARKED_COMPLETE", user.id)
        elif user.id == case.requester_user_id and case.status == "EXPERT_COMPLETED" and action == "CONTINUE":
            if _consultation_capacity_full(s, case.expert_user_id):
                return JSONResponse({"ok": False, "error": "Uzmanın 5 aktif vaka sınırı dolu. Devam etmek için bir vakanın tamamlanmasını bekleyin."}, status_code=409)
            case.status = "ACTIVE"; case.completion_confirmation_deadline = None; _consultation_event(s, case.id, "REQUESTER_CONTINUE", user.id)
        elif user.id == case.requester_user_id and action == "DISPUTE" and (case.status == "EXPERT_COMPLETED" or (case.status == "COMPLETED" and case.completed_at and now <= _consultation_retention_start(case) + timedelta(days=CONSULTATION_REPORT_DAYS))) and not case.messages_deleted_at:
            case.status = "DISPUTE"
            case.completion_confirmation_deadline = None
            case.dispute_opened_at = now
            payment = s.exec(select(ConsultationPayment).where(ConsultationPayment.case_id == case.id)).first()
            if payment and payment.status in PAYMENT_FUNDED_STATUSES:
                payment.status = "ON_HOLD"
                payment.updated_at = now
                s.add(payment)
            _consultation_event(s, case.id, "DISPUTE_OPENED", user.id)
        else:
            if wants_json:
                return JSONResponse({
                    "ok": False,
                    "error": "Bu işlem mevcut danışmanlık durumunda uygulanamaz.",
                    "status": case.status,
                    "action": action,
                    "role": "REQUESTER" if user.id == case.requester_user_id else "EXPERT",
                }, status_code=409)
            return HTMLResponse("Geçersiz işlem.", status_code=400)
        s.add(case)
        notification_events: list[RealtimeEvent] = []
        if case.status == "EXPERT_COMPLETED":
            _, notice_event, _ = _notify_user(
                s, user_id=case.requester_user_id, actor_user_id=user.id,
                notice_type="CONSULTATION_COMPLETION_CONFIRMATION", title="Danışmanlık tamamlanmak üzere",
                message=f"{user.display_name} danışmanlığı tamamlandı olarak işaretledi. Onayınız veya devam talebiniz bekleniyor.",
                related_type="consultation_case", related_id=case.id,
                dedup_key=f"consultation:{case.id}:completion-confirmation:{case.expert_completed_at.isoformat() if case.expert_completed_at else ''}", target_url=f"/expert-support/cases/{case.id}",
            )
            if notice_event:
                notification_events.append(notice_event)
        elif user.id == case.requester_user_id:
            notification_events.extend(_resolve_notifications(
                s, user_id=case.requester_user_id, notice_type="CONSULTATION_DEADLINE_WARNING",
                related_type="consultation_case", related_id=case.id,
            ))
            notification_events.extend(_resolve_notifications(
                s, user_id=case.requester_user_id, notice_type="CONSULTATION_COMPLETION_CONFIRMATION",
                related_type="consultation_case", related_id=case.id,
            ))
            if case.status == "COMPLETED":
                title, message, notice_type = "Danışmanlık tamamlandı", f"{user.display_name} danışmanlığın tamamlandığını onayladı.", "CONSULTATION_COMPLETED"
            elif case.status == "ACTIVE":
                title, message, notice_type = "Danışmanlığa devam edilecek", f"{user.display_name} danışmanlığa devam etmek istedi.", "CONSULTATION_CONTINUE"
            else:
                title, message, notice_type = "Danışmanlık için inceleme açıldı", f"{user.display_name} danışmanlıkla ilgili inceleme başlattı.", "CONSULTATION_DISPUTE"
            _, notice_event, _ = _notify_user(
                s, user_id=case.expert_user_id, actor_user_id=user.id,
                notice_type=notice_type, title=title, message=message,
                related_type="consultation_case", related_id=case.id,
                dedup_key=f"consultation:{case.id}:{case.status}:{now.isoformat()}", target_url=f"/expert-support/cases/{case.id}",
            )
            if notice_event:
                notification_events.append(notice_event)
        if case.status in {"COMPLETED", "DISPUTE"}:
            for stale_type in ("CONSULTATION_ACCEPTED", "CONSULTATION_PROPOSAL_ACCEPTED", "CONSULTATION_CONTINUE"):
                notification_events.extend(_resolve_notifications(
                    s, user_id=case.expert_user_id if stale_type != "CONSULTATION_ACCEPTED" else case.requester_user_id,
                    notice_type=stale_type, related_type="consultation_case", related_id=case.id,
                ))
        notification_events.extend(_sync_expert_capacity(s, case.expert_user_id, actor_user_id=user.id))
        realtime_events = _record_case_status_realtime_events(s, case)
        if case.status == "EXPERT_COMPLETED" and case.completion_confirmation_deadline:
            _enqueue_deadline_pair(s, case.id, "COMPLETION", case.completion_confirmation_deadline)
        _enqueue_chat_retention(s, case)
        s.commit()
        status = case.status
        response_state = _case_status_realtime_payload(case, user.id)
        socket_state = _case_status_socket_payload(case)
    if status in {"EXPERT_COMPLETED", "COMPLETED"}:
        _wake_consultation_deadline_worker()
    on_loop(consultation_socket_hub.broadcast, case_id, socket_state)
    for realtime_event in realtime_events:
        on_loop(_publish_realtime_event, realtime_event)
    for notification_event in notification_events:
        on_loop(_publish_realtime_event, notification_event)
    if wants_json:
        return JSONResponse({"ok": True, **response_state})
    return RedirectResponse(f"/expert-support/cases/{case_id}", status_code=303)


@app.get("/patients/new", response_class=HTMLResponse)
def new_patient(request: Request):
    user = get_current_user(request)
    if not user:
        destination = request.url.path
        if request.url.query:
            destination += f"?{request.url.query}"
        return RedirectResponse(
            f"/login?next={quote_plus(destination)}",
            status_code=303,
        )
    return templates.TemplateResponse(
        request=request,
        name="patient_new.html",
        context={"form_data": {}},
    )

@app.post("/patients/new")
@offload
def create_patient(
    request: Request,
    first_name: str = Form(...),
    last_name: str = Form(...),
    birth_date: Optional[str] = Form(None),
    phone: Optional[str] = Form(None),
    tc_kimlik_no: Optional[str] = Form(None),
    address: Optional[str] = Form(None),
    chief_complaint: Optional[str] = Form(None),
    force_create: Optional[str] = Form(None),
):
    user = get_current_user(request)
    if not user:
        return RedirectResponse("/login", status_code=303)

    first_name = first_name.strip()
    last_name = last_name.strip()

    # Yaşı doğum tarihinden otomatik hesapla
    calculated_age = None
    if birth_date:
        try:
            birth = datetime.strptime(birth_date, "%Y-%m-%d").date()
            today = _utcnow_naive().date()
            calculated_age = today.year - birth.year - (
                (today.month, today.day) < (birth.month, birth.day)
            )
        except ValueError:
            calculated_age = None

    phone = phone.strip() if phone else None
    form_data = {
        "first_name": first_name,
        "last_name": last_name,
        "birth_date": birth_date or "",
        "phone": phone or "",
        "tc_kimlik_no": tc_kimlik_no.strip() if tc_kimlik_no else "",
        "address": address.strip() if address else "",
        "chief_complaint": chief_complaint.strip() if chief_complaint else "",
    }

    # Türkiye telefon numarası doğrulaması
    if phone:
        if not phone.isdigit() or len(phone) != 11 or not phone.startswith("05"):
            return templates.TemplateResponse(
                request=request,
                name="patient_new.html",
                context={
                    "error": "Telefon numarası 05 ile başlamalı ve toplam 11 rakam olmalıdır.",
                    "form_data": form_data,
                },
                status_code=400,
            )

    with Session(engine, expire_on_commit=False) as s:
        # Mükerrer hasta kontrolü kesinlikle kullanıcının kendi hasta havuzuyla
        # sınırlıdır. Başka hekimin hastası bu uyarıda dahi görünmez.
        duplicate_patient, duplicate_reason = _find_duplicate_patient(
            s,
            user.id,
            first_name,
            last_name,
            birth_date,
            calculated_age,
            phone,
        )
        if duplicate_patient and force_create != "1":
            return templates.TemplateResponse(
                request=request,
                name="patient_new.html",
                context={
                    "duplicate_patient": duplicate_patient,
                    "duplicate_reason": duplicate_reason,
                    "form_data": form_data,
                },
                status_code=409,
            )

        patient = Patient(
            anonymous_id=f"PAT-{uuid.uuid4().hex[:10].upper()}",
            owner_user_id=user.id,
            first_name=first_name,
            last_name=last_name,
            phone=phone,
            tc_kimlik_no=tc_kimlik_no.strip() if tc_kimlik_no else None,
            birth_date=birth_date,
            age=calculated_age,
            chief_complaint=chief_complaint.strip() if chief_complaint else None,
        )

        s.add(patient)
        s.flush()

        patient_profile = PatientProfile(
            patient_id=patient.id,
            address=address.strip() if address else None,
        )
        s.add(patient_profile)
        patient_events = _record_patient_realtime_events(s, patient, "PATIENT_CREATED", patient_profile)
        s.commit()

        for patient_event in patient_events:
            on_loop(_publish_realtime_event, patient_event)

        if request.query_params.get("next") == "analysis":
            return RedirectResponse(
                f"/analysis/new/{patient.id}",
                status_code=303
            )

        return RedirectResponse(
            f"/patients/{patient.id}",
            status_code=303
        )



@app.get("/tooth-charts", response_class=HTMLResponse)
def browse_tooth_charts(request: Request, q: str = ""):
    user = get_current_user(request)
    if not user:
        return RedirectResponse("/login", status_code=303)

    q = q.strip()

    with Session(engine, expire_on_commit=False) as s:
        query = select(Patient)

        # Kullanıcı izolasyonu: normal hekim yalnızca kendi hastalarını görebilir.
        if user.role != "ADMIN":
            query = query.where(Patient.owner_user_id == user.id)

        if q:
            # İsim + soyisim birlikte yazıldığında da çalışması için her kelimeyi
            # ad veya soyad alanlarından birinde arıyoruz.
            for token in q.split():
                pattern = f"%{token}%"
                query = query.where(
                    (Patient.first_name.like(pattern))
                    | (Patient.last_name.like(pattern))
                )
            query = query.order_by(Patient.id.desc()).limit(50)
        else:
            query = query.order_by(Patient.id.desc()).limit(10)

        patients = s.exec(query).all()

    return templates.TemplateResponse(
        request=request,
        name="tooth_chart_browser.html",
        context={
            "patients": patients,
            "q": q,
        },
    )


@app.get("/patients", response_class=HTMLResponse)
def all_patients(request: Request):
    user = get_current_user(request)

    if not user:
        return RedirectResponse("/login", status_code=303)

    with Session(engine, expire_on_commit=False) as s:
        query = select(Patient).order_by(Patient.id.desc())

        if user.role != "ADMIN":
            query = query.where(Patient.owner_user_id == user.id)

        patients = s.exec(query).all()

    return templates.TemplateResponse(
        request=request,
        name="patients_all.html",
        context={
            "patients": patients,
        },
    )


@app.get("/patients/search", response_class=HTMLResponse)
def search_patients(request: Request, q: str = ""):
    user = get_current_user(request)
    if not user:
        return RedirectResponse("/login", status_code=303)

    q = q.strip()

    with Session(engine, expire_on_commit=False) as s:
        if q:
            pattern = f"%{q}%"
            patients = s.exec(
                select(Patient)
                .where(
                    (
                        (Patient.tc_kimlik_no.like(pattern))
                        | (Patient.first_name.like(pattern))
                        | (Patient.last_name.like(pattern))
                        | (Patient.anonymous_id.like(pattern))
                        | (Patient.phone.ilike(pattern))
                    )
                    & (
                        (Patient.owner_user_id == user.id)
                        if user.role != "ADMIN"
                        else True
                    )
                )
                .order_by(Patient.last_name, Patient.first_name)
                .limit(50)
            ).all()
        else:
            patients = []

        return templates.TemplateResponse(
            request=request,
            name="patient_search.html",
            context={
                "patients": patients,
                "q": q,
            },
        )

@app.post("/patients/{patient_id}/treatment/new")
def create_treatment(
    request: Request,
    patient_id: int,
    tooth_number: Optional[str] = Form(None),
    treatment_name: str = Form(...),
    treatment_date: Optional[str] = Form(None),
    material: Optional[str] = Form(None),
    doctor_note: Optional[str] = Form(None),
    result: Optional[str] = Form(None),
):
    user = get_current_user(request)
    if not user:
        return RedirectResponse("/login", status_code=303)

    with Session(engine, expire_on_commit=False) as s:
        patient = s.get(Patient, patient_id)

        if not patient:
            return HTMLResponse("Hasta bulunamadı", status_code=404)

        if user.role != "ADMIN" and patient.owner_user_id != user.id:
            return HTMLResponse("Bu hastaya erişim yetkiniz yok.", status_code=403)

        treatment = Treatment(
            patient_id=patient_id,
            tooth_number=tooth_number.strip() if tooth_number else None,
            treatment_name=treatment_name.strip(),
            treatment_date=treatment_date,
            material=material.strip() if material else None,
            doctor_note=doctor_note.strip() if doctor_note else None,
            result=result,
        )

        s.add(treatment)
        s.commit()

        return RedirectResponse(
            f"/patients/{patient_id}",
            status_code=303
        )

@app.get("/patients/{patient_id}/treatment/new", response_class=HTMLResponse)
def new_treatment(request: Request, patient_id: int):
    user = get_current_user(request)
    if not user:
        return RedirectResponse("/login", status_code=303)

    with Session(engine, expire_on_commit=False) as s:
        patient = s.get(Patient, patient_id)

        if not patient:
            return HTMLResponse("Hasta bulunamadı", status_code=404)

        if user.role != "ADMIN" and patient.owner_user_id != user.id:
            return HTMLResponse("Bu hastaya erişim yetkiniz yok.", status_code=403)

        return templates.TemplateResponse(
            request=request,
            name="treatment_new.html",
            context={
                "patient": patient,
            },
        )

@app.post("/patients/{patient_id}/teeth/{tooth_number}")
def update_tooth_status(
    request: Request,
    patient_id: int,
    tooth_number: str,
    status: str = Form(...),
    note: Optional[str] = Form(None),
    surface: Optional[str] = Form(None),
    expected_revision: str = Form(...),
    expected_surface_revision: Optional[str] = Form(None),
):
    allowed_statuses = {
        "HEALTHY",
        "CARIES",
        "FILLING",
        "CROWN",
        "ROOT_CANAL",
        "EXTRACTED",
        "IMPLANT",
        "OTHER",
    }

    if status not in allowed_statuses:
        return HTMLResponse("Geçersiz diş durumu", status_code=400)

    if not valid_fdi_tooth_number(tooth_number):
        return HTMLResponse("Geçersiz FDI diş numarası", status_code=422)
    if note is not None and len(note) > 2000:
        return HTMLResponse("Diş notu 2000 karakteri aşamaz", status_code=422)
    if surface and not is_applicable_tooth_surface(tooth_number, surface):
        return HTMLResponse("Geçersiz veya bu diş için anatomik olarak uygun olmayan yüzey", status_code=422)

    user = get_current_user(request)
    if not user:
        return RedirectResponse("/login", status_code=303)

    if not re.fullmatch(r"[0-9a-f]{64}", expected_revision):
        return HTMLResponse("Diş kaydı sürümü eksik veya geçersiz. Sayfayı yenileyin.", status_code=422)
    if surface and not re.fullmatch(r"[0-9a-f]{64}", expected_surface_revision or ""):
        return HTMLResponse("Diş yüzeyi sürümü eksik veya geçersiz. Sayfayı yenileyin.", status_code=422)
    if expected_surface_revision and not re.fullmatch(r"[0-9a-f]{64}", expected_surface_revision):
        return HTMLResponse("Diş yüzeyi sürümü geçersiz. Sayfayı yenileyin.", status_code=422)
    with Session(engine, expire_on_commit=False) as s:
        patient = s.exec(select(Patient).where(Patient.id == patient_id).with_for_update()).first()

        if not patient:
            return HTMLResponse("Hasta bulunamadı", status_code=404)

        if user.role != "ADMIN" and patient.owner_user_id != user.id:
            return HTMLResponse("Bu hastaya erişim yetkiniz yok.", status_code=403)

        current_tooth = s.exec(select(ToothStatus).where(
            ToothStatus.patient_id == patient_id, ToothStatus.tooth_number == tooth_number
        )).first()
        if not hmac.compare_digest(
            observation_revision(current_tooth, kind="tooth", patient_id=patient_id, tooth_number=tooth_number),
            expected_revision,
        ):
            return HTMLResponse("Diş başka bir oturumda güncellendi. Güncel şemayı yükleyip yeniden uygulayın.", status_code=409)
        if surface:
            current_surface = s.exec(select(ToothSurfaceStatus).where(
                ToothSurfaceStatus.patient_id == patient_id,
                ToothSurfaceStatus.tooth_number == tooth_number,
                ToothSurfaceStatus.surface == surface,
            )).first()
            if not hmac.compare_digest(
                observation_revision(current_surface, kind="surface", patient_id=patient_id,
                                     tooth_number=tooth_number, surface=surface),
                expected_surface_revision,
            ):
                return HTMLResponse("Diş yüzeyi başka bir oturumda güncellendi. Güncel şemayı yükleyip yeniden uygulayın.", status_code=409)

        normalized_note = note.strip() if note else None
        updated_at = _utcnow_naive()
        if surface:
            upsert_tooth_surface_observation(
                s, ToothSurfaceStatus, patient_id, tooth_number,
                surface, status, normalized_note, updated_at,
            )
        upsert_tooth_observation(
            s, ToothStatus, patient_id, tooth_number, status, normalized_note, updated_at,
        )


        # A clinical observation is not evidence that a procedure was performed.
        # Completed treatments are recorded explicitly via the treatment workflow.

        s.commit()

        return RedirectResponse(
            f"/patients/{patient_id}/teeth",
            status_code=303
        )

@app.get("/patients/{patient_id}/teeth/{tooth_number}/history")
def tooth_history(request: Request, patient_id: int, tooth_number: str):
    user = get_current_user(request)
    if not user:
        return RedirectResponse("/login", status_code=303)

    with Session(engine, expire_on_commit=False) as s:
        patient = s.get(Patient, patient_id)

        if not patient:
            return HTMLResponse("Hasta bulunamadı", status_code=404)

        if user.role != "ADMIN" and patient.owner_user_id != user.id:
            return HTMLResponse("Bu hastaya erişim yetkiniz yok.", status_code=403)
        treatments = s.exec(
            select(Treatment).where(
                Treatment.patient_id == patient_id,
                Treatment.tooth_number == tooth_number
            )
        ).all()

        analyses = s.exec(
            select(Analysis).where(
                Analysis.patient_id == patient_id,
                Analysis.tooth_number == tooth_number
            )
        ).all()

        surface_statuses = s.exec(
            select(ToothSurfaceStatus).where(
                ToothSurfaceStatus.patient_id == patient_id,
                ToothSurfaceStatus.tooth_number == tooth_number
            )
        ).all()

        surface_names = {
            "OCCLUSAL": "Oklüzal",
            "INCISAL": "İnsizal",
            "MESIAL": "Mesial",
            "DISTAL": "Distal",
            "BUCCAL": "Bukkal / Vestibül",
            "LINGUAL": "Lingual / Palatinal",
        }

        status_names = {
            "HEALTHY": "Sağlıklı",
            "CARIES": "Çürük",
            "FILLING": "Dolgu",
            "CROWN": "Kron",
            "ROOT_CANAL": "Kanal Tedavisi",
            "EXTRACTED": "Çekilmiş",
            "IMPLANT": "İmplant",
            "OTHER": "Diğer",
        }

        return {
            "surface_statuses": [
                {
                    "surface": surface_names.get(s.surface, s.surface),
                    "status": status_names.get(s.status, s.status),
                    "note": s.note or "",
                    "updated_at": s.updated_at.strftime("%d.%m.%Y %H:%M"),
                }
                for s in surface_statuses
            ],
            "treatments": [
                {
                    "name": t.treatment_name,
                    "date": t.treatment_date or "",
                    "material": t.material or "",
                    "result": t.result or "",
                    "note": t.doctor_note or ""
                }
                for t in treatments
            ],
            "analyses": [
                {
                    "id": a.id,
                    "date": a.created_at.strftime("%d.%m.%Y %H:%M"),
                    "status": a.status or "",
                    "notes": a.clinical_notes or ""
                }
                for a in analyses
            ]
        }


@app.get("/patients/{patient_id}/teeth", response_class=HTMLResponse)
def tooth_chart(request: Request, patient_id: int):
    user = get_current_user(request)
    if not user:
        return RedirectResponse("/login", status_code=303)

    with Session(engine, expire_on_commit=False) as s:
        patient = s.get(Patient, patient_id)

        if not patient:
            return HTMLResponse("Hasta bulunamadı", status_code=404)

        if user.role != "ADMIN" and patient.owner_user_id != user.id:
            return HTMLResponse("Bu hastaya erişim yetkiniz yok.", status_code=403)

        statuses = s.exec(
            select(ToothStatus).where(
                ToothStatus.patient_id == patient_id
            )
        ).all()
        surface_statuses = s.exec(
            select(ToothSurfaceStatus).where(ToothSurfaceStatus.patient_id == patient_id)
        ).all()
        tooth_revisions = {
            number: observation_revision(next((item for item in statuses if item.tooth_number == number), None),
                                          kind="tooth", patient_id=patient_id, tooth_number=number)
            for number in (
                [f"{q}{n}" for q in "1234" for n in "12345678"] +
                [f"{q}{n}" for q in "5678" for n in "12345"]
            )
        }
        surface_revisions = {
            f"{tooth_number}:{surface}": observation_revision(
                next((row for row in surface_statuses
                      if row.tooth_number == tooth_number and row.surface == surface), None),
                kind="surface", patient_id=patient_id, tooth_number=tooth_number, surface=surface,
            )
            for tooth_number in tooth_revisions
            for surface in ("OCCLUSAL", "INCISAL", "MESIAL", "DISTAL", "BUCCAL", "LINGUAL")
        }

        status_map = {
            item.tooth_number: item.status
            for item in statuses
        }

        status_info = {
            "HEALTHY": ("Sağlıklı", "healthy"),
            "CARIES": ("Çürük", "caries"),
            "FILLING": ("Dolgu", "filling"),
            "CROWN": ("Kron", "crown"),
            "ROOT_CANAL": ("Kanal", "root-canal"),
            "EXTRACTED": ("Çekilmiş", "extracted"),
            "IMPLANT": ("İmplant", "implant"),
            "OTHER": ("Diğer", "other"),
        }

        def tooth_data(number):
            status = status_map.get(number, "HEALTHY")
            label, css_class = status_info.get(
                status,
                ("Sağlıklı", "healthy")
            )

            return {
                "number": number,
                "status": label,
                "css_class": css_class,
            }

        upper_numbers = [
            "18", "17", "16", "15", "14", "13", "12", "11",
            "21", "22", "23", "24", "25", "26", "27", "28"
        ]

        lower_numbers = [
            "48", "47", "46", "45", "44", "43", "42", "41",
            "31", "32", "33", "34", "35", "36", "37", "38"
        ]

        primary_upper_numbers = [
            "55", "54", "53", "52", "51",
            "61", "62", "63", "64", "65"
        ]
        primary_lower_numbers = [
            "85", "84", "83", "82", "81",
            "71", "72", "73", "74", "75"
        ]

        latest_analysis_tooth = s.exec(
            select(Analysis.tooth_number)
            .where(
                Analysis.patient_id == patient_id,
                Analysis.status.in_(["AI_ANALYZED", "AI_FINAL", "VISION_READY"]),
                Analysis.tooth_number.in_(
                    upper_numbers + lower_numbers + primary_upper_numbers + primary_lower_numbers
                ),
            )
            .order_by(Analysis.created_at.desc(), Analysis.id.desc())
            .limit(1)
        ).first()

        upper_teeth = [tooth_data(n) for n in upper_numbers]
        lower_teeth = [tooth_data(n) for n in lower_numbers]
        primary_upper_teeth = [tooth_data(n) for n in primary_upper_numbers]
        primary_lower_teeth = [tooth_data(n) for n in primary_lower_numbers]

        return templates.TemplateResponse(
            request=request,
            name="tooth_chart.html",
            context={
                "patient": patient,
                "upper_teeth": upper_teeth,
                "lower_teeth": lower_teeth,
                "primary_upper_teeth": primary_upper_teeth,
                "primary_lower_teeth": primary_lower_teeth,
                "latest_analysis_tooth": latest_analysis_tooth,
                "tooth_notes": {item.tooth_number: item.note or "" for item in statuses},
                "tooth_revisions": tooth_revisions,
                "surface_revisions": surface_revisions,
            },
        )

@app.get("/patients/{patient_id}/realtime")
def patient_realtime_snapshot(request: Request, patient_id: int):
    user = get_current_user(request)
    if not user:
        return JSONResponse({"ok": False, "error": "Oturum gerekli."}, status_code=401)
    with Session(engine, expire_on_commit=False) as s:
        patient = s.get(Patient, patient_id)
        if not patient:
            return JSONResponse({"ok": False, "error": "not_found"}, status_code=404)
        allowed, include_private = _patient_realtime_access(s, user, patient)
        if not allowed:
            return JSONResponse({"ok": False, "error": "forbidden"}, status_code=403)
        profile = s.exec(select(PatientProfile).where(PatientProfile.patient_id == patient.id)).first()
        return {"ok": True, "patient": _patient_realtime_snapshot(patient, profile, include_private=include_private)}


def _patient_edit_revision(patient: Patient, profile: Optional[PatientProfile]) -> str:
    """Opaque optimistic-concurrency token for editable patient identity fields.

    This is not an authorization credential. Ownership is always checked separately.
    Including PatientProfile.address keeps web and native edits on one revision.
    """
    values = {
        "patient_id": int(patient.id or 0),
        "owner_user_id": int(patient.owner_user_id or 0),
        "first_name": patient.first_name or "",
        "last_name": patient.last_name or "",
        "phone": patient.phone or "",
        "birth_date": patient.birth_date or "",
        "age": patient.age,
        "tc_kimlik_no": patient.tc_kimlik_no or "",
        "chief_complaint": patient.chief_complaint or "",
        "address": profile.address if profile and profile.address else "",
    }
    canonical = json.dumps(values, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(b"dental-ai-patient-edit-v1:" + canonical).hexdigest()


@app.post("/patients/{patient_id}/edit")
@offload
def edit_patient(
    request: Request,
    patient_id: int,
    first_name: str = Form(...),
    last_name: str = Form(...),
    birth_date: Optional[str] = Form(None),
    phone: Optional[str] = Form(None),
    tc_kimlik_no: Optional[str] = Form(None),
    address: Optional[str] = Form(None),
    chief_complaint: Optional[str] = Form(None),
    expected_revision: Optional[str] = Form(None),
):
    user = get_current_user(request)
    if not user:
        return RedirectResponse("/login", status_code=303)
    first_name, last_name = first_name.strip(), last_name.strip()
    phone = phone.strip() if phone else None
    if not first_name or not last_name:
        return HTMLResponse("Ad ve soyad zorunludur.", status_code=400)
    if phone and (not phone.isdigit() or len(phone) != 11 or not phone.startswith("05")):
        return HTMLResponse("Telefon numarası 05 ile başlamalı ve toplam 11 rakam olmalıdır.", status_code=400)
    calculated_age = None
    if birth_date:
        try:
            birth = datetime.strptime(birth_date, "%Y-%m-%d").date()
            today = _utcnow_naive().date()
            calculated_age = today.year - birth.year - ((today.month, today.day) < (birth.month, birth.day))
        except ValueError:
            return HTMLResponse("Doğum tarihi geçersiz.", status_code=400)
    expected_revision = (expected_revision or "").strip() or None
    if expected_revision and not re.fullmatch(r"[0-9a-f]{64}", expected_revision):
        return HTMLResponse("Hasta kayıt sürümü geçersiz. Sayfayı yenileyin.", status_code=400)
    with Session(engine, expire_on_commit=False) as s:
        patient_query = select(Patient).where(Patient.id == patient_id)
        if s.get_bind().dialect.name == "postgresql":
            patient_query = patient_query.with_for_update()
        patient = s.exec(patient_query).first()
        if (
            not patient
            or (user.role != "ADMIN" and patient.owner_user_id != user.id)
            or (user.role == "ADMIN" and patient.owner_user_id not in {None, user.id})
        ):
            return HTMLResponse("Bu hastaya erişim yetkiniz yok.", status_code=403)
        profile = s.exec(select(PatientProfile).where(PatientProfile.patient_id == patient.id)).first()
        if expected_revision and not hmac.compare_digest(_patient_edit_revision(patient, profile), expected_revision):
            return HTMLResponse(
                "Hasta bilgileri başka bir oturumda güncellendi. Güncel kaydı yükleyip değişikliklerinizi yeniden uygulayın.",
                status_code=409,
            )
        patient.first_name = first_name
        patient.last_name = last_name
        patient.birth_date = birth_date or None
        patient.age = calculated_age
        patient.phone = phone
        patient.tc_kimlik_no = tc_kimlik_no.strip() if tc_kimlik_no else None
        patient.chief_complaint = chief_complaint.strip() if chief_complaint else None
        if not profile:
            profile = PatientProfile(patient_id=patient.id)
        profile.address = address.strip() if address else None
        s.add(patient)
        s.add(profile)
        patient_events = _record_patient_realtime_events(s, patient, "PATIENT_UPDATED", profile)
        s.commit()
    for patient_event in patient_events:
        on_loop(_publish_realtime_event, patient_event)
    if "application/json" in request.headers.get("accept", ""):
        return {"ok": True, "patient_id": patient_id}
    return RedirectResponse(f"/patients/{patient_id}?updated=1", status_code=303)


@app.post("/patients/{patient_id}/delete")
@offload
def delete_patient(request: Request, patient_id: int):
    user = get_current_user(request)
    if not user:
        return RedirectResponse("/login", status_code=303)
    with Session(engine, expire_on_commit=False) as s:
        patient = _owned_patient(s, user, patient_id)
        if not patient:
            return HTMLResponse("Bu hastaya erişim yetkiniz yok.", status_code=403)
        if s.exec(select(ApprovedAnamnesis.id).where(
            ApprovedAnamnesis.patient_id == patient.id
        ).limit(1)).first() is not None:
            return HTMLResponse(
                "Hastanın hekim onaylı anamnez kayıtları var. Güvenli silme işlemi henüz desteklenmiyor.",
                status_code=409,
            )
        patient_events = _record_patient_realtime_events(s, patient, "PATIENT_DELETED")
        profile = s.exec(select(PatientProfile).where(PatientProfile.patient_id == patient.id)).first()
        if profile:
            s.delete(profile)
        s.delete(patient)
        s.commit()
    for patient_event in patient_events:
        on_loop(_publish_realtime_event, patient_event)
    if "application/json" in request.headers.get("accept", ""):
        return {"ok": True, "patient_id": patient_id}
    return RedirectResponse("/patients?deleted=1", status_code=303)


@app.get("/patients/{patient_id}", response_class=HTMLResponse)
def patient_detail(request: Request, patient_id: int):
    user = get_current_user(request)
    if not user:
        return RedirectResponse("/login", status_code=303)

    with Session(engine, expire_on_commit=False) as s:
        patient = s.get(Patient, patient_id)

        if not patient:
            return HTMLResponse("Hasta bulunamadı", status_code=404)

        if user.role != "ADMIN" and patient.owner_user_id != user.id:
            return HTMLResponse("Bu hastaya erişim yetkiniz yok.", status_code=403)

        from app.patient_history_pagination import HISTORY_PAGE_SIZE, history_page_slice

        analysis_rows = s.exec(
            select(Analysis).where(
                Analysis.patient_id == patient_id
            ).order_by(Analysis.created_at.desc(), Analysis.id.desc())
            .limit(HISTORY_PAGE_SIZE + 1)
        ).all()
        analyses, analyses_next_cursor = history_page_slice(analysis_rows)

        treatment_rows = s.exec(
            select(Treatment).where(
                Treatment.patient_id == patient_id
            ).order_by(Treatment.created_at.desc(), Treatment.id.desc())
            .limit(HISTORY_PAGE_SIZE + 1)
        ).all()
        treatments, treatments_next_cursor = history_page_slice(treatment_rows)

        patient_profile = s.exec(
            select(PatientProfile).where(
                PatientProfile.patient_id == patient_id
            )
        ).first()

        analysis_assets = {analysis.id: [] for analysis in analyses}
        analysis_ids = [analysis.id for analysis in analyses if analysis.id is not None]
        media_owner_id = patient.owner_user_id if patient.owner_user_id is not None else user.id
        voice_review_ids = set()
        if analysis_ids:
            voice_review_ids = set(s.exec(
                select(work_jobs.WorkJob.resource_id).distinct().where(
                    work_jobs.WorkJob.resource_id.in_(analysis_ids),
                    work_jobs.WorkJob.owner_user_id == media_owner_id,
                    work_jobs.WorkJob.resource_type == "ANALYSIS",
                    work_jobs.WorkJob.kind == "VOICE_REVIEW",
                    work_jobs.WorkJob.status == "DONE",
                )
            ).all())
            for asset in s.exec(
                select(ImageAsset).where(ImageAsset.analysis_id.in_(analysis_ids))
            ).all():
                analysis_assets.setdefault(asset.analysis_id, []).append(asset)

        from app.clinical_media_gallery import (
            CLINICAL_MEDIA_GALLERY_PAGE_SIZE,
            media_page_slice,
        )
        media_query = select(PatientMedia).where(
            PatientMedia.patient_id == patient_id,
            PatientMedia.owner_user_id == media_owner_id,
        ).order_by(PatientMedia.id.desc()).limit(CLINICAL_MEDIA_GALLERY_PAGE_SIZE + 1)
        media_rows = s.exec(media_query).all()
        patient_media, patient_media_next_before = media_page_slice(media_rows)
        patient_media_total = int(s.exec(
            select(func.count(PatientMedia.id)).where(
                PatientMedia.patient_id == patient_id,
                PatientMedia.owner_user_id == media_owner_id,
            )
        ).one() or 0)

        # Surface only explicitly saved voice-review fields on the owning clinician's
        # patient profile. Never derive anamnesis from arbitrary analysis notes.
        voice_history = {'fields': {}, 'notice': ''}
        if patient.owner_user_id == user.id:
            from app.voice_exam import reviewed_history_payload
            from app import main as main_module
            voice_history = reviewed_history_payload(s, main_module, user, patient_id) or voice_history

        return templates.TemplateResponse(
            request=request,
            name="patient_detail.html",
            context={
                "patient": patient,
                "analysis_image_limit": MAX_ANALYSIS_IMAGES,
            "analysis_image_max_bytes": MAX_ANALYSIS_IMAGE_BYTES,
            "analysis_batch_max_bytes": MAX_ANALYSIS_BATCH_BYTES,
                "patient_media_upload_limit": MAX_PATIENT_MEDIA_UPLOAD_FILES,
                "patient_media_max_file_bytes": MAX_PATIENT_MEDIA_FILE_BYTES,
                "patient_media_max_batch_bytes": MAX_PATIENT_MEDIA_BATCH_BYTES,
                "patient_profile": patient_profile,
                "patient_edit_revision": _patient_edit_revision(patient, patient_profile),
                "analyses": analyses,
                "analyses_next_cursor": analyses_next_cursor,
                "analyses_has_more": analyses_next_cursor is not None,
                "voice_review_ids": voice_review_ids,
                "voice_history": voice_history,
                "treatments": treatments,
                "treatments_next_cursor": treatments_next_cursor,
                "treatments_has_more": treatments_next_cursor is not None,
                "analysis_assets": analysis_assets,
                "patient_media": patient_media,
                "patient_media_total": patient_media_total,
                "patient_media_next_before": patient_media_next_before,
                "patient_media_has_more": patient_media_next_before is not None,
            },
        )


MAX_PATIENT_MEDIA_UPLOAD_FILES = MAX_PATIENT_MEDIA_FILES  # Shared archive count contract.


def _patient_media_has_valid_signature(path: Path, extension: str) -> bool:
    try:
        with path.open("rb") as image_file:
            header = image_file.read(16)
    except OSError:
        return False
    if extension in {".jpg", ".jpeg"}:
        return header.startswith(b"\xff\xd8\xff")
    if extension == ".png":
        return header.startswith(b"\x89PNG\r\n\x1a\n")
    if extension == ".webp":
        return len(header) >= 12 and header[:4] == b"RIFF" and header[8:12] == b"WEBP"
    return False


def _parse_patient_media_ids(raw_value: Optional[str]) -> list[int]:
    """Comma-separated media ids -> unique positive integer ids, preserving order."""
    values: list[int] = []
    for raw_id in (raw_value or "").split(","):
        raw_id = raw_id.strip()
        if not raw_id:
            continue
        try:
            media_id = int(raw_id)
        except ValueError:
            continue
        if media_id > 0 and media_id not in values:
            values.append(media_id)
    return values


@app.post("/patients/{patient_id}/media")
@offload
def upload_patient_media(
    request: Request,
    patient_id: int,
    media_type: str = Form(...),
    tooth_number: Optional[str] = Form(None),
    note: Optional[str] = Form(None),
    files: list[UploadFile] = File(default=[]),
):
    user = get_current_user(request)
    if not user:
        return RedirectResponse("/login", status_code=303)

    normalized_type = (media_type or "").strip().upper()
    if normalized_type not in {"PHOTO", "RADIOGRAPH"}:
        return HTMLResponse("Geçersiz klinik görüntü türü.", status_code=400)

    allowed_extensions = {".jpg", ".jpeg", ".png", ".webp"}
    max_bytes = MAX_PATIENT_MEDIA_FILE_BYTES
    saved_paths: list[Path] = []
    selected_files = [upload for upload in files if upload and upload.filename]
    if len(selected_files) > MAX_PATIENT_MEDIA_UPLOAD_FILES:
        return HTMLResponse(f"Tek seferde en fazla {MAX_PATIENT_MEDIA_UPLOAD_FILES} görüntü yükleyebilirsiniz.", status_code=400)
    try:
        validate_upload_batch(selected_files, maximum_file=MAX_PATIENT_MEDIA_FILE_BYTES,
                              maximum_total=MAX_PATIENT_MEDIA_BATCH_BYTES)
    except HTTPException as exc:
        return HTMLResponse(str(exc.detail), status_code=exc.status_code)

    try:
        with Session(engine, expire_on_commit=False) as auth_session:
            patient = auth_session.get(Patient, patient_id)
            if not patient:
                return HTMLResponse("Hasta bulunamadı", status_code=404)
            if user.role != "ADMIN" and patient.owner_user_id != user.id:
                return HTMLResponse("Bu hastaya erişim yetkiniz yok.", status_code=403)
            owner_id = patient.owner_user_id if patient.owner_user_id is not None else user.id

        pending_media: list[PatientMedia] = []
        valid_count = 0
        for upload in selected_files:
            original_name = Path(upload.filename).name
            extension = Path(original_name).suffix.lower()
            if extension not in allowed_extensions:
                continue

            stored_name = f"patient_{patient_id}_{uuid.uuid4().hex}{extension}"
            destination = UPLOAD_DIR / stored_name
            saved_paths.append(destination)
            total = 0
            with destination.open("wb") as buffer:
                while True:
                    chunk = upload.file.read(1024 * 1024)
                    if not chunk:
                        break
                    total += len(chunk)
                    if total > max_bytes:
                        raise ValueError("Bir görüntü en fazla 12 MiB olabilir.")
                    buffer.write(chunk)

            if not _patient_media_has_valid_signature(destination, extension):
                raise ValueError("Seçilen dosyalardan biri geçerli bir JPG, PNG veya WEBP görüntüsü değil.")
            # The browser upload path must apply the same orientation and
            # metadata privacy rules as native uploads before durable storage.
            sanitize_clinical_media_image(destination, extension, max_pixels=40_000_000)
            storage_persist_file(destination)
            pending_media.append(PatientMedia(
                patient_id=patient_id,
                owner_user_id=owner_id,
                original_filename=original_name,
                stored_filename=stored_name,
                file_path=str(destination),
                media_type=normalized_type,
                tooth_number=(tooth_number or "").strip() or None,
                note=(note or "").strip() or None,
            ))
            valid_count += 1

        if valid_count == 0:
            return HTMLResponse("Kaydedilecek geçerli JPG/PNG/WEBP görüntüsü seçilmedi.", status_code=400)

        with Session(engine, expire_on_commit=False) as s:
            patient_query = select(Patient).where(Patient.id == patient_id)
            if engine.dialect.name == "postgresql":
                patient_query = patient_query.with_for_update()
            live_patient = s.exec(patient_query).first()
            if not live_patient or (user.role != "ADMIN" and live_patient.owner_user_id != user.id):
                raise ValueError("Hasta silindi veya erişim yetkiniz değişti.")
            s.add_all(pending_media)
            s.commit()
    except ValueError as exc:
        for path in saved_paths:
            storage_delete(path)
        return HTMLResponse(str(exc), status_code=400)
    except Exception:
        for path in saved_paths:
            storage_delete(path)
        raise

    return RedirectResponse(f"/patients/{patient_id}#clinical-media", status_code=303)


@app.get("/patients/{patient_id}/media/{media_id}/file")
def patient_media_file(request: Request, patient_id: int, media_id: int):
    # Clinical originals are private patient data. Keep every response out of
    # shared caches, including errors and the post-storage authorization check.
    private_headers = {
        "Cache-Control": "private, no-store",
        "Pragma": "no-cache",
        "Vary": "Cookie",
        "X-Content-Type-Options": "nosniff",
        "Content-Security-Policy": "default-src 'none'; sandbox",
    }

    def private_error(detail: str, status_code: int, extra_headers: Optional[dict] = None):
        headers = dict(private_headers)
        if extra_headers:
            headers.update(extra_headers)
        return HTMLResponse(detail, status_code=status_code, headers=headers)

    user = get_current_user(request)
    if not user:
        return private_error("Yetkisiz erişim.", 401)

    with Session(engine, expire_on_commit=False) as s:
        patient = s.get(Patient, patient_id)
        media = s.get(PatientMedia, media_id)
        if not patient or not media or media.patient_id != patient_id or not media.file_path:
            return private_error("Klinik görüntü bulunamadı.", 404)
        if user.role != "ADMIN" and patient.owner_user_id != user.id:
            return private_error("Bu hastaya erişim yetkiniz yok.", 403)
        if user.role != "ADMIN" and media.owner_user_id != user.id:
            return private_error("Bu klinik görüntüye erişim yetkiniz yok.", 403)
        reference = media.file_path
        original_filename = media.original_filename

    try:
        # R2 hydration is deliberately outside the DB pool. The authorization
        # and immutable source identity are rechecked after this network wait.
        path = storage_ensure_local(reference)
    except FileNotFoundError:
        return private_error("Klinik görüntü dosyası bulunamadı.", 404)
    except Exception:
        logger.exception("Clinical media original hydration failed for media_id=%s", media_id)
        return private_error(
            "Klinik görüntü deposuna şu anda erişilemiyor.",
            503,
            {"Retry-After": "2"},
        )

    try:
        with Session(engine, expire_on_commit=False) as verify:
            current_patient = verify.get(Patient, patient_id)
            current_media = verify.get(PatientMedia, media_id)
            still_owned = bool(
                current_patient
                and current_media
                and current_media.patient_id == patient_id
                and current_media.file_path == reference
                and current_media.original_filename == original_filename
                and (
                    user.role == "ADMIN"
                    or (
                        current_patient.owner_user_id == user.id
                        and current_media.owner_user_id == user.id
                    )
                )
            )
    except Exception:
        logger.exception("Clinical media original ownership recheck failed for media_id=%s", media_id)
        return private_error(
            "Klinik görüntü güvenli biçimde doğrulanamadı; lütfen yeniden deneyin.",
            503,
            {"Retry-After": "2"},
        )

    if not still_owned:
        return private_error("Klinik görüntü bulunamadı.", 404)

    media_type = {
        ".jpg": "image/jpeg",
        ".jpeg": "image/jpeg",
        ".png": "image/png",
        ".webp": "image/webp",
    }.get(Path(path).suffix.lower(), "application/octet-stream")
    return FileResponse(path, media_type=media_type, headers=private_headers)


@app.get("/patients/{patient_id}/media/page")
def patient_media_gallery_page(request: Request, patient_id: int, before: Optional[int] = None):
    """Cookie-authenticated, bounded gallery paging for the web patient profile."""
    from app.clinical_media_gallery import (
        CLINICAL_MEDIA_GALLERY_PAGE_SIZE,
        normalize_media_page_cursor,
        serialize_media_page,
    )

    def private_json(payload, status_code=200):
        result = JSONResponse(payload, status_code=status_code)
        result.headers.update({
            "Cache-Control": "private, no-store",
            "Pragma": "no-cache",
            "Vary": "Cookie",
            "X-Content-Type-Options": "nosniff",
        })
        return result

    user = get_current_user(request)
    if not user:
        return private_json({"ok": False, "error": "Oturum gerekli."}, 401)
    try:
        before_id = normalize_media_page_cursor(before)
    except ValueError:
        return private_json({"ok": False, "error": "Geçersiz galeri imleci."}, 400)

    with Session(engine, expire_on_commit=False) as s:
        patient = s.get(Patient, patient_id)
        if not patient:
            return private_json({"ok": False, "error": "Hasta bulunamadı."}, 404)
        if user.role != "ADMIN" and patient.owner_user_id != user.id:
            return private_json({"ok": False, "error": "Bu hastaya erişim yetkiniz yok."}, 403)
        media_owner_id = patient.owner_user_id if patient.owner_user_id is not None else user.id
        query = select(PatientMedia).where(
            PatientMedia.patient_id == patient_id,
            PatientMedia.owner_user_id == media_owner_id,
        )
        if before_id is not None:
            query = query.where(PatientMedia.id < before_id)
        rows = s.exec(
            query.order_by(PatientMedia.id.desc()).limit(CLINICAL_MEDIA_GALLERY_PAGE_SIZE + 1)
        ).all()
        payload = serialize_media_page(rows, patient_id, CLINICAL_MEDIA_GALLERY_PAGE_SIZE)
    return private_json(payload)


@app.get("/patients/{patient_id}/media/{media_id}/thumbnail")
def patient_media_thumbnail(request: Request, patient_id: int, media_id: int):
    """Serve a private, lazily generated derivative without exposing storage keys."""
    user = get_current_user(request)
    if not user:
        return HTMLResponse("Yetkisiz erişim.", status_code=401)

    with Session(engine, expire_on_commit=False) as s:
        patient = s.get(Patient, patient_id)
        media = s.get(PatientMedia, media_id)
        if not patient or not media or media.patient_id != patient_id:
            return HTMLResponse("Klinik görüntü bulunamadı.", status_code=404)
        if user.role != "ADMIN" and patient.owner_user_id != user.id:
            return HTMLResponse("Bu hastaya erişim yetkiniz yok.", status_code=403)
        if user.role != "ADMIN" and media.owner_user_id != user.id:
            return HTMLResponse("Bu klinik görüntüye erişim yetkiniz yok.", status_code=403)
        reference = media.file_path
        if not reference:
            return HTMLResponse("Klinik görüntü dosyası bulunamadı.", status_code=404)

    from app.clinical_media_thumbnail import ensure_thumbnail, delete_thumbnail
    try:
        path = ensure_thumbnail(reference)
        # The row can be deleted or reassigned while R2 hydration/generation runs.
        # Recheck patient + media ownership before serving the derivative.
        with Session(engine, expire_on_commit=False) as verify:
            current_patient = verify.get(Patient, patient_id)
            current_media = verify.get(PatientMedia, media_id)
            still_owned = bool(
                current_patient
                and current_media
                and current_media.patient_id == patient_id
                and current_media.file_path == reference
                and (
                    user.role == "ADMIN"
                    or (
                        current_patient.owner_user_id == user.id
                        and current_media.owner_user_id == user.id
                    )
                )
            )
        if not still_owned:
            try:
                delete_thumbnail(reference)
            except Exception:
                logger.exception("Failed to clean orphan clinical thumbnail for media_id=%s", media_id)
            return HTMLResponse("Klinik görüntü bulunamadı.", status_code=404)
    except FileNotFoundError:
        return HTMLResponse("Klinik görüntü dosyası bulunamadı.", status_code=404)
    except ValueError:
        return HTMLResponse("Klinik görüntü önizlemesi oluşturulamadı.", status_code=415)
    except Exception:
        logger.exception("Clinical media thumbnail generation failed for media_id=%s", media_id)
        return HTMLResponse(
            "Önizleme deposuna şu anda erişilemiyor.",
            status_code=503,
            headers={"Retry-After": "2", "Cache-Control": "private, no-store"},
        )

    return FileResponse(
        path,
        media_type="image/jpeg",
        filename=f"clinical-{media_id}-thumbnail.jpg",
        content_disposition_type="inline",
        headers={
            "Cache-Control": "private, no-store",
            "Pragma": "no-cache",
            "Vary": "Cookie",
            "X-Content-Type-Options": "nosniff",
            "Content-Security-Policy": "default-src 'none'; sandbox",
        },
    )


@app.post("/patients/{patient_id}/media/{media_id}/delete")
def delete_patient_media(request: Request, patient_id: int, media_id: int):
    user = get_current_user(request)
    if not user:
        return RedirectResponse("/login", status_code=303)

    file_path = None
    queued = False
    with Session(engine, expire_on_commit=False) as s:
        patient_query = select(Patient).where(Patient.id == patient_id)
        if engine.dialect.name == "postgresql":
            patient_query = patient_query.with_for_update()
        patient = s.exec(patient_query).first()
        media = s.get(PatientMedia, media_id)
        if not patient or not media or media.patient_id != patient_id:
            return HTMLResponse("Klinik görüntü bulunamadı.", status_code=404)
        if user.role != "ADMIN" and patient.owner_user_id != user.id:
            return HTMLResponse("Bu hastaya erişim yetkiniz yok.", status_code=403)
        if user.role != "ADMIN" and media.owner_user_id != user.id:
            return HTMLResponse("Bu klinik görüntüye erişim yetkiniz yok.", status_code=403)
        file_path = media.file_path
        from app.clinical_media_thumbnail import thumbnail_reference
        thumbnail_path = thumbnail_reference(file_path) if file_path else None
        queued = work_jobs.enqueue_patient_media_cleanup(s, file_path) if file_path else True
        thumbnail_queued = work_jobs.enqueue_patient_media_cleanup(s, thumbnail_path) if thumbnail_path else True
        s.delete(media)
        s.commit()

    if file_path and not queued:
        storage_delete(file_path)
    if thumbnail_path and not thumbnail_queued:
        storage_delete(thumbnail_path)
    return RedirectResponse(f"/patients/{patient_id}#clinical-media", status_code=303)


@app.post("/patients/{patient_id}/media/delete-all")
def delete_all_patient_media(request: Request, patient_id: int):
    user = get_current_user(request)
    if not user:
        return RedirectResponse("/login", status_code=303)

    fallback_paths: list[str] = []
    with Session(engine, expire_on_commit=False) as s:
        patient_query = select(Patient).where(Patient.id == patient_id)
        if engine.dialect.name == "postgresql":
            patient_query = patient_query.with_for_update()
        patient = s.exec(patient_query).first()
        if not patient:
            return HTMLResponse("Hasta bulunamadı", status_code=404)
        if user.role != "ADMIN" and patient.owner_user_id != user.id:
            return HTMLResponse("Bu hastaya erişim yetkiniz yok.", status_code=403)

        media_owner_id = patient.owner_user_id if patient.owner_user_id is not None else user.id
        # Bound ORM memory while keeping the patient row locked for the entire
        # metadata-delete transaction. Uploads and other deletes take the same lock.
        while True:
            media_query = select(PatientMedia).where(
                PatientMedia.patient_id == patient_id,
                PatientMedia.owner_user_id == media_owner_id,
            ).order_by(PatientMedia.id).limit(100)
            if engine.dialect.name == "postgresql":
                media_query = media_query.with_for_update()
            media_items = s.exec(media_query).all()
            if not media_items:
                break
            for media in media_items:
                from app.clinical_media_thumbnail import thumbnail_reference
                if not work_jobs.enqueue_patient_media_cleanup(s, media.file_path):
                    fallback_paths.append(media.file_path)
                thumbnail_path = thumbnail_reference(media.file_path)
                if not work_jobs.enqueue_patient_media_cleanup(s, thumbnail_path):
                    fallback_paths.append(thumbnail_path)
                s.delete(media)
            s.flush()
            s.expunge_all()
        s.commit()

    # Only legacy/unrecognized paths retain the old synchronous fallback.
    for file_path in fallback_paths:
        storage_delete(file_path)
    return RedirectResponse(f"/patients/{patient_id}#clinical-media", status_code=303)


@app.get("/analyses", response_class=HTMLResponse)
def all_analyses(request: Request):
    user = get_current_user(request)

    if not user:
        return RedirectResponse("/login", status_code=303)

    items = []

    with Session(engine, expire_on_commit=False) as s:
        patient_analyses = s.exec(
            select(Analysis).order_by(Analysis.id.desc())
        ).all()

        for analysis in patient_analyses:
            patient = s.get(Patient, analysis.patient_id)

            if not patient:
                continue

            if user.role != "ADMIN" and patient.owner_user_id != user.id:
                continue

            patient_name = (
                f"{patient.first_name or ''} {patient.last_name or ''}"
            ).strip() or patient.anonymous_id or "Hasta"

            items.append({
                "is_guest": False,
                "patient_name": patient_name,
                "tooth_number": analysis.tooth_number,
                "clinical_notes": analysis.clinical_notes,
                "created_at": analysis.created_at,
                "result_url": f"/analysis/{analysis.id}",
            })

        guest_analyses = s.exec(
            select(GuestAnalysis).order_by(GuestAnalysis.id.desc())
        ).all()

        for analysis in guest_analyses:
            if user.role != "ADMIN" and analysis.owner_user_id != user.id:
                continue

            items.append({
                "is_guest": True,
                "patient_name": "",
                "tooth_number": analysis.tooth_number,
                "clinical_notes": analysis.clinical_notes,
                "created_at": analysis.created_at,
                "result_url": f"/analysis/guest/{analysis.id}",
            })

    items.sort(
        key=lambda x: x["created_at"] or datetime.min,
        reverse=True,
    )

    return templates.TemplateResponse(
        request=request,
        name="analyses_all.html",
        context={
            "analyses": items,
        },
    )


# === TEMP_XRAY_TRACE_ENDPOINT_BEGIN ===
@app.get("/analysis/diagnostics/trace")
def xray_trace_diagnostics(request: Request, limit: int = 200):
    user = get_current_user(request)
    if not user:
        return JSONResponse({"ok": False, "error": "Oturumunuz sona ermiş."}, status_code=401)
    return JSONResponse(
        {"ok": True, "events": get_xray_trace_events(user.id, limit=limit)},
        headers={"Cache-Control": "no-store"},
    )
# === TEMP_XRAY_TRACE_ENDPOINT_END ===


@app.get("/analysis/new", response_class=HTMLResponse)
def analysis_choice(request: Request):
    user = get_current_user(request)
    if not user:
        return RedirectResponse("/login", status_code=303)

    return templates.TemplateResponse(
        request=request,
        name="analysis_choice.html",
        context={}
    )


@app.get("/analysis/guest/new", response_class=HTMLResponse)
def guest_analysis_new(request: Request):
    user = get_current_user(request)
    if not user:
        return RedirectResponse("/login", status_code=303)

    return templates.TemplateResponse(
        request=request,
        name="guest_analysis_new.html",
        context={}
    )


@app.get("/analysis/new/{patient_id}", response_class=HTMLResponse)
def new_analysis(
    request: Request,
    patient_id: int,
    media_id: Optional[int] = None,
    media_ids: Optional[str] = None,
):
    user = get_current_user(request)
    if not user:
        return RedirectResponse("/login", status_code=303)

    requested_ids = _parse_patient_media_ids(media_ids)
    if media_id is not None and media_id not in requested_ids:
        requested_ids.insert(0, media_id)
    if len(requested_ids) > MAX_ANALYSIS_IMAGES:
        return HTMLResponse(f"Tek analizde en fazla {MAX_ANALYSIS_IMAGES} kayıtlı görüntü seçebilirsiniz.", status_code=400)

    selected_media: list[PatientMedia] = []
    with Session(engine, expire_on_commit=False) as s:
        patient = s.get(Patient, patient_id)

        if not patient:
            return HTMLResponse("Hasta bulunamadı", status_code=404)

        if user.role != "ADMIN" and patient.owner_user_id != user.id:
            return HTMLResponse("Bu hastaya erişim yetkiniz yok.", status_code=403)

        for selected_id in requested_ids:
            media = s.get(PatientMedia, selected_id)
            if not media or media.patient_id != patient_id:
                return HTMLResponse("Klinik görüntü bulunamadı.", status_code=404)
            if user.role != "ADMIN" and media.owner_user_id != user.id:
                return HTMLResponse("Bu klinik görüntüye erişim yetkiniz yok.", status_code=403)
            selected_media.append(media)

    return templates.TemplateResponse(
        request=request,
        name="analysis_new.html",
        context={
            "patient": patient,
            "selected_media": selected_media,
            "selected_media_ids": ",".join(str(media.id) for media in selected_media),
            "analysis_image_limit": MAX_ANALYSIS_IMAGES,
        },
    )


def _get_specialty_rag_context(
    patient,
    analysis,
    assets,
    extra_text="",
    vision_payload=None,
):
    image_types = [
        asset.image_type
        for asset in assets
        if asset.image_type
    ]

    routing_text = "\n".join(
        x for x in [
            analysis.clinical_notes or "",
            extra_text or "",
        ]
        if x
    )

    router = route_clinical_case(
        structured_vision=json.dumps(vision_payload, ensure_ascii=False, separators=(",", ":")) if vision_payload is not None else None,
        age=patient.age,
        tooth_number=analysis.tooth_number or "",
        clinical_notes=analysis.clinical_notes or "",
        chief_complaint=patient.chief_complaint or "",
        extra_text=extra_text or "",
        image_paths=[str(storage_ensure_local(asset.file_path)) for asset in assets if asset.file_path],
        stored_image_types=image_types,
        cache_key=f"patient:{patient.id}:{analysis.id}",
        top_k=5,
    )
    image_types = router.get("image_types") or image_types
    routing_findings = router.get("routing_findings") or []
    routing_signal_text = router.get("canonical_signal_text") or ""

    ranked = router.get("ranked_specialties", [])

    # === TEMP_XRAY_TRACE_ROUTER_RESULT_BEGIN ===
    xray_trace_event(
        "rag.router.result",
        ranked=[
            {
                "specialty": item.get("specialty"),
                "label": item.get("label"),
                "score": item.get("score"),
            }
            for item in ranked[:5]
            if isinstance(item, dict)
        ],
        image_types=image_types,
    )
    # === TEMP_XRAY_TRACE_ROUTER_RESULT_END ===

    specialties = [
        item.get("specialty")
        for item in ranked
        if item.get("specialty")
    ][:5]

    labels = [
        item.get("label")
        for item in ranked
        if item.get("label")
    ][:5]

    rag_query = f"""
Hasta yaşı: {patient.age if patient.age is not None else ""}
Diş: {analysis.tooth_number or ""}
Hasta şikayeti: {patient.chief_complaint or ""}
Klinik bilgi: {analysis.clinical_notes or ""}
Ek hekim bilgisi: {extra_text or ""}
AI yönlendirme bulguları: {"; ".join(routing_findings)}
AI standart klinik sinyalleri: {routing_signal_text}
Görüntü tipleri: {", ".join(image_types)}

İlgili dental branşlar:
{", ".join(labels)}

Bu vaka için görüntü bulguları, klinik değerlendirme,
ayırıcı tanı, ek değerlendirme ve tedavi yaklaşımı
açısından en ilgili güncel kanıtları bul.
"""

    # === TEMP_XRAY_TRACE_RAG_CONTEXT_BEGIN ===
    _rag_trace_started = _xray_trace_time.perf_counter()
    xray_trace_event(
        "rag.search.begin",
        specialties=specialties,
        specialty_labels=labels,
    )
    context = get_specialty_relevant_context(
        rag_query,
        specialties=specialties,
        top_k=5,
        max_chars=7000,
    )
    _rag_sources = re.findall(r"\[KAYNAK:\s*([^\]]+)\]", context or "")
    # MOTOR KANIT BAĞLAMI (tur 5, 2027-01-02): Tek Bilgi Deposu'ndan ek kanıt —
    # eski kartlar korunur; ajanlar/depo kapalıysa sessizce boş (fail-safe).
    from app.dental_motor_context import motor_context_block
    _motor_block = motor_context_block(
        rag_query, specialties,
        tooth_number=analysis.tooth_number or "",
        clinical_notes=analysis.clinical_notes or "",
    )
    if _motor_block:
        context = (context or "") + "\n\n" + _motor_block
    xray_trace_event(
        "rag.search.success",
        context_chars=len(context or ""),
        source_count=len(_rag_sources),
        motor_block_chars=len(_motor_block or ""),
        sources=_rag_sources[:8],
        elapsed_ms=round((_xray_trace_time.perf_counter() - _rag_trace_started) * 1000, 1),
    )
    # === TEMP_XRAY_TRACE_RAG_CONTEXT_END ===

    return (
        "ROUTER TARAFINDAN SEÇİLEN BRANŞLAR:\n"
        + "\n".join(f"- {label}" for label in labels)
        + "\n\nGÖRÜNTÜ TİPLERİ:\n"
        + (", ".join(image_types) if image_types else "BELİRSİZ")
        + "\n\n"
        + context
    )



def _get_guest_specialty_rag_context(
    analysis,
    assets,
    extra_text="",
    vision_payload=None,
):
    image_types = [
        asset.image_type
        for asset in assets
        if asset.image_type
    ]

    routing_text = "\n".join(
        x for x in [
            analysis.clinical_notes or "",
            extra_text or "",
        ]
        if x
    )

    router = route_clinical_case(
        structured_vision=json.dumps(vision_payload, ensure_ascii=False, separators=(",", ":")) if vision_payload is not None else None,
        age=None,
        tooth_number=analysis.tooth_number or "",
        clinical_notes=analysis.clinical_notes or "",
        chief_complaint="",
        extra_text=extra_text or "",
        image_paths=[str(storage_ensure_local(asset.file_path)) for asset in assets if asset.file_path],
        stored_image_types=image_types,
        cache_key=f"guest:{analysis.id}",
        top_k=5,
    )
    image_types = router.get("image_types") or image_types
    routing_findings = router.get("routing_findings") or []
    routing_signal_text = router.get("canonical_signal_text") or ""

    ranked = router.get("ranked_specialties", [])

    # === TEMP_XRAY_TRACE_ROUTER_RESULT_BEGIN ===
    xray_trace_event(
        "rag.router.result",
        ranked=[
            {
                "specialty": item.get("specialty"),
                "label": item.get("label"),
                "score": item.get("score"),
            }
            for item in ranked[:5]
            if isinstance(item, dict)
        ],
        image_types=image_types,
    )
    # === TEMP_XRAY_TRACE_ROUTER_RESULT_END ===

    specialties = [
        item.get("specialty")
        for item in ranked
        if item.get("specialty")
    ][:5]

    labels = [
        item.get("label")
        for item in ranked
        if item.get("label")
    ][:5]

    rag_query = f"""
Diş: {analysis.tooth_number or ""}
Klinik bilgi: {analysis.clinical_notes or ""}
Ek hekim bilgisi: {extra_text or ""}
AI yönlendirme bulguları: {"; ".join(routing_findings)}
AI standart klinik sinyalleri: {routing_signal_text}
Görüntü tipleri: {", ".join(image_types)}

İlgili dental branşlar:
{", ".join(labels)}

Bu vaka için görüntü bulguları, klinik değerlendirme,
ayırıcı tanı, ek değerlendirme ve tedavi yaklaşımı
açısından en ilgili güncel kanıtları bul.
"""

    # === TEMP_XRAY_TRACE_RAG_CONTEXT_BEGIN ===
    _rag_trace_started = _xray_trace_time.perf_counter()
    xray_trace_event(
        "rag.search.begin",
        specialties=specialties,
        specialty_labels=labels,
    )
    context = get_specialty_relevant_context(
        rag_query,
        specialties=specialties,
        top_k=5,
        max_chars=7000,
    )
    _rag_sources = re.findall(r"\[KAYNAK:\s*([^\]]+)\]", context or "")
    # MOTOR KANIT BAĞLAMI (tur 5, 2027-01-02): Tek Bilgi Deposu'ndan ek kanıt —
    # eski kartlar korunur; ajanlar/depo kapalıysa sessizce boş (fail-safe).
    from app.dental_motor_context import motor_context_block
    _motor_block = motor_context_block(
        rag_query, specialties,
        tooth_number=analysis.tooth_number or "",
        clinical_notes=analysis.clinical_notes or "",
    )
    if _motor_block:
        context = (context or "") + "\n\n" + _motor_block
    xray_trace_event(
        "rag.search.success",
        context_chars=len(context or ""),
        source_count=len(_rag_sources),
        motor_block_chars=len(_motor_block or ""),
        sources=_rag_sources[:8],
        elapsed_ms=round((_xray_trace_time.perf_counter() - _rag_trace_started) * 1000, 1),
    )
    # === TEMP_XRAY_TRACE_RAG_CONTEXT_END ===

    return (
        "ROUTER TARAFINDAN SEÇİLEN BRANŞLAR:\n"
        + "\n".join(f"- {label}" for label in labels)
        + "\n\n"
        + context
    )




def _enqueue_work(session, kind, resource_type, resource_id, payload=None):
    job = work_jobs.enqueue(session, kind=kind, resource_type=resource_type,
                            resource_id=resource_id, payload=payload)
    if resource_type != "COURSE" and job.status in {"QUEUED", "RUNNING"}:
        model = GuestAnalysis if resource_type == "GUEST" else Analysis
        live = session.get(model, resource_id)
        live.status = "VISION_PENDING" if kind == "VISION" else "AI_ANALYZING"
        session.add(live)
    return job


def _queue_work(kind, resource_type, resource_id, payload=None):
    with Session(engine, expire_on_commit=False) as session:
        job = _enqueue_work(session, kind, resource_type, resource_id, payload)
        session.commit()
        return job


def _publish_clinical_result(session, analysis, serialized, *, status):
    session.close()
    guest = isinstance(analysis, GuestAnalysis)
    path = Path("uploads/ai_results") / ("guest" if guest else "patient") / str(analysis.id) / (secrets.token_hex(16) + ".json")
    # Register cleanup before remote upload. Ambiguous DB commits must never
    # delete an object that might already be the published analysis pointer.
    with Session(engine) as allocation:
        allocation.add(work_jobs.WorkGarbage(reference=str(path)))
        allocation.commit()
    storage_write_text(path, serialized, encoding="utf-8")
    try:
        work_jobs.guard_publication(session)
        live = session.get(type(analysis), analysis.id)
        if live is None:
            raise work_jobs.WorkCancelled("RESOURCE_DELETED")
        previous = live.result_path
        live.result_path = str(path)
        live.status = status
        session.add(live)
        job = work_jobs.current_job.get()
        if job is not None:
            live_job = session.get(work_jobs.WorkJob, job.id)
            result_status = (json.loads(serialized).get("ai_result") or {}).get("status")
            live_job.status = "FAILED" if result_status in {"AI_ERROR", "AI_INVALID"} else "DONE"
            live_job.error_code = result_status if live_job.status == "FAILED" else None
            live_job.result_ref = str(path)
            live_job.lease_token = None
            live_job.lease_until = None
            live_job.updated_at = work_jobs.now()
            session.add(live_job)
        if previous and previous != str(path):
            session.add(work_jobs.WorkGarbage(reference=previous))
        session.exec(__import__("sqlalchemy").delete(work_jobs.WorkGarbage).where(work_jobs.WorkGarbage.reference == str(path)))
        owner_id = None
        if guest:
            owner_id = getattr(live, "owner_user_id", None)
        else:
            patient = session.get(Patient, getattr(live, "patient_id", None))
            owner_id = patient.owner_user_id if patient else None
        realtime_event = _record_realtime_event(session, int(owner_id), "ANALYSIS_UPDATED", "analysis", live.id, {
            "analysis_id": live.id, "patient_id": getattr(live, "patient_id", None),
            "status": live.status, "result_ready": True, "stage": (json.loads(serialized).get("stage") or None),
        }) if owner_id else None
        session.commit()
        if realtime_event:
            on_loop(_publish_realtime_event, realtime_event)
    except BaseException:
        session.rollback()
        session.close()
        raise


def _result_reference(analysis, guest=False):
    return Path(analysis.result_path or f"uploads/ai_results/{'guest_' if guest else ''}{analysis.id}.json")


def _latest_work(session, resource_type, resource_id):
    return session.exec(select(work_jobs.WorkJob).where(
        work_jobs.WorkJob.resource_type == resource_type, work_jobs.WorkJob.resource_id == resource_id,
        work_jobs.WorkJob.kind.in_(["PRELIMINARY", "FINAL"]),
    ).order_by(work_jobs.WorkJob.id.desc()).limit(1)).first()


def _latest_vision_work(session, resource_type, resource_id):
    return session.exec(select(work_jobs.WorkJob).where(
        work_jobs.WorkJob.resource_type == resource_type, work_jobs.WorkJob.resource_id == resource_id,
        work_jobs.WorkJob.kind == "VISION",
    ).order_by(work_jobs.WorkJob.id.desc()).limit(1)).first()


def _pending_result(request, analysis, guest=False):
    with Session(engine, expire_on_commit=False) as session:
        job = _latest_work(session, "GUEST" if guest else "ANALYSIS", analysis.id)
    if job and job.kind != "VISION" and job.status != "DONE":
        return templates.TemplateResponse(request=request, name="work_pending.html", context={
            "job": job, "result_url": f"/analysis/{'guest/' if guest else ''}{analysis.id}",
        })
    return None


@app.get("/jobs/{job_id}")
def work_status(request: Request, job_id: int):
    user = get_current_user(request)
    with Session(engine) as session:
        job = session.get(work_jobs.WorkJob, job_id)
        if not user or not job or (job.owner_user_id != user.id and user.role != "ADMIN"):
            return JSONResponse({"ok": False}, status_code=404)
        return JSONResponse({"ok": True, "status": job.status, "retryable": job.status == "FAILED" or (job.status == "CANCELLED" and job.error_code == "USER_CANCELLED")},
                            headers={"Cache-Control": "no-store", "Retry-After": "5"})


@app.post("/jobs/{job_id}/cancel")
def cancel_work(request: Request, job_id: int):
    user = get_current_user(request)
    with Session(engine) as session:
        job = session.get(work_jobs.WorkJob, job_id)
        if not user or not job or (job.owner_user_id != user.id and user.role != "ADMIN"):
            return JSONResponse({"ok": False}, status_code=404)
        session.exec(__import__("sqlalchemy").update(work_jobs.WorkJob).where(
            work_jobs.WorkJob.id == job_id, work_jobs.WorkJob.status.in_(["QUEUED", "RUNNING"])
        ).values(status="CANCELLED", error_code="USER_CANCELLED", lease_token=None,
                 lease_until=None, updated_at=work_jobs.now()))
        session.commit()
    return JSONResponse({"ok": True})


@app.post("/jobs/{job_id}/retry")
def retry_work(request: Request, job_id: int):
    user = get_current_user(request)
    with Session(engine, expire_on_commit=False) as session:
        job = session.get(work_jobs.WorkJob, job_id)
        if not user or not job or (job.owner_user_id != user.id and user.role != "ADMIN"):
            return JSONResponse({"ok": False}, status_code=404)
        job = work_jobs.retry(session, job)
        session.commit()
        target = f"/notes/courses/{job.resource_id}" if job.resource_type == "COURSE" else f"/analysis/{'guest/' if job.resource_type == 'GUEST' else ''}{job.resource_id}"
    if job.kind == "VISION":
        target += "/viewer"
    return RedirectResponse(target, status_code=303)


def _enqueue_final(request, analysis_id, *, guest):
    user = get_current_user(request)
    if not user:
        return RedirectResponse("/login", status_code=303)
    with Session(engine) as session:
        _, owner, _ = work_jobs.source_identity(session, "FINAL", "GUEST" if guest else "ANALYSIS", analysis_id)
        if owner != user.id and user.role != "ADMIN":
            return HTMLResponse("Yetkisiz işlem.", status_code=404)
    form = on_loop(request.form)
    answers = {str(k): str(v) for k, v in form.items() if str(k).startswith("answer_")}
    _queue_work("FINAL", "GUEST" if guest else "ANALYSIS", analysis_id, payload=answers)
    return RedirectResponse(f"/analysis/{'guest/' if guest else ''}{analysis_id}", status_code=303)


@app.post("/analysis/guest/{analysis_id}/final", response_class=HTMLResponse)
@offload
def guest_final_analysis(request: Request, analysis_id: int):
    return _enqueue_final(request, analysis_id, guest=True)


@app.post("/analysis/{analysis_id}/final", response_class=HTMLResponse)
@offload
def final_analysis(request: Request, analysis_id: int):
    return _enqueue_final(request, analysis_id, guest=False)


@app.exception_handler(ObjectStorageError)
async def storage_unavailable(request, exc):
    return JSONResponse({"ok": False, "error": "Dosya servisi geçici olarak kullanılamıyor."},
                        status_code=503, headers={"Retry-After": "5"})


@app.exception_handler(ProviderBusy)
@app.exception_handler(work_jobs.WorkCapacity)
@app.exception_handler(CacheCapacityError)
async def work_capacity_error(request, exc):
    return JSONResponse({"ok": False, "error": "İşlem kapasitesi dolu. Lütfen biraz sonra tekrar deneyin."},
                        status_code=503, headers={"Retry-After": "5"})


@app.exception_handler(work_jobs.WorkCancelled)
async def stale_work_error(request, exc):
    return JSONResponse({"ok": False, "error": "Kaynak değişti veya artık mevcut değil. Analizi yeniden başlatın."}, status_code=409)


@app.exception_handler(Exception)
async def unhandled_server_error(request, exc):
    # Beklenmeyen istisnalar Starlette'te düz metin "Internal Server Error"
    # döndürür; mobil istemciler JSON ayrıştırması yapamayıp "yanıt okunamadı"
    # der. Son çare işleyicisi her zaman okunabilir JSON döndürür; istisna
    # sunucu günlüğüne yine düşer (ServerErrorMiddleware yeniden fırlatır).
    return JSONResponse(
        {"detail": "Sunucu geçici bir sorun yaşadı. Lütfen tekrar deneyin."},
        status_code=500, headers={"Retry-After": "2"},
    )


VALID_ANALYSIS_IMAGE_TYPES = {"PANORAMIC", "BITEWING", "PERIAPICAL", "INTRAORAL_PHOTO"}

def _analysis_image_type(value: Optional[str]) -> str:
    normalized = (value or "").strip().upper()
    return normalized if normalized in VALID_ANALYSIS_IMAGE_TYPES else "PANORAMIC"


def _persisted_vision_payload(session: Session, assets, modality_hint: str = "") -> dict:
    """Return one durable vision snapshot per asset; run a motor only for assets without one."""
    images, failures = [], []
    missing = []
    for asset in assets:
        try:
            snap = json.loads(asset.vision_snapshot_json) if asset.vision_snapshot_json else None
        except (TypeError, ValueError, json.JSONDecodeError):
            snap = None
        # Only successful motor snapshots are durable. Transient failures stay retryable.
        if isinstance(snap, dict) and snap.get("ok", True) and snap.get("status") != "unavailable" and snap.get("_inference_revision", "1") == os.getenv("DENTAL_INFERENCE_REVISION", "1"):
            images.append((asset, snap))
        else:
            missing.append(asset)

    if missing:
        session.close()
        fresh_images = []
        for start in range(0, len(missing), 4):
            batch = missing[start:start + 4]
            fresh = structured_vision_payload(
                [str(storage_ensure_local(asset.file_path)) for asset in batch],
                modality_hint=modality_hint,
                image_types=[asset.image_type or "OTHER" for asset in batch],
            )
            failures.extend(fresh.get("partial_failures") or [])
            fresh_images.extend(fresh.get("images") or [])
        work_jobs.guard_publication(session)
        for asset, snap in zip(missing, fresh_images):
            live = session.get(type(asset), asset.id)
            if live is None or live.file_path != asset.file_path or live.image_type != asset.image_type:
                raise work_jobs.WorkCancelled("ASSET_CHANGED")
            original_asset = asset
            asset = live
            snap = dict(snap)
            snap["_inference_revision"] = os.getenv("DENTAL_INFERENCE_REVISION", "1")
            snap["source_image_id"] = f"analysis_asset:{asset.id}"
            captured_at = asset.uploaded_at.isoformat() if asset.uploaded_at else None
            for pool in ("findings", "auxiliary_radiographic_findings", "image_level_findings"):
                for finding in snap.get(pool) or []:
                    if isinstance(finding, dict):
                        finding["source_image_id"] = snap["source_image_id"]
                        finding["captured_at"] = finding.get("captured_at") or captured_at
            if snap.get("ok", True) and snap.get("status") != "unavailable":
                asset.vision_snapshot_json = json.dumps(snap, ensure_ascii=False, separators=(",", ":"))
                original_asset.vision_snapshot_json = asset.vision_snapshot_json
                session.add(asset)
                images.append((asset, snap))
            else:
                asset.vision_snapshot_json = None
                session.add(asset)
                logger.error(
                    "vision motor unavailable asset=%s modality=%s error_type=%s error=%s",
                    getattr(asset, "id", None), getattr(asset, "image_type", None),
                    snap.get("error_type"), snap.get("error_message") or snap.get("error"),
                )
        session.commit()

    session.close()
    ordered = []
    by_id = {getattr(asset, "id", None): snap for asset, snap in images}
    for asset in assets:
        snap = by_id.get(getattr(asset, "id", None))
        if snap is not None:
            snap = dict(snap)
            snap["source_image_id"] = f"analysis_asset:{asset.id}"
            captured_at = asset.uploaded_at.isoformat() if asset.uploaded_at else None
            for pool in ("findings", "auxiliary_radiographic_findings", "image_level_findings"):
                for finding in snap.get(pool) or []:
                    if isinstance(finding, dict):
                        finding["source_image_id"] = snap["source_image_id"]
                        finding["captured_at"] = finding.get("captured_at") or captured_at
            ordered.append(snap)

    modalities = {str(x.get("modality")) for x in ordered if x.get("modality")}
    return {
        "status": "ok" if ordered and not failures else ("partial" if ordered else "vision_motor_unavailable"),
        "route": ("MIXED" if len(modalities) > 1 else (next(iter(modalities)) if modalities else "NONE")),
        "images": ordered,
        "partial_failures": failures,
    }



def _run_vision(analysis_id: int, *, guest: bool):
    model = GuestAnalysis if guest else Analysis
    asset_model = GuestImageAsset if guest else ImageAsset
    with Session(engine, expire_on_commit=False) as session:
        analysis = session.get(model, analysis_id)
        if analysis is None:
            raise work_jobs.WorkCancelled("RESOURCE_DELETED")
        condition = asset_model.guest_analysis_id == analysis_id if guest else asset_model.analysis_id == analysis_id
        assets = session.exec(select(asset_model).where(condition)).all()
        payload = _persisted_vision_payload(session, assets)
        work_jobs.guard_publication(session)
        analysis = session.get(model, analysis_id)
        if analysis is None:
            raise work_jobs.WorkCancelled("RESOURCE_DELETED")
        analysis.status = "VISION_READY" if payload.get("status") in {"ok", "partial"} else "VISION_ERROR"
        session.add(analysis)
        session.commit()
        # Keep successful snapshots; retries process only failed assets.
        if payload.get("status") != "ok":
            raise RuntimeError("VISION_PROVIDER_UNAVAILABLE")


def _run_analysis_vision(analysis_id: int):
    _run_vision(analysis_id, guest=False)


def _run_guest_vision(analysis_id: int):
    _run_vision(analysis_id, guest=True)


def _run_guest_preliminary_ai(analysis_id: int):
    from app.ai_engine import (
        PRELIMINARY_RESPONSE_SCHEMA,
        build_preliminary_prompt,
        parse_ai_result,
        validate_preliminary_result,
    )
    from app.ai_provider import ask_ai

    with Session(engine, expire_on_commit=False) as s:
        analysis = s.get(GuestAnalysis, analysis_id)

        if not analysis:
            return

        # === TEMP_XRAY_TRACE_GUEST_PRE_START_BEGIN ===
        _xray_case_started = _xray_trace_time.perf_counter()
        begin_xray_trace(
            getattr(analysis, "owner_user_id", None),
            stage="preliminary",
            analysis_id=analysis_id,
            guest=True,
        )
        xray_trace_event(
            "analysis.case.loaded",
            tooth_number=analysis.tooth_number or "",
            has_clinical_notes=bool(analysis.clinical_notes),
        )
        # === TEMP_XRAY_TRACE_GUEST_PRE_START_END ===

        assets = s.exec(
            select(GuestImageAsset).where(
                GuestImageAsset.guest_analysis_id == analysis_id
            )
        ).all()

        s.close()
        image_paths = [
            str(storage_ensure_local(asset.file_path))
            for asset in assets
            if asset.file_path
        ]

        image_path = image_paths[0] if image_paths else None

        # === TEMP_XRAY_TRACE_GUEST_PRE_IMAGES_BEGIN ===
        xray_trace_event(
            "analysis.images.ready",
            image_count=len(image_paths),
            image_types=[asset.image_type for asset in assets if asset.image_type],
        )
        # === TEMP_XRAY_TRACE_GUEST_PRE_IMAGES_END ===

        try:
            s.close()
            vision_payload = _persisted_vision_payload(s, assets)
            knowledge_context = _get_guest_specialty_rag_context(
                vision_payload=vision_payload,
                analysis=analysis,
                assets=assets,
            )

            vision_payload = _persisted_vision_payload(s, assets, knowledge_context)
            persisted_vision_text = json.dumps(vision_payload, ensure_ascii=False, separators=(",", ":"))

            prompt = build_preliminary_prompt(
                tooth_number=analysis.tooth_number or "",
                clinical_notes=analysis.clinical_notes or "",
                image_path=image_path,
                knowledge_context=knowledge_context,
            )

            # === TEMP_XRAY_TRACE_GUEST_PRE_AI_BEGIN ===
            xray_trace_event(
                "analysis.ai.begin",
                stage="preliminary",
                prompt_chars=len(prompt or ""),
                schema="preliminary",
            )
            # === TEMP_XRAY_TRACE_GUEST_PRE_AI_END ===
            s.close()
            ai_text = ask_ai(
                prompt,
                image_paths=image_paths,
                response_schema=PRELIMINARY_RESPONSE_SCHEMA,
                structured_vision=persisted_vision_text,
            )

            ai_result = validate_preliminary_result(parse_ai_result(ai_text))
            # === TEMP_XRAY_TRACE_GUEST_PRE_RESULT_BEGIN ===
            xray_trace_event(
                "analysis.ai.result",
                stage="preliminary",
                status=ai_result.get("status") if isinstance(ai_result, dict) else None,
                finding_count=len(ai_result.get("findings") or []) if isinstance(ai_result, dict) else 0,
                treatment_count=len(ai_result.get("treatment_options") or []) if isinstance(ai_result, dict) else 0,
                differential_count=len(ai_result.get("differential") or []) if isinstance(ai_result, dict) else 0,
                question_count=len(ai_result.get("questions") or []) if isinstance(ai_result, dict) else 0,
                question_types=[q.get("type") for q in (ai_result.get("questions") or []) if isinstance(q, dict)] if isinstance(ai_result, dict) else [],
            )
            # === TEMP_XRAY_TRACE_GUEST_PRE_RESULT_END ===

            # Geçerli JSON gelse bile beklenen klinik şemaya uymuyorsa 1 kez yeniden dene.
            if ai_result.get("status") == "AI_INVALID":
                # === TEMP_XRAY_TRACE_GUEST_PRE_SCHEMA_RETRY_BEGIN ===
                xray_trace_event("analysis.schema.retry", stage="preliminary")
                # === TEMP_XRAY_TRACE_GUEST_PRE_SCHEMA_RETRY_END ===
                s.close()
                ai_text = ask_ai(
                    prompt,
                    image_paths=image_paths,
                    response_schema=PRELIMINARY_RESPONSE_SCHEMA,
                    structured_vision=persisted_vision_text,
                )
                ai_result = validate_preliminary_result(parse_ai_result(ai_text))

        except Exception as e:
            # === TEMP_XRAY_TRACE_GUEST_PRE_ERROR_BEGIN ===
            xray_trace_event(
                "analysis.error",
                stage="preliminary",
                error_type=type(e).__name__,
                error_message=str(e),
            )
            # === TEMP_XRAY_TRACE_GUEST_PRE_ERROR_END ===
            ai_text = ""
            ai_result = {
                "status": "AI_ERROR",
                "error": str(e),
            }

        if isinstance(ai_result, dict):
            questions = ai_result.get("questions")
            if isinstance(questions, list):
                ai_result["questions"] = questions[:3]

        result_dir = Path("uploads/ai_results")
        result_dir.mkdir(parents=True, exist_ok=True)

        result_file = result_dir / f"guest_{analysis_id}.json"

        _publish_clinical_result(s, analysis, json.dumps(
                {
                    "ai_result": ai_result,
                    "ai_text": ai_text,
                    "stage": "PRELIMINARY",
                },
                ensure_ascii=False,
                indent=2,
            ), status="AI_ANALYZED")


        # === TEMP_XRAY_TRACE_GUEST_PRE_COMPLETE_BEGIN ===
        xray_trace_event(
            "analysis.complete",
            stage="preliminary",
            result_status=ai_result.get("status") if isinstance(ai_result, dict) else None,
            elapsed_ms=round((_xray_trace_time.perf_counter() - _xray_case_started) * 1000, 1),
        )
        end_xray_trace(stage="preliminary")
        # === TEMP_XRAY_TRACE_GUEST_PRE_COMPLETE_END ===


def _run_preliminary_ai(analysis_id: int):
    from app.ai_engine import (
        PRELIMINARY_RESPONSE_SCHEMA,
        build_preliminary_prompt,
        parse_ai_result,
        validate_preliminary_result,
    )
    from app.ai_provider import ask_ai

    with Session(engine, expire_on_commit=False) as s:
        analysis = s.get(Analysis, analysis_id)

        if not analysis:
            return

        # === TEMP_XRAY_TRACE_PATIENT_PRE_START_BEGIN ===
        _trace_patient = s.get(Patient, analysis.patient_id)
        _xray_case_started = _xray_trace_time.perf_counter()
        begin_xray_trace(
            getattr(_trace_patient, "owner_user_id", None),
            stage="preliminary",
            analysis_id=analysis_id,
            guest=False,
        )
        xray_trace_event(
            "analysis.case.loaded",
            tooth_number=analysis.tooth_number or "",
            has_clinical_notes=bool(analysis.clinical_notes),
            has_patient=bool(_trace_patient),
        )
        # === TEMP_XRAY_TRACE_PATIENT_PRE_START_END ===

        assets = s.exec(
            select(ImageAsset).where(
                ImageAsset.analysis_id == analysis_id
            )
        ).all()

        s.close()
        image_paths = [
            str(storage_ensure_local(asset.file_path))
            for asset in assets
            if asset.file_path
        ]

        image_path = image_paths[0] if image_paths else None

        # === TEMP_XRAY_TRACE_PATIENT_PRE_IMAGES_BEGIN ===
        xray_trace_event(
            "analysis.images.ready",
            image_count=len(image_paths),
            image_types=[asset.image_type for asset in assets if asset.image_type],
        )
        # === TEMP_XRAY_TRACE_PATIENT_PRE_IMAGES_END ===

        evidence_package = None

        try:
            rag_query = f"""
Diş: {analysis.tooth_number or ""}
Klinik bilgi: {analysis.clinical_notes or ""}
Dental vaka için tanı, ayırıcı tanı, gerekli değerlendirme
ve tedavi yaklaşımını etkileyebilecek güncel kanıtları bul.
"""

            patient = s.get(Patient, analysis.patient_id)
            if not patient:
                raise RuntimeError("Hasta kaydı bulunamadı.")

            s.close()
            vision_payload = _persisted_vision_payload(s, assets)
            knowledge_context = _get_specialty_rag_context(
                vision_payload=vision_payload,
                patient=patient,
                analysis=analysis,
                assets=assets,
            )

            # Build the selected-tooth evidence package before the clinical LLM runs.
            # Image findings stay owned by dedicated vision motors; Gemini receives
            # structured evidence, the tooth record and RAG context, never image pixels.
            tooth_evidence_context = ""
            try:
                selected_fdi = int((analysis.tooth_number or "").strip())
                tooth_status = s.exec(
                    select(ToothStatus).where(
                        ToothStatus.patient_id == analysis.patient_id,
                        ToothStatus.tooth_number == str(selected_fdi),
                    )
                ).first()
                surface_rows = s.exec(
                    select(ToothSurfaceStatus).where(
                        ToothSurfaceStatus.patient_id == analysis.patient_id,
                        ToothSurfaceStatus.tooth_number == str(selected_fdi),
                    )
                ).all()
                treatment_rows = s.exec(
                    select(Treatment).where(
                        Treatment.patient_id == analysis.patient_id,
                        Treatment.tooth_number == str(selected_fdi),
                    )
                ).all()

                tooth_record = {
                    "status": (
                        {
                            "status": tooth_status.status,
                            "note": tooth_status.note,
                            "updated_at": tooth_status.updated_at.isoformat() if tooth_status.updated_at else None,
                        }
                        if tooth_status else None
                    ),
                    "surfaces": [
                        {
                            "surface": row.surface,
                            "status": row.status,
                            "note": row.note,
                            "updated_at": row.updated_at.isoformat() if row.updated_at else None,
                        }
                        for row in surface_rows
                    ],
                    "treatment_history": [
                        {
                            "treatment_name": row.treatment_name,
                            "treatment_date": row.treatment_date,
                            "material": row.material,
                            "doctor_note": row.doctor_note,
                            "result": row.result,
                        }
                        for row in treatment_rows
                    ],
                }

                vision_payload = _persisted_vision_payload(s, assets, knowledge_context)

                persisted_vision_text = json.dumps(vision_payload, ensure_ascii=False, separators=(",", ":"))

                evidence_package = build_tooth_evidence_package(
                    tooth_fdi=selected_fdi,
                    modality_results=vision_payload.get("images") or [],
                    tooth_record=tooth_record,
                    manual_findings=(),
                    clinical_context={
                        "clinical_notes": analysis.clinical_notes or "",
                        "chief_complaint": patient.chief_complaint or "",
                        "vision_status": vision_payload.get("status"),
                        "vision_route": vision_payload.get("route"),
                        "partial_failures": vision_payload.get("partial_failures") or [],
                    },
                )
                tooth_evidence_context = json.dumps(
                    evidence_package,
                    ensure_ascii=False,
                    separators=(",", ":"),
                )
            except (TypeError, ValueError):
                # Invalid/missing FDI keeps the legacy flow; never guess a tooth.
                tooth_evidence_context = ""

            if tooth_evidence_context:
                knowledge_context += (
                    "\n\nDENTALAI TOOTH EVIDENCE PACKAGE — SEÇİLEN DİŞ İÇİN YAPILANDIRILMIŞ KANIT:\n"
                    + tooth_evidence_context
                    + "\nRejected kanıtı kullanma; unassigned_image_evidence öğelerini seçilen dişe aitmış gibi kabul etme."
                )

            prompt = build_preliminary_prompt(
                tooth_number=analysis.tooth_number or "",
                clinical_notes=analysis.clinical_notes or "",
                image_path=image_path,
                knowledge_context=knowledge_context
            )

            # === TEMP_XRAY_TRACE_PATIENT_PRE_AI_BEGIN ===
            xray_trace_event(
                "analysis.ai.begin",
                stage="preliminary",
                prompt_chars=len(prompt or ""),
                schema="preliminary",
            )
            # === TEMP_XRAY_TRACE_PATIENT_PRE_AI_END ===
            s.close()
            ai_text = ask_ai(
                prompt,
                image_paths=image_paths,
                response_schema=PRELIMINARY_RESPONSE_SCHEMA,
                structured_vision=persisted_vision_text,
            )

            ai_result = validate_preliminary_result(parse_ai_result(ai_text))
            # === TEMP_XRAY_TRACE_PATIENT_PRE_RESULT_BEGIN ===
            xray_trace_event(
                "analysis.ai.result",
                stage="preliminary",
                status=ai_result.get("status") if isinstance(ai_result, dict) else None,
                finding_count=len(ai_result.get("findings") or []) if isinstance(ai_result, dict) else 0,
                treatment_count=len(ai_result.get("treatment_options") or []) if isinstance(ai_result, dict) else 0,
                differential_count=len(ai_result.get("differential") or []) if isinstance(ai_result, dict) else 0,
                question_count=len(ai_result.get("questions") or []) if isinstance(ai_result, dict) else 0,
                question_types=[q.get("type") for q in (ai_result.get("questions") or []) if isinstance(q, dict)] if isinstance(ai_result, dict) else [],
            )
            # === TEMP_XRAY_TRACE_PATIENT_PRE_RESULT_END ===

            if ai_result.get("status") == "AI_INVALID":
                # === TEMP_XRAY_TRACE_PATIENT_PRE_SCHEMA_RETRY_BEGIN ===
                xray_trace_event("analysis.schema.retry", stage="preliminary")
                # === TEMP_XRAY_TRACE_PATIENT_PRE_SCHEMA_RETRY_END ===
                s.close()
                ai_text = ask_ai(
                    prompt,
                    image_paths=image_paths,
                    response_schema=PRELIMINARY_RESPONSE_SCHEMA,
                structured_vision=persisted_vision_text,
                )
                ai_result = validate_preliminary_result(parse_ai_result(ai_text))

        except Exception as e:
            # === TEMP_XRAY_TRACE_PATIENT_PRE_ERROR_BEGIN ===
            xray_trace_event(
                "analysis.error",
                stage="preliminary",
                error_type=type(e).__name__,
                error_message=str(e),
            )
            # === TEMP_XRAY_TRACE_PATIENT_PRE_ERROR_END ===
            ai_text = ""
            ai_result = {
                "status": "AI_ERROR",
                "error": str(e)
            }

        if isinstance(ai_result, dict):
            questions = ai_result.get("questions")

            if isinstance(questions, list):
                ai_result["questions"] = questions[:3]

        result_dir = Path("uploads/ai_results")
        result_dir.mkdir(parents=True, exist_ok=True)

        result_file = result_dir / f"{analysis_id}.json"

        _publish_clinical_result(s, analysis, json.dumps(
                {
                    "ai_result": ai_result,
                    "ai_text": ai_text,
                    "stage": "PRELIMINARY",
                    "tooth_evidence": evidence_package,
                },
                ensure_ascii=False,
                indent=2
            ), status="AI_ANALYZED")


        # === TEMP_XRAY_TRACE_PATIENT_PRE_COMPLETE_BEGIN ===
        xray_trace_event(
            "analysis.complete",
            stage="preliminary",
            result_status=ai_result.get("status") if isinstance(ai_result, dict) else None,
            elapsed_ms=round((_xray_trace_time.perf_counter() - _xray_case_started) * 1000, 1),
        )
        end_xray_trace(stage="preliminary")
        # === TEMP_XRAY_TRACE_PATIENT_PRE_COMPLETE_END ===



@app.post("/analysis/guest/new")
@offload
def create_guest_analysis(
    request: Request,
    background_tasks: BackgroundTasks,
    tooth_number: Optional[str] = Form(None),
    clinical_notes: Optional[str] = Form(None),
    ai_consent: Optional[str] = Form(None),
    images: list[UploadFile] = File(default=[]),
):
    if ai_consent != "on":
        return HTMLResponse(
            "Analiz başlatmak için radyograf ve klinik bilgilerinizin yapay zekâ ile işlenmesine açık rıza vermeniz gerekir.",
            status_code=400,
        )

    user = get_current_user(request)

    if not user:
        return RedirectResponse("/login", status_code=303)

    with Session(engine, expire_on_commit=False) as s:
        analysis = GuestAnalysis(
            owner_user_id=user.id,
            tooth_number=tooth_number,
            clinical_notes=clinical_notes,
            status="ANALYZING",
        )

        s.add(AgreementAcceptance(
            user_id=user.id,
            agreement_type="AI_GUEST_ANALYSIS",
            agreement_version=LEGAL_VERSION,
        ))
        s.add(analysis)
        s.commit()
        s.refresh(analysis)
        s.close()
        pending_assets = []

        allowed_extensions = {".jpg", ".jpeg", ".png", ".webp"}
        valid_images = [img for img in images if img and img.filename]
        if len(valid_images) > 4:
            return HTMLResponse("Tek analizde en fazla 4 görüntü yükleyebilirsiniz.", status_code=400)

        for image in valid_images:
            if not image or not image.filename:
                continue

            original_name = Path(image.filename).name
            extension = Path(original_name).suffix.lower()

            if extension not in allowed_extensions:
                continue

            stored_name = (
                f"guest_analysis_{analysis.id}_"
                f"{uuid.uuid4().hex}{extension}"
            )

            destination = UPLOAD_DIR / stored_name

            copy_image(image.file, destination)
            sanitize_clinical_media_image(destination, extension, max_pixels=40_000_000)

            storage_persist_file(destination)

            asset = GuestImageAsset(
                guest_analysis_id=analysis.id,
                original_filename=original_name,
                stored_filename=stored_name,
                file_path=str(destination),
                image_type=classify_dental_image(str(destination)),
            )

            pending_assets.append(asset)

        # Serialize the final guest-upload publication with account erasure.
        # Erasure locks the same User row before deleting guest rows and assets.
        live_user_stmt = select(User).where(User.id == user.id)
        if s.get_bind().dialect.name == "postgresql":
            live_user_stmt = live_user_stmt.with_for_update()
        live_user = s.exec(
            live_user_stmt.execution_options(populate_existing=True)
        ).first()
        if not live_user or not live_user.is_active:
            orphan_references = [
                asset.file_path for asset in pending_assets if asset.file_path
            ]
            s.rollback()
            if orphan_references:
                # The GuestAnalysis row may already have been erased while
                # uploads were being written. Queue those uncommitted assets
                # in a separate transaction so the cleanup survives this rollback.
                try:
                    with Session(engine, expire_on_commit=False) as cleanup_session:
                        rejected = 0
                        for reference in orphan_references:
                            if not work_jobs.enqueue_guest_analysis_cleanup(
                                cleanup_session, reference
                            ):
                                rejected += 1
                        cleanup_session.commit()
                    if rejected:
                        logger.warning(
                            "Guest upload cleanup allowlist rejected %s object(s)",
                            rejected,
                        )
                except Exception:
                    logger.exception(
                        "Guest upload cleanup receipt could not be persisted"
                    )
                    for reference in orphan_references:
                        try:
                            storage_delete(reference)
                        except Exception:
                            logger.exception("Guest upload cleanup fallback failed")
            raise work_jobs.WorkCancelled("OWNER_UNAVAILABLE")
        s.add_all(pending_assets)
        s.flush()
        _enqueue_work(s, "VISION" if pending_assets else "PRELIMINARY", "GUEST", analysis.id)
        s.commit()

        analysis_id = analysis.id

    target = f"/analysis/guest/{analysis_id}" + ("/viewer" if pending_assets else "")
    return RedirectResponse(url=target, status_code=303)


def _recover_failed_web_analysis_upload(analysis_id: int, references: list[str]) -> None:
    """Durably collect files from a failed web upload without deleting an ambiguous commit.

    Object-store writes happen after the initial Analysis allocation commit. If a
    later write or the final metadata commit fails, persist cleanup receipts in a
    fresh transaction. A fresh read fences an ambiguous commit: committed
    ImageAsset/WorkJob/legacy-path references keep the Analysis and its objects.
    """
    with Session(engine, expire_on_commit=False) as cleanup:
        expected_prefix = f"uploads/analysis_{analysis_id}_"
        for reference in dict.fromkeys(references):
            if (
                not isinstance(reference, str)
                or not reference.startswith(expected_prefix)
                or not work_jobs.enqueue_analysis_asset_cleanup(cleanup, reference)
            ):
                raise RuntimeError("Generated analysis asset cleanup key was rejected.")

        statement = select(Analysis).where(Analysis.id == analysis_id)
        if cleanup.get_bind().dialect.name == "postgresql":
            statement = statement.with_for_update()
        analysis = cleanup.exec(statement.execution_options(populate_existing=True)).first()
        if analysis is not None:
            has_assets = cleanup.exec(
                select(ImageAsset.id).where(ImageAsset.analysis_id == analysis_id).limit(1)
            ).first()
            has_jobs = cleanup.exec(
                select(work_jobs.WorkJob.id).where(
                    work_jobs.WorkJob.resource_type == "ANALYSIS",
                    work_jobs.WorkJob.resource_id == analysis_id,
                ).limit(1)
            ).first()
            has_legacy_reference = bool(
                getattr(analysis, "image_path", None)
                or getattr(analysis, "radiograph_path", None)
            )
            if not has_assets and not has_jobs and not has_legacy_reference:
                cleanup.delete(analysis)
        cleanup.commit()


@app.post("/analysis/new/{patient_id}")
@offload
def create_analysis(
    request: Request,
    patient_id: int,
    background_tasks: BackgroundTasks,
    tooth_number: Optional[str] = Form(None),
    clinical_notes: Optional[str] = Form(None),
    existing_media_id: Optional[int] = Form(None),
    existing_media_ids: Optional[str] = Form(None),
    images: list[UploadFile] = File(default=[]),
):
    user = get_current_user(request)
    if not user:
        return RedirectResponse("/login", status_code=303)

    with Session(engine, expire_on_commit=False) as s:
        patient = s.get(Patient, patient_id)
        if not patient:
            return HTMLResponse("Hasta bulunamadı", status_code=404)
        if user.role != "ADMIN" and patient.owner_user_id != user.id:
            return HTMLResponse("Bu hastaya erişim yetkiniz yok.", status_code=403)

        requested_media_ids = _parse_patient_media_ids(existing_media_ids)
        if existing_media_id is not None and existing_media_id not in requested_media_ids:
            requested_media_ids.insert(0, existing_media_id)
        allowed_extensions = {".jpg", ".jpeg", ".png", ".webp"}
        if any(image is not None and not image.filename for image in images):
            return HTMLResponse("Her klinik görüntünün dosya adı bulunmalıdır.", status_code=400)
        new_images = [image for image in images if image and image.filename]
        new_images = [image for image in images if image and image.filename]
        new_image_count = len(new_images)
        if len(requested_media_ids) + new_image_count > MAX_ANALYSIS_IMAGES:
            return HTMLResponse(f"Tek analizde kayıtlı ve yeni görüntülerin toplamı en fazla {MAX_ANALYSIS_IMAGES} olabilir.", status_code=400)

        allowed_extensions = {".jpg", ".jpeg", ".png", ".webp"}

        # Never silently drop a disallowed image from a clinical batch: mirror
        # the mobile API and reject the upload before any Analysis row exists.
        skipped_images = [
            Path(image.filename).name
            for image in images
            if image
            and image.filename
            and Path(image.filename).suffix.lower() not in allowed_extensions
        ]
        if skipped_images:
            raise HTTPException(
                status_code=422,
                detail=(
                    "Yalnızca JPEG, PNG veya WebP görüntüler yüklenebilir. "
                    f"Atlanan dosyalar: {', '.join(skipped_images)}"
                ),
            )

        selected_media_items: list[tuple[PatientMedia, Path]] = []
        selected_media_rows = []
        for selected_id in requested_media_ids:
            media = s.get(PatientMedia, selected_id)
            if not media or media.patient_id != patient_id:
                return HTMLResponse("Klinik görüntü bulunamadı.", status_code=404)
            if user.role != "ADMIN" and media.owner_user_id != user.id:
                return HTMLResponse("Bu klinik görüntüye erişim yetkiniz yok.", status_code=403)
            selected_media_rows.append(media)
        s.close()
        for media in selected_media_rows:
            try:
                media_path = storage_ensure_local(media.file_path)
            except FileNotFoundError:
                return HTMLResponse("Seçilen klinik görüntü dosyası bulunamadı.", status_code=404)
            if media_path.suffix.lower() not in {".jpg", ".jpeg", ".png", ".webp"} or not media_path.is_file():
                return HTMLResponse("Seçilen klinik görüntü dosyası bulunamadı.", status_code=404)
            selected_media_items.append((media, media_path))

        # Reject oversized batches before creating an Analysis row or staging
        # any clinical bytes. Saved media is re-counted from private storage;
        # new multipart sizes come from Starlette's parsed byte counter.
        try:
            new_bytes = validate_upload_batch(
                [image for image in images if image and image.filename],
                maximum_file=MAX_ANALYSIS_IMAGE_BYTES,
                maximum_total=MAX_ANALYSIS_BATCH_BYTES,
            )
            saved_bytes = validate_path_batch(
                [path for _, path in selected_media_items],
                maximum_file=MAX_ANALYSIS_IMAGE_BYTES,
                maximum_total=MAX_ANALYSIS_BATCH_BYTES,
            )
            if new_bytes + saved_bytes > MAX_ANALYSIS_BATCH_BYTES:
                raise HTTPException(413, "Kayıtlı ve yeni görüntülerin toplamı en fazla 48 MiB olabilir.")
        except HTTPException as exc:
            return HTMLResponse(str(exc.detail), status_code=exc.status_code)

        analysis = Analysis(
            patient_id=patient_id,
            tooth_number=tooth_number,
            clinical_notes=clinical_notes,
            status="ANALYZING",
        )

        s.add(analysis)
        s.commit()
        s.refresh(analysis)
        analysis_id = analysis.id
        s.close()
        pending_assets = []
        published_references = []

        try:
            for selected_media, selected_media_path in selected_media_items:
                source_ext = selected_media_path.suffix.lower()
                stored_name = (
                    f"analysis_{analysis_id}_"
                    f"{uuid.uuid4().hex}{source_ext}"
                )
                destination = UPLOAD_DIR / stored_name
                # Register before local copy/R2 persistence: either operation may
                # fail after creating a partial object.
                published_references.append(str(destination))
                with selected_media_path.open("rb") as source:
                    copy_image(source, destination, maximum=MAX_ANALYSIS_IMAGE_BYTES)
                # Legacy gallery objects are sanitized again on the analysis copy
                # before classification/provider work; the archived original is untouched.
                sanitize_clinical_media_image(destination, source_ext, max_pixels=40_000_000)
                storage_persist_file(destination)
                pending_assets.append(ImageAsset(
                    analysis_id=analysis_id,
                    original_filename=selected_media.original_filename,
                    stored_filename=stored_name,
                    file_path=str(destination),
                    image_type=classify_dental_image(str(destination)),
                ))

            for image in images:
                if not image or not image.filename:
                    continue

                original_name = Path(image.filename).name
                extension = Path(original_name).suffix.lower()
                if extension not in allowed_extensions:
                    raise HTTPException(
                        status_code=422,
                        detail="Yalnızca JPEG, PNG veya WebP görüntüler yüklenebilir.",
                    )

                stored_name = (
                    f"analysis_{analysis_id}_"
                    f"{uuid.uuid4().hex}{extension}"
                )
                destination = UPLOAD_DIR / stored_name
                published_references.append(str(destination))
                copy_image(image.file, destination, maximum=MAX_ANALYSIS_IMAGE_BYTES)
                sanitize_clinical_media_image(destination, extension, max_pixels=40_000_000)
                storage_persist_file(destination)
                pending_assets.append(ImageAsset(
                    analysis_id=analysis_id,
                    original_filename=original_name,
                    stored_filename=stored_name,
                    file_path=str(destination),
                    image_type=classify_dental_image(str(destination)),
                ))

            live_user = s.get(User, user.id)
            if not live_user or not live_user.is_active:
                raise work_jobs.WorkCancelled("OWNER_UNAVAILABLE")
            live_patient = s.exec(
                select(Patient).where(Patient.id == patient_id).with_for_update()
            ).first()
            if not live_patient or (user.role != "ADMIN" and live_patient.owner_user_id != user.id):
                raise work_jobs.WorkCancelled("OWNER_CHANGED")
            s.add_all(pending_assets)
            s.flush()
            _enqueue_work(s, "VISION" if pending_assets else "PRELIMINARY", "ANALYSIS", analysis_id)
            s.commit()
        except asyncio.CancelledError:
            s.rollback()
            s.close()
            try:
                _recover_failed_web_analysis_upload(analysis_id, published_references)
            except Exception:
                logger.exception("Could not persist cleanup receipts for a cancelled web analysis upload")
            raise
        except Exception as exc:
            s.rollback()
            s.close()
            try:
                _recover_failed_web_analysis_upload(analysis_id, published_references)
            except Exception:
                logger.exception("Could not persist cleanup receipts for a failed web analysis upload")

            status_code = getattr(exc, "status_code", None)
            if status_code is None and isinstance(exc, ValueError):
                status_code = 422
            if not isinstance(status_code, int) or status_code < 400 or status_code > 599:
                status_code = 503
            if status_code >= 500:
                logger.exception(
                    "Web clinical analysis upload failed for analysis_id=%s",
                    analysis_id,
                )
                message = "Görüntüler şu anda güvenli biçimde kaydedilemedi. Lütfen tekrar deneyin."
                return HTMLResponse(message, status_code=503, headers={"Retry-After": "5"})
            message = str(getattr(exc, "detail", exc))
            return HTMLResponse(message, status_code=status_code)

    target = f"/analysis/{analysis_id}" + ("/viewer" if pending_assets else "")
    return RedirectResponse(url=target, status_code=303)


# c80fa44f güvenlik başlığı. Üretimde sabittir; DENTAL_TEST_RELAX_CSP yalnızca
# Playwright browser sözleşme testlerinde (browser_app fixture) istek sırasında okunur.
CONTENT_SECURITY_POLICY = (
    "default-src 'self'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; "
    "img-src 'self' data: blob: https:; font-src 'self' data:; connect-src 'self' https: wss:; "
    "object-src 'none'; base-uri 'self'; frame-ancestors 'none'; form-action 'self'"
)

ADMIN_CENTER_PATH = "/dayedunyaxayine4721"
ADMIN_FIXED_EMAIL = "dentalaidestek@gmail.com"


def _admin_only(request: Request) -> Optional[User]:
    user = get_current_user(request)
    if not user or user.role != "ADMIN" or not user.is_active or (user.email or "").strip().lower() != ADMIN_FIXED_EMAIL or not user.email_verified_at:
        return None
    cookie = request.cookies.get(SESSION_COOKIE, "")
    if not cookie:
        return None
    with Session(engine) as s:
        verified = s.get(AdminVerifiedSession, hash_session_token(cookie))
        return user if verified and verified.user_id == user.id else None


@app.get("/admin", response_class=HTMLResponse)
def legacy_admin_hidden(request: Request):
    return HTMLResponse("Sayfa bulunamadı.", status_code=404)


ADMIN_SECTIONS = {"home":"Ana Sayfa","users":"Kullanıcılar","experts":"Uzmanlar","approvals":"Onay Bekleyenler","bans":"Ban İşlemleri","search":"Kullanıcı Ara","complaints":"Şikayet / Sorun Bildirimleri","support":"Destek Talepleri","broadcast":"Toplu Bildirim Gönder","notice":"Kullanıcıya Özel Bildirim","notifications":"Bildirim Zinciri (cihaz push)","email":"E-posta Yönetimi","homepage":"Ana Sayfa İçerikleri","texts":"Başlıklar ve Metinler","announcements":"Duyurular","faq":"SSS Yönetimi","legal":"Yasal Sayfalar","maintenance":"Bakım Modu","stats":"Site İstatistikleri","reports":"Kullanım Raporları","revenue":"Gelir / Ödemeler","logs":"Sistem Logları","settings":"Genel Ayarlar","security":"Güvenlik","admins":"Admin Hesapları","backup":"Yedekleme"}

def _set_site_setting(session: Session, key: str, value: str, admin_id: int):
    from app.settings_cache import invalidate
    invalidate()
    row=session.exec(select(SiteSetting).where(SiteSetting.key==key)).first()
    if not row: row=SiteSetting(key=key)
    row.value=value; row.updated_by_user_id=admin_id; row.updated_at=_utcnow_naive(); session.add(row)

def _maintenance_response(request):
    try:
        from app.settings_cache import get
        def load_settings():
            with Session(engine, expire_on_commit=False) as session:
                rows = session.exec(select(SiteSetting).where(
                    SiteSetting.key.in_(["maintenance_mode", "maintenance_message"])
                )).all()
                return {row.key: row.value for row in rows}
        settings = get(load_settings)
        if settings.get("maintenance_mode") == "1":
            user = get_current_user(request)
            if not user or user.role != "ADMIN":
                message = html.escape(settings.get("maintenance_message") or "Kısa süre sonra tekrar deneyin.")
                return HTMLResponse("<h2>Dental AI kısa süreli bakımda</h2><p>" + message + "</p>", status_code=503)
    except Exception:
        logger.exception("Maintenance settings unavailable")
    return None


@app.middleware("http")
async def security_headers(request: Request, call_next):
    response = await call_next(request)
    if request.url.path.startswith("/static/") and request.query_params.get("v") and response.status_code in (200, 304):
        response.headers["Cache-Control"] = "public, max-age=86400"
    # Authenticated clinical files must not inherit long-lived cache policies.
    private_request = bool(request.cookies.get(SESSION_COOKIE)) or request.headers.get("authorization", "").lower().startswith("bearer ")
    if private_request:
        clinical_roots = ("/uploads", "/patients", "/analysis", "/expert-support/cases", "/notes/courses", "/api/mobile/v1/patients", "/api/mobile/v1/consultations")
        clinical_path = any(request.url.path == root or request.url.path.startswith(root + "/") for root in clinical_roots)
        if clinical_path or "text/html" in response.headers.get("content-type", ""):
            response.headers["Cache-Control"] = "private, no-store"
        elif not request.url.path.startswith("/static/"):
            response.headers.setdefault("Cache-Control", "private, no-store")
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    response.headers.setdefault("Permissions-Policy", "camera=(self), microphone=(self), geolocation=(), payment=()")
    csp = CONTENT_SECURITY_POLICY
    if os.getenv("DENTAL_TEST_RELAX_CSP") == "1":
        # Yalnızca Playwright browser sözleşme testleri: evaluate(string) gerektirir.
        # Bayrak istek zamanında okunur; üretimde asla set edilmez.
        csp = csp.replace("script-src 'self' 'unsafe-inline'", "script-src 'self' 'unsafe-inline' 'unsafe-eval'")
    response.headers.setdefault("Content-Security-Policy", csp)
    # TLS edge proxy'de sonlandırılır; HSTS koşulsuz basılır (http yanıtta zararsızdır).
    response.headers.setdefault("Strict-Transport-Security", "max-age=31536000; includeSubDomains")
    return response


_MUTATING_METHODS = {"POST", "PUT", "PATCH", "DELETE"}


@app.middleware("http")
async def cookie_csrf_guard(request: Request, call_next):
    # Çerezle kimliklenen mutasyonlar aynı siteden gelmeli; Bearer (mobil) etkilenmez.
    # SameSite=Lax üzerine derinlemesine savunma: sec-fetch-site + Origin kontrolü.
    if request.method in _MUTATING_METHODS and request.cookies.get(SESSION_COOKIE) and not request.headers.get("authorization", "").lower().startswith("bearer "):
        site = (request.headers.get("sec-fetch-site") or "").strip().lower()
        if site and site not in {"same-origin", "same-site", "none"}:
            return JSONResponse({"detail": "Cross-site istek reddedildi."}, status_code=403)
        origin = (request.headers.get("origin") or "").strip()
        if not site and origin and urlparse(origin).netloc != request.url.netloc:
            return JSONResponse({"detail": "Cross-site istek reddedildi."}, status_code=403)
    return await call_next(request)


@app.middleware("http")
async def admin_maintenance_guard(request: Request, call_next):
    path = request.url.path
    if path.startswith("/static") or path.startswith(ADMIN_CENTER_PATH) or path in {"/login", "/logout", "/site/runtime-config", "/healthz", "/readyz"}:
        return await call_next(request)
    response = await run_in_threadpool(_maintenance_response, request)
    return response if response is not None else await call_next(request)


@app.get("/healthz")
async def healthz():
    return {"ok": True}


@app.get("/readyz")
def readyz():
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
        return {"ok": True}
    except Exception:
        return JSONResponse({"ok": False}, status_code=503)


@app.get("/site/runtime-config")
def site_runtime_config():
    with Session(engine, expire_on_commit=False) as s:
        rows=s.exec(select(SiteSetting)).all()
        data={r.key:(r.value or "") for r in rows}
        version=max((r.updated_at for r in rows),default=datetime(1970,1,1)).isoformat()
    payload={"announcement":data.get("announcement",""),"home_title":data.get("home_title",""),"home_subtitle":data.get("home_subtitle",""),"site_name":data.get("site_name","DENTAL AI"),"version":version}
    return JSONResponse(payload,headers={"Cache-Control":"private, max-age=300, stale-while-revalidate=86400"})

ADMIN_BOOTSTRAP_USERNAME = os.getenv("ADMIN_BOOTSTRAP_USERNAME", "").strip()
ADMIN_BOOTSTRAP_TOKEN = os.getenv("ADMIN_BOOTSTRAP_TOKEN", "").strip()

@app.get(ADMIN_CENTER_PATH + "/setup", response_class=HTMLResponse)
def admin_first_setup_page(request: Request, token: str = ""):
    if not ADMIN_BOOTSTRAP_USERNAME or not ADMIN_BOOTSTRAP_TOKEN or not secrets.compare_digest(token, ADMIN_BOOTSTRAP_TOKEN):
        return HTMLResponse("Sayfa bulunamadı.",status_code=404)
    with Session(engine, expire_on_commit=False) as s:
        admin=s.exec(select(User).where(User.username==ADMIN_BOOTSTRAP_USERNAME,User.role=="ADMIN")).first()
        if admin and admin.password_hash:return HTMLResponse("Bu tek kullanımlık kurulum bağlantısı artık geçersiz.",status_code=410)
    return templates.TemplateResponse(request=request,name="admin_setup.html",context={"admin_path":ADMIN_CENTER_PATH,"token":token,"username":ADMIN_BOOTSTRAP_USERNAME,"error":None})

@app.post(ADMIN_CENTER_PATH + "/setup", response_class=HTMLResponse)
def admin_first_setup(request: Request, token: str = Form(...), password: str = Form(...), password_confirm: str = Form(...)):
    if not ADMIN_BOOTSTRAP_USERNAME or not ADMIN_BOOTSTRAP_TOKEN or not secrets.compare_digest(token, ADMIN_BOOTSTRAP_TOKEN):
        return HTMLResponse("Sayfa bulunamadı.",status_code=404)
    def page(error,status=400):
        return templates.TemplateResponse(request=request,name="admin_setup.html",context={"admin_path":ADMIN_CENTER_PATH,"token":token,"username":ADMIN_BOOTSTRAP_USERNAME,"error":error},status_code=status)
    if len(password)<12:return page("Yönetici şifresi en az 12 karakter olmalıdır.")
    if password!=password_confirm:return page("Şifreler eşleşmiyor.")
    with Session(engine, expire_on_commit=False) as s:
        admin=s.exec(select(User).where(User.username==ADMIN_BOOTSTRAP_USERNAME,User.role=="ADMIN")).first()
        if admin and admin.password_hash:return HTMLResponse("Bu tek kullanımlık kurulum bağlantısı artık geçersiz.",status_code=410)
        if not admin:
            existing=s.exec(select(User).where(User.username==ADMIN_BOOTSTRAP_USERNAME)).first()
            if existing:return page("Bu kullanıcı adı başka bir hesapta kullanılıyor.",409)
            admin=User(username=ADMIN_BOOTSTRAP_USERNAME,role="ADMIN",display_name="Dental AI Yöneticisi",is_active=True)
            s.add(admin);s.flush()
        # Bind the bootstrap admin to the fixed mailbox; login still requires its OTP.
        admin.email = ADMIN_FIXED_EMAIL
        admin.password_hash=hash_password(password);admin.is_active=True;s.add(admin)
        s.add(AdminAuditLog(admin_user_id=admin.id,action="ADMIN_INITIAL_PASSWORD_SET",target_user_id=admin.id,detail="Tek kullanımlık güvenli kurulum"));s.commit()
    return RedirectResponse(ADMIN_CENTER_PATH+"?setup=success",status_code=303)


@app.get(ADMIN_CENTER_PATH, response_class=HTMLResponse)
def admin_center(request: Request, q: str = "", section: str = "home", cursor: Optional[int] = None, support_status: str = "ALL", push_test: Optional[int] = None):
    user=_admin_only(request)
    if not user:return templates.TemplateResponse(request=request,name="admin_gate.html",context={"error":None})
    section=section if section in ADMIN_SECTIONS else "home"
    page_size=25;has_more=False;next_cursor=None
    # Admin is section-scoped: opening one screen must not hydrate every other screen.
    users=[];pending_rows=[];notices=[];audits=[];expert_profiles=[];expert_users={};expert_metas={};title_changes=[];cases=[];payments=[];tickets=[];ticket_rows=[];reports=[];report_rows=[];disputes=[];storage_by_user={};admins=[];settings={};report_ticket_by_report={}
    push_chain={};push_devices=[];push_device_users={};push_deliveries=[];push_delivery_users={};push_test_result=None
    patients_count=0;analyses_count=0;cases_count=0;gross_revenue=0;platform_revenue=0;support_counts={};support_status="ALL" if support_status not in {"ALL","OPEN","WAITING","IN_PROGRESS","ANSWERED","CLOSED"} else support_status
    with Session(engine,expire_on_commit=False) as s:
        # Small navigation/home counters use COUNT, never full-table materialization.
        pending_count=int(s.exec(select(func.count(ExpertProfile.id)).where(ExpertProfile.application_status=="SUBMITTED")).one() or 0)
        pending_count += int(s.exec(select(func.count(ExpertTitleChange.id)).where(ExpertTitleChange.status=="PENDING_REVIEW")).one() or 0)
        open_report_count=int(s.exec(select(func.count(UserReport.id)).where(UserReport.status!="CLOSED")).one() or 0)
        from app.expert_social_models import SocialModerationTask
        social_review_count = int(s.exec(select(func.count()).select_from(SocialModerationTask).where(
            SocialModerationTask.state.in_(["WAITING_HUMAN", "FAILED"]),
        )).one())
        if section=="home":
            deleted_ids=select(DeletedAccountEmail.deleted_user_id)
            users_count=int(s.exec(select(func.count(User.id)).where(~User.id.in_(deleted_ids))).one() or 0)
            experts_count=int(s.exec(select(func.count(ExpertProfile.id))).one() or 0)
            open_support_count=int(s.exec(select(func.count(SupportTicket.id)).where(SupportTicket.source_type=="SUPPORT",SupportTicket.status!="CLOSED")).one() or 0)
            patients_count=int(s.exec(select(func.count(Patient.id))).one() or 0)
            analyses_count=int(s.exec(select(func.count(Analysis.id))).one() or 0)
            audits=s.exec(select(AdminAuditLog).order_by(AdminAuditLog.created_at.desc()).limit(6)).all()
        else:
            users_count=experts_count=open_support_count=0
        if section in {"users","search","bans","notice"}:
            query=select(User)
            deleted_ids=select(DeletedAccountEmail.deleted_user_id)
            query=query.where(~User.id.in_(deleted_ids))
            if section=="bans":query=query.where(User.is_active==False)
            if q.strip():
                needle=f"%{q.strip().lower()}%"
                query=query.where(func.lower(func.coalesce(User.username,"")).like(needle)|func.lower(func.coalesce(User.display_name,"")).like(needle)|func.lower(func.coalesce(User.email,"")).like(needle))
            if cursor is not None:query=query.where(User.id < cursor)
            users=s.exec(query.order_by(User.id.desc()).limit(page_size+1)).all()
            has_more=len(users)>page_size;users=users[:page_size];next_cursor=users[-1].id if has_more and users else None
            storage_by_user=_admin_user_storage_summaries(s,users)
        if section in {"experts","approvals"}:
            eq=select(ExpertProfile)
            if section=="experts":eq=eq.where(ExpertProfile.application_status=="APPROVED", ExpertProfile.verification_status=="VERIFIED", ExpertProfile.specialty_verified==True)
            if section=="approvals":eq=eq.where(ExpertProfile.application_status=="SUBMITTED")
            if cursor is not None:eq=eq.where(ExpertProfile.id < cursor)
            expert_profiles=s.exec(eq.order_by(ExpertProfile.id.desc()).limit(page_size+1)).all()
            has_more=len(expert_profiles)>page_size;expert_profiles=expert_profiles[:page_size];next_cursor=expert_profiles[-1].id if has_more and expert_profiles else None
            expert_user_ids={p.user_id for p in expert_profiles}
            expert_users={u.id:u for u in s.exec(select(User).where(User.id.in_(expert_user_ids))).all()} if expert_user_ids else {}
            expert_metas={x.user_id:x for x in s.exec(select(UserAccountMeta).where(UserAccountMeta.user_id.in_(expert_user_ids))).all()} if expert_user_ids else {}
            if section=="approvals":
                pending_title_changes=s.exec(select(ExpertTitleChange).where(
                    ExpertTitleChange.status=="PENDING_REVIEW"
                ).order_by(ExpertTitleChange.submitted_at.desc())).all()
                title_user_ids={item.user_id for item in pending_title_changes}
                title_users={u.id:u for u in s.exec(select(User).where(User.id.in_(title_user_ids))).all()} if title_user_ids else {}
                title_changes=[{"change":item,"user":title_users.get(item.user_id)} for item in pending_title_changes]
        if section=="support":
            support_status=support_status if support_status in {"ALL","OPEN","WAITING","IN_PROGRESS","ANSWERED","CLOSED"} else "ALL"
            base_support=SupportTicket.source_type=="SUPPORT"
            count_rows=s.exec(select(SupportTicket.status,func.count(SupportTicket.id)).where(base_support).group_by(SupportTicket.status)).all()
            support_counts={str(status):int(count or 0) for status,count in count_rows}
            support_counts["ALL"]=sum(support_counts.values())
            tq=select(SupportTicket).where(base_support)
            if support_status=="WAITING":tq=tq.where(SupportTicket.status=="USER_REPLIED")
            elif support_status!="ALL":tq=tq.where(SupportTicket.status==support_status)
            if q.strip():
                needle=f"%{q.strip().lower()}%"
                tq=tq.outerjoin(User,SupportTicket.user_id==User.id).where(
                    func.lower(func.coalesce(SupportTicket.subject,"")).like(needle)
                    | func.lower(func.coalesce(SupportTicket.message,"")).like(needle)
                    | func.lower(func.coalesce(User.display_name,"")).like(needle)
                    | func.lower(func.coalesce(User.username,"")).like(needle)
                    | cast(SupportTicket.id,String).like(f"%{q.strip()}%")
                )
            if cursor is not None:tq=tq.where(SupportTicket.id < cursor)
            tickets=s.exec(tq.order_by(SupportTicket.id.desc()).limit(page_size+1)).all()
            has_more=len(tickets)>page_size;tickets=tickets[:page_size];next_cursor=tickets[-1].id if has_more and tickets else None
            ids=[t.id for t in tickets if t.id is not None]
            user_ids={t.user_id for t in tickets if t.user_id}
            related={u.id:u for u in s.exec(select(User).where(User.id.in_(user_ids))).all()} if user_ids else {}
            unread=_support_unread_map(s,ids,"ADMIN") if ids else {}
            ticket_rows=[{"ticket":t,"sender":related.get(t.user_id) if t.user_id else None,"messages":[],"unread_count":unread.get(t.id,0)} for t in tickets]
        if section=="complaints":
            rq=select(UserReport)
            if cursor is not None:rq=rq.where(UserReport.id < cursor)
            reports=s.exec(rq.order_by(UserReport.id.desc()).limit(page_size+1)).all()
            has_more=len(reports)>page_size;reports=reports[:page_size];next_cursor=reports[-1].id if has_more and reports else None
            report_ticket_by_report=_ensure_report_support_tickets(s,reports)
            disputes=s.exec(select(ConsultationCase).where(ConsultationCase.status=="DISPUTE").order_by(ConsultationCase.dispute_opened_at.desc()).limit(25)).all()
            ids={uid for r in reports for uid in (r.reporter_user_id,r.reported_user_id)}
            related={u.id:u for u in s.exec(select(User).where(User.id.in_(ids))).all()} if ids else {}
            ticket_ids=[t.id for t in report_ticket_by_report.values() if t.id is not None]
            unread=_support_unread_map(s,ticket_ids,"ADMIN") if ticket_ids else {}
            report_rows=[{"report":r,"reporter":related.get(r.reporter_user_id),"reported":related.get(r.reported_user_id),"unread_count":unread.get(report_ticket_by_report[r.id].id,0) if r.id in report_ticket_by_report else 0} for r in reports]
        if section in {"stats","reports"}:
            deleted_ids=select(DeletedAccountEmail.deleted_user_id)
            users_count=int(s.exec(select(func.count(User.id)).where(~User.id.in_(deleted_ids))).one() or 0)
            patients_count=int(s.exec(select(func.count(Patient.id))).one() or 0)
            analyses_count=int(s.exec(select(func.count(Analysis.id))).one() or 0)
            cases_count=int(s.exec(select(func.count(ConsultationCase.id))).one() or 0)
        if section=="revenue":
            pq=select(ConsultationPayment)
            if cursor is not None:pq=pq.where(ConsultationPayment.id < cursor)
            payments=s.exec(pq.order_by(ConsultationPayment.id.desc()).limit(page_size+1)).all()
            has_more=len(payments)>page_size;payments=payments[:page_size];next_cursor=payments[-1].id if has_more and payments else None
            completed_statuses={"PAID","COMPLETED","CAPTURED"}
            gross_revenue=int(s.exec(select(func.coalesce(func.sum(ConsultationPayment.amount),0)).where(ConsultationPayment.status.in_(completed_statuses))).one() or 0)
            platform_revenue=int(s.exec(select(func.coalesce(func.sum(ConsultationPayment.amount * func.coalesce(ConsultationPayment.platform_fee_rate,20) / 100.0),0)).where(ConsultationPayment.status.in_(completed_statuses))).one() or 0)
        if section=="logs":
            aq=select(AdminAuditLog)
            if cursor is not None:aq=aq.where(AdminAuditLog.id < cursor)
            audits=s.exec(aq.order_by(AdminAuditLog.id.desc()).limit(page_size+1)).all();has_more=len(audits)>page_size;audits=audits[:page_size];next_cursor=audits[-1].id if has_more and audits else None
        if section=="admins":admins=s.exec(select(User).where(User.role=="ADMIN").order_by(User.created_at.desc())).all()
        if section=="notifications":
            # V99 (kullanıcı: 'bildirim sistemim çalışmıyor, cihaza bildirimler
            # gelmiyor — her yeni APK'da bu zincir kontrol edilsin'): zincirin
            # HER halkası bu panoda görünür — görünmez hata kalmaz. Gizli değer
            # (servis hesabı anahtarı vb.) asla gösterilmez; yalnız durum.
            import os as _os
            from app.mobile_fcm import ENV_NAMES as _FCM_ENV_NAMES, FILE_ENV_NAMES as _FCM_FILE_ENV_NAMES, _load_service_account, is_configured as _fcm_direct_configured
            from app.mobile_push import is_enabled as _expo_transport_enabled
            _account=_load_service_account()
            _fcm_source=""
            for _name in _FCM_ENV_NAMES:
                if _os.getenv(_name,"").strip():_fcm_source=_name;break
            if not _fcm_source:
                for _name in _FCM_FILE_ENV_NAMES:
                    if _os.getenv(_name,"").strip():_fcm_source=_name;break
            push_chain={
                "fcm_configured":bool(_fcm_direct_configured()),
                "fcm_source":_fcm_source,
                "fcm_project":str(_account.get("project_id") or "") if isinstance(_account,dict) else "",
                "fcm_client_email":str(_account.get("client_email") or "") if isinstance(_account,dict) else "",
                "fcm_private_key_present":bool(isinstance(_account,dict) and isinstance(_account.get("private_key"),str) and "PRIVATE KEY" in _account["private_key"]),
                "expo_flag_enabled":bool(_expo_transport_enabled()),
                "expo_token_present":bool(_os.getenv("EXPO_ACCESS_TOKEN","").strip()),
            }
            push_devices=s.exec(select(MobilePushDevice).order_by(MobilePushDevice.id.desc()).limit(12)).all()
            _dev_uids={d.user_id for d in push_devices}
            push_device_users={u.id:u for u in s.exec(select(User).where(User.id.in_(_dev_uids))).all()} if _dev_uids else {}
            push_deliveries=s.exec(select(MobilePushDelivery).order_by(MobilePushDelivery.id.desc()).limit(15)).all()
            _del_uids={d.user_id for d in push_deliveries}
            push_delivery_users={u.id:u for u in s.exec(select(User).where(User.id.in_(_del_uids))).all()} if _del_uids else {}
            if push_test:
                _rows=s.exec(select(MobilePushDelivery).where(MobilePushDelivery.event_id==int(push_test)).order_by(MobilePushDelivery.id)).all()
                if _rows:
                    push_test_result={"event_id":int(push_test),"rows":[{"device_id":row.device_id,"transport":row.transport,"status":row.status,"error_code":row.error_code,"attempts":row.attempts,"updated_at":row.updated_at} for row in _rows]}
        if section in {"settings","homepage","texts","announcements","faq","legal","maintenance","email","security","backup"}:
            settings={row.key:(row.value or "") for row in s.exec(select(SiteSetting)).all()}
    return templates.TemplateResponse(request=request,name="admin_center.html",context={
        "user":user,"users":users,"pending_rows":[],"pending_count":pending_count,"notices":notices,"audits":audits,
        "patients_count":patients_count,"analyses_count":analyses_count,"cases_count":cases_count,"q":q,"admin_path":ADMIN_CENTER_PATH,
        "section":section,"sections":ADMIN_SECTIONS,"expert_profiles":expert_profiles,"expert_users":expert_users,"expert_metas":expert_metas,"title_changes":title_changes,"cases":cases,"payments":payments,
        "tickets":tickets,"ticket_rows":ticket_rows,"reports":reports,"report_rows":report_rows,"disputes":disputes,"storage_by_user":storage_by_user,
        "admins":admins,"settings":settings,"gross_revenue":gross_revenue,"platform_revenue":platform_revenue,"report_ticket_by_report":report_ticket_by_report,
        "users_count":users_count,"experts_count":experts_count,"open_support_count":open_support_count,"open_report_count":open_report_count,"social_review_count":social_review_count,
        "page_size":page_size,"has_more":has_more,"next_cursor":next_cursor,"support_counts":support_counts,"support_status":support_status,
        "push_chain":push_chain,"push_devices":push_devices,"push_device_users":push_device_users,"push_deliveries":push_deliveries,"push_delivery_users":push_delivery_users,"push_test_result":push_test_result,
    })


@app.post(ADMIN_CENTER_PATH + "/push-test")
def admin_push_diagnostics_send(request: Request):
    """V99 — cihaz bildirim zincirinin UÇTAN UCA canlı testi (kullanıcı talimatı:
    'her yeni APK derlerken bildirim sistemi kontrol edilsin').

    Gerçek üretim yolunun TAMAMINI kullanır: gerçek cihaz kayıtları, gerçek
    taşıyıcı seçimi (Android + ham FCM anahtarı + servis hesabı → doğrudan
    FCM v1; diğerleri → Expo), gerçek teslim defteri (MobilePushDelivery).
    Test, yöneticinin KENDİ cihazlarına gider; sonuç teslim satırlarıyla panoda
    gösterilir. Gövde metni SAFE_PUSH_BODIES sözlüğündeki sabit test satırıdır.
    """
    user=_admin_only(request)
    if not user:
        return JSONResponse({"error":"Yönetici oturumu gerekli."},status_code=403)
    from app.mobile_push_receipts import complete_mobile_push_deliveries, reserve_mobile_push_deliveries
    with Session(engine,expire_on_commit=False) as session:
        devices=session.exec(select(MobilePushDevice).where(
            MobilePushDevice.user_id==user.id,
            MobilePushDevice.enabled==True,
        ).order_by(MobilePushDevice.id).limit(10)).all()
        if not devices:
            return JSONResponse({"error":"Hesabınızda etkin cihaz kaydı yok. Uygulamada oturum açın, Profil > Cihaz Bildirimleri ekranından kaydı tamamlayın, sonra bu testi tekrarlayın."},status_code=409)
        notice=AdminNotice(
            user_id=user.id,
            title="Dental AI",
            message="Bildirim zinciri testi: bu mesajı cihazınızda gördüyseniz bildirim sistemi çalışıyor.",
            notice_type="SYSTEM",
            status="ACTIVE",
        )
        session.add(notice);session.flush()
        event=_record_realtime_event(session,user.id,"NOTICE_CREATED","admin_notice",notice.id,{"notice_id":notice.id,"push_test":True})
        session.commit()
    reserved=reserve_mobile_push_deliveries(engine,event_id=int(event.id),user_id=int(user.id),devices=devices)
    if not reserved:
        return JSONResponse({"error":"Teslim rezervasyonu kurulamadı (olay kaydı eksik). Birkaç saniye sonra tekrar deneyin."},status_code=409)
    result=_send_reserved_mobile_pushes(
        reserved,
        title="Dental AI",
        body="Bildirim zinciri testi — cihazınızda gördüyseniz sistem çalışıyor.",
        data={"kind":"notification","notice_id":notice.id},
    )
    complete_mobile_push_deliveries(engine,reserved,result)
    return RedirectResponse(f"{ADMIN_CENTER_PATH}?section=notifications&push_test={event.id}",status_code=303)


@app.get(ADMIN_CENTER_PATH + "/login")
def admin_center_login_get():    return RedirectResponse(ADMIN_CENTER_PATH,status_code=303)


@app.post(ADMIN_CENTER_PATH + "/login")
def admin_center_login(request: Request, username: str = Form(...), password: str = Form(...)):
    username = username.strip()
    login_rate_key = _check_web_login_rate(request, username)
    with Session(engine, expire_on_commit=False) as s:
        user = s.exec(select(User).where(User.username == username)).first()
        if not user or user.role != "ADMIN" or not user.is_active or not user.password_hash or not verify_password(password, user.password_hash):
            _record_web_login_failure(login_rate_key)
            return templates.TemplateResponse(request=request, name="admin_gate.html", context={"error":"Kullanıcı adı veya şifre hatalı."}, status_code=401)
        # Always send to the fixed mailbox, regardless of the legacy stored email.
        # First verification and subsequent logins both require a fresh Gmail code.
        _clear_web_login_failures(login_rate_key)
        now = _utcnow_naive()
        # Serialize code issuance with verification and throttle repeated sends.
        user = s.exec(select(User).where(User.id == user.id).with_for_update()).one()
        recent = s.exec(select(AdminLoginChallenge).where(
            AdminLoginChallenge.user_id == user.id,
            AdminLoginChallenge.used_at == None,
            AdminLoginChallenge.expires_at > now,
        ).order_by(AdminLoginChallenge.id.desc())).first()
        if recent and recent.expires_at > now + timedelta(minutes=9):
            return templates.TemplateResponse(request=request, name="admin_gate.html", context={"error":"Yeni kod istemeden önce 60 saniye bekleyin."}, status_code=429)
        # Only one active challenge per admin; a new login invalidates older codes.
        for old in s.exec(select(AdminLoginChallenge).where(AdminLoginChallenge.user_id == user.id)).all():
            s.delete(old)
        token = secrets.token_urlsafe(32)
        code = f"{secrets.randbelow(1000000):06d}"
        challenge = AdminLoginChallenge(user_id=user.id, token_hash=hash_session_token(token), code_hash=hash_session_token(code), expires_at=now + timedelta(minutes=10))
        s.add(challenge)
        s.commit()
        try:
            send_email_verification_code(ADMIN_FIXED_EMAIL, code)
        except Exception as exc:
            s.delete(challenge)
            s.commit()
            return templates.TemplateResponse(request=request, name="admin_gate.html", context={"error":"Doğrulama kodu gönderilemedi. " + turkish_email_send_error(exc)}, status_code=503)
        response = RedirectResponse(ADMIN_CENTER_PATH + "/verify", status_code=303)
        response.set_cookie("admin_login_pending", token, httponly=True, secure=True, samesite="strict", max_age=600, path=ADMIN_CENTER_PATH)
        return response


@app.get(ADMIN_CENTER_PATH + "/verify", response_class=HTMLResponse)
def admin_login_verify_page(request: Request):
    if not request.cookies.get("admin_login_pending"):
        return RedirectResponse(ADMIN_CENTER_PATH, status_code=303)
    return templates.TemplateResponse(request=request, name="admin_verify.html", context={"error":None})


@app.post(ADMIN_CENTER_PATH + "/verify", response_class=HTMLResponse)
def admin_login_verify(request: Request, code: str = Form(...)):
    if request.headers.get("sec-fetch-site") == "cross-site" or not _push_request_same_origin(request):
        return HTMLResponse("İstek kaynağı doğrulanamadı.", status_code=403)
    token = request.cookies.get("admin_login_pending", "")
    if not token or len(token) > 256:
        return templates.TemplateResponse(request=request, name="admin_verify.html", context={"error":"Kod geçersiz."}, status_code=400)
    with Session(engine, expire_on_commit=False) as s:
        # Lock user before challenge (same order as code issuance), preventing
        # deadlocks and concurrent replay on PostgreSQL.
        candidate = s.exec(select(AdminLoginChallenge).where(AdminLoginChallenge.token_hash == hash_session_token(token))).first()
        if not candidate:
            return templates.TemplateResponse(request=request, name="admin_verify.html", context={"error":"Kod geçersiz."}, status_code=403)
        user = s.exec(select(User).where(User.id == candidate.user_id).with_for_update()).first()
        challenge = s.exec(select(AdminLoginChallenge).where(AdminLoginChallenge.id == candidate.id).with_for_update().execution_options(populate_existing=True)).first()
        now = _utcnow_naive()
        if not challenge or challenge.used_at or challenge.expires_at <= now or challenge.attempts >= 5:
            return templates.TemplateResponse(request=request, name="admin_verify.html", context={"error":"Kodun süresi dolmuş. Yeniden giriş yapın."}, status_code=403)
        if not user or not user.is_active or user.role != "ADMIN":
            return HTMLResponse("Yönetici doğrulaması başarısız.", status_code=403)
        if not re.fullmatch(r"[0-9]{6}", code.strip()) or not secrets.compare_digest(challenge.code_hash, hash_session_token(code.strip())):
            challenge.attempts += 1
            s.add(challenge)
            s.commit()
            return templates.TemplateResponse(request=request, name="admin_verify.html", context={"error":"Kod yanlış veya geçersiz."}, status_code=401)
        challenge.used_at = now
        challenge.code_hash = secrets.token_urlsafe(32)
        user.email = ADMIN_FIXED_EMAIL
        # Revoke any sessions issued before the two-factor login was completed.
        for old_session in s.exec(select(SessionToken).where(SessionToken.user_id == user.id)).all():
            s.delete(old_session)
        for old_verified in s.exec(select(AdminVerifiedSession).where(AdminVerifiedSession.user_id == user.id)).all():
            s.delete(old_verified)
        if not user.email_verified_at:
            user.email_verified_at = now
        s.add(challenge)
        s.add(user)
        s.commit()
        response = RedirectResponse(ADMIN_CENTER_PATH, status_code=303)
        response.delete_cookie("admin_login_pending", path=ADMIN_CENTER_PATH)
        create_user_session(response, user.id, admin_otp_verified=True)
        return response


def _admin_user_storage_summaries(session: Session, users: list[User]) -> dict[int, dict]:
    """Bulk storage accounting for admin lists; fixed query count instead of per-user N+1."""
    user_ids=[u.id for u in users if u.id is not None]
    if not user_ids:return {}
    patient_media=session.exec(select(PatientMedia).where(PatientMedia.owner_user_id.in_(user_ids))).all()
    chat_media=session.exec(select(ConsultationMessage).where(ConsultationMessage.sender_user_id.in_(user_ids))).all()
    study_materials=session.exec(select(StudyMaterial).where(StudyMaterial.owner_user_id.in_(user_ids))).all()
    patients=session.exec(select(Patient).where(Patient.owner_user_id.in_(user_ids))).all()
    patient_owner={p.id:p.owner_user_id for p in patients if p.id is not None}
    patient_ids=list(patient_owner)
    analyses=session.exec(select(Analysis).where(Analysis.patient_id.in_(patient_ids))).all() if patient_ids else []
    analysis_owner={a.id:patient_owner.get(a.patient_id) for a in analyses if a.id is not None}
    analysis_ids=list(analysis_owner)
    assets=session.exec(select(ImageAsset).where(ImageAsset.analysis_id.in_(analysis_ids))).all() if analysis_ids else []
    guests=session.exec(select(GuestAnalysis).where(GuestAnalysis.owner_user_id.in_(user_ids))).all()
    guest_owner={g.id:g.owner_user_id for g in guests if g.id is not None}
    guest_ids=list(guest_owner)
    guest_assets=session.exec(select(GuestImageAsset).where(GuestImageAsset.guest_analysis_id.in_(guest_ids))).all() if guest_ids else []
    profiles=session.exec(select(ExpertProfile).where(ExpertProfile.user_id.in_(user_ids))).all()
    profile_by_user={p.user_id:p for p in profiles}
    account_by_user={u.id:u for u in users if u.id is not None}
    # R2 metadata calls can be slow. Release the scarce web DB connection after
    # collecting ownership/reference rows and before performing any network I/O.
    session.close()
    values={uid:{"Hasta dosyaları":0,"Analiz görüntüleri":0,"Sohbet ekleri":0,"Akademik dosyalar":0,"Misafir analizleri":0,"Uzmanlık belgesi":0,"Profil fotoğrafı":0} for uid in user_ids}
    for item in patient_media:values[item.owner_user_id]["Hasta dosyaları"]+=storage_size(item.file_path)
    for item in assets:
        uid=analysis_owner.get(item.analysis_id)
        if uid in values:values[uid]["Analiz görüntüleri"]+=storage_size(item.file_path)
    for item in chat_media:values[item.sender_user_id]["Sohbet ekleri"]+=storage_size(item.media_path)+storage_size(item.original_media_path)
    for item in study_materials:values[item.owner_user_id]["Akademik dosyalar"]+=storage_size(item.file_path)
    for item in guest_assets:
        uid=guest_owner.get(item.guest_analysis_id)
        if uid in values:values[uid]["Misafir analizleri"]+=storage_size(item.file_path)
    for uid in user_ids:
        profile=profile_by_user.get(uid);account=account_by_user.get(uid)
        if profile and profile.credential_document_path:values[uid]["Uzmanlık belgesi"]+=storage_size(profile.credential_document_path)
        if account and account.profile_photo_path:values[uid]["Profil fotoğrafı"]+=storage_size(account.profile_photo_path)
    def human_bytes(value:int)->str:
        amount=float(value)
        for unit in ("B","KB","MB","GB","TB"):
            if amount<1024 or unit=="TB":return f"{int(amount)} {unit}" if unit=="B" else f"{amount:.1f} {unit}"
            amount/=1024
        return f"{value} B"
    result={}
    for uid,cats in values.items():
        total=sum(cats.values())
        result[uid]={"total_bytes":total,"display":human_bytes(total),"total_gb":round(total/(1024**3),3),"total_mb":round(total/(1024**2),1),"categories":[{"name":name,"bytes":value,"display":human_bytes(value),"gb":round(value/(1024**3),3),"mb":round(value/(1024**2),1)} for name,value in cats.items()]}
    return result


def _admin_user_storage_summary(session: Session, user_id: int):
    def size(path_value):
        return storage_size(path_value)
    patient_media = session.exec(select(PatientMedia).where(PatientMedia.owner_user_id == user_id)).all()
    chat_media = session.exec(select(ConsultationMessage).where(ConsultationMessage.sender_user_id == user_id)).all()
    study_materials = session.exec(select(StudyMaterial).where(StudyMaterial.owner_user_id == user_id)).all()
    patient_ids = [p.id for p in session.exec(select(Patient).where(Patient.owner_user_id == user_id)).all()]
    analyses = session.exec(select(Analysis).where(Analysis.patient_id.in_(patient_ids))).all() if patient_ids else []
    analysis_ids = [a.id for a in analyses if a.id is not None]
    analysis_assets = session.exec(select(ImageAsset).where(ImageAsset.analysis_id.in_(analysis_ids))).all() if analysis_ids else []
    guest_ids = [g.id for g in session.exec(select(GuestAnalysis).where(GuestAnalysis.owner_user_id == user_id)).all()]
    guest_assets = session.exec(select(GuestImageAsset).where(GuestImageAsset.guest_analysis_id.in_(guest_ids))).all() if guest_ids else []
    expert_profile = session.exec(select(ExpertProfile).where(ExpertProfile.user_id == user_id)).first()
    account_user = session.get(User, user_id)
    # All references are detached-safe because callers use expire_on_commit=False.
    # Do not occupy a DB pool slot while R2 HEAD requests are in flight.
    session.close()
    credential_bytes = size(expert_profile.credential_document_path) if expert_profile and expert_profile.credential_document_path else 0
    profile_photo_bytes = size(account_user.profile_photo_path) if account_user and account_user.profile_photo_path else 0
    def human_bytes(value: int) -> str:
        amount=float(value)
        for unit in ("B","KB","MB","GB","TB"):
            if amount < 1024 or unit == "TB":
                return f"{int(amount)} {unit}" if unit == "B" else f"{amount:.1f} {unit}"
            amount /= 1024
        return f"{value} B"
    categories = [
        ("Hasta dosyaları", sum(size(x.file_path) for x in patient_media)),
        ("Analiz görüntüleri", sum(size(x.file_path) for x in analysis_assets)),
        ("Sohbet ekleri", sum(size(x.media_path) + size(x.original_media_path) for x in chat_media)),
        ("Akademik dosyalar", sum(size(x.file_path) for x in study_materials)),
        ("Misafir analizleri", sum(size(x.file_path) for x in guest_assets)),
        ("Uzmanlık belgesi", credential_bytes),
        ("Profil fotoğrafı", profile_photo_bytes),
    ]
    total = sum(v for _, v in categories)
    return {
        "total_bytes": total,
        "display": human_bytes(total),
        "total_gb": round(total / (1024 ** 3), 3),
        "total_mb": round(total / (1024 ** 2), 1),
        "categories": [{"name": name, "bytes": value, "display": human_bytes(value), "gb": round(value/(1024**3),3), "mb": round(value/(1024**2),1)} for name, value in categories],
    }


@app.get(ADMIN_CENTER_PATH + "/users/{user_id}", response_class=HTMLResponse)
def admin_center_user_detail(request: Request, user_id: int):
    admin=_admin_only(request)
    if not admin:return HTMLResponse("Yetkisiz işlem.",status_code=403)
    with Session(engine, expire_on_commit=False) as s:
        target=s.get(User,user_id)
        if not target:return HTMLResponse("Kullanıcı bulunamadı.",status_code=404)
        meta=s.exec(select(UserAccountMeta).where(UserAccountMeta.user_id==user_id)).first()
        profile=s.exec(select(ExpertProfile).where(ExpertProfile.user_id==user_id)).first()
        requested=s.exec(select(ConsultationCase).where(ConsultationCase.requester_user_id==user_id).order_by(ConsultationCase.id.desc()).limit(25)).all()
        received=s.exec(select(ConsultationCase).where(ConsultationCase.expert_user_id==user_id).order_by(ConsultationCase.id.desc()).limit(25)).all()
        events=s.exec(select(ConsultationEvent).where(ConsultationEvent.actor_user_id==user_id).order_by(ConsultationEvent.id.desc()).limit(50)).all()
        notices=s.exec(select(AdminNotice).where(AdminNotice.user_id==user_id).order_by(AdminNotice.id.desc()).limit(30)).all()
        audits=s.exec(select(AdminAuditLog).where(AdminAuditLog.target_user_id==user_id).order_by(AdminAuditLog.id.desc()).limit(30)).all()
        performance=_expert_performance(s,user_id) if profile else None
        policy=_expert_policy_state(s,user_id) if profile else None
        storage=_admin_user_storage_summary(s,user_id)
        s.commit()
    return templates.TemplateResponse(request=request,name="admin_user_detail.html",context={
        "user":admin,"target":target,"meta":meta,"profile":profile,"requested":requested,"received":received,
        "events":events,"notices":notices,"audits":audits,"performance":performance,"policy":policy,"storage":storage,"admin_path":ADMIN_CENTER_PATH,
        "expert_specialties":EXPERT_SPECIALTIES,"expert_min_price":_expert_minimum_price(meta.professional_title if meta else None),
    })


@app.post(ADMIN_CENTER_PATH + "/users/{user_id}/expert-profile")
@offload
def admin_center_expert_profile_update(
    request: Request,
    user_id: int,
    specialty: str = Form(...),
    institution: str = Form(""),
    bio: str = Form(""),
    publications_text: str = Form(""),
    orcid_url: str = Form(""),
    consultation_price: int = Form(...),
):
    admin=_admin_only(request)
    if not admin:return HTMLResponse("Yetkisiz işlem.",status_code=403)
    specialty=specialty.strip()
    if specialty not in EXPERT_SPECIALTIES:return HTMLResponse("Geçersiz branş.",status_code=400)
    normalized_orcid=_normalize_orcid_url(orcid_url)
    if orcid_url.strip() and not normalized_orcid:return HTMLResponse("ORCID iD geçersiz.",status_code=400)
    profile_events=[]
    with Session(engine,expire_on_commit=False) as s:
        profile=s.exec(select(ExpertProfile).where(ExpertProfile.user_id==user_id)).first()
        if not profile:return HTMLResponse("Uzman profili bulunamadı.",status_code=404)
        account_meta=s.exec(select(UserAccountMeta).where(UserAccountMeta.user_id==user_id)).first()
        minimum=_expert_minimum_price(account_meta.professional_title if account_meta else None)
        if consultation_price < minimum:return HTMLResponse(f"Danışmanlık ücreti en az {minimum} TL olmalıdır.",status_code=400)
        old_specialty=profile.specialty
        profile.specialty=specialty
        profile.institution=institution.strip()[:180] or None
        profile.bio=bio.strip()[:3000] or None
        profile.publications_text=publications_text.strip()[:5000] or None
        profile.orcid_url=normalized_orcid
        profile.consultation_price=consultation_price
        # Admin is editing an already reviewed profile. Do not silently destroy its
        # verified/availability state; sensitive title/credential changes use their own review flow.
        profile.updated_at=_utcnow_naive()
        s.add(profile)
        profile_events=_record_expert_profile_realtime_events(s,profile)
        s.add(AdminAuditLog(admin_user_id=admin.id,action="EXPERT_PROFILE_UPDATED",target_user_id=user_id,
            detail=f"Branş: {old_specialty} -> {profile.specialty}; kurum/profil bilgileri yönetici tarafından güncellendi"))
        s.commit()
    for event in profile_events:on_loop(_publish_realtime_event,event)
    return RedirectResponse(f"{ADMIN_CENTER_PATH}/users/{user_id}",status_code=303)


@app.post(ADMIN_CENTER_PATH + "/settings")
@offload
def admin_center_settings(request: Request, section: str = Form(...), key: str = Form(...), value: str = Form("")):
    admin=_admin_only(request)
    if not admin:return HTMLResponse("Yetkisiz işlem.",status_code=403)
    allowed={"home_title","home_subtitle","announcement","faq_text","legal_text","maintenance_mode","maintenance_message","site_name","support_email"}
    if key not in allowed:return HTMLResponse("Bu ayar panelden değiştirilemez.",status_code=400)
    with Session(engine, expire_on_commit=False) as s:
        _set_site_setting(s,key,value.strip(),admin.id)
        targets=s.exec(select(User).where(User.is_active==True)).all()
        setting_events=[_record_realtime_event(s,target.id,"SITE_CONFIG_UPDATED","site_setting",key,{"key":key,"value":value.strip()}) for target in targets]
        s.add(AdminAuditLog(admin_user_id=admin.id,action="SETTING_UPDATED",detail=key));s.commit()
    for setting_event in setting_events:
        on_loop(_publish_realtime_event, setting_event)
    return RedirectResponse(f"{ADMIN_CENTER_PATH}?section={section}",status_code=303)

@app.post(ADMIN_CENTER_PATH + "/broadcast")
@offload
def admin_center_broadcast(request: Request, title: str = Form(...), message: str = Form(...)):
    admin=_admin_only(request)
    if not admin:return HTMLResponse("Yetkisiz işlem.",status_code=403)
    title=title.strip()[:120];message=message.strip()[:2000]
    if not title or not message:return HTMLResponse("Başlık ve mesaj gerekli.",status_code=400)
    notice_events: list[RealtimeEvent] = []
    with Session(engine, expire_on_commit=False) as s:
        targets=s.exec(select(User).where(User.is_active==True)).all()
        broadcast_key=f"admin-broadcast:{admin.id}:{_utcnow_naive().isoformat()}:{hashlib.sha256((title + chr(0) + message).encode('utf-8')).hexdigest()[:16]}"
        delivered=0
        for target in targets:
            _, event, created = _notify_user(
                s,
                user_id=target.id,
                actor_user_id=admin.id,
                notice_type="ADMIN_BROADCAST",
                title=title,
                message=message,
                dedup_key=broadcast_key,
            )
            if event:
                notice_events.append(event)
            if created:
                delivered += 1
        s.add(AdminAuditLog(admin_user_id=admin.id,action="BROADCAST_SENT",detail=f"{title} · {delivered} kullanıcı"));s.commit()
    for event in notice_events:
        on_loop(_publish_realtime_event, event)
    return RedirectResponse(f"{ADMIN_CENTER_PATH}?section=broadcast",status_code=303)

@app.get(ADMIN_CENTER_PATH + "/support-fragment", response_class=HTMLResponse)
def admin_center_support_fragment(request: Request, section: str = "support", cursor: Optional[int] = None, q: str = "", support_status: str = "ALL"):
    admin=_admin_only(request)
    if not admin:return HTMLResponse("",status_code=403)
    with Session(engine, expire_on_commit=False) as s:
        if section=="complaints":
            rq=select(UserReport)
            if cursor is not None:rq=rq.where(UserReport.id < cursor)
            reports=s.exec(rq.order_by(UserReport.id.desc()).limit(25)).all()
            report_ticket_by_report=_ensure_report_support_tickets(s,reports)
            disputes=s.exec(select(ConsultationCase).where(ConsultationCase.status=="DISPUTE").order_by(ConsultationCase.id.desc()).limit(25)).all()
            user_ids={uid for r in reports for uid in (r.reporter_user_id,r.reported_user_id)}
            users={u.id:u for u in s.exec(select(User).where(User.id.in_(user_ids))).all()} if user_ids else {}
            report_ticket_ids=[t.id for t in report_ticket_by_report.values() if t.id is not None]
            report_unread=_support_unread_map(s,report_ticket_ids,"ADMIN")
            rows=[{"report":r,"reporter":users.get(r.reporter_user_id),"reported":users.get(r.reported_user_id),"unread_count":report_unread.get(report_ticket_by_report[r.id].id,0) if r.id in report_ticket_by_report else 0} for r in reports]
            return templates.TemplateResponse(request=request,name="_admin_complaints_region.html",context={"report_rows":rows,"disputes":disputes,"admin_path":ADMIN_CENTER_PATH,"report_ticket_by_report":report_ticket_by_report})
        support_status=support_status if support_status in {"ALL","OPEN","WAITING","IN_PROGRESS","ANSWERED","CLOSED"} else "ALL"
        base_support=SupportTicket.source_type=="SUPPORT"
        count_rows=s.exec(select(SupportTicket.status,func.count(SupportTicket.id)).where(base_support).group_by(SupportTicket.status)).all()
        support_counts={str(status):int(count or 0) for status,count in count_rows}
        support_counts["ALL"]=sum(support_counts.values())
        tq=select(SupportTicket).where(base_support)
        if support_status=="WAITING":tq=tq.where(SupportTicket.status=="USER_REPLIED")
        elif support_status!="ALL":tq=tq.where(SupportTicket.status==support_status)
        if q.strip():
            needle=f"%{q.strip().lower()}%"
            tq=tq.outerjoin(User,SupportTicket.user_id==User.id).where(
                func.lower(func.coalesce(SupportTicket.subject,"")).like(needle)
                | func.lower(func.coalesce(SupportTicket.message,"")).like(needle)
                | func.lower(func.coalesce(User.display_name,"")).like(needle)
                | func.lower(func.coalesce(User.username,"")).like(needle)
                | cast(SupportTicket.id,String).like(f"%{q.strip()}%")
            )
        if cursor is not None:tq=tq.where(SupportTicket.id < cursor)
        tickets=s.exec(tq.order_by(SupportTicket.id.desc()).limit(26)).all()
        has_more=len(tickets)>25;tickets=tickets[:25];next_cursor=tickets[-1].id if has_more and tickets else None
        ids=[t.id for t in tickets if t.id is not None]
        user_ids={t.user_id for t in tickets if t.user_id}
        users={u.id:u for u in s.exec(select(User).where(User.id.in_(user_ids))).all()} if user_ids else {}
        unread_by_ticket=_support_unread_map(s,ids,"ADMIN") if ids else {}
        rows=[{"ticket":t,"sender":users.get(t.user_id) if t.user_id else None,"messages":[],"unread_count":unread_by_ticket.get(t.id,0)} for t in tickets]
        return templates.TemplateResponse(request=request,name="_admin_support_region.html",context={"ticket_rows":rows,"admin_path":ADMIN_CENTER_PATH,"support_counts":support_counts,"support_status":support_status,"q":q,"has_more":has_more,"next_cursor":next_cursor})

@app.get(ADMIN_CENTER_PATH + "/support/{ticket_id}/conversation", response_class=JSONResponse)
def admin_center_support_conversation(request: Request, ticket_id: int, before_id: Optional[int] = None):
    admin=_admin_only(request)
    if not admin:return JSONResponse({"ok":False},status_code=403)
    limit=5
    with Session(engine,expire_on_commit=False) as s:
        ticket=s.get(SupportTicket,ticket_id)
        if not ticket:return JSONResponse({"ok":False},status_code=404)
        q=select(SupportTicketMessage).where(SupportTicketMessage.ticket_id==ticket.id)
        if before_id is not None:q=q.where(SupportTicketMessage.id < before_id)
        rows=s.exec(q.order_by(SupportTicketMessage.id.desc()).limit(limit+1)).all()
        has_more=len(rows)>limit
        rows=list(reversed(rows[:limit]))
        sender=s.get(User,ticket.user_id) if ticket.user_id else None
        initial_message=ticket.message
        if ticket.source_type=="REPORT" and ticket.source_id:
            report=s.get(UserReport,ticket.source_id)
            if report:
                parts=[f"Bildirme nedeni: {report.reason}"]
                if report.detail: parts.append(report.detail)
                initial_message="\n\n".join(parts)
        return JSONResponse({"ok":True,"ticket":{"id":ticket.id,"subject":ticket.subject,"status":ticket.status,"created_at":ticket.created_at.isoformat(),"initial_message":initial_message,"user_name":sender.display_name if sender else "Misafir kullanıcı"},"messages":[{"id":m.id,"sender_role":m.sender_role,"message":m.message,"created_at":m.created_at.isoformat()} for m in rows],"has_more":has_more,"next_before_id":rows[0].id if has_more and rows else None,"read_through":rows[-1].id if rows else 0,"unread_count":_support_unread_count(s,ticket.id,"ADMIN")})


@app.post(ADMIN_CENTER_PATH + "/support/{ticket_id}/read")
@offload
def admin_center_support_read(request: Request, ticket_id: int, through_message_id: Optional[int] = Form(None)):
    admin=_admin_only(request)
    if not admin:return JSONResponse({"ok":False},status_code=403)
    with Session(engine,expire_on_commit=False) as s:
        ticket=s.get(SupportTicket,ticket_id)
        if not ticket:return JSONResponse({"ok":False},status_code=404)
        remaining=_mark_support_read(s,ticket.id,"ADMIN",through_message_id)
        s.commit()
    return {"ok":True,"ticket_id":ticket_id,"unread_count":remaining}


@app.post(ADMIN_CENTER_PATH + "/support/{ticket_id}/message")
@offload
def admin_center_support_message(request: Request, ticket_id: int, message: str = Form(...)):
    admin=_admin_only(request)
    if not admin:return JSONResponse({"ok":False,"error":"Yetkisiz işlem."},status_code=403)
    message=message.strip()[:4000]
    if not message:return JSONResponse({"ok":False,"error":"Mesaj boş olamaz."},status_code=400)
    user_event=None;notice_event=None;peer_events=[]
    with Session(engine,expire_on_commit=False) as s:
        ticket=s.exec(select(SupportTicket).where(SupportTicket.id==ticket_id).with_for_update()).first()
        if not ticket:return JSONResponse({"ok":False,"error":"Talep bulunamadı."},status_code=404)
        if ticket.status=="CLOSED":return JSONResponse({"ok":False,"error":"Kapatılmış destek talebine mesaj gönderilemez."},status_code=409)
        support_message=SupportTicketMessage(ticket_id=ticket.id,sender_user_id=admin.id,sender_role="ADMIN",message=message)
        s.add(support_message);s.flush()
        # An admin message opens exactly one user reply turn and makes the
        # waiting direction explicit for filters/realtime clients.
        ticket.status="ANSWERED"
        ticket.updated_at=_utcnow_naive();s.add(ticket)
        if ticket.user_id:
            user_event=_record_realtime_event(
                s,ticket.user_id,"SUPPORT_MESSAGE_CREATED","support_ticket_message",support_message.id,
                _support_message_payload(ticket,support_message,viewer_role="USER"),
            )
            _, notice_event, _ = _notify_user(
                s,user_id=ticket.user_id,actor_user_id=admin.id,
                notice_type="SUPPORT_MESSAGE",title="Destek Ekibinden yeni mesaj",
                message="Uzman bildiriminiz hakkında yeni bir mesaj var." if ticket.source_type=="REPORT" else "Destek talebinizde yeni bir mesaj var.",
                related_type="support_ticket",related_id=ticket.id,
                dedup_key=f"support-message:{support_message.id}",target_url=f"/support-request?ticket_id={ticket.id}",
            )
        for peer in s.exec(select(User).where(User.role=="ADMIN",User.is_active==True,User.id!=admin.id)).all():
            peer_events.append(_record_realtime_event(
                s,peer.id,"SUPPORT_MESSAGE_CREATED","support_ticket_message",support_message.id,
                _support_message_payload(ticket,support_message,viewer_role="ADMIN"),
            ))
        s.add(AdminAuditLog(admin_user_id=admin.id,action="SUPPORT_MESSAGE_SENT",target_user_id=ticket.user_id,detail=f"#{ticket.id}"))
        s.commit()
    if user_event:on_loop(_publish_realtime_event, user_event)
    if notice_event:on_loop(_publish_realtime_event, notice_event)
    for event in peer_events:on_loop(_publish_realtime_event, event)
    wants_json=request.headers.get("x-requested-with")=="XMLHttpRequest" or "application/json" in request.headers.get("accept","")
    if wants_json:
        return JSONResponse({"ok":True,"ticket_id":ticket.id,"message_id":support_message.id,"status":ticket.status,"message":support_message.message,"created_at":support_message.created_at.isoformat(),"sender_role":"ADMIN"})
    return RedirectResponse(f"{ADMIN_CENTER_PATH}?section=support",status_code=303)


@app.post(ADMIN_CENTER_PATH + "/support/{ticket_id}")
@offload
def admin_center_support_update(request: Request, ticket_id: int, status: str = Form(...), reply: str = Form("")):
    admin=_admin_only(request)
    if not admin:return HTMLResponse("Yetkisiz işlem.",status_code=403)
    if status not in {"IN_PROGRESS","CLOSED"}:return HTMLResponse("Geçersiz durum.",status_code=400)
    reply=reply.strip()[:4000]
    if reply:return HTMLResponse("Destek mesajı ayrı konuşma alanından gönderilmelidir.",status_code=400)
    notice_event=None;user_status_event=None;admin_events=[]
    wants_json=request.headers.get("x-requested-with")=="XMLHttpRequest" or "application/json" in request.headers.get("accept","")
    with Session(engine, expire_on_commit=False) as s:
        ticket=s.exec(select(SupportTicket).where(SupportTicket.id==ticket_id).with_for_update()).first()
        if not ticket:return HTMLResponse("Talep bulunamadı.",status_code=404)
        if ticket.source_type=="REPORT":return HTMLResponse("Bildirim durumu yalnız bildirim yönetimi üzerinden değiştirilebilir.",status_code=409)
        if ticket.status=="CLOSED":return HTMLResponse("Kapatılmış destek talebi yeniden açılamaz.",status_code=409)
        if status=="IN_PROGRESS" and ticket.status in {"ANSWERED","USER_REPLIED"}:
            return HTMLResponse("Aktif konuşmanın yanıt sırası durum değişikliğiyle bozulamaz.",status_code=409)
        changed=ticket.status!=status
        ticket.status=status;ticket.updated_at=_utcnow_naive();s.add(ticket)
        if changed and ticket.user_id:
            labels={"IN_PROGRESS":"inceleniyor","CLOSED":"kapatıldı"}
            message=f"Destek talebiniz {labels[status]}."
            _, notice_event, _ = _notify_user(
                s,
                user_id=ticket.user_id,
                actor_user_id=admin.id,
                notice_type="SUPPORT_TICKET_UPDATE",
                title="Destek talebi güncellendi",
                message=message,
                related_type="support_ticket",
                related_id=ticket.id,
                dedup_key=f"support-ticket:{ticket.id}:{status}:{ticket.updated_at.isoformat()}",
                target_url=f"/support-request?ticket_id={ticket.id}",
            )
            user_status_event=_record_realtime_event(
                s,ticket.user_id,"SUPPORT_TICKET_UPDATED","support_ticket",ticket.id,
                {"ticket_id":ticket.id,"status":status,"requires_fragment":False,"has_reply":False},
            )
        action="SUPPORT_CLOSED" if status=="CLOSED" else "SUPPORT_IN_PROGRESS"
        for peer in s.exec(select(User).where(User.role=="ADMIN",User.is_active==True,User.id!=admin.id)).all():admin_events.append(_record_realtime_event(s,peer.id,"SUPPORT_TICKET_UPDATED","support_ticket",ticket.id,{"ticket_id":ticket.id,"status":status,"requires_fragment":False,"has_reply":False}))
        s.add(AdminAuditLog(admin_user_id=admin.id,action=action,target_user_id=ticket.user_id,detail=f"#{ticket.id}"));s.commit()
    if notice_event:on_loop(_publish_realtime_event, notice_event)
    if user_status_event:on_loop(_publish_realtime_event, user_status_event)
    for event in admin_events:on_loop(_publish_realtime_event, event)
    if wants_json:return JSONResponse({"ok":True,"ticket_id":ticket.id,"status":status})
    return RedirectResponse(f"{ADMIN_CENTER_PATH}?section=support",status_code=303)

@app.post(ADMIN_CENTER_PATH + "/reports/{report_id}")
@offload
def admin_center_report_update(request: Request, report_id: int, status: str = Form(...)):
    admin=_admin_only(request)
    if not admin:return HTMLResponse("Yetkisiz işlem.",status_code=403)
    if status not in {"OPEN","IN_PROGRESS","CLOSED"}:return HTMLResponse("Geçersiz durum.",status_code=400)
    notice_event=None;report_support_event=None;admin_events=[]
    wants_json=request.headers.get("x-requested-with")=="XMLHttpRequest" or "application/json" in request.headers.get("accept","")
    with Session(engine, expire_on_commit=False) as s:
        report=s.get(UserReport,report_id)
        if not report:return HTMLResponse("Bildirim bulunamadı.",status_code=404)
        if report.status=="CLOSED" and status!="CLOSED":return HTMLResponse("Sonuçlandırılmış bildirim yeniden açılamaz.",status_code=409)
        changed=report.status!=status
        report.status=status;s.add(report)
        linked_ticket=s.exec(select(SupportTicket).where(SupportTicket.source_type=="REPORT",SupportTicket.source_id==report.id)).first()
        if linked_ticket:
            linked_ticket.status="CLOSED" if status=="CLOSED" else ("IN_PROGRESS" if status=="IN_PROGRESS" else "OPEN")
            linked_ticket.updated_at=_utcnow_naive();s.add(linked_ticket)
            if changed:
                report_support_event=_record_realtime_event(s,report.reporter_user_id,"SUPPORT_TICKET_UPDATED","support_ticket",linked_ticket.id,{"ticket_id":linked_ticket.id,"status":linked_ticket.status,"requires_fragment":False,"has_reply":False,"source_type":"REPORT","report_id":report.id})
        if changed:
            labels={"OPEN":"Açık","IN_PROGRESS":"İnceleniyor","CLOSED":"Sonuçlandı"}
            message=f"Gönderdiğiniz bildirim artık {labels[status].lower()} durumunda."
            _, notice_event, _ = _notify_user(
                s,
                user_id=report.reporter_user_id,
                actor_user_id=admin.id,
                notice_type="REPORT_UPDATE",
                title="Bildiriminiz güncellendi",
                message=message,
                related_type="user_report",
                related_id=report.id,
                dedup_key=f"user-report:{report.id}:{status}",
                target_url=f"/support-request?ticket_id={linked_ticket.id}" if linked_ticket else "/support-request",
            )
        for peer in s.exec(select(User).where(User.role=="ADMIN",User.is_active==True,User.id!=admin.id)).all():admin_events.append(_record_realtime_event(s,peer.id,"USER_REPORT_UPDATED","user_report",report.id,{"report_id":report.id,"status":status,"case_id":report.case_id,"requires_fragment":False}))
        s.add(AdminAuditLog(admin_user_id=admin.id,action="USER_REPORT_"+status,target_user_id=report.reported_user_id,detail=f"#{report.id}"));s.commit()
    if notice_event: on_loop(_publish_realtime_event, notice_event)
    if report_support_event: on_loop(_publish_realtime_event, report_support_event)
    for event in admin_events:on_loop(_publish_realtime_event, event)
    if wants_json:return JSONResponse({"ok":True,"report_id":report.id,"status":status})
    return RedirectResponse(f"{ADMIN_CENTER_PATH}?section=complaints",status_code=303)

@app.post(ADMIN_CENTER_PATH + "/users/{user_id}/status")
def admin_center_user_status(request: Request, user_id: int, action: str = Form(...)):
    admin=_admin_only(request)
    if not admin: return HTMLResponse("Yetkisiz işlem.",status_code=403)
    if user_id == admin.id: return HTMLResponse("Kendi yönetici hesabınızı bu ekrandan devre dışı bırakamazsınız.",status_code=409)
    with Session(engine, expire_on_commit=False) as s:
        target=s.get(User,user_id)
        if not target: return HTMLResponse("Kullanıcı bulunamadı.",status_code=404)
        deleted=s.exec(select(DeletedAccountEmail).where(DeletedAccountEmail.deleted_user_id==target.id)).first()
        if deleted:return HTMLResponse("Silinmiş hesap yeniden etkinleştirilemez.",status_code=409)
        if action == "BAN":
            target.is_active=False
            sessions=s.exec(select(SessionToken).where(SessionToken.user_id==target.id)).all()
            for token in sessions: s.delete(token)
            _cancel_user_program_reminders(s, target.id)
            _resolve_notifications(s, user_id=target.id, notice_type="PROGRAM_REMINDER")
        elif action == "UNBAN":
            target.is_active=True
            _restore_user_program_reminders(s, target.id)
        else: return HTMLResponse("Geçersiz işlem.",status_code=400)
        s.add(target);s.add(AdminAuditLog(admin_user_id=admin.id,action=action,target_user_id=target.id,detail=target.username));s.commit()
    return RedirectResponse(ADMIN_CENTER_PATH,status_code=303)


@app.post(ADMIN_CENTER_PATH + "/users/{user_id}/delete")
def admin_center_delete_user(
    request: Request,
    user_id: int,
    confirm_username: str = Form(...),
):
    from app.account_erasure import begin_account_erasure

    admin = _admin_only(request)
    if not admin:
        return HTMLResponse("Yetkisiz işlem.", status_code=403)
    if user_id == admin.id:
        return HTMLResponse("Kendi yönetici hesabınızı silemezsiniz.", status_code=409)

    storage_paths: list[str] = []
    with Session(engine, expire_on_commit=False) as s:
        target = s.get(User, user_id)
        if not target:
            return HTMLResponse("Kullanıcı bulunamadı.", status_code=404)
        if target.role == "ADMIN":
            return HTMLResponse("Yönetici hesapları bu ekrandan silinemez.", status_code=409)
        if not secrets.compare_digest(
            confirm_username.strip().casefold(),
            (target.username or "").strip().casefold(),
        ):
            return HTMLResponse("Onay için kullanıcı adını eksiksiz yazın.", status_code=400)
        if not target.email:
            return HTMLResponse("Bu hesapta engellenecek e-posta adresi bulunamadı.", status_code=409)
        fingerprint = _deleted_email_fingerprint(target.email)
        try:
            storage_paths = begin_account_erasure(
                s, user_id=target.id, actor="ADMIN",
                block_registration=True,
                deleted_email_fingerprint=fingerprint,
                admin_user_id=admin.id,
            )
            _cancel_user_program_reminders(s, target.id)
            _resolve_notifications(s, user_id=target.id, notice_type="PROGRAM_REMINDER")
            s.commit()
            invalidate_user_retrieval_caches(target.id)
        except ValueError as exc:
            s.rollback()
            return HTMLResponse(str(exc), status_code=409)

    # Legacy non-academic objects still use best-effort cleanup for now.
    # Academic originals/derivatives are already in durable deletion jobs.
    for path in set(storage_paths):
        try:
            storage_delete(path)
        except Exception:
            logger.exception("Deleted account storage cleanup failed")
    return RedirectResponse(ADMIN_CENTER_PATH + "?section=users&deleted=1", status_code=303)


@app.post("/account/delete")
def delete_own_account(
    request: Request,
    confirm_username: str = Form(...),
    password: str = Form(...),
):
    """User-initiated erasure: no permanent email registration block."""
    from app.account_erasure import begin_account_erasure

    current = get_current_user(request)
    if not current:
        return HTMLResponse("Oturum gerekli.", status_code=401)
    if current.role == "ADMIN":
        return HTMLResponse("Yönetici hesabı bu ekrandan silinemez.", status_code=409)
    if not secrets.compare_digest(
        confirm_username.strip().casefold(),
        (current.username or "").strip().casefold(),
    ):
        return HTMLResponse("Onay için kullanıcı adınızı eksiksiz yazın.", status_code=400)
    if not current.password_hash or not verify_password(password, current.password_hash):
        return HTMLResponse("Şifre doğrulanamadı.", status_code=403)

    storage_paths: list[str] = []
    with Session(engine, expire_on_commit=False) as s:
        target = s.get(User, current.id)
        if not target or not target.is_active:
            return HTMLResponse("Hesap bulunamadı.", status_code=404)
        storage_paths = begin_account_erasure(
            s, user_id=target.id, actor="SELF", block_registration=False
        )
        _cancel_user_program_reminders(s, target.id)
        _resolve_notifications(s, user_id=target.id, notice_type="PROGRAM_REMINDER")
        s.commit()
        invalidate_user_retrieval_caches(target.id)

    for path in set(storage_paths):
        try:
            storage_delete(path)
        except Exception:
            logger.exception("Self-deleted account storage cleanup failed")

    response = RedirectResponse(url="/login?account_deleted=1", status_code=303)
    response.delete_cookie(SESSION_COOKIE, path="/")
    response.delete_cookie("dai_push_subscription_id", path="/")
    return response


@app.post(ADMIN_CENTER_PATH + "/users/{user_id}/expert-status")
def admin_center_expert_status(request: Request, user_id: int, action: str = Form(...)):
    admin=_admin_only(request)
    if not admin: return HTMLResponse("Yetkisiz işlem.",status_code=403)
    with Session(engine, expire_on_commit=False) as s:
        profile=s.exec(select(ExpertProfile).where(ExpertProfile.user_id==user_id)).first()
        if not profile: return HTMLResponse("Uzman profili bulunamadı.",status_code=404)
        if action == "PAUSE": profile.availability="PASSIVE"; profile.capacity_auto_busy=False
        elif action == "RESUME":
            if not _is_verified_expert(s, user_id): return HTMLResponse("Başvurusu ve belgeleri doğrulanmamış uzman aktifleştirilemez.",status_code=409)
            policy_state=_expert_policy_state(s,user_id)
            if policy_state.rules_version!=EXPERT_RULES_VERSION or not policy_state.rules_accepted_at:
                return HTMLResponse("Uzman güncel vaka kabul kurallarını onaylamadan aktifleştirilemez.",status_code=409)
            if _expert_is_blocked(policy_state):
                return HTMLResponse("Uzmanın yeni vaka kabulü geçici olarak kısıtlı.",status_code=409)
            active_count=_expert_open_case_count(s,user_id)
            if active_count>=max(1,min(int(profile.max_active_cases or 5),5)):
                return HTMLResponse("Uzmanın aktif vaka kapasitesi dolu.",status_code=409)
            profile.availability="AVAILABLE"; profile.capacity_auto_busy=False
        else: return HTMLResponse("Geçersiz işlem.",status_code=400)
        profile.updated_at=_utcnow_naive();s.add(profile);s.add(AdminAuditLog(admin_user_id=admin.id,action="EXPERT_"+action,target_user_id=user_id));s.commit()
    return RedirectResponse(ADMIN_CENTER_PATH,status_code=303)


@app.post(ADMIN_CENTER_PATH + "/users/{user_id}/notice")
@offload
def admin_center_notice(request: Request, user_id: int, title: str = Form(...), message: str = Form(...)):
    admin=_admin_only(request)
    if not admin: return HTMLResponse("Yetkisiz işlem.",status_code=403)
    title=title.strip();message=message.strip()
    if not title or not message: return HTMLResponse("Başlık ve mesaj gerekli.",status_code=400)
    with Session(engine, expire_on_commit=False) as s:
        target=s.get(User,user_id)
        if not target: return HTMLResponse("Kullanıcı bulunamadı.",status_code=404)
        _, notice_event, _ = _notify_user(
            s,
            user_id=user_id,
            actor_user_id=admin.id,
            notice_type="ADMIN",
            title=title,
            message=message,
        )
        s.add(AdminAuditLog(admin_user_id=admin.id,action="NOTICE_SENT",target_user_id=user_id,detail=title[:120]));s.commit()
    if notice_event:
        on_loop(_publish_realtime_event, notice_event)
    return RedirectResponse(ADMIN_CENTER_PATH,status_code=303)


@app.post(ADMIN_CENTER_PATH + "/expert-verifications/{profile_id}")
@offload
def admin_center_verify(request: Request, profile_id: int, decision: str = Form(...)):
    admin=_admin_only(request)
    if not admin: return HTMLResponse("Yetkisiz işlem.",status_code=403)
    if decision not in {"APPROVE","REJECT","SUBMITTED"}: return HTMLResponse("Geçersiz karar.",status_code=400)
    with Session(engine, expire_on_commit=False) as s:
        profile_stmt=select(ExpertProfile).where(ExpertProfile.id==profile_id)
        if engine.dialect.name=="postgresql": profile_stmt=profile_stmt.with_for_update()
        profile=s.exec(profile_stmt).first()
        if not profile: return HTMLResponse("Profil bulunamadı.",status_code=404)
        if decision=="APPROVE":
            expert=s.get(User,profile.user_id)
            if not storage_exists(profile.credential_document_path): return HTMLResponse("Onay için e-Devlet mesleki belgesi gereklidir.",status_code=409)
            if not expert or not storage_exists(expert.profile_photo_path): return HTMLResponse("Onay için profil fotoğrafı gereklidir.",status_code=409)
            if not profile.phone: return HTMLResponse("Onay için telefon numarası gereklidir.",status_code=409)
            profile.application_status="APPROVED"
            profile.application_reviewed_at=_utcnow_naive()
            profile.verification_status="VERIFIED"
            profile.identity_verified=False
            profile.specialty_verified=True
            profile.academic_title_verified=bool(profile.academic_title)
            profile.verified_at=_utcnow_naive()
            profile.availability="PASSIVE"; profile.capacity_auto_busy=False
        elif decision=="REJECT":
            profile.application_status="REJECTED";profile.verification_status="REJECTED";profile.application_reviewed_at=_utcnow_naive();profile.verified_at=None;profile.availability="PASSIVE";profile.capacity_auto_busy=False
        else:
            profile.application_status="SUBMITTED";profile.verification_status="PENDING";profile.specialty_verified=False;profile.application_reviewed_at=None;profile.verified_at=None;profile.availability="PASSIVE";profile.capacity_auto_busy=False
        labels = {
            "APPROVE": ("Uzmanlık başvurunuz onaylandı", "Uzmanlık başvurunuz onaylandı. Uzman profiliniz artık doğrulanmış durumda."),
            "REJECT": ("Uzmanlık başvurunuz sonuçlandı", "Uzmanlık başvurunuz reddedildi. Başvuru bilgilerinizi Uzman Profilim ekranından inceleyebilirsiniz."),
            "SUBMITTED": ("Uzmanlık başvurunuz incelemede", "Uzmanlık başvurunuz yeniden inceleme durumuna alındı."),
        }
        notice_title, notice_message = labels[decision]
        _, notice_event, _ = _notify_user(
            s,
            user_id=profile.user_id,
            actor_user_id=admin.id,
            notice_type=f"EXPERT_APPLICATION_{decision}",
            title=notice_title,
            message=notice_message,
            related_type="expert_profile",
            related_id=profile.id,
            dedup_key=f"expert-application:{profile.id}:{decision}:{profile.updated_at.isoformat()}",
            target_url="/expert-support/profile",
        )
        profile.updated_at=_utcnow_naive();s.add(profile);s.add(AdminAuditLog(admin_user_id=admin.id,action="EXPERT_"+decision,target_user_id=profile.user_id));s.commit()
    if notice_event:
        on_loop(_publish_realtime_event, notice_event)
    return RedirectResponse(ADMIN_CENTER_PATH,status_code=303)


@app.get(ADMIN_CENTER_PATH + "/expert-title-changes/{change_id}/document")
def admin_title_change_document(request: Request, change_id: int):
    admin=_admin_only(request)
    if not admin: return HTMLResponse("Yetkisiz işlem.",status_code=403)
    with Session(engine, expire_on_commit=False) as s:
        change=s.get(ExpertTitleChange,change_id)
        if not change or change.status!="PENDING_REVIEW" or not change.credential_document_path:
            return HTMLResponse("İncelenecek belge bulunamadı.",status_code=404)
        reference=change.credential_document_path
        filename=change.credential_document_name or Path(reference).name
        media_type=change.credential_document_mime or "application/octet-stream"
    try:
        path=storage_ensure_local(reference)
    except FileNotFoundError:
        return HTMLResponse("Belge dosyası bulunamadı.",status_code=404)
    except Exception:
        logger.exception("Admin title-change credential could not be loaded: change_id=%s",change_id)
        return HTMLResponse("Belge depodan yüklenemedi.",status_code=503)
    return FileResponse(path,media_type=media_type,filename=filename,content_disposition_type="inline")


@app.post(ADMIN_CENTER_PATH + "/expert-title-changes/{change_id}")
@offload
def admin_title_change_decision(request: Request, change_id: int, decision: str = Form(...)):
    admin=_admin_only(request)
    if not admin: return HTMLResponse("Yetkisiz işlem.",status_code=403)
    if decision not in {"APPROVE","REJECT"}:
        return HTMLResponse("Geçersiz karar.",status_code=400)
    notice_event=None
    profile_events=[]
    profile_event=None
    with Session(engine,expire_on_commit=False) as s:
        stmt=select(ExpertTitleChange).where(ExpertTitleChange.id==change_id)
        if engine.dialect.name=="postgresql": stmt=stmt.with_for_update()
        change=s.exec(stmt).first()
        if not change or change.status!="PENDING_REVIEW":
            return HTMLResponse("Bu unvan değişikliği artık incelemede değil.",status_code=409)
        profile=s.exec(select(ExpertProfile).where(ExpertProfile.user_id==change.user_id)).first()
        meta=s.exec(select(UserAccountMeta).where(UserAccountMeta.user_id==change.user_id)).first()
        if not profile or not meta:
            return HTMLResponse("Aktif uzman profili bulunamadı.",status_code=409)
        if not (profile.application_status=="APPROVED" and profile.verification_status=="VERIFIED" and profile.specialty_verified):
            return HTMLResponse("Aktif uzman doğrulaması değişmiş; unvan işlemi uygulanamadı.",status_code=409)
        now=_utcnow_naive()
        if decision=="APPROVE":
            if not storage_exists(change.credential_document_path):
                return HTMLResponse("Onay için yeni unvan belgesi gereklidir.",status_code=409)
            meta.professional_title=change.requested_title
            doctor=s.exec(select(DoctorProfile).where(DoctorProfile.user_id==change.user_id)).first()
            if doctor:
                doctor.graduation_status="Öğrenci" if change.requested_title=="Öğrenci" else "Mezun"
                doctor.is_specialist=change.requested_title in {"Uzman Diş Hekimi","Dr. Öğr. Üyesi","Doç. Dr.","Prof. Dr."}
                s.add(doctor)
            profile.academic_title=change.requested_title if change.requested_title in {"Dr. Öğr. Üyesi","Doç. Dr.","Prof. Dr."} else None
            profile.academic_title_verified=bool(profile.academic_title)
            profile.credential_document_path=change.credential_document_path
            profile.credential_document_name=change.credential_document_name
            profile.credential_document_mime=change.credential_document_mime
            profile.updated_at=now
            # Preserve APPROVED/VERIFIED, specialty verification and availability.
            change.status="APPROVED"
            change.reviewed_at=now;change.reviewed_by_user_id=admin.id;change.rejection_reason=None;change.updated_at=now
            s.add(meta);s.add(profile);s.add(change)
            profile_event=_record_realtime_event(s,change.user_id,"PROFILE_UPDATED","user",change.user_id,
                {"user_id":change.user_id,"professional_title":change.requested_title})
            profile_events=_record_expert_profile_realtime_events(s,profile)
            title="Yeni unvanınız onaylandı"
            message=f"{change.requested_title} doğrulandı ve uzman profilinizde kullanılmaya başlandı."
        else:
            change.status="REJECTED";change.reviewed_at=now;change.reviewed_by_user_id=admin.id;change.updated_at=now
            s.add(change)
            title="Yeni unvanınız doğrulanamadı"
            message=f"{change.requested_title} için gönderdiğiniz belge doğrulanamadı. Mevcut doğrulanmış unvanınız ve vaka kabul durumunuz değişmedi. Belgeyi yeniden gönderebilirsiniz."
        _,notice_event,_=_notify_user(s,user_id=change.user_id,actor_user_id=admin.id,
            notice_type=f"EXPERT_TITLE_CHANGE_{decision}",title=title,message=message,
            related_type="expert_title_change",related_id=change.id,
            dedup_key=f"expert-title-change:{change.id}:{decision}:{now.isoformat()}",
            target_url="/expert-support/profile")
        s.add(AdminAuditLog(admin_user_id=admin.id,action="EXPERT_TITLE_CHANGE_"+decision,
            target_user_id=change.user_id,detail=f"{change.previous_title or '-'} -> {change.requested_title}"))
        s.commit()
    if profile_event: on_loop(_publish_realtime_event,profile_event)
    for event in profile_events: on_loop(_publish_realtime_event,event)
    if notice_event: on_loop(_publish_realtime_event,notice_event)
    return RedirectResponse(ADMIN_CENTER_PATH+"?section=approvals",status_code=303)


@app.get("/analysis/guest/{analysis_id}/clinical")
def start_guest_clinical_analysis(request: Request, analysis_id: int, background_tasks: BackgroundTasks):
    user = get_current_user(request)
    if not user:
        return RedirectResponse("/login", status_code=303)
    with Session(engine, expire_on_commit=False) as s:
        analysis = s.get(GuestAnalysis, analysis_id)
        if not analysis or (user.role != "ADMIN" and analysis.owner_user_id != user.id):
            return HTMLResponse("Analiz bulunamadı.", status_code=404)
    _queue_work("PRELIMINARY", "GUEST", analysis_id)
    return RedirectResponse(f"/analysis/guest/{analysis_id}", status_code=303)


@app.get("/analysis/guest/{analysis_id}", response_class=HTMLResponse)
def guest_analysis_result(request: Request, analysis_id: int):
    user = get_current_user(request)

    if not user:
        return RedirectResponse("/login", status_code=303)

    with Session(engine, expire_on_commit=False) as s:
        analysis = s.get(GuestAnalysis, analysis_id)

        if not analysis:
            return HTMLResponse(
                "Analiz bulunamadı.",
                status_code=404
            )

        if user.role != "ADMIN" and analysis.owner_user_id != user.id:
            return HTMLResponse(
                "Bu analize erişim yetkiniz yok.",
                status_code=403
            )

        dx = s.exec(
            select(ClinicalRecord).where(
                ClinicalRecord.clinical_id == "CARIES-DX"
            )
        ).first()

    pending = _pending_result(request, analysis, guest=True)
    if pending is not None:
        return pending

    result_file = _result_reference(analysis, guest=True)

    ai_result = {
        "status": "AI_ANALYZING",
        "error": ""
    }

    ai_text = ""

    if storage_exists(result_file):
        result_file = storage_ensure_local(result_file)
        try:
            saved = json.loads(
                result_file.read_text(
                    encoding="utf-8"
                )
            )

            ai_result = saved.get(
                "ai_result",
                ai_result
            )

            ai_text = saved.get(
                "ai_text",
                ""
            )

        except Exception as e:
            ai_result = {
                "status": "AI_ERROR",
                "error": str(e)
            }

    return templates.TemplateResponse(
        request=request,
        name="guest_result.html",
        context={
            "analysis": analysis,
            "patient": None,
            "dx": dx,
            "ai_result": ai_result,
            "ai_text": ai_text
        }
    )


@app.post("/analysis/{analysis_id}/viewer-note")
@offload
def save_analysis_viewer_note(request: Request, analysis_id: int):
    user = get_current_user(request)
    if not user: return JSONResponse({"ok":False}, status_code=401)
    body = on_loop(request.json)
    tooth = str(body.get("tooth") or "").strip()
    note = str(body.get("note") or "").strip()
    if not note: return JSONResponse({"ok":False,"error":"Not boş olamaz."}, status_code=400)
    with Session(engine, expire_on_commit=False) as s:
        analysis = s.get(Analysis, analysis_id)
        patient = s.get(Patient, analysis.patient_id) if analysis else None
        if not analysis or not patient or (user.role!="ADMIN" and patient.owner_user_id!=user.id):
            return JSONResponse({"ok":False}, status_code=404)
        line = (f"[Diş {tooth}] " if tooth else "") + note
        analysis.clinical_notes = "\n".join(x for x in [analysis.clinical_notes or "", line] if x).strip()
        if tooth: analysis.tooth_number = tooth
        s.add(analysis); s.commit()
    return JSONResponse({"ok":True})


@app.post("/analysis/guest/{analysis_id}/viewer-note")
@offload
def save_guest_viewer_note(request: Request, analysis_id: int):
    user = get_current_user(request)
    if not user: return JSONResponse({"ok":False}, status_code=401)
    body = on_loop(request.json)
    tooth = str(body.get("tooth") or "").strip()
    note = str(body.get("note") or "").strip()
    if not note: return JSONResponse({"ok":False,"error":"Not boş olamaz."}, status_code=400)
    with Session(engine, expire_on_commit=False) as s:
        analysis = s.get(GuestAnalysis, analysis_id)
        if not analysis or (user.role!="ADMIN" and analysis.owner_user_id!=user.id):
            return JSONResponse({"ok":False}, status_code=404)
        line = (f"[Diş {tooth}] " if tooth else "") + note
        analysis.clinical_notes = "\n".join(x for x in [analysis.clinical_notes or "", line] if x).strip()
        if tooth: analysis.tooth_number = tooth
        s.add(analysis); s.commit()
    return JSONResponse({"ok":True})


@app.post("/analysis/{analysis_id}/viewer-finding")
@offload
def save_viewer_finding(request: Request, analysis_id: int):
    user=get_current_user(request)
    if not user:return JSONResponse({"ok":False},status_code=401)
    body=on_loop(request.json); tooth=str(body.get("tooth") or "").strip(); finding=str(body.get("finding") or "").strip(); note=str(body.get("note") or "").strip()
    if not finding:return JSONResponse({"ok":False,"error":"Bulgu gerekli."},status_code=400)
    with Session(engine, expire_on_commit=False) as s:
        analysis=s.get(Analysis,analysis_id); patient=s.get(Patient,analysis.patient_id) if analysis else None
        if not analysis or not patient or (user.role!="ADMIN" and patient.owner_user_id!=user.id):return JSONResponse({"ok":False},status_code=404)
        line=(f"[Diş {tooth}] " if tooth else "")+"Manuel bulgu: "+finding+((" — "+note) if note else "")
        analysis.clinical_notes="\n".join(x for x in [analysis.clinical_notes or "",line] if x).strip()
        if tooth: analysis.tooth_number=tooth
        s.add(analysis);s.commit()
    return JSONResponse({"ok":True})

@app.post("/analysis/{analysis_id}/viewer-analyze")
@offload
def viewer_analyze(request: Request, analysis_id: int, background_tasks: BackgroundTasks):
    user=get_current_user(request)
    if not user:return JSONResponse({"ok":False},status_code=401)
    try: body=on_loop(request.json)
    except Exception: body={}
    teeth=[str(x).strip() for x in (body.get("teeth") or []) if str(x).strip()]
    with Session(engine, expire_on_commit=False) as s:
        analysis=s.get(Analysis,analysis_id); patient=s.get(Patient,analysis.patient_id) if analysis else None
        if not analysis or not patient or (user.role!="ADMIN" and patient.owner_user_id!=user.id):return JSONResponse({"ok":False},status_code=404)
        if teeth:
            analysis.tooth_number=",".join(teeth)
        s.add(analysis);s.flush()
        _enqueue_work(s, "PRELIMINARY", "ANALYSIS", analysis_id)
        s.commit()
    return JSONResponse({"ok":True,"status":"AI_ANALYZING"})


@app.post("/analysis/guest/{analysis_id}/viewer-analyze")
@offload
def guest_viewer_analyze(request: Request, analysis_id: int, background_tasks: BackgroundTasks):
    user=get_current_user(request)
    if not user:return JSONResponse({"ok":False},status_code=401)
    try: body=on_loop(request.json)
    except Exception: body={}
    teeth=[str(x).strip() for x in (body.get("teeth") or []) if str(x).strip()]
    with Session(engine, expire_on_commit=False) as s:
        analysis=s.get(GuestAnalysis,analysis_id)
        if not analysis or (user.role!="ADMIN" and analysis.owner_user_id!=user.id):return JSONResponse({"ok":False},status_code=404)
        if teeth:
            analysis.tooth_number=",".join(teeth)
        s.add(analysis);s.flush()
        _enqueue_work(s, "PRELIMINARY", "GUEST", analysis_id)
        s.commit()
    return JSONResponse({"ok":True,"status":"AI_ANALYZING"})


def _viewer_job_state(analysis, guest=False):
    with Session(engine, expire_on_commit=False) as session:
        job = _latest_work(session, "GUEST" if guest else "ANALYSIS", analysis.id)
    if job and job.status != "DONE":
        failed = job.status in {"FAILED", "CANCELLED"}
        return JSONResponse({"ok": not failed, "status": "AI_ERROR" if failed else "AI_ANALYZING",
            "job_id": job.id, "retry_url": f"/jobs/{job.id}/retry",
            "error": "Analiz tamamlanamadı. Analiz sayfasından yeniden deneyin." if failed else ""},
            status_code=503 if failed else 202, headers={"Cache-Control": "no-store", "Retry-After": "5"})
    return None


@app.get("/analysis/{analysis_id}/viewer-result")
def viewer_result(request: Request, analysis_id: int):
    user=get_current_user(request)
    if not user:return JSONResponse({"ok":False},status_code=401)
    with Session(engine, expire_on_commit=False) as s:
        analysis=s.get(Analysis,analysis_id); patient=s.get(Patient,analysis.patient_id) if analysis else None
        if not analysis or not patient or (user.role!="ADMIN" and patient.owner_user_id!=user.id):return JSONResponse({"ok":False},status_code=404)
        status=analysis.status
    pending = _viewer_job_state(analysis, guest=False)
    if pending is not None:
        return pending
    p=_result_reference(analysis)
    if status!="AI_ANALYZED" or not storage_exists(p):return JSONResponse({"ok":True,"status":status},status_code=202)
    p = storage_ensure_local(p)
    try:
        result=json.loads(p.read_text(encoding="utf-8")).get("ai_result",{})
        if isinstance(result,dict) and result.get("status") in {"AI_ERROR","AI_INVALID"}:
            return JSONResponse({"ok":False,"status":result.get("status"),"error":result.get("error") or "Tedavi analizi tamamlanamadı."})
        return JSONResponse({"ok":True,"status":"AI_ANALYZED","result":result})
    except Exception as e:return JSONResponse({"ok":False,"error":str(e)},status_code=500)


@app.get("/analysis/guest/{analysis_id}/viewer-result")
def guest_viewer_result(request: Request, analysis_id: int):
    user=get_current_user(request)
    if not user:return JSONResponse({"ok":False},status_code=401)
    with Session(engine, expire_on_commit=False) as s:
        analysis=s.get(GuestAnalysis,analysis_id)
        if not analysis or (user.role!="ADMIN" and analysis.owner_user_id!=user.id):return JSONResponse({"ok":False},status_code=404)
        status=analysis.status
    pending = _viewer_job_state(analysis, guest=True)
    if pending is not None:
        return pending
    p=_result_reference(analysis, guest=True)
    if status!="AI_ANALYZED" or not storage_exists(p):return JSONResponse({"ok":True,"status":status},status_code=202)
    p = storage_ensure_local(p)
    try:
        result=json.loads(p.read_text(encoding="utf-8")).get("ai_result",{})
        if isinstance(result,dict) and result.get("status") in {"AI_ERROR","AI_INVALID"}:
            return JSONResponse({"ok":False,"status":result.get("status"),"error":result.get("error") or "Tedavi analizi tamamlanamadı."})
        return JSONResponse({"ok":True,"status":"AI_ANALYZED","result":result})
    except Exception as e:return JSONResponse({"ok":False,"error":str(e)},status_code=500)


@app.get("/analysis-assets/{analysis_id}/asset/{asset_id}")
def analysis_asset(request: Request, analysis_id: int, asset_id: int):
    user = get_current_user(request)
    if not user:
        return HTMLResponse("Oturum gerekli.", status_code=401)
    with Session(engine, expire_on_commit=False) as s:
        analysis = s.get(Analysis, analysis_id)
        if not analysis:
            return HTMLResponse("Analiz bulunamadı.", status_code=404)
        patient = s.get(Patient, analysis.patient_id)
        if not patient or (user.role != "ADMIN" and patient.owner_user_id != user.id):
            return HTMLResponse("Bu görüntüye erişim yetkiniz yok.", status_code=403)
        asset = s.get(ImageAsset, asset_id)
        if not asset or asset.analysis_id != analysis_id:
            return HTMLResponse("Görüntü bulunamadı.", status_code=404)
        s.close()
        path = storage_ensure_local(asset.file_path)
    media_type = {".jpg":"image/jpeg",".jpeg":"image/jpeg",".png":"image/png",".webp":"image/webp"}.get(path.suffix.lower(),"application/octet-stream")
    return FileResponse(path, media_type=media_type, filename=asset.original_filename)



@app.get("/analysis-assets/{analysis_id}/asset/{asset_id}/vision")
def analysis_asset_vision(request: Request, analysis_id: int, asset_id: int):
    user = get_current_user(request)
    if not user:
        return JSONResponse({"ok": False, "status": "AUTH_REQUIRED"}, status_code=401)
    with Session(engine, expire_on_commit=False) as s:
        analysis = s.get(Analysis, analysis_id)
        patient = s.get(Patient, analysis.patient_id) if analysis else None
        asset = s.get(ImageAsset, asset_id)
        if not analysis or not patient or (user.role != "ADMIN" and patient.owner_user_id != user.id):
            return JSONResponse({"ok": False, "status": "NOT_FOUND"}, status_code=404)
        if not asset or asset.analysis_id != analysis_id:
            return JSONResponse({"ok": False, "status": "NOT_FOUND"}, status_code=404)
        try:
            stored_snapshot = json.loads(asset.vision_snapshot_json or "null")
        except ValueError:
            stored_snapshot = None
        if not stored_snapshot or stored_snapshot.get("_inference_revision", "1") != os.getenv("DENTAL_INFERENCE_REVISION", "1"):
            s.close()
            job = _queue_work("VISION", "ANALYSIS", analysis_id)
            return JSONResponse({"ok": False, "status": "VISION_ERROR" if job.status in {"FAILED", "CANCELLED"} else "VISION_PENDING",
                                 "job_id": job.id, "retry_url": f"/jobs/{job.id}/retry"},
                                status_code=503 if job.status in {"FAILED", "CANCELLED"} else 202,
                                headers={"Cache-Control": "no-store", "Retry-After": "5"})
        try:
            return JSONResponse(json.loads(asset.vision_snapshot_json), headers={"Cache-Control":"no-store"})
        except Exception:
            return JSONResponse({"ok": False, "status": "VISION_INVALID"}, status_code=500)


@app.get("/analysis/guest/{analysis_id}/viewer", response_class=HTMLResponse)
def guest_analysis_viewer(request: Request, analysis_id: int):
    user = get_current_user(request)
    if not user:
        return RedirectResponse("/login", status_code=303)
    with Session(engine, expire_on_commit=False) as s:
        analysis = s.get(GuestAnalysis, analysis_id)
        if not analysis or (user.role != "ADMIN" and analysis.owner_user_id != user.id):
            return HTMLResponse("Analiz bulunamadı.", status_code=404)
        assets = s.exec(select(GuestImageAsset).where(GuestImageAsset.guest_analysis_id == analysis_id)).all()
    return templates.TemplateResponse(request=request, name="analysis_viewer.html",
        context={"analysis": analysis, "patient": None, "assets": assets, "guest": True})


@app.get("/analysis/guest-assets/{analysis_id}/{asset_id}")
def guest_analysis_asset(request: Request, analysis_id: int, asset_id: int):
    user = get_current_user(request)
    if not user:
        return HTMLResponse("Oturum gerekli.", status_code=401)
    with Session(engine, expire_on_commit=False) as s:
        analysis = s.get(GuestAnalysis, analysis_id)
        asset = s.get(GuestImageAsset, asset_id)
        if not analysis or (user.role != "ADMIN" and analysis.owner_user_id != user.id):
            return HTMLResponse("Analiz bulunamadı.", status_code=404)
        if not asset or asset.guest_analysis_id != analysis_id:
            return HTMLResponse("Görüntü bulunamadı.", status_code=404)
        s.close()
        path = storage_ensure_local(asset.file_path)
    media_type={".jpg":"image/jpeg",".jpeg":"image/jpeg",".png":"image/png",".webp":"image/webp"}.get(path.suffix.lower(),"application/octet-stream")
    return FileResponse(path, media_type=media_type, filename=asset.original_filename)


@app.get("/analysis/guest-assets/{analysis_id}/{asset_id}/vision")
def guest_analysis_asset_vision(request: Request, analysis_id: int, asset_id: int):
    user = get_current_user(request)
    if not user:
        return JSONResponse({"ok": False, "status": "AUTH_REQUIRED"}, status_code=401)
    with Session(engine, expire_on_commit=False) as s:
        analysis = s.get(GuestAnalysis, analysis_id)
        asset = s.get(GuestImageAsset, asset_id)
        if not analysis or (user.role != "ADMIN" and analysis.owner_user_id != user.id):
            return JSONResponse({"ok": False, "status": "NOT_FOUND"}, status_code=404)
        if not asset or asset.guest_analysis_id != analysis_id:
            return JSONResponse({"ok": False, "status": "NOT_FOUND"}, status_code=404)
        try:
            stored_snapshot = json.loads(asset.vision_snapshot_json or "null")
        except ValueError:
            stored_snapshot = None
        if not stored_snapshot or stored_snapshot.get("_inference_revision", "1") != os.getenv("DENTAL_INFERENCE_REVISION", "1"):
            s.close()
            job = _queue_work("VISION", "GUEST", analysis_id)
            return JSONResponse({"ok": False, "status": "VISION_ERROR" if job.status in {"FAILED", "CANCELLED"} else "VISION_PENDING",
                                 "job_id": job.id, "retry_url": f"/jobs/{job.id}/retry"},
                                status_code=503 if job.status in {"FAILED", "CANCELLED"} else 202,
                                headers={"Cache-Control": "no-store", "Retry-After": "5"})
        try:
            return JSONResponse(json.loads(asset.vision_snapshot_json), headers={"Cache-Control":"no-store"})
        except Exception:
            return JSONResponse({"ok": False, "status": "VISION_INVALID"}, status_code=500)


@app.get("/analysis-assets/{analysis_id}/primary")
def analysis_primary_asset(request: Request, analysis_id: int):
    user = get_current_user(request)
    if not user:
        return HTMLResponse("Oturum gerekli.", status_code=401)
    with Session(engine, expire_on_commit=False) as s:
        analysis = s.get(Analysis, analysis_id)
        if not analysis:
            return HTMLResponse("Analiz bulunamadı.", status_code=404)
        patient = s.get(Patient, analysis.patient_id)
        if not patient:
            return HTMLResponse("Hasta bulunamadı.", status_code=404)
        if user.role != "ADMIN" and patient.owner_user_id != user.id:
            return HTMLResponse("Bu görüntüye erişim yetkiniz yok.", status_code=403)
        asset = s.exec(select(ImageAsset).where(ImageAsset.analysis_id == analysis_id).order_by(ImageAsset.id.asc())).first()
        if not asset:
            return HTMLResponse("Görüntü bulunamadı.", status_code=404)
        reference = asset.file_path
        original_filename = asset.original_filename
    try:
        path = storage_ensure_local(reference)
    except FileNotFoundError:
        return HTMLResponse("Görüntü bulunamadı.", status_code=404)
    media_type = {
        ".jpg": "image/jpeg",
        ".jpeg": "image/jpeg",
        ".png": "image/png",
        ".webp": "image/webp",
    }.get(path.suffix.lower(), "application/octet-stream")
    return FileResponse(path, media_type=media_type, filename=original_filename, headers={"Cache-Control":"private, no-store"})


@app.get("/analysis/{analysis_id}/viewer", response_class=HTMLResponse)
def analysis_viewer(request: Request, analysis_id: int):
    user = get_current_user(request)
    if not user:
        return RedirectResponse("/login", status_code=303)
    with Session(engine, expire_on_commit=False) as s:
        analysis = s.get(Analysis, analysis_id)
        if not analysis:
            return HTMLResponse("Analiz bulunamadı.", status_code=404)
        patient = s.get(Patient, analysis.patient_id)
        if not patient:
            return HTMLResponse("Hasta bulunamadı.", status_code=404)
        if user.role != "ADMIN" and patient.owner_user_id != user.id:
            return HTMLResponse("Bu analize erişim yetkiniz yok.", status_code=403)
        assets = s.exec(select(ImageAsset).where(ImageAsset.analysis_id == analysis_id)).all()
    return templates.TemplateResponse(
        request=request,
        name="analysis_viewer.html",
        context={"analysis": analysis, "patient": patient, "assets": assets, "guest": False},
    )


@app.post("/analysis/{analysis_id}/tooth/{tooth_fdi}/analyze")
def analyze_selected_tooth(request: Request, analysis_id: int, tooth_fdi: int, background_tasks: BackgroundTasks):
    user = get_current_user(request)
    if not user:
        return JSONResponse({"ok": False, "error": "Oturum gerekli."}, status_code=401)
    fdi_text = str(tooth_fdi)
    if len(fdi_text) != 2 or fdi_text[0] not in "12345678" or fdi_text[1] not in "12345678":
        return JSONResponse({"ok": False, "error": "Geçersiz FDI diş numarası."}, status_code=400)
    with Session(engine, expire_on_commit=False) as s:
        analysis = s.get(Analysis, analysis_id)
        if not analysis:
            return JSONResponse({"ok": False, "error": "Analiz bulunamadı."}, status_code=404)
        patient = s.get(Patient, analysis.patient_id)
        if not patient:
            return JSONResponse({"ok": False, "error": "Hasta bulunamadı."}, status_code=404)
        if user.role != "ADMIN" and patient.owner_user_id != user.id:
            return JSONResponse({"ok": False, "error": "Bu analize erişim yetkiniz yok."}, status_code=403)
        analysis.tooth_number = fdi_text
        s.add(analysis);s.flush()
        _enqueue_work(s, "PRELIMINARY", "ANALYSIS", analysis_id)
        s.commit()
    return JSONResponse({"ok": True, "analysis_id": analysis_id, "tooth_fdi": fdi_text, "status": "ANALYZING", "result_url": f"/analysis/{analysis_id}"})


@app.get("/analysis/{analysis_id}", response_class=HTMLResponse)
def analysis_result(request: Request, analysis_id: int):
    user = get_current_user(request)
    if not user:
        return RedirectResponse("/login", status_code=303)

    with Session(engine, expire_on_commit=False) as s:

        analysis = s.get(Analysis, analysis_id)

        if not analysis:
            return HTMLResponse(
                "Analiz bulunamadı.",
                status_code=404
            )

        patient = s.get(Patient, analysis.patient_id)

        if not patient:
            return HTMLResponse("Hasta bulunamadı.", status_code=404)

        if user.role != "ADMIN" and patient.owner_user_id != user.id:
            return HTMLResponse("Bu hastaya erişim yetkiniz yok.", status_code=403)

        dx = s.exec(
            select(ClinicalRecord).where(
                ClinicalRecord.clinical_id == "CARIES-DX"
            )
        ).first()

        vision_job = _latest_vision_work(s, "ANALYSIS", analysis.id)

    # -----------------------------------------------------
    # ÖNEMLİ:
    # BURADA GEMINI ÇALIŞMIYOR.
    # Sadece daha önce kaydedilmiş sonucu okuyor.
    # -----------------------------------------------------

    pending = _pending_result(request, analysis, guest=False)
    if pending is not None:
        return pending

    result_file = _result_reference(analysis, guest=False)

    ai_result = {
        "status": "AI_ANALYZING",
        "error": ""
    }

    ai_text = ""

    if storage_exists(result_file):
        result_file = storage_ensure_local(result_file)

        try:
            saved = json.loads(
                result_file.read_text(
                    encoding="utf-8"
                )
            )

            ai_result = saved.get(
                "ai_result",
                ai_result
            )

            ai_text = saved.get(
                "ai_text",
                ""
            )

        except Exception as e:

            ai_result = {
                "status": "AI_ERROR",
                "error": str(e)
            }

    return templates.TemplateResponse(
        request=request,
        name="result.html",
        context={
            "analysis": analysis,
            "patient": patient,
            "dx": dx,
            "ai_result": ai_result,
            "ai_text": ai_text,
            "vision_job": vision_job
        }
    )


# ---------------------------------------------------------
# VAR / YOK BİTTİĞİNDE OTOMATİK NİHAİ ANALİZ
# ---------------------------------------------------------


@storage_scoped
def _run_guest_final_analysis(analysis_id: int, owner_user_id: int, form: dict):
    from app.ai_engine import (
        FINAL_RESPONSE_SCHEMA,
        build_final_prompt,
        parse_ai_result,
        validate_final_result,
    )
    from app.ai_provider import ask_ai

    with Session(engine, expire_on_commit=False) as auth_session:
        user = auth_session.get(User, owner_user_id)

    if not user:
        return RedirectResponse("/login", status_code=303)

    with Session(engine, expire_on_commit=False) as s:
        analysis = s.get(
            GuestAnalysis,
            analysis_id
        )

        if not analysis:
            return HTMLResponse(
                "Analiz bulunamadı.",
                status_code=404
            )

        if user.role != "ADMIN" and analysis.owner_user_id != user.id:
            return HTMLResponse(
                "Bu analize erişim yetkiniz yok.",
                status_code=403
            )

        # === TEMP_XRAY_TRACE_GUEST_FINAL_START_BEGIN ===
        _xray_case_started = _xray_trace_time.perf_counter()
        begin_xray_trace(
            getattr(analysis, "owner_user_id", None),
            stage="final",
            analysis_id=analysis_id,
            guest=True,
        )
        xray_trace_event(
            "analysis.case.loaded",
            tooth_number=analysis.tooth_number or "",
            has_clinical_notes=bool(analysis.clinical_notes),
        )
        # === TEMP_XRAY_TRACE_GUEST_FINAL_START_END ===

        assets = s.exec(
            select(GuestImageAsset).where(
                GuestImageAsset.guest_analysis_id == analysis.id
            )
        ).all()

        s.close()
        image_paths = [
            str(storage_ensure_local(asset.file_path))
            for asset in assets
            if asset.file_path
        ]

        image_path = image_paths[0] if image_paths else None

        # Final answers were captured durably by the HTTP endpoint.

        answers = {}

        for key, value in form.items():
            if key.startswith("answer_"):
                index = key.replace(
                    "answer_",
                    ""
                )
                answers[index] = str(value)

        # === TEMP_XRAY_TRACE_GUEST_FINAL_ANSWERS_BEGIN ===
        xray_trace_event(
            "analysis.answers.ready",
            answer_count=len(answers),
            answer_lengths=[len(str(value)) for value in answers.values()],
            image_count=len(image_paths),
        )
        # === TEMP_XRAY_TRACE_GUEST_FINAL_ANSWERS_END ===

        try:
            s.close()
            vision_payload = _persisted_vision_payload(s, assets)
            knowledge_context = _get_guest_specialty_rag_context(
                vision_payload=vision_payload,
                analysis=analysis,
                assets=assets,
                extra_text=f"Hekim cevapları: {answers}",
            )

            vision_payload = _persisted_vision_payload(s, assets, knowledge_context)
            persisted_vision_text = json.dumps(vision_payload, ensure_ascii=False, separators=(",", ":"))

            prompt = build_final_prompt(
                tooth_number=analysis.tooth_number or "",
                clinical_notes=analysis.clinical_notes or "",
                answers=answers,
                image_path=image_path,
                knowledge_context=knowledge_context,
            )

            # === TEMP_XRAY_TRACE_GUEST_FINAL_AI_BEGIN ===
            xray_trace_event(
                "analysis.ai.begin",
                stage="final",
                prompt_chars=len(prompt or ""),
                schema="final",
            )
            # === TEMP_XRAY_TRACE_GUEST_FINAL_AI_END ===
            s.close()
            ai_text = ask_ai(
                prompt,
                image_paths=image_paths,
                response_schema=FINAL_RESPONSE_SCHEMA,
                structured_vision=persisted_vision_text,
            )

            ai_result = validate_final_result(parse_ai_result(ai_text))
            # === TEMP_XRAY_TRACE_GUEST_FINAL_RESULT_BEGIN ===
            xray_trace_event(
                "analysis.ai.result",
                stage="final",
                status=ai_result.get("status") if isinstance(ai_result, dict) else None,
                finding_count=len(ai_result.get("findings") or []) if isinstance(ai_result, dict) else 0,
                treatment_count=len(ai_result.get("treatment_options") or []) if isinstance(ai_result, dict) else 0,
                differential_count=len(ai_result.get("differential") or []) if isinstance(ai_result, dict) else 0,
            )
            # === TEMP_XRAY_TRACE_GUEST_FINAL_RESULT_END ===

            if ai_result.get("status") == "AI_INVALID":
                # === TEMP_XRAY_TRACE_GUEST_FINAL_SCHEMA_RETRY_BEGIN ===
                xray_trace_event("analysis.schema.retry", stage="final")
                # === TEMP_XRAY_TRACE_GUEST_FINAL_SCHEMA_RETRY_END ===
                s.close()
                ai_text = ask_ai(
                    prompt,
                    image_paths=image_paths,
                    response_schema=FINAL_RESPONSE_SCHEMA,
                    structured_vision=persisted_vision_text,
                )
                ai_result = validate_final_result(parse_ai_result(ai_text))

        except Exception as e:
            # === TEMP_XRAY_TRACE_GUEST_FINAL_ERROR_BEGIN ===
            xray_trace_event(
                "analysis.error",
                stage="final",
                error_type=type(e).__name__,
                error_message=str(e),
            )
            # === TEMP_XRAY_TRACE_GUEST_FINAL_ERROR_END ===
            ai_text = ""

            ai_result = {
                "status": "AI_ERROR",
                "error": str(e)
            }

        result_dir = Path(
            "uploads/ai_results"
        )

        result_dir.mkdir(
            parents=True,
            exist_ok=True
        )

        result_file = (
            result_dir /
            f"guest_{analysis_id}.json"
        )

        _publish_clinical_result(s, analysis, json.dumps(
                {
                    "ai_result": ai_result,
                    "ai_text": ai_text,
                    "stage": "FINAL",
                    "answers": answers
                },
                ensure_ascii=False,
                indent=2
            ), status="AI_FINAL")


        # === TEMP_XRAY_TRACE_GUEST_FINAL_COMPLETE_BEGIN ===
        xray_trace_event(
            "analysis.complete",
            stage="final",
            result_status=ai_result.get("status") if isinstance(ai_result, dict) else None,
            elapsed_ms=round((_xray_trace_time.perf_counter() - _xray_case_started) * 1000, 1),
        )
        end_xray_trace(stage="final")
        # === TEMP_XRAY_TRACE_GUEST_FINAL_COMPLETE_END ===

    return RedirectResponse(
        url=f"/analysis/guest/{analysis_id}",
        status_code=303
    )


@storage_scoped
def _run_final_analysis(analysis_id: int, owner_user_id: int, form: dict):

    from app.ai_engine import (
        FINAL_RESPONSE_SCHEMA,
        build_final_prompt,
        parse_ai_result,
        validate_final_result,
    )
    from app.ai_provider import ask_ai

    with Session(engine, expire_on_commit=False) as auth_session:
        user = auth_session.get(User, owner_user_id)
    if not user:
        return RedirectResponse("/login", status_code=303)

    with Session(
        engine,
        expire_on_commit=False
    ) as s:

        analysis = s.get(
            Analysis,
            analysis_id
        )

        if not analysis:
            return HTMLResponse(
                "Analiz bulunamadı.",
                status_code=404
            )

        patient = s.get(
            Patient,
            analysis.patient_id
        )

        if not patient:
            return HTMLResponse("Hasta bulunamadı.", status_code=404)

        if user.role != "ADMIN" and patient.owner_user_id != user.id:
            return HTMLResponse("Bu hastaya erişim yetkiniz yok.", status_code=403)

        # === TEMP_XRAY_TRACE_PATIENT_FINAL_START_BEGIN ===
        _xray_case_started = _xray_trace_time.perf_counter()
        begin_xray_trace(
            getattr(patient, "owner_user_id", None),
            stage="final",
            analysis_id=analysis_id,
            guest=False,
        )
        xray_trace_event(
            "analysis.case.loaded",
            tooth_number=analysis.tooth_number or "",
            has_clinical_notes=bool(analysis.clinical_notes),
        )
        # === TEMP_XRAY_TRACE_PATIENT_FINAL_START_END ===

        dx = s.exec(
            select(ClinicalRecord).where(
                ClinicalRecord.clinical_id == "CARIES-DX"
            )
        ).first()

        assets = s.exec(
            select(ImageAsset).where(
                ImageAsset.analysis_id == analysis.id
            )
        ).all()

        s.close()
        image_paths = [
            str(storage_ensure_local(asset.file_path))
            for asset in assets
            if asset.file_path
        ]

        image_path = image_paths[0] if image_paths else None

    # -----------------------------------------------------
    # HEKİM CEVAPLARINI AL
    # -----------------------------------------------------

    # Final answers were captured durably by the HTTP endpoint.

    answers = {}

    for key, value in form.items():

        if key.startswith("answer_"):
            index = key.replace(
                "answer_",
                ""
            )

            answers[index] = str(value)

    # === TEMP_XRAY_TRACE_PATIENT_FINAL_ANSWERS_BEGIN ===
    xray_trace_event(
        "analysis.answers.ready",
        answer_count=len(answers),
        answer_lengths=[len(str(value)) for value in answers.values()],
        image_count=len(image_paths),
    )
    # === TEMP_XRAY_TRACE_PATIENT_FINAL_ANSWERS_END ===

    # -----------------------------------------------------
    # SADECE SON AŞAMADA GEMINI ÇALIŞIR
    # -----------------------------------------------------

    # The authorization/read session above is intentionally closed before
    # awaiting form data. Open a fresh session for RAG + durable vision access.
    s = Session(engine, expire_on_commit=False)
    analysis = s.get(Analysis, analysis_id)
    if not analysis:
        s.close()
        return HTMLResponse("Analiz bulunamadı.", status_code=404)
    patient = s.get(Patient, analysis.patient_id)
    assets = s.exec(select(ImageAsset).where(ImageAsset.analysis_id == analysis.id)).all()

    try:

        rag_query = f"""
Diş: {analysis.tooth_number or ""}
Klinik bilgi: {analysis.clinical_notes or ""}
Hekim cevapları: {answers}

Dental vaka için nihai klinik karar desteği,
ayırıcı tanı, ek değerlendirme ve tedavi yaklaşımı
için en ilgili kanıtları bul.
"""

        patient = s.get(Patient, analysis.patient_id)
        if not patient:
            raise RuntimeError("Hasta kaydı bulunamadı.")

        s.close()
        vision_payload = _persisted_vision_payload(s, assets)
        knowledge_context = _get_specialty_rag_context(
            vision_payload=vision_payload,
            patient=patient,
            analysis=analysis,
            assets=assets,
            extra_text=f"Hekim cevapları: {answers}",
        )

        vision_payload = _persisted_vision_payload(s, assets, knowledge_context)
        persisted_vision_text = json.dumps(vision_payload, ensure_ascii=False, separators=(",", ":"))

        prompt = build_final_prompt(
            tooth_number=analysis.tooth_number or "",
            clinical_notes=analysis.clinical_notes or "",
            answers=answers,
            image_path=image_path,
            knowledge_context=knowledge_context
        )

        # === TEMP_XRAY_TRACE_PATIENT_FINAL_AI_BEGIN ===
        xray_trace_event(
            "analysis.ai.begin",
            stage="final",
            prompt_chars=len(prompt or ""),
            schema="final",
        )
        # === TEMP_XRAY_TRACE_PATIENT_FINAL_AI_END ===
        s.close()
        ai_text = ask_ai(
            prompt,
            image_paths=image_paths,
            response_schema=FINAL_RESPONSE_SCHEMA,
            structured_vision=persisted_vision_text,
        )

        ai_result = validate_final_result(parse_ai_result(ai_text))
        # === TEMP_XRAY_TRACE_PATIENT_FINAL_RESULT_BEGIN ===
        xray_trace_event(
            "analysis.ai.result",
            stage="final",
            status=ai_result.get("status") if isinstance(ai_result, dict) else None,
            finding_count=len(ai_result.get("findings") or []) if isinstance(ai_result, dict) else 0,
            treatment_count=len(ai_result.get("treatment_options") or []) if isinstance(ai_result, dict) else 0,
            differential_count=len(ai_result.get("differential") or []) if isinstance(ai_result, dict) else 0,
        )
        # === TEMP_XRAY_TRACE_PATIENT_FINAL_RESULT_END ===

        if ai_result.get("status") == "AI_INVALID":
            # === TEMP_XRAY_TRACE_PATIENT_FINAL_SCHEMA_RETRY_BEGIN ===
            xray_trace_event("analysis.schema.retry", stage="final")
            # === TEMP_XRAY_TRACE_PATIENT_FINAL_SCHEMA_RETRY_END ===
            s.close()
            ai_text = ask_ai(
                prompt,
                image_paths=image_paths,
                response_schema=FINAL_RESPONSE_SCHEMA,
                structured_vision=persisted_vision_text,
            )
            ai_result = validate_final_result(parse_ai_result(ai_text))

    except Exception as e:

        # === TEMP_XRAY_TRACE_PATIENT_FINAL_ERROR_BEGIN ===
        xray_trace_event(
            "analysis.error",
            stage="final",
            error_type=type(e).__name__,
            error_message=str(e),
        )
        # === TEMP_XRAY_TRACE_PATIENT_FINAL_ERROR_END ===
        ai_text = ""

        ai_result = {
            "status": "AI_ERROR",
            "error": str(e)
        }

    # -----------------------------------------------------
    # NİHAİ SONUCU KAYDET
    # -----------------------------------------------------

    s.close()

    result_dir = Path(
        "uploads/ai_results"
    )

    result_dir.mkdir(
        parents=True,
        exist_ok=True
    )

    result_file = (
        result_dir /
        f"{analysis_id}.json"
    )

    _publish_clinical_result(s, analysis, json.dumps(
            {
                "ai_result": ai_result,
                "ai_text": ai_text,
                "stage": "FINAL",
                "answers": answers
            },
            ensure_ascii=False,
            indent=2
        ), status="AI_FINAL")

    # === TEMP_XRAY_TRACE_PATIENT_FINAL_COMPLETE_BEGIN ===
    xray_trace_event(
        "analysis.complete",
        stage="final",
        result_status=ai_result.get("status") if isinstance(ai_result, dict) else None,
        elapsed_ms=round((_xray_trace_time.perf_counter() - _xray_case_started) * 1000, 1),
    )
    end_xray_trace(stage="final")
    # === TEMP_XRAY_TRACE_PATIENT_FINAL_COMPLETE_END ===

    return RedirectResponse(
        url=f"/analysis/{analysis_id}",
        status_code=303
    )


# -----------------------------------------------------
# DENTAL AI'YE SOR — DOĞRUDAN GEMMA
# -----------------------------------------------------

@app.post("/ai/ask", response_class=HTMLResponse)
def ai_ask(
    request: Request,
    question: str = Form(...),
):
    user = get_current_user(request)

    if not user:
        return RedirectResponse("/login", status_code=303)

    question = question.strip()

    answer = None
    error = None

    if not question:
        error = "Lütfen bir soru yazın."
    else:
        prompt = f"""
Sen DENTAL AI'sın.
Hekimin sorusuna doğrudan Türkçe cevap ver.
Bu bölümde RAG veya harici kaynak kullanma; doğrudan kendi model bilgini kullan.
Cevabı anlaşılır ve klinik olarak temkinli ver.
Gereksiz JSON üretme.
Kesin tanı veya otomatik reçete verme.
Son klinik kararın hekim tarafından verilmesi gerektiğini belirt.

Hekimin sorusu:
{question}
"""

        try:
            from app.ai_provider import ask_ai
            answer = ask_ai(prompt)
        except Exception as e:
            error = str(e)

    with Session(engine, expire_on_commit=False) as s:
        patient_query = select(Patient).order_by(Patient.id.desc())
        if user.role != "ADMIN":
            patient_query = patient_query.where(Patient.owner_user_id == user.id)
        patients = s.exec(patient_query).all()

        analysis_query = (
            select(Analysis)
            .join(Patient, Analysis.patient_id == Patient.id)
            .order_by(Analysis.id.desc())
        )
        if user.role != "ADMIN":
            analysis_query = analysis_query.where(Patient.owner_user_id == user.id)
        analyses = s.exec(analysis_query).all()

        records = s.exec(select(ClinicalRecord)).all()

        guest_analyses = s.exec(
            select(GuestAnalysis)
            .where(GuestAnalysis.owner_user_id == user.id)
            .order_by(GuestAnalysis.id.desc())
            .limit(5)
        ).all()

    return templates.TemplateResponse(
        request=request,
        name="dashboard.html",
        context={
            "patients": patients,
            "analyses": analyses,
            "records": records,
            "guest_analyses": guest_analyses,
            "ai_question": question,
            "ai_answer": answer,
            "ai_error": error,
        },
    )


from app.membership_verification import register as register_membership_verification, state as membership_state
register_membership_verification(app)
from app.profile_hub import register as register_profile_hub, document_page as profile_document_page
register_profile_hub(app)

# Native Android JSON API
# Import the complete router tree before mounting it. mobile_api attaches its
# nested account/program/voice/academic/clinical routers before this import
# returns; this block in main.py is the single canonical application mount.
from app.mobile_route_registry import remove_shadowed_routes as _remove_shadowed_mobile_routes
from app.mobile_api import router as mobile_router
from app.mobile_analysis_api import router as mobile_analysis_router
from app.mobile_modern_api_v3 import router as mobile_modern_router
app.include_router(mobile_router)
app.include_router(mobile_analysis_router)
_remove_shadowed_mobile_routes((mobile_router, mobile_analysis_router), mobile_modern_router)
app.include_router(mobile_modern_router)

# KlinikArkadaşım: clinics, job listings, partnership offers, professional chat.
from app.clinic_network_api import router as clinic_network_router
app.include_router(clinic_network_router)


# Owned interactive quiz choices; deterministic grading without provider calls.
from app.academic_quiz_interactions import router as academic_quiz_interactions_router
app.include_router(academic_quiz_interactions_router)

# Voice examination drafts are reviewed before existing clinical records change.
from app.voice_exam import router as voice_exam_router, VoiceBodyLimitMiddleware
app.include_router(voice_exam_router)
app.add_middleware(VoiceBodyLimitMiddleware)

# Render the voice entry with its final visibility; no asynchronous layout jump.
from app.voice_exam_core import enabled as voice_exam_enabled
templates.env.globals['voice_exam_enabled'] = voice_exam_enabled



# Member-only expert posts and structured publications.
from app.expert_social_api import register as register_expert_social
register_expert_social(app, _study_trace_sys.modules[__name__])

# Cookie-session patient history pages share the same server-rendered cards as the first page.
from app.patient_history_web import router as patient_history_web_router
app.include_router(patient_history_web_router)

# Foto Fikir: onaylı metinlerden hekime özel içerik görselleri (mock/gerçek mod).
# Modül import'u FotoFikirJob tablosunu SQLModel.metadata'ya ekler; init_db create_all kapsar.
from app.foto_fikir_api import foto_fikir_router
app.include_router(foto_fikir_router)


# Specialist agents: çok uzmanlı orkestre edilmiş akademik yanıtlar + denetim döngüsü.
# Tüm uçlar auth-gated; öğrenme tetikleri admin-gated; varsayılan kapalı (feature branch).
from app.specialists_api import router as specialists_router
app.include_router(specialists_router)

# Klinik Arkadaşım: motorla saf soru-cevap mesaj kutusu (tur 6, 2027-01-02).
from app.klinik_arkadas_api import router as klinik_arkadas_router
app.include_router(klinik_arkadas_router)


@app.get("/foto-fikir", response_class=HTMLResponse)
def foto_fikir_page(request: Request):
    user = get_current_user(request)
    if not user:
        return RedirectResponse("/login", status_code=303)
    return templates.TemplateResponse(request=request, name="foto_fikir.html", context={"user": user})
