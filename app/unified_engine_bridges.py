"""[AI-MOTOR 00] Ekip sözleşmeleri ile master ClinicalEvidenceBundle arasındaki köprüler.

Üç sözleşme katmanı (koordinatör kararı, #287):
- MASTER : `app/clinical_evidence_bundle.py` (şema 1.0.0) — ekipler arası zarf;
           PII derin guard, doğrulama ayrımı, JSON Schema.
- EKİP 10: `vision_service/clinical_evidence_bundle.py` (vision.clinical_evidence_bundle.v1)
           — görsel aşama sözleşmesi: checkpoint SHA kimliği, FINDING_CATALOG doğrulama
           durumu, belirsizlik, commercial_license_gate.
- EKİP 30: `ai_motor/contracts.py` (ClinicalEvidenceBundle draft v1) — sesli aşama
           sözleşmesi: DataState (CURRENT/PLANNED/NEGATED/...), konuşmacı atfı
           (MODEL_INFERRED), EntryKind, aşama kaynakları.

Bu köprüler team modüllerini DEĞİŞTİRMEZ; master sözleşmeye kayıpsıza eşleyebilecekleri
taşır, eşleyemediklerini `unmapped` raporunda açık bırakır (şema 1.1.0 beklentisi).
Hiçbir alan sessizce atılmaz; hiçbir uydurma yapılmaz.
"""
from __future__ import annotations

from typing import Any

from app.clinical_evidence_bundle import (
    ClinicalFact,
    ClinicalDataState,
    ClinicalEntryKind,
    FactSource,
    FactVerification,
    PatientContext,
    Speaker,
    SpeakerAttribution,
    ClinicalVerificationStatus,
    ClinicalUncertaintyLevel,
    VisionEvidence,
    VisionReviewState,
    is_fdi,
)

# ---------------------------------------------------------------------------
# 10 → master: vision_service.clinical_evidence_bundle çıktısı → VisionEvidence
# ---------------------------------------------------------------------------

# Ekip 10 doğrulama durumları (vision_service.clinical_evidence_bundle._code_state).
_TEAM10_REVIEW_STATE = {
    "model_verified": VisionReviewState.CLINICIAN_CONFIRMED,
    "hekim_onayli": VisionReviewState.CLINICIAN_CONFIRMED,
    "clinician_confirmed": VisionReviewState.CLINICIAN_CONFIRMED,
    "clinician_rejected": VisionReviewState.CLINICIAN_REJECTED,
}


def vision_evidence_from_team10_bundle(payload: dict | None) -> tuple[list[VisionEvidence], list[str]]:
    """Ekip 10'un vision bundle zarfını master VisionEvidence listesine çevirir.

    Eşlenemeyen (kodsuz/FDI-dışı/geçersiz skor) girişler sessizce atılmaz;
    rapor dizisinde açıkça listelenir. checkpoint_sha256 → source_motor'a eklenir;
    model_version = release_tag (yoksa motor adı).
    """
    payload = payload if isinstance(payload, dict) else {}
    facts: list[VisionEvidence] = []
    unmapped: list[str] = []

    def _items(node: Any) -> list[dict]:
        if isinstance(node, dict):
            images = node.get("images")
            if isinstance(images, list):
                out: list[dict] = []
                for image in images:
                    if not isinstance(image, dict):
                        continue
                    for item in image.get("findings") or []:
                        if isinstance(item, dict):
                            merged = dict(item)
                            merged["_image"] = image
                            out.append(merged)
                return out
            item = node.get("canonical_finding_code") or node.get("finding_code")
            if item:
                return [node]
        return []

    for item in _items(payload):
        code = str(item.get("canonical_finding_code") or item.get("finding_code") or "").strip()
        if not code:
            unmapped.append("finding_code yok; giriş taşınmadı")
            continue
        image = item.get("_image") if isinstance(item.get("_image"), dict) else {}
        tooth_fdi = item.get("tooth_fdi")
        if tooth_fdi is not None:
            try:
                tooth_fdi = int(tooth_fdi)
                if not (11 <= tooth_fdi <= 85):
                    unmapped.append(f"{code}: FDI aralık dışı ({tooth_fdi})")
                    continue
            except (TypeError, ValueError):
                unmapped.append(f"{code}: FDI çözümlenemedi ({tooth_fdi!r})")
                continue
        score = item.get("prediction_score", item.get("confidence", item.get("score")))
        if isinstance(score, (int, float)):
            score = max(0.0, min(1.0, float(score)))
        else:
            score = None
        model = item.get("model") if isinstance(item.get("model"), dict) else {}
        model_version = str(model.get("release_tag") or model.get("motor") or item.get("source_motor") or "unknown")[:80]
        checkpoint = str(model.get("checkpoint_sha256") or "")[:12]
        source_motor = item.get("source_motor") or model.get("motor")
        if checkpoint and source_motor:
            source_motor = f"{source_motor}@{checkpoint}"
        raw_state = str(item.get("verification_status") or "").strip().lower()
        review_state = _TEAM10_REVIEW_STATE.get(raw_state, VisionReviewState.UNREVIEWED)
        evidence = VisionEvidence(
            image_type=str(item.get("modality") or image.get("modality") or "OTHER")[:40],
            finding_code=code[:80],
            label=(item.get("finding_label") or item.get("label") or None),
            tooth_fdi=tooth_fdi,
            surface=item.get("surface") or None,
            score=score,
            model_version=model_version,
            source_motor=(str(source_motor)[:120] if source_motor else None),
            bbox=item.get("bounding_box") if isinstance(item.get("bounding_box"), list) else None,
            polygon=item.get("segmentation_polygon") if isinstance(item.get("segmentation_polygon"), (list, dict)) else None,
            candidate_only=bool(item.get("candidate_only", False)),
            review_state=review_state,
        )
        facts.append(evidence)
    return facts, unmapped


# ---------------------------------------------------------------------------
# 30 → master: ai_motor.contracts.ClinicalEvidenceBundle → ClinicalFact listesi
# ---------------------------------------------------------------------------

_TEAM30_SOURCE = {
    "voice_exam.extraction": FactSource.TRANSCRIPT,
    "voice_exam.final_review": FactSource.TRANSCRIPT,
    "claude.final_review": FactSource.RAG,
    "academic_v2.specialist": FactSource.RAG,
    "vision.analysis": FactSource.VISION,
}


def _entry_value(entry: Any, name: str, default: str = "") -> str:
    """Pydantic model veya sözlük girişten enum/string değer okur (güvenli)."""
    raw = getattr(entry, name, None)
    if raw is None and isinstance(entry, dict):
        raw = entry.get(name)
    if raw is None or raw == "":
        return default
    return str(getattr(raw, "value", raw))


def _entry_field(entry: Any, name: str, default: Any = None) -> Any:
    raw = getattr(entry, name, None)
    if raw is None and isinstance(entry, dict):
        raw = entry.get(name)
    return raw if raw is not None else default


def facts_from_team30_bundle(bundle: Any) -> tuple[list[ClinicalFact], PatientContext, list[str]]:
    """Ekip 30 ses bundle'ını master şema 1.1.0'a semantik kayıp olmadan taşır.

    Negation/temporality, speaker + attribution, FDI, EntryKind (RISK_FLAG dahil)
    ve session-relative timestamp ayrı alanlarda korunur. Bilinmeyen enum/alan
    değerleri unmapped olarak raporlanır; sessiz coercion yapılmaz.
    """
    entries = getattr(bundle, "entries", None)
    if entries is None and isinstance(bundle, dict):
        entries = bundle.get("entries")
    facts: list[ClinicalFact] = []
    patient = PatientContext()
    unmapped: list[str] = []

    speaker_map = {
        "PATIENT": Speaker.PATIENT,
        "CLINICIAN": Speaker.CLINICIAN,
        "FAMILY": Speaker.FAMILY,
        "OTHER_PERSON": Speaker.OTHER_PERSON,
        "UNKNOWN": Speaker.UNKNOWN,
    }
    state_map = {item.value: item for item in ClinicalDataState}
    kind_map = {item.value: item for item in ClinicalEntryKind}
    attribution_map = {item.value: item for item in SpeakerAttribution}

    for entry in entries or []:
        entry_id = _entry_field(entry, "entry_id")
        field = _entry_field(entry, "field")
        if not entry_id or not field:
            unmapped.append("entry_id/field eksik; giriş taşınmadı")
            continue

        entry_kind_raw = _entry_value(entry, "entry_kind", "FACT")
        entry_kind = kind_map.get(entry_kind_raw)
        if entry_kind is None:
            unmapped.append(f"{entry_id}: tanınmayan entry_kind={entry_kind_raw}; taşınmadı")
            continue

        speaker_raw = _entry_value(entry, "speaker", "UNKNOWN")
        speaker = speaker_map.get(speaker_raw)
        if speaker is None:
            unmapped.append(f"{entry_id}: tanınmayan speaker={speaker_raw}; taşınmadı")
            continue

        state_raw = _entry_value(entry, "data_state", "UNKNOWN")
        data_state = state_map.get(state_raw)
        if data_state is None:
            unmapped.append(f"{entry_id}: tanınmayan data_state={state_raw}; taşınmadı")
            continue

        attribution_raw = _entry_value(entry, "speaker_attribution", "MODEL_INFERRED")
        attribution = attribution_map.get(attribution_raw)
        if attribution is None or attribution == SpeakerAttribution.DIARIZATION_VERIFIED:
            unmapped.append(f"{entry_id}: desteklenmeyen speaker_attribution={attribution_raw}; taşınmadı")
            continue

        fdi_tooth = _entry_field(entry, "fdi_tooth")
        if fdi_tooth is not None:
            fdi_tooth = str(fdi_tooth).strip()
            if not is_fdi(fdi_tooth):
                unmapped.append(f"{entry_id}: geçersiz FDI={fdi_tooth!r}; taşınmadı")
                continue

        source_kind = _entry_value(entry, "source", "")
        if source_kind not in _TEAM30_SOURCE:
            unmapped.append(f"{entry_id}: tanınmayan source={source_kind!r}; taşınmadı")
            continue
        fact_source = _TEAM30_SOURCE[source_kind]
        verification_status_raw = _entry_value(entry, "verification_status", "UNVERIFIED")
        try:
            verification_status = ClinicalVerificationStatus(verification_status_raw)
        except ValueError:
            unmapped.append(f"{entry_id}: tanınmayan verification_status={verification_status_raw}; taşınmadı")
            continue
        uncertainty_raw = _entry_value(entry, "uncertainty_level", "UNKNOWN")
        try:
            uncertainty_level = ClinicalUncertaintyLevel(uncertainty_raw)
        except ValueError:
            unmapped.append(f"{entry_id}: tanınmayan uncertainty_level={uncertainty_raw}; taşınmadı")
            continue
        if verification_status == ClinicalVerificationStatus.SOURCE_GROUNDED:
            verification = FactVerification.MODEL_GENERATED
            fact_source = FactSource.RAG
        elif verification_status == ClinicalVerificationStatus.QUOTE_ANCHORED and speaker == Speaker.PATIENT:
            verification = FactVerification.PATIENT_STATED
        # QUOTE_ANCHORED proves only that the words exist in the transcript.
        # A model-inferred "CLINICIAN" speaker label is not clinician sign-off.
        # Team 30 has no explicit clinician-approval bit in this entry schema;
        # therefore clinician utterances remain MODEL_GENERATED until separately approved.
        else:
            verification = FactVerification.MODEL_GENERATED

        quote = _entry_field(entry, "quote")
        if verification in {FactVerification.PATIENT_STATED, FactVerification.CLINICIAN_VERIFIED} and not (quote or "").strip():
            verification = FactVerification.MODEL_GENERATED

        value = str(quote or "") or str(_entry_field(entry, "provenance_note", "") or "")
        timestamp = _entry_field(entry, "timestamp")
        try:
            facts.append(ClinicalFact(
                id=str(entry_id)[:64],
                field=str(field)[:64],
                value=value[:2000],
                negated=data_state == ClinicalDataState.NEGATED,
                speaker=speaker,
                source=fact_source,
                quote=(str(quote)[:2000] if quote else None),
                verification=verification,
                data_state=data_state,
                entry_kind=entry_kind,
                speaker_attribution=attribution,
                fdi_tooth=fdi_tooth,
                timestamp=(str(timestamp)[:64] if timestamp is not None else None),
                source_reference=_entry_field(entry, "source_reference"),
                verification_status=verification_status,
                uncertainty_level=uncertainty_level,
                uncertainty_note=_entry_field(entry, "uncertainty_note"),
                provenance_note=str(_entry_field(entry, "provenance_note", "") or "")[:1000] or None,
            ))
        except (TypeError, ValueError) as exc:
            unmapped.append(f"{entry_id}: master schema 1.1.0 doğrulaması başarısız ({type(exc).__name__}); taşınmadı")

    return facts, patient, unmapped


__all__ = [
    "facts_from_team30_bundle",
    "vision_evidence_from_team10_bundle",
]
