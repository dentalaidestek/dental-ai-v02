"""[AI-MOTOR 00] ClinicalEvidenceBundle — dört ekibin ortak klinik veri sözleşmesi.

Sürümlenebilir, tek sözleşme. İkinci bir RAG/provider/worker katmanı kurulmaz;
bu modül mevcut sistemlerin (voice_exam, vision_service, clinical_rag_router,
academic v2 retrieval) çıktılarını tek bir kanıt zarfında birleştirir.

Güvenlik kuralları (bağlayıcı):
- Hasta kimliği (ad, soyad, telefon, TC, e-posta, adres) bundle'a ASLA girmez;
  serbest metinlerdeki doğrudan tanımlayıcılar model doğrulamasında reddedilir.
- Model tarafından üretilen olgular ile hasta/hekim tarafından doğrulanan olgular
  kesinlikle ayrıdır (FactVerification).
- Motor kesin tanı/tedavi kararı sahiplenmez: EngineResult.physician_review_required
  her zaman True'dur; hastaya yönelik her çıktı hekim onayına sunulan adaydır.
- Bu modül DB'ye, hasta dosyasına, diş şemasına veya tedavi planına YAZMAZ.
"""
from __future__ import annotations

import re
from datetime import date, datetime
from enum import Enum
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

# Tek uzmanlık listesi: dental_rag.specialty_router. İkinci liste kurulmaz.
try:  # pragma: no cover - import hatası test ortamında da sert hata olmalı
    from dental_rag.specialty_router import SPECIALTIES

    SPECIALTY_KEYS = frozenset(SPECIALTIES.keys())
except Exception:  # pragma: no cover
    SPECIALTIES = {}
    SPECIALTY_KEYS = frozenset()

# [AI-MOTOR 00 kararı — uzmanlık anahtarı birleştirme, 2026-12-27]
# Ekip 20 (ai-motor/20) registry'si 20 anahtar taşır; kanonik kaynak (dental_rag)
# 13 anahtardır. 00 koordinatörü olarak kanonik kümeyi GENİŞLETTİM: dental_rag
# 13'ü birincil kanonik kaynak olarak kalır, Ekip 20'nin bilgi tabanı/paketleri
# bu 9 ek anahtarla KURULMUŞ durumda (bu anahtarlar olmadan paketler boş kalır),
# bu yüzden sözleşme bunları tanımak ZORUNDADIR. 'public_health' != 'dental_public_health'
# alias'ı birebir eşlenir. İkinci uzmanlık kaynağı/kuralları YOKTUR: tek küme, tek validator.
# Ekip 20'nin adaptöründeki alan-uyumlu yedek-fallback bundan sonra gereksizleşir
# (ama zararsız kalır: kanonik küme artık tüm registry anahtarlarını kapsar).
_SPECIALIST_REGISTRY_EXTENSION = frozenset({
    "dental_materials",       # Ekip 20 paketi yalnız LiteratDENT referans birimi taşır
    "emergency_first_aid",    # Ekip 20 paketi
    "forensic_dentistry",     # Ekip 20 paketi
    "general_dentistry",      # Ekip 20 yönlendirici ajan (bilinçli paketsiz)
    "implantology",          # Ekip 20 paketi yalnız referans birimi taşır
    "laser_dentistry",        # Ekip 20 paketi
    "occlusion",             # Ekip 20 paketi
    "pharmacology",           # Ekip 20 paketi
    "surgical_disease",       # Ekip 20 paketi (routing zayıf: 0.05 — dürüst sınırlar)
})
_SPECIALTY_ALIASES = {"public_health": "dental_public_health"}
# Alias'ın kendisi de kümede KALIR: Ekip 20 registry'si 'public_health' anahtarıyla
# kurulmuştur; adaptör bu anahtarı 'dental_public_health'e map'ler, ham hâlinin de
# doğrudan kabul edilmesi istenir. Tek küme, tek validator; ikinci liste yok.
SPECIALTY_KEYS = frozenset(
    set(SPECIALTY_KEYS)
    | set(_SPECIALIST_REGISTRY_EXTENSION)
    | set(_SPECIALTY_ALIASES)          # ham alias anahtarları ('public_health')
    | set(_SPECIALTY_ALIASES.values())  # eşlendikleri kanonik anahtar ('dental_public_health')
) if SPECIALTY_KEYS else frozenset(
    set(_SPECIALIST_REGISTRY_EXTENSION) | set(_SPECIALTY_ALIASES)
)


SCHEMA_VERSION = "1.1.0"


_FDI_TOOTH_RE = re.compile(r"^(?:[1-4][1-8]|[5-8][1-5])$")


def is_fdi(value: Any) -> bool:
    """Return whether value is a valid two-digit FDI tooth code."""
    return isinstance(value, str) and bool(_FDI_TOOTH_RE.fullmatch(value.strip()))

# ---------------------------------------------------------------------------
# PII guard: bundle içinden doğrudan tanımlayıcı taşıyan metinleri reddet.
# Eşleşme desenleri app.clinical_privacy ve clinical_rag_router._PROVIDER_PII_LABEL_RE
# ile aynı ailededir; ikinci bir "redaksiyon kütüphanesi" değil, sözleşme sınırıdır.
# ---------------------------------------------------------------------------
_PII_EMAIL_RE = re.compile(r"[A-Z0-9._%+-]+@[A-Z0-9.-]+[.][A-Z]{2,}", re.I)
_PII_TC_RE = re.compile(r"(?<![0-9])[0-9]{11}(?![0-9])")
_PII_PHONE_RE = re.compile(
    r"(?<![0-9])(?:[+]?90[ -]?)?(?:0?5[0-9]{2})[ -]?[0-9]{3}[ -]?[0-9]{2}[ -]?[0-9]{2}(?![0-9])"
)
_PII_LABEL_RE = re.compile(
    r"(?im)(?:ad[ \t]*soyad|hasta[ \t]*ad(?:ı|i)|soyad(?:ı)?|telefon|cep[ \t]*telefonu|e[- ]?posta|email|"
    r"tc(?:[ \t]*kimlik)?(?:[ \t]*no)?|kimlik(?:[ \t]*no)?|t[ \t]*c[ \t]*kimlik(?:[ \t]*no)?|"
    r"ikametgah|adres(?:i)?|do[ğg]um[ \t]*tarihi)[ \t]*[:=][ \t]*\S"
)


def find_direct_identifiers(text: str) -> list[str]:
    """Serbest metindeki doğrudan tanımlayıcı kategorilerini (değeri değil) döner."""
    hits: list[str] = []
    if not isinstance(text, str) or not text:
        return hits
    if _PII_EMAIL_RE.search(text):
        hits.append("email")
    if _PII_TC_RE.search(text):
        hits.append("tc_number")
    if _PII_PHONE_RE.search(text):
        hits.append("phone")
    if _PII_LABEL_RE.search(text):
        hits.append("identity_label")
    return hits


class BundlePIIError(ValueError):
    """Bundle içinde doğrudan tanımlayıcı bulundu; PII değeri hataya yazılmaz."""


class FactVerification(str, Enum):
    MODEL_GENERATED = "model_generated"
    PATIENT_STATED = "patient_stated"
    CLINICIAN_VERIFIED = "clinician_verified"


# Model üretimi ile doğrulanmış olgu kümeleri asla kesişmez.
VERIFIED_VERIFICATIONS = frozenset(
    {FactVerification.PATIENT_STATED, FactVerification.CLINICIAN_VERIFIED}
)


class FactSource(str, Enum):
    TRANSCRIPT = "transcript"
    STRUCTURED_ANAMNESIS = "structured_anamnesis"
    VISION = "vision"
    RAG = "rag"
    CLINICAL_RECORD = "clinical_record"


class Speaker(str, Enum):
    PATIENT = "patient"
    CLINICIAN = "clinician"
    FAMILY = "family"
    OTHER_PERSON = "other_person"
    UNKNOWN = "unknown"
    SYSTEM = "system"


class ClinicalDataState(str, Enum):
    CURRENT = "CURRENT"
    HISTORICAL = "HISTORICAL"
    PLANNED = "PLANNED"
    NEGATED = "NEGATED"
    UNKNOWN = "UNKNOWN"


class ClinicalEntryKind(str, Enum):
    FACT = "FACT"
    CONTRADICTION = "CONTRADICTION"
    CLARIFICATION_QUESTION = "CLARIFICATION_QUESTION"
    MISSING_INFORMATION = "MISSING_INFORMATION"
    RISK_FLAG = "RISK_FLAG"


class SpeakerAttribution(str, Enum):
    MODEL_INFERRED = "MODEL_INFERRED"
    DIARIZATION_VERIFIED = "DIARIZATION_VERIFIED"


class ClinicalVerificationStatus(str, Enum):
    UNVERIFIED = "UNVERIFIED"
    QUOTE_ANCHORED = "QUOTE_ANCHORED"
    SOURCE_GROUNDED = "SOURCE_GROUNDED"


class ClinicalUncertaintyLevel(str, Enum):
    UNKNOWN = "UNKNOWN"
    NONE = "NONE"
    LOW = "LOW"
    MEDIUM = "MEDIUM"
    HIGH = "HIGH"


class EvidenceLevel(str, Enum):
    SYSTEMATIC_REVIEW = "systematic_review"
    META_ANALYSIS = "meta_analysis"
    RCT = "rct"
    COHORT = "cohort"
    CASE_SERIES = "case_series"
    NARRATIVE_REVIEW = "narrative_review"
    EXPERT_OPINION = "expert_opinion"
    IN_VITRO = "in_vitro"
    GUIDELINE = "guideline"
    UNKNOWN = "unknown"


class VisionReviewState(str, Enum):
    UNREVIEWED = "unreviewed"
    CLINICIAN_CONFIRMED = "clinician_confirmed"
    CLINICIAN_REJECTED = "clinician_rejected"


class AssessmentStatus(str, Enum):
    SUPPORT = "support"
    UNCERTAIN = "uncertain"
    ABSTAIN = "abstain"


_ANON_CASE_REF_RE = re.compile(r"^[a-z0-9][a-z0-9._-]{0,63}$")


def _assert_no_pii(value: Any, path: str) -> None:
    if isinstance(value, str):
        hits = find_direct_identifiers(value)
        if hits:
            raise BundlePIIError(
                f"ClinicalEvidenceBundle PII ihlali: {path} alanında doğrudan tanımlayıcı ({', '.join(sorted(set(hits)))}). "
                "Ad, telefon, TC, e-posta ve adres bundle'a giremez."
            )
    elif isinstance(value, dict):
        for key, item in value.items():
            _assert_no_pii(item, f"{path}.{key}")
    elif isinstance(value, (list, tuple)):
        for index, item in enumerate(value):
            _assert_no_pii(item, f"{path}[{index}]")


class EncounterContext(BaseModel):
    """Anonim vaka bağlamı. Kimlik taşıyan serbest metin reddedilir."""

    case_ref: str = Field(description="Anonim vaka referansı; opak token (örn. 'case-x7f3a2').")
    schema_version: str = Field(default=SCHEMA_VERSION)
    data_version: int = Field(default=1, ge=1, description="Kaynak revizyonu; idempotent yeniden işlem için.")
    encounter_at: datetime | None = None
    specialty_context: list[str] = Field(default_factory=list)

    @field_validator("schema_version")
    @classmethod
    def _supported_schema_version(cls, value: str) -> str:
        if value not in {"1.0.0", "1.1.0"}:
            raise ValueError("ClinicalEvidenceBundle yalnız 1.0.0 ve 1.1.0 sürümlerini kabul eder.")
        return value

    @field_validator("case_ref")
    @classmethod
    def _case_ref_opaque(cls, value: str) -> str:
        value = (value or "").strip()
        if not value or not _ANON_CASE_REF_RE.match(value):
            raise ValueError(
                "case_ref yalnız opak anonim referans olabilir (küçük harf, rakam, . _ -; "
                "boşluk ve kimlik bilgisi içeremez)."
            )
        return value


class ClinicalFact(BaseModel):
    """Tek klinik olgu; birebir alıntı ile ankrelenmiş, olumsuzluğu korunmuş."""

    model_config = ConfigDict(extra="forbid")

    id: str = Field(min_length=1, max_length=64)
    field: str = Field(min_length=1, max_length=64, description="Alan adı (örn. 'medications', 'allergies', 'pain').")
    value: str = Field(max_length=2000)
    negated: bool = False
    speaker: Speaker = Speaker.PATIENT
    source: FactSource = FactSource.TRANSCRIPT
    quote: str | None = Field(default=None, max_length=2000, description="Kaynak metinden birebir kısa alıntı.")
    confidence: float | None = Field(default=None, ge=0.0, le=1.0)
    verification: FactVerification = FactVerification.MODEL_GENERATED
    captured_at: datetime | None = None
    # Schema 1.1.0 additive voice semantics. Defaults preserve 1.0.0 payloads.
    data_state: ClinicalDataState = ClinicalDataState.CURRENT
    entry_kind: ClinicalEntryKind = ClinicalEntryKind.FACT
    speaker_attribution: SpeakerAttribution = SpeakerAttribution.MODEL_INFERRED
    fdi_tooth: str | None = Field(default=None, pattern=r"^(?:[1-4][1-8]|[5-8][1-5])$")
    timestamp: str | None = Field(default=None, max_length=64)
    source_reference: str | None = Field(default=None, max_length=200)
    verification_status: ClinicalVerificationStatus = ClinicalVerificationStatus.UNVERIFIED
    uncertainty_level: ClinicalUncertaintyLevel = ClinicalUncertaintyLevel.UNKNOWN
    uncertainty_note: str | None = Field(default=None, max_length=1000)
    provenance_note: str | None = Field(default=None, max_length=1000)

    @model_validator(mode="after")
    def _schema_11_invariants(self) -> "ClinicalFact":
        # Keep the legacy negated boolean and the richer temporal enum coherent.
        if self.negated and self.data_state == ClinicalDataState.CURRENT:
            self.data_state = ClinicalDataState.NEGATED
        elif self.data_state == ClinicalDataState.NEGATED:
            self.negated = True
        if self.speaker_attribution == SpeakerAttribution.DIARIZATION_VERIFIED:
            raise ValueError("Bu akışta diarization doğrulaması yok; MODEL_INFERRED kullan.")
        if self.speaker in {Speaker.FAMILY, Speaker.OTHER_PERSON, Speaker.UNKNOWN} and self.verification in VERIFIED_VERIFICATIONS:
            raise ValueError("Aile/diğer/bilinmeyen konuşmacı patient_stated veya clinician_verified sayılamaz.")
        if self.verification_status == ClinicalVerificationStatus.SOURCE_GROUNDED:
            if self.verification != FactVerification.MODEL_GENERATED:
                raise ValueError("Kaynak-temelli çıkarım hasta/hekim doğrulaması sayılamaz.")
            if not (self.source_reference or "").strip():
                raise ValueError("SOURCE_GROUNDED olgu source_reference taşımak zorundadır.")
        # Legacy 1.0 payloads may omit verification_status. Derive only when
        # a verbatim quote exists; approved anamnesis may legitimately have no quote.
        if self.verification_status == ClinicalVerificationStatus.UNVERIFIED and self.quote and self.verification in VERIFIED_VERIFICATIONS:
            self.verification_status = ClinicalVerificationStatus.QUOTE_ANCHORED
        return self

    @model_validator(mode="after")
    def _quote_anchors_verification(self) -> "ClinicalFact":
        if self.verification in VERIFIED_VERIFICATIONS and self.source == FactSource.TRANSCRIPT:
            if not (self.quote or "").strip():
                raise ValueError(
                    "Doğrulanmış (patient_stated/clinician_verified) transcript olgusu bos alıntı olamaz; "
                    "alıntı olmadan doğrulama iddiası kurulmaz."
                )
        return self


class MedicationStatement(BaseModel):
    model_config = ConfigDict(extra="forbid")

    drug: str = Field(min_length=1, max_length=200)
    dose: str | None = Field(default=None, max_length=120)
    route: str | None = Field(default=None, max_length=80)
    frequency: str | None = Field(default=None, max_length=120)
    negated: bool = False
    fact_id: str | None = Field(default=None, max_length=64)

    @property
    def display(self) -> str:
        return " ".join(part for part in (self.drug, self.dose or "", self.route or "", self.frequency or "") if part)


class AllergyStatement(BaseModel):
    model_config = ConfigDict(extra="forbid")

    allergen: str = Field(min_length=1, max_length=200)
    reaction: str | None = Field(default=None, max_length=300)
    negated: bool = False
    fact_id: str | None = Field(default=None, max_length=64)


class PatientContext(BaseModel):
    """Anamnez, hastalık, alerji, ilaç, geçmiş/planlı işlemler. Kimlik alanı YOKTUR."""

    model_config = ConfigDict(extra="forbid")

    anamnesis: list[ClinicalFact] = Field(default_factory=list)
    conditions: list[ClinicalFact] = Field(default_factory=list)
    allergies: list[AllergyStatement] = Field(default_factory=list)
    medications: list[MedicationStatement] = Field(default_factory=list)
    past_procedures: list[ClinicalFact] = Field(default_factory=list)
    planned_procedures: list[ClinicalFact] = Field(default_factory=list)
    age: int | None = Field(default=None, ge=0, le=120)


class VisionEvidence(BaseModel):
    """Görsel motor çıktısı; canonical bulgu kodu ve model sürümü ile."""

    model_config = ConfigDict(extra="forbid")

    image_type: str = Field(min_length=1, max_length=40)
    finding_code: str = Field(min_length=1, max_length=80)
    label: str | None = Field(default=None, max_length=200)
    tooth_fdi: int | None = Field(default=None, ge=11, le=85)
    surface: str | None = Field(default=None, max_length=40)
    score: float | None = Field(default=None, ge=0.0, le=1.0)
    model_version: str = Field(min_length=1, max_length=80)
    source_motor: str | None = Field(default=None, max_length=120)
    bbox: list[float] | None = None
    polygon: list[Any] | None = None
    candidate_only: bool = False
    review_state: VisionReviewState = VisionReviewState.UNREVIEWED
    captured_at: datetime | None = None

    @property
    def is_clinician_confirmed(self) -> bool:
        return self.review_state == VisionReviewState.CLINICIAN_CONFIRMED

    @model_validator(mode="after")
    def _bbox_shape(self) -> "VisionEvidence":
        if self.bbox is not None and len(self.bbox) not in (0, 4):
            raise ValueError("bbox ya 4 elemanlı [x1,y1,x2,y2] ya da boş olmalı.")
        return self


class EvidenceUnit(BaseModel):
    """Specialist değerlendirmesinin kaynaklı bilgi birimi (literature'e ankre)."""

    model_config = ConfigDict(extra="forbid")

    source_id: str = Field(min_length=1, max_length=80)
    source_quote: str = Field(min_length=1, max_length=1800, description="Kaynak pasajından birebir alıntı.")
    note: str | None = Field(default=None, max_length=800)


class SpecialistAssessment(BaseModel):
    model_config = ConfigDict(extra="forbid")

    specialty: str
    status: AssessmentStatus = AssessmentStatus.UNCERTAIN
    summary: str = Field(default="", max_length=4000)
    evidence: list[EvidenceUnit] = Field(default_factory=list)
    supported_fact_ids: list[str] = Field(default_factory=list)
    uncertain_fact_ids: list[str] = Field(default_factory=list)
    uncertainties: list[str] = Field(default_factory=list)
    contradictions: list[str] = Field(default_factory=list)
    questions: list[str] = Field(default_factory=list, max_length=8)

    @field_validator("specialty")
    @classmethod
    def _known_specialty(cls, value: str) -> str:
        value = (value or "").strip().lower()
        if value not in SPECIALTY_KEYS:
            raise ValueError(f"Bilinmeyen uzmanlık anahtarı: {value!r}; izin verilen: {sorted(SPECIALTY_KEYS)}")
        return value

    @model_validator(mode="after")
    def _abstain_clean(self) -> "SpecialistAssessment":
        if self.status == AssessmentStatus.ABSTAIN and self.evidence:
            raise ValueError("abstain durumunda kaynak birimi taşınmaz; motor dayanaksız iddiada bulunmaz.")
        return self


class LiteratureEvidence(BaseModel):
    model_config = ConfigDict(extra="forbid")

    source_id: str = Field(min_length=1, max_length=80)
    title: str | None = Field(default=None, max_length=400)
    doc_type: str | None = Field(default=None, max_length=80)
    published_on: date | None = None
    retrieved_on: date | None = None
    passages: list[str] = Field(default_factory=list, max_length=8)
    evidence_level: EvidenceLevel = EvidenceLevel.UNKNOWN
    clinical_use: bool = True
    patient_applicable: bool | None = Field(default=None, description="Bu vaka için uygulanabilirlik; kaynakla gerekçelendirilir.")

    @property
    def usable_for_clinical_use(self) -> bool:
        return self.clinical_use is True


class CandidateAssessment(BaseModel):
    """Olası değerlendirme; desteklenen ve desteklenmeyen yönleriyle."""

    model_config = ConfigDict(extra="forbid")

    description: str = Field(min_length=1, max_length=1200)
    status: AssessmentStatus = AssessmentStatus.UNCERTAIN
    supported_by: list[str] = Field(default_factory=list, description="Destekleyen ClinicalFact/VisionEvidence id'leri.")
    unsupported_by: list[str] = Field(default_factory=list)
    cautions: list[str] = Field(default_factory=list, max_length=6)
    open_questions: list[str] = Field(default_factory=list, max_length=8)


class ProviderCall(BaseModel):
    """Kaynak/maliyet izi; mevcut provider_budget + xray_trace sözleşmesiyle uyumlu."""

    model_config = ConfigDict(extra="forbid")

    provider: str
    model: str
    purpose: str = Field(max_length=120)
    prompt_tokens: int | None = None
    output_tokens: int | None = None
    latency_ms: float | None = None
    fallback: bool = False
    error: str | None = Field(default=None, max_length=200)
    estimated_cost_usd: float | None = Field(default=None, ge=0.0)


class ResourceTrace(BaseModel):
    model_config = ConfigDict(extra="forbid")

    calls: list[ProviderCall] = Field(default_factory=list)
    retrieval_ms: float | None = None
    vision_ms: float | None = None
    orchestration_ms: float | None = None
    total_latency_ms: float | None = None

    @property
    def provider_call_count(self) -> int:
        return len(self.calls)

    @property
    def prompt_tokens(self) -> int:
        return sum(call.prompt_tokens or 0 for call in self.calls)

    @property
    def output_tokens(self) -> int:
        return sum(call.output_tokens or 0 for call in self.calls)

    @property
    def estimated_cost_usd(self) -> float:
        return round(sum(call.estimated_cost_usd or 0.0 for call in self.calls), 6)

    @property
    def fallback_count(self) -> int:
        return sum(1 for call in self.calls if call.fallback)


class EngineResult(BaseModel):
    """Orkestratör çıktısı: hekim onayına sunulan, denetlenebilir değerlendirme."""

    model_config = ConfigDict(extra="forbid")

    status: Literal["support", "uncertain", "abstain", "error"] = "uncertain"
    candidates: list[CandidateAssessment] = Field(default_factory=list, max_length=6)
    missing_information: list[str] = Field(default_factory=list, max_length=12)
    clarifying_questions: list[str] = Field(default_factory=list, max_length=8)
    warnings: list[str] = Field(default_factory=list, max_length=8)
    source_ids: list[str] = Field(default_factory=list)
    abstain_reason: str | None = Field(default=None, max_length=500)
    physician_review_required: bool = True

    @model_validator(mode="after")
    def _physician_boundary(self) -> "EngineResult":
        if self.physician_review_required is not True:
            raise ValueError(
                "physician_review_required=False kurulamaz; motor kesin tanı/tedavi kararı sahiplenmez."
            )
        if self.status == "abstain" and not (self.abstain_reason or "").strip():
            raise ValueError("abstain durumunda sebep zorunludur.")
        if self.status == "abstain" and self.candidates:
            raise ValueError("abstain durumunda aday değerlendirme listelenmez.")
        return self


class ClinicalEvidenceBundle(BaseModel):
    """Dört ekibin ortak kanıt zarfı. Production yazması yoktur; shadow/analiz amaçlıdır."""

    model_config = ConfigDict(extra="forbid")

    encounter: EncounterContext
    facts: list[ClinicalFact] = Field(default_factory=list)
    patient: PatientContext = Field(default_factory=PatientContext)
    vision: list[VisionEvidence] = Field(default_factory=list)
    literature: list[LiteratureEvidence] = Field(default_factory=list)
    specialists: list[SpecialistAssessment] = Field(default_factory=list)
    engine_result: EngineResult | None = None
    resource_trace: ResourceTrace = ResourceTrace()

    # -- çapraz referans doğrulaması -------------------------------------
    @model_validator(mode="after")
    def _cross_references(self) -> "ClinicalEvidenceBundle":
        seen_fact_ids: set[str] = set()
        for fact in self.facts:
            if fact.id in seen_fact_ids:
                raise ValueError(f"Tekrarlanan fact id: {fact.id}")
            seen_fact_ids.add(fact.id)
        literature_ids = {item.source_id for item in self.literature}
        for assessment in self.specialists:
            for unit in assessment.evidence:
                if unit.source_id not in literature_ids:
                    raise ValueError(
                        f"{assessment.specialty} değerlendirmesi bilinmeyen kaynağa ({unit.source_id}) gönderme yapıyor."
                    )
        if self.engine_result is not None:
            for candidate in self.engine_result.candidates:
                for ref in list(candidate.supported_by) + list(candidate.unsupported_by):
                    if ref not in seen_fact_ids and ref not in {f"vision:{index}" for index in range(len(self.vision))}:
                        raise ValueError(f"Aday değerlendirme bilinmeyen olguya ({ref}) atıf yapıyor.")
        return self

    # -- PII guard --------------------------------------------------------
    @model_validator(mode="after")
    def _no_direct_identifiers(self) -> "ClinicalEvidenceBundle":
        _assert_no_pii(self.model_dump(mode="json", exclude_none=True), "bundle")
        return self

    # -- olgu ayrımı yardımcıları ------------------------------------------
    def model_generated_facts(self) -> list[ClinicalFact]:
        return [fact for fact in self.facts if fact.verification == FactVerification.MODEL_GENERATED]

    def verified_facts(self) -> list[ClinicalFact]:
        return [fact for fact in self.facts if fact.verification in VERIFIED_VERIFICATIONS]

    def patient_stated_facts(self) -> list[ClinicalFact]:
        return [fact for fact in self.facts if fact.verification == FactVerification.PATIENT_STATED]

    def clinician_verified_facts(self) -> list[ClinicalFact]:
        return [fact for fact in self.facts if fact.verification == FactVerification.CLINICIAN_VERIFIED]

    def facts_by_verification(self) -> dict[str, list[ClinicalFact]]:
        return {
            "model_generated": self.model_generated_facts(),
            "patient_stated": self.patient_stated_facts(),
            "clinician_verified": self.clinician_verified_facts(),
        }


def bundle_json_schema() -> dict:
    """Sözleşmenin JSON Schema'sı (sürümlenebilir; ekip handoff'larında kullanılır)."""
    schema = ClinicalEvidenceBundle.model_json_schema()
    schema["$schema"] = "https://json-schema.org/draft/2020-12/schema"
    schema["title"] = "ClinicalEvidenceBundle"
    schema["schema_version"] = SCHEMA_VERSION
    return schema


def bundle_pii_violations(data: Any) -> list[str]:
    """Pydantic doğrulamasından ÖNCE ham verideki PII ihlallerini listeler (alan:yasadı)."""
    hits: list[str] = []

    def walk(node: Any, path: str) -> None:
        if isinstance(node, str):
            for category in find_direct_identifiers(node):
                hits.append(f"{path}:{category}")
        elif isinstance(node, dict):
            for key, item in node.items():
                walk(item, f"{path}.{key}")
        elif isinstance(node, (list, tuple)):
            for index, item in enumerate(node):
                walk(item, f"{path}[{index}]")

    walk(data, "bundle")
    return hits


def parse_bundle(data: dict | str) -> ClinicalEvidenceBundle:
    """Sözlük/JSON'u doğrulayıp bundle döner; PII ve sözleşme ihlallerinde ValueError.

    PII kontrolü pydantic'ten önce ayrı çalışır: ihlalde BundlePIIError doğrudan
    fırlatılır (değilse pydantic ValidationError'a sarılır). Model seviyesindeki
    _no_direct_identifiers doğrulaması ikinci, derin güvence olarak kalır.
    """
    if isinstance(data, str):
        import json

        data = json.loads(data)
    violations = bundle_pii_violations(data)
    if violations:
        raise BundlePIIError(
            "ClinicalEvidenceBundle PII ihlali: "
            + ", ".join(violations[:5])
            + ". Ad, telefon, TC, e-posta ve adres bundle'a giremez."
        )
    return ClinicalEvidenceBundle.model_validate(data)
