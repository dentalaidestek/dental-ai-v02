"""Kaggle/Vision team result intake adapter (team 10 -> unified motor).

Accepts vision model results with their model versions and findings, and
normalizes them into ClinicalEvidenceBundle entries. Vision results carry no
conversation quotes; they are always UNVERIFIED model output with an explicit
uncertainty level derived from the reported confidence.

The adapter never infers diagnoses, never writes tooth charts and never merges
model findings with clinical findings: each entry keeps source
``vision.analysis`` so downstream evaluation can weigh it separately.
"""
from __future__ import annotations

from ai_motor.contracts import (
    DataState,
    EntryKind,
    EvidenceSourceKind,
    SpeakerAttribution,
    SpeakerKind,
    UncertaintyLevel,
    VerificationStatus,
    ClinicalEvidenceBundle,
    ClinicalEvidenceEntry,
    is_fdi,
)

TOOTH_STATES = {'CARIES', 'FILLING', 'CROWN', 'ROOT_CANAL', 'EXTRACTED', 'IMPLANT', 'OTHER'}
MAX_FINDINGS = 64


def uncertainty_from_confidence(confidence: float | None) -> UncertaintyLevel:
    if confidence is None:
        return UncertaintyLevel.HIGH
    if not 0.0 <= confidence <= 1.0:
        raise ValueError('Güven skoru 0–1 arasında olmalı.')
    if confidence >= 0.9:
        return UncertaintyLevel.LOW
    if confidence >= 0.7:
        return UncertaintyLevel.MEDIUM
    return UncertaintyLevel.HIGH


def validate_vision_result(payload: dict) -> dict:
    """Validate a vision result envelope without any clinical inference."""
    if not isinstance(payload, dict):
        raise ValueError('Vision sonucu dict değil.')
    if set(payload) - {'model_version', 'produced_at', 'findings', 'notes'}:
        raise ValueError('Vision sonucu bilinmeyen alan içeriyor.')
    model_version = str(payload.get('model_version', '')).strip()
    if not model_version or len(model_version) > 100:
        raise ValueError('Vision model sürümü geçersiz.')
    findings = payload.get('findings', [])
    if not isinstance(findings, list) or len(findings) > MAX_FINDINGS:
        raise ValueError('Vision bulgu listesi geçersiz.')
    for finding in findings:
        if not isinstance(finding, dict):
            raise ValueError('Vision bulgusu dict değil.')
        if set(finding) - {'fdi_tooth', 'condition', 'confidence', 'state'}:
            raise ValueError('Vision bulgusu bilinmeyen alan içeriyor.')
        if not is_fdi(str(finding.get('fdi_tooth', ''))):
            raise ValueError('FDI diş numarası geçersiz.')
        condition = str(finding.get('condition', '')).strip()
        if not condition or len(condition) > 200:
            raise ValueError('Vision bulgu metni geçersiz.')
        state = finding.get('state', 'OTHER')
        if state not in TOOTH_STATES:
            raise ValueError('Vision diş durumu geçersiz.')
        confidence = finding.get('confidence')
        if confidence is not None and not isinstance(confidence, (int, float)):
            raise ValueError('Güven skoru sayı değil.')
    return payload


def build_from_vision_result(payload: dict, *, case_ref: str, bundle_id: str) -> ClinicalEvidenceBundle:
    """Vision result -> bundle entries (no conversation quotes, UNVERIFIED)."""
    payload = validate_vision_result(payload)
    entries = []
    model_version = payload['model_version']
    for index, finding in enumerate(payload.get('findings', [])):
        entries.append(ClinicalEvidenceEntry(
            entry_id=f'{EvidenceSourceKind.VISION_ANALYSIS.value}:{index}',
            source=EvidenceSourceKind.VISION_ANALYSIS,
            field='clinical_findings', entry_kind=EntryKind.FACT,
            quote=None,
            speaker=SpeakerKind.UNKNOWN,
            speaker_attribution=SpeakerAttribution.MODEL_INFERRED,
            fdi_tooth=str(finding['fdi_tooth']),
            data_state=DataState.CURRENT,
            verification_status=VerificationStatus.UNVERIFIED,
            uncertainty_level=uncertainty_from_confidence(finding.get('confidence')),
            provenance_note=(f"Görsel analiz bulgusu '{finding['condition']}' "
                             f"(model {model_version}, durum {finding.get('state', 'OTHER')})")))
    return ClinicalEvidenceBundle(
        bundle_id=bundle_id, case_ref=case_ref,
        deidentification='synthetic_only',
        generator='ai_motor.vision_adapter',
        entries=entries)
