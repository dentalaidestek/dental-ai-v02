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
    FactSource,
    FactVerification,
    PatientContext,
    Speaker,
    VisionEvidence,
    VisionReviewState,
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
    """Ekip 30'un sesli aşama bundle draft'ını master ClinicalFact listesine çevirir.

    Kayıpsız eşleme kuralları (bağlayıcı):
    - Yalnız FACT girişleri ve PATIENT/CLINICIAN konuşmacılar taşınır; FAMILY/OTHER/
      UNKNOWN konuşmacı, PLANNED/HISTORICAL/UNKNOWN data_state ve fdi_tooth taşıyan
      girişler `unmapped` raporuna gider (master şeması bunları 1.0.0'da taşımaz).
    - verification: QUOTE_ANCHORED+PATIENT -> patient_stated; CLINICIAN -> clinician_verified;
      UNVERIFIED -> model_generated; SOURCE_GROUNDED -> model_generated (kaynak=RAG).
    - DataState.NEGATED -> negated=True.
    """
    entries = getattr(bundle, "entries", None)
    if entries is None and isinstance(bundle, dict):
        entries = bundle.get("entries")
    facts: list[ClinicalFact] = []
    patient = PatientContext()
    unmapped: list[str] = []

    for entry in entries or []:
        entry_id = _entry_field(entry, "entry_id")
        field = _entry_field(entry, "field")
        if not entry_id or not field:
            unmapped.append("entry_id/field eksik; giriş taşınmadı")
            continue
        entry_kind = _entry_value(entry, "entry_kind", "FACT")
        if entry_kind != "FACT":
            unmapped.append(f"{entry_id}: entry_kind={entry_kind} master FACT dışı; taşınmadı")
            continue
        speaker = _entry_value(entry, "speaker", "UNKNOWN")
        if speaker not in {"PATIENT", "CLINICIAN"}:
            unmapped.append(f"{entry_id}: konuşmacı {speaker} master 1.0.0'te kayıpsız taşınmaz; taşınmadı")
            continue
        data_state = _entry_value(entry, "data_state", "UNKNOWN")
        if data_state not in {"CURRENT", "NEGATED"}:
            unmapped.append(f"{entry_id}: data_state={data_state} master 1.0.0'te karşılıksız; taşınmadı")
            continue
        if _entry_field(entry, "fdi_tooth"):
            unmapped.append(f"{entry_id}: fdi_tooth master ClinicalFact'ta alan yok; taşınmadı")
            continue

        source_kind = _entry_value(entry, "source", "")
        fact_source = _TEAM30_SOURCE.get(source_kind, FactSource.TRANSCRIPT)
        verification_status = _entry_value(entry, "verification_status", "UNVERIFIED")
        if verification_status == "SOURCE_GROUNDED":
            verification = FactVerification.MODEL_GENERATED
            fact_source = FactSource.RAG
        elif verification_status == "QUOTE_ANCHORED" and speaker == "CLINICIAN":
            verification = FactVerification.CLINICIAN_VERIFIED
        elif verification_status == "QUOTE_ANCHORED":
            verification = FactVerification.PATIENT_STATED
        else:
            verification = FactVerification.MODEL_GENERATED

        quote = _entry_field(entry, "quote")
        if verification in {FactVerification.PATIENT_STATED, FactVerification.CLINICIAN_VERIFIED} and not (quote or "").strip():
            verification = FactVerification.MODEL_GENERATED  # doğrulama iddiası alıntısız kurulmaz

        # Ekip 30 girişinde klinik İÇERİK alıntının kendisidir; meta açıklama yalnız
        # alıntı yoksa (vision/model aşaması) value için son çare olarak kullanılır.
        value = str(quote or "") or str(_entry_field(entry, "provenance_note", "") or "")
        facts.append(ClinicalFact(
            id=str(entry_id)[:64],
            field=str(field)[:64],
            value=value[:2000],
            negated=data_state == "NEGATED",
            speaker=Speaker.PATIENT if speaker == "PATIENT" else Speaker.CLINICIAN,
            source=fact_source,
            quote=(str(quote)[:600] if quote else None),
            verification=verification,
        ))

    return facts, patient, unmapped


__all__ = [
    "facts_from_team30_bundle",
    "vision_evidence_from_team10_bundle",
]
