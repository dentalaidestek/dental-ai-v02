"""ClinicalEvidenceBundle — shared clinical evidence contract (draft v1).

Proposed by the voice-exam/clinical team (30) for the unified AI motor. The
contract is designed to be ratified by the integration coordinator and shared
by the Kaggle/Vision (10) and Specialist/Academic V2 (20) teams.

Design rules:
- Every clinical statement keeps its source, verbatim quote, speaker kind,
  attribution method, temporal state, FDI link, verification status and
  uncertainty level.
- Patient identity (first/last name) never enters a bundle. Direct
  identifiers must be redacted upstream (app.clinical_privacy).
- Speaker attribution from conversation labels is MODEL-INFERRED. The bundle
  carries an explicit disclaimer: no diarization verification exists in the
  current pipeline, so no definite speaker identity is claimed.
- Data state preserves negation, history, planning and genuine uncertainty.
  A clinician suggestion is never encoded as a performed procedure; a planned
  drug is never encoded as a taken drug; a patient utterance is never encoded
  as a clinician diagnosis.
- Clinical information that never appeared in the transcript must not be
  fabricated by any adapter: entries are quote-anchored or explicitly marked
  UNVERIFIED with an uncertainty level.
"""
from __future__ import annotations

import re
from datetime import datetime, timezone
from enum import Enum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from ai_motor import CONTRACT_VERSION

#: FDI two-digit notation used by the live tooth chart.
FDI_PATTERN = r'(?:[1-4][1-8]|[5-8][1-5])'

#: Clinical fields the live voice flow can produce, excluding identity.
CLINICAL_FIELDS = (
    'chief_complaint', 'medical_history', 'medications', 'allergies',
    'clinical_findings', 'plan', 'dental_history', 'oral_habits',
    'family_history', 'materials',
)
#: Non-record, clinically relevant statement kinds preserved in the bundle.
SPECIAL_FIELDS = ('appointment', 'missing_information', 'age')
ALLOWED_FIELDS = frozenset(CLINICAL_FIELDS + SPECIAL_FIELDS)

#: Identity fields are forbidden inside bundles by contract.
FORBIDDEN_FIELDS = frozenset({'first_name', 'last_name', 'patient_id', 'owner_user_id'})

MAX_QUOTE = 2000
MAX_NOTE = 1000

SPEAKER_ATTRIBUTION_DISCLAIMER = (
    'Konuşmacı atfı model çıkımıdır (MODEL_INFERRED); bu akışta bağımsız '
    'diarization doğrulaması yoktur. Bundaki konuşmacı kimliği kesin iddia '
    'değildir; hekim onayı öncesinde klinik kayda yazılamaz.'
)


class SpeakerKind(str, Enum):
    PATIENT = 'PATIENT'
    CLINICIAN = 'CLINICIAN'
    FAMILY = 'FAMILY'
    OTHER_PERSON = 'OTHER_PERSON'
    UNKNOWN = 'UNKNOWN'


class SpeakerAttribution(str, Enum):
    MODEL_INFERRED = 'MODEL_INFERRED'
    DIARIZATION_VERIFIED = 'DIARIZATION_VERIFIED'


class DataState(str, Enum):
    CURRENT = 'CURRENT'
    HISTORICAL = 'HISTORICAL'
    PLANNED = 'PLANNED'
    NEGATED = 'NEGATED'
    UNKNOWN = 'UNKNOWN'


class VerificationStatus(str, Enum):
    UNVERIFIED = 'UNVERIFIED'
    QUOTE_ANCHORED = 'QUOTE_ANCHORED'
    SOURCE_GROUNDED = 'SOURCE_GROUNDED'


class UncertaintyLevel(str, Enum):
    NONE = 'NONE'
    LOW = 'LOW'
    MEDIUM = 'MEDIUM'
    HIGH = 'HIGH'


class EntryKind(str, Enum):
    FACT = 'FACT'
    CONTRADICTION = 'CONTRADICTION'
    CLARIFICATION_QUESTION = 'CLARIFICATION_QUESTION'
    MISSING_INFORMATION = 'MISSING_INFORMATION'
    RISK_FLAG = 'RISK_FLAG'


class EvidenceSourceKind(str, Enum):
    VOICE_EXAM_EXTRACTION = 'voice_exam.extraction'
    VOICE_FINAL_REVIEW = 'voice_exam.final_review'
    VISION_ANALYSIS = 'vision.analysis'
    ACADEMIC_V2_SPECIALIST = 'academic_v2.specialist'
    CLAUDE_FINAL_REVIEW = 'claude.final_review'

    @property
    def is_voice_stage(self) -> bool:
        return self in (EvidenceSourceKind.VOICE_EXAM_EXTRACTION,
                        EvidenceSourceKind.VOICE_FINAL_REVIEW,
                        EvidenceSourceKind.CLAUDE_FINAL_REVIEW)


class ClinicalEvidenceEntry(BaseModel):
    """One atomic clinical statement with preserved provenance."""
    model_config = ConfigDict(extra='forbid')

    entry_id: str = Field(min_length=1, max_length=64)
    source: EvidenceSourceKind
    field: str
    entry_kind: EntryKind = EntryKind.FACT

    #: Verbatim conversation quote. Mandatory for voice stages; vision/model
    #: results have no conversation and must use `provenance_note` instead.
    quote: str | None = Field(default=None, max_length=MAX_QUOTE)
    source_reference: str | None = Field(default=None, max_length=200)

    speaker: SpeakerKind = SpeakerKind.UNKNOWN
    speaker_attribution: SpeakerAttribution = SpeakerAttribution.MODEL_INFERRED
    #: Session-relative marker if known; never a fabricated wall-clock time.
    timestamp: str | None = Field(default=None, max_length=64)

    fdi_tooth: str | None = Field(default=None, pattern=rf'^{FDI_PATTERN}$')
    data_state: DataState = DataState.UNKNOWN
    verification_status: VerificationStatus = VerificationStatus.UNVERIFIED
    uncertainty_level: UncertaintyLevel = UncertaintyLevel.MEDIUM
    uncertainty_note: str = Field(default='', max_length=MAX_NOTE)
    provenance_note: str = Field(default='', max_length=MAX_NOTE)

    @field_validator('field')
    @classmethod
    def _field_allowed(cls, value: str) -> str:
        if value in FORBIDDEN_FIELDS:
            raise ValueError('Hasta kimlik alanı bundle içine giremez.')
        if value not in ALLOWED_FIELDS:
            raise ValueError(f'Tanımsız klinik alan: {value}')
        return value

    @model_validator(mode='after')
    def _entry_invariants(self) -> 'ClinicalEvidenceEntry':
        source = self.source
        if source is not None and source.is_voice_stage:
            if not self.quote or not self.quote.strip():
                raise ValueError('Sesli aşama girdisi birebir alıntı olmadan geçersiz.')
        if self.quote is not None:
            self.quote = self.quote.strip()
        if self.verification_status == VerificationStatus.SOURCE_GROUNDED and not (self.source_reference or '').strip():
            raise ValueError('SOURCE_GROUNDED girdi kaynak referansı olmadan geçersiz.')
        if self.verification_status == VerificationStatus.SOURCE_GROUNDED and not (self.quote or '').strip():
            raise ValueError('Kaynak dayanaklı girdi aynı zamanda alıntı dayanağı ister.')
        if self.speaker_attribution == SpeakerAttribution.DIARIZATION_VERIFIED:
            # No diarization exists in the current pipeline; the contract keeps
            # the value reserved but this implementation must not claim it.
            raise ValueError('Bu akışta diarization doğrulaması yok; MODEL_INFERRED kullan.')
        if self.entry_kind == EntryKind.FACT and self.data_state == DataState.PLANNED and self.speaker == SpeakerKind.PATIENT and self.field == 'plan':
            raise ValueError('Hastanın sözü hekim planı değildir; konuşmacı/satır atfını kontrol et.')
        return self


class ClinicalEvidenceBundle(BaseModel):
    """Versioned, identity-free clinical evidence container."""
    model_config = ConfigDict(extra='forbid')

    contract_version: str = Field(default=CONTRACT_VERSION)
    bundle_id: str = Field(min_length=1, max_length=64)
    case_ref: str = Field(min_length=1, max_length=64,
        description='Opaque case reference; never a patient identity.')
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    deidentification: Literal['direct_identifiers_redacted', 'synthetic_only'] = 'synthetic_only'
    generator: str = Field(min_length=1, max_length=64)
    entries: list[ClinicalEvidenceEntry] = Field(default_factory=list, max_length=512)

    @field_validator('contract_version')
    @classmethod
    def _version_matches(cls, value: str) -> str:
        if value != CONTRACT_VERSION:
            raise ValueError(f'Sözleşme sürümü uyumsuz: {value} != {CONTRACT_VERSION}')
        return value

    @model_validator(mode='after')
    def _bundle_invariants(self) -> 'ClinicalEvidenceBundle':
        seen = set()
        for entry in self.entries:
            if entry.entry_id in seen:
                raise ValueError('entry_id bundle içinde benzersiz olmalı.')
            seen.add(entry.entry_id)
        return self

    def speaker_disclaimer(self) -> str:
        return SPEAKER_ATTRIBUTION_DISCLAIMER


def is_fdi(value: str) -> bool:
    return bool(re.fullmatch(FDI_PATTERN, value or ''))


def make_entry_id(source: str, index: int) -> str:
    return f'{source}:{index}'
