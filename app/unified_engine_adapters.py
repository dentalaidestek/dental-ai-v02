"""[AI-MOTOR 00] Mevcut sistem çıktılarını ClinicalEvidenceBundle'a taşıyan adaptörler.

İkinci bir RAG/provider/OCR/worker katmanı KURULMAZ; bu modül yalnız çeviridir:
- voice_exam (30): fields + approved_anamnesis -> ClinicalFact (+doğrulama ayrımı)
- vision_service/Modal (10): persisted vision payload -> VisionEvidence
- clinical_rag_router: route_clinical_case -> uzman seçimi (tek liste)
- voice_exam_research (30/20): retrieve() references -> LiteratureEvidence
- voice_exam_final.finalize (Claude): questions/clinical_items -> EngineResult adayları
- mevcut klinik analiz (main._run_final_analysis): FINAL_RESPONSE_SCHEMA -> EngineResult

Hiçbir adaptör DB'ye, hasta dosyasına veya API'ye YAZMAZ. approved_anamnesis sözleşmesi
(quote == "") ve voice fact alanlarının birebir alıntı ankorlanması bozulmadan taşınır.
"""
from __future__ import annotations

import re
from datetime import date, datetime
from typing import Any

from app.unified_engine_bridges import facts_from_team30_bundle

from app.clinical_evidence_bundle import (
    AssessmentStatus,
    CandidateAssessment,
    ClinicalFact,
    EncounterContext,
    EngineResult,
    EvidenceLevel,
    EvidenceUnit,
    FactSource,
    FactVerification,
    LiteratureEvidence,
    MedicationStatement,
    PatientContext,
    Speaker,
    VisionEvidence,
    VisionReviewState,
)

try:  # pragma: no cover
    from dental_rag.specialty_router import SPECIALTIES
except Exception:  # pragma: no cover
    SPECIALTIES = {}

# voice_exam_core.clinical_context'taki kimlik alanları bundle'a ASLA taşınmaz.
_IDENTITY_FIELD_NAMES = frozenset({"first_name", "last_name"})

# Uzman seçimi üst sınırı: "her soru için 20 uzman çalıştırma" kuralı.
DEFAULT_MAX_SPECIALISTS = 5

_VISION_FINDING_POOLS = ("findings", "auxiliary_radiographic_findings", "image_level_findings")
_FDI_MIN, _FDI_MAX = 11, 85

_DOSE_RE = re.compile(
    r"(?P<drug>.+?)\s+(?P<dose>(?:\d+(?:[.,]\d+)?)\s*(?:mg|mcg|µg|g|ml|unit|iu|ü)(?:[ /].*)?|(?:\d+\s*x\s*\d+))\s*$",
    re.I,
)


def _safe_str(value: Any, limit: int) -> str:
    text = str(value or "").strip()
    return text[:limit]


def _parse_date(value: Any) -> date | None:
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    if isinstance(value, str) and value.strip():
        for fmt in ("%Y-%m-%d", "%d.%m.%Y", "%Y-%m-%dT%H:%M:%S"):
            try:
                return datetime.strptime(value.strip()[:19], fmt).date()
            except ValueError:
                continue
    return None


# ---------------------------------------------------------------------------
# 30 — Sesli muayene: voice_exam fields -> ClinicalFact listesi
# ---------------------------------------------------------------------------

def from_team30_bundle(bundle: Any) -> tuple[list[ClinicalFact], PatientContext, list[str]]:
    """Voice stage schema 1.1 girdisini master bundle alanlarına kayıpsız çevirir."""
    return facts_from_team30_bundle(bundle)


def from_voice_exam(
    context: dict | Any | None,
    *,
    approved_fields: dict[str, str] | None = None,
) -> tuple[list[ClinicalFact], PatientContext]:
    """Legacy voice context veya yeni team30 bundle'ını read-only çevirir.

    Yeni entries zarfında bilinmeyen enum/FDI varsa ValueError ile durur; sessiz
    alan kaybı olmaz. Legacy fields + approved_anamnesis davranışı korunur.

    Doğrulama ayrımı (bağlayıcı):
    - hekim düzeltmesi (edited=True)   -> CLINICIAN_VERIFIED
    - onaylı anamnez (approved_fields)  -> CLINICIAN_VERIFIED (kaynak: structured_anamnesis, quote=YOK)
    - alıntı ankorlu hasta beyanı       -> PATIENT_STATED (kaynak: transcript, quote zorunlu)
    - alıntısı olmayan çıkarım          -> MODEL_GENERATED
    """
    has_team30_entries = (
        (isinstance(context, dict) and "entries" in context)
        or getattr(context, "entries", None) is not None
    )
    if has_team30_entries:
        if approved_fields:
            raise ValueError("team30 entries ile approved_fields aynı çağrıda birleştirilemez.")
        facts, patient, unmapped = from_team30_bundle(context)
        if unmapped:
            raise ValueError("Voice schema 1.1 alanları master'a taşınamadı: " + "; ".join(unmapped[:5]))
        return facts, patient

    context = context if isinstance(context, dict) else {}
    fields = context.get("fields") or {}
    facts: list[ClinicalFact] = []
    patient = PatientContext()
    approved_fields = approved_fields or {}

    approved_seen: set[str] = set()
    for name, value in approved_fields.items():
        if name in _IDENTITY_FIELD_NAMES or not str(value or "").strip():
            continue
        approved_seen.add(name)
        # Onaylı anamnez sözleşmesi: quote yok (""), transcript taşımadan gelir.
        facts.append(ClinicalFact(
            id=f"fact-approved-{name}",
            field=name,
            value=_safe_str(value, 2000),
            speaker=Speaker.PATIENT,
            source=FactSource.STRUCTURED_ANAMNESIS,
            quote=None,
            verification=FactVerification.CLINICIAN_VERIFIED,
        ))

    for name, raw in fields.items():
        if name in _IDENTITY_FIELD_NAMES or not isinstance(raw, dict):
            continue
        value = _safe_str(raw.get("value"), 2000)
        if not value:
            continue
        if name == "age":
            try:
                patient.age = max(0, min(120, int(float(value))))
            except (TypeError, ValueError):
                pass
            continue
        if name in approved_seen:
            # Onaylı değer zaten yapılandırılmış anamnez olarak işlendi; transcript
            # kopyası ikinci kez taşınmaz (tek gerçek kaynak: onaylı anamnez).
            continue
        edited = bool(raw.get("edited"))
        quote = raw.get("quote") or (raw.get("evidence_quote") or None)
        if edited:
            verification = FactVerification.CLINICIAN_VERIFIED
        elif quote:
            verification = FactVerification.PATIENT_STATED
        else:
            verification = FactVerification.MODEL_GENERATED
        facts.append(ClinicalFact(
            id=f"fact-voice-{name}",
            field=name,
            value=value,
            speaker=Speaker.PATIENT,
            source=FactSource.TRANSCRIPT,
            quote=_safe_str(quote, 600) or None,
            verification=verification,
        ))
        if name == "medications" and not edited and verification != FactVerification.MODEL_GENERATED:
            for statement in medication_statements_from_value(value, fact_id=f"fact-voice-{name}"):
                patient.medications.append(statement)

    patient.anamnesis = [fact for fact in facts if fact.verification == FactVerification.CLINICIAN_VERIFIED
                         and fact.source == FactSource.STRUCTURED_ANAMNESIS]
    return facts, patient


def medication_statements_from_value(value: str, *, fact_id: str | None = None) -> list[MedicationStatement]:
    """'Warfarin 5 mg' gibi tek metin değerini ilacımsı ifadelere ayırır (tolerant, güvenli).

    Eşleşmeyen metin yalnız fact olarak kalır; uydurma ilaç/doz üretilmez.
    """
    statements: list[MedicationStatement] = []
    for chunk in re.split(r"\s*(?:,|;|\band\b|\bve\b)\s*", str(value or "")):
        chunk = chunk.strip()
        if not chunk:
            continue
        match = _DOSE_RE.match(chunk)
        if match:
            drug = _safe_str(match.group("drug"), 200)
            statements.append(MedicationStatement(drug=drug, dose=_safe_str(match.group("dose"), 120), fact_id=fact_id))
    return statements


# ---------------------------------------------------------------------------
# 10 — Görsel motor: persisted vision payload -> VisionEvidence listesi
# ---------------------------------------------------------------------------

def _default_vision_model_version() -> str:
    try:  # pragma: no cover - manifest mevcut koddan gelir
        from vision_service.model_manifest import MODEL_ASSETS

        return ",".join(sorted({
            spec.get("release_tag") or key for key, spec in MODEL_ASSETS.items()
        })) or "unknown"
    except Exception:
        return "unknown"


def from_vision_payload(payload: dict | None) -> list[VisionEvidence]:
    """structured_vision_payload / _persisted_vision_payload çıktısını kanıta çevirir.

    Bulgu kodu olmayan veya FDI aralığı dışındaki girişler taşınmaz ve sayaç olarak
    döner; piksel veya tahmin ÜRETİLMEZ, motor çıktısı birebir korunur.
    """
    payload = payload if isinstance(payload, dict) else {}
    images = payload.get("images")
    if not isinstance(images, list):
        images = [payload] if payload and payload.get("modality") else []
    evidence: list[VisionEvidence] = []
    fallback_version = _default_vision_model_version()

    for image in images:
        if not isinstance(image, dict) or image.get("ok", True) is False:
            continue
        image_type = _safe_str(image.get("modality") or payload.get("route") or "OTHER", 40) or "OTHER"
        captured_raw = image.get("captured_at")
        captured_at = None
        if isinstance(captured_raw, str) and captured_raw:
            try:
                captured_at = datetime.fromisoformat(captured_raw)
            except ValueError:
                captured_at = None
        for pool in _VISION_FINDING_POOLS:
            for finding in image.get(pool) or []:
                if not isinstance(finding, dict):
                    continue
                finding_code = _safe_str(finding.get("finding_code") or finding.get("code"), 80)
                if not finding_code:
                    continue
                tooth_fdi = finding.get("tooth_fdi", finding.get("fdi", finding.get("tooth")))
                if tooth_fdi is not None:
                    try:
                        tooth_fdi = int(tooth_fdi)
                        if not (_FDI_MIN <= tooth_fdi <= _FDI_MAX):
                            continue
                    except (TypeError, ValueError):
                        continue
                score = finding.get("confidence", finding.get("score"))
                if isinstance(score, (int, float)):
                    score = max(0.0, min(1.0, float(score)))
                else:
                    score = None
                polygon = finding.get("polygon") or finding.get("segmentation") or finding.get("contour")
                evidence.append(VisionEvidence(
                    image_type=image_type,
                    finding_code=finding_code,
                    label=_safe_str(finding.get("label") or finding.get("finding"), 200) or None,
                    tooth_fdi=tooth_fdi,
                    surface=_safe_str(finding.get("surface"), 40) or None,
                    score=score,
                    model_version=_safe_str(finding.get("source_motor") or image.get("engine") or fallback_version, 80),
                    source_motor=_safe_str(finding.get("source_motor"), 120) or None,
                    bbox=finding.get("bbox") if isinstance(finding.get("bbox"), list) else None,
                    polygon=polygon if isinstance(polygon, (list, dict)) else None,
                    candidate_only=bool(finding.get("candidate_only", False)),
                    review_state=_vision_review_state(finding.get("review_state")),
                    captured_at=captured_at,
                ))
    return evidence


def _vision_review_state(value: Any) -> VisionReviewState:
    text = _safe_str(value, 40).lower()
    if text in {"clinician_confirmed", "confirmed"}:
        return VisionReviewState.CLINICIAN_CONFIRMED
    if text in {"clinician_rejected", "rejected"}:
        return VisionReviewState.CLINICIAN_REJECTED
    return VisionReviewState.UNREVIEWED


# ---------------------------------------------------------------------------
# 00 — Uzmanlık yönlendirme: route_clinical_case -> sınırlı uzman seçimi
# ---------------------------------------------------------------------------

def specialties_from_route(route: dict | None, *, max_specialists: int = DEFAULT_MAX_SPECIALISTS) -> list[str]:
    """route_clinical_case'in ranked_specialties listesini tek uzman listesine indirger.

    Tek liste kuralı: route'ta olmayan uzmanlık eklenmez; üst sınır aşılırsa fazlası atılır.
    """
    route = route if isinstance(route, dict) else {}
    ranked = route.get("ranked_specialties") or []
    selected: list[str] = []
    for item in ranked:
        if not isinstance(item, dict):
            continue
        specialty = _safe_str(item.get("specialty"), 64).lower()
        if specialty in SPECIALTIES and specialty not in selected:
            selected.append(specialty)
        if len(selected) >= max_specialists:
            break
    if not selected:
        selected = ["oral_diagnosis_radiology"]  # route_clinical_case güvenli varsayılanıyla aynı.
    return selected


# ---------------------------------------------------------------------------
# 20/30 — Kaynaklar: voice_exam_research.retrieve -> LiteratureEvidence
# ---------------------------------------------------------------------------

_EVIDENCE_LEVEL_BY_DOC_TYPE = {
    "systematic_review": EvidenceLevel.SYSTEMATIC_REVIEW,
    "meta_analysis": EvidenceLevel.META_ANALYSIS,
    "meta-analysis": EvidenceLevel.META_ANALYSIS,
    "rct": EvidenceLevel.RCT,
    "randomized": EvidenceLevel.RCT,
    "cohort": EvidenceLevel.COHORT,
    "guideline": EvidenceLevel.GUIDELINE,
    "narrative_review": EvidenceLevel.NARRATIVE_REVIEW,
    "review": EvidenceLevel.NARRATIVE_REVIEW,
    "expert": EvidenceLevel.EXPERT_OPINION,
    "in_vitro": EvidenceLevel.IN_VITRO,
    "case_series": EvidenceLevel.CASE_SERIES,
}


def literature_from_references(references: list[dict] | None) -> list[LiteratureEvidence]:
    """retrieve() references zarfını LiteratureEvidence listesine çevirir.

    clinical_use=False kaynaklar taşınır ama usable_for_clinical_use=False kalır;
    specialist değerlendirme bunları klinik dayanak yapamaz (bağlayıcı).
    """
    items: list[LiteratureEvidence] = []
    for reference in references or []:
        if not isinstance(reference, dict):
            continue
        source_id = _safe_str(reference.get("id"), 80)
        if not source_id:
            continue
        passages = [p for p in (reference.get("excerpts") or []) if isinstance(p, str) and p.strip()][:8]
        doc_type = _safe_str(reference.get("doc_type") or reference.get("source_type") or reference.get("type"), 80) or None
        items.append(LiteratureEvidence(
            source_id=source_id,
            title=_safe_str(reference.get("title"), 400) or None,
            doc_type=doc_type,
            published_on=_parse_date(reference.get("published_on") or reference.get("published")),
            retrieved_on=_parse_date(reference.get("retrieved_at")),
            passages=passages,
            evidence_level=_EVIDENCE_LEVEL_BY_DOC_TYPE.get((doc_type or "").lower(), EvidenceLevel.UNKNOWN),
            clinical_use=reference.get("clinical_use") is not False,
        ))
    return items


# ---------------------------------------------------------------------------
# 30 — Claude final review: voice_exam_final.finalize -> EngineResult katkısı
# ---------------------------------------------------------------------------

def from_claude_review(finalize_output: dict | None, *, fact_ids: set[str] | None = None) -> EngineResult:
    """finalize() çıktısını EngineResult adaylarına çevirir (yalnız okuma; yazma yok).

    clinical_items: kaynaklı kontrol noktaları -> aday değerlendirme.
    questions/contradictions: netleştirme soruları ve çelişkiler.
    """
    output = finalize_output if isinstance(finalize_output, dict) else {}
    fact_ids = set(fact_ids or set())
    candidates: list[CandidateAssessment] = []
    questions: list[str] = []
    warnings: list[str] = []
    source_ids: set[str] = set()

    for item in output.get("clinical_items") or []:
        if not isinstance(item, dict):
            continue
        consideration = _safe_str(item.get("consideration"), 1200)
        if not consideration:
            continue
        supported_by: list[str] = []
        patient_field = item.get("patient_field")
        fact_id = f"fact-voice-{patient_field}" if patient_field else None
        if fact_id and (not fact_ids or fact_id in fact_ids):
            supported_by.append(fact_id)
        source_id = _safe_str(item.get("source_id"), 80)
        if source_id:
            source_ids.add(source_id)
        cautions: list[str] = []
        missing = _safe_str(item.get("missing_information"), 300)
        if missing:
            cautions.append(f"Eksik bilgi: {missing}")
        candidates.append(CandidateAssessment(
            description=consideration,
            status=AssessmentStatus.UNCERTAIN,
            supported_by=supported_by,
            cautions=cautions[:6],
        ))

    for item in output.get("questions") or []:
        if isinstance(item, dict):
            text = _safe_str(item.get("text"), 300)
            if text:
                questions.append(text)
        elif isinstance(item, str) and item.strip():
            questions.append(item.strip()[:300])

    for item in output.get("contradictions") or []:
        if not isinstance(item, dict):
            continue
        field = _safe_str(item.get("field"), 64)
        quotes = [q for q in (item.get("quotes") or []) if isinstance(q, str)]
        if quotes:
            warnings.append(f"Çelişki ({field}): iki farklı beyan aynı konuda")
        elif field:
            warnings.append(f"Çelişki ({field})")

    status: str = "uncertain"
    if not candidates and not questions and output.get("not_modified"):
        status = "support"
    if not candidates and not questions and not warnings and not output.get("not_modified"):
        status = "abstain"
    abstain_reason = ("Kaynaklı kontrol noktası üretilemedi; bu durum güvenlik onayı değildir."
                      if status == "abstain" else None)
    return EngineResult(
        status=status,
        candidates=candidates,
        missing_information=[],
        clarifying_questions=questions[:8],
        warnings=warnings[:8],
        source_ids=sorted(source_ids),
        abstain_reason=abstain_reason,
    )


# ---------------------------------------------------------------------------
# 00 — Mevcut klinik analiz: FINAL_RESPONSE_SCHEMA -> EngineResult (karşılaştırma için)
# ---------------------------------------------------------------------------

def from_legacy_analysis(ai_result: dict | None) -> EngineResult:
    """main._run_final_analysis'in ai_result zarfını EngineResult'a çevirir.

    Dürüst ayrım: legacy sonuç KAYNAKSIZDIR (source_ids boş); karşılaştırma raporu
    bu farkı açıkça gösterir.
    """
    result = ai_result if isinstance(ai_result, dict) else {}
    status = _safe_str(result.get("status"), 20).upper()
    if status == "FINAL":
        mapped_status = "uncertain"  # legacy sonuç kesin tanı değildir; hekim onayı şart.
    elif status == "AI_ERROR":
        mapped_status = "error"
    else:
        mapped_status = "abstain"
    candidates: list[CandidateAssessment] = []
    cautions = [_safe_str(text, 300) for text in (result.get("treatment_cautions") or []) if _safe_str(text, 300)][:6]
    most_likely = _safe_str(result.get("most_likely"), 1200)
    if most_likely:
        candidates.append(CandidateAssessment(
            description=most_likely,
            status=AssessmentStatus.UNCERTAIN,
            cautions=cautions,
        ))
    for treatment in (result.get("treatment_options") or [])[:2]:
        text = _safe_str(treatment, 1200)
        if text and text != most_likely:
            candidates.append(CandidateAssessment(description=text, status=AssessmentStatus.UNCERTAIN))
    abstain_reason = None
    if mapped_status == "abstain":
        abstain_reason = _safe_str(result.get("error"), 500) or "Eski akış geçerli bir sonuç üretmedi."
    return EngineResult(
        status=mapped_status,
        candidates=candidates,
        clarifying_questions=[],
        warnings=cautions,
        source_ids=[],  # legacy akış kaynak bağlamaz; boş bırakılır.
        abstain_reason=abstain_reason,
    )


__all__ = [
    "DEFAULT_MAX_SPECIALISTS",
    "EncounterContext",
    "EvidenceUnit",
    "from_claude_review",
    "from_legacy_analysis",
    "from_team30_bundle",
    "from_voice_exam",
    "from_vision_payload",
    "literature_from_references",
    "medication_statements_from_value",
    "specialties_from_route",
]
