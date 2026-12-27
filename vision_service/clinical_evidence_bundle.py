from __future__ import annotations

"""Vision-side ClinicalEvidenceBundle adapter (PROPOSAL v1).

Converts the existing structured vision output (vision_service pipeline results and the
app-side structured_vision_payload payload) into the shared ClinicalEvidenceBundle fields
required by the Unified Clinical Engine integration record:

- modality
- canonical finding code
- prediction score
- bounding box / segmentation
- model + checkpoint version
- image source
- confidence & uncertainty
- verification status
- unsupported / unresolved classes

CONTRACT SAFETY: this module is ADD-ONLY. It does not modify the Modal inference
service, the web/mobile inference contracts, or any existing engine output. It only
wraps existing payloads. Vision findings are presented as IMAGE EVIDENCE with
uncertainty - never as a definitive clinical diagnosis. Downstream academic agents and
the clinical motor must treat `is_definitive_diagnosis=false` as binding.

PROVENANCE RULE (CodeRabbit #286 finding "Require matching provenance before assigning
pinned-baseline status"): `PINNED_DIRECT_BASELINE` may only be assigned when the
producing result itself carries matching identity evidence - the modality is PANORAMIC
(the only modality the pinned panorama motors run on) AND the item's motor resolves to
a pinned first-party checkpoint in MODEL_ASSETS. A motor name alone (e.g. an intraoral
result mentioning a motor) is NOT execution provenance: verification of a downloaded
release file does not verify the worker that answered. When identity evidence is
missing, the status stays UNVALIDATED and the reason is surfaced in uncertainty_reasons.

IMAGE IDENTITY RULE (CodeRabbit #286 finding "Require image identity for raw
single-image results"): a raw single-image dict (no 'images' key) is accepted only when
it carries a non-empty source_image_id; otherwise the conversion raises ValueError.
The image and its findings must never receive a missing provenance value.

The authoritative ClinicalEvidenceBundle schema is owned by the integration
coordinator team (ai-motor/00). When their contract lands, this module adapts to it;
the field names below follow the coordination record's current field list.
"""

import os
from typing import Any

from vision_service.model_manifest import MODEL_ASSETS
from vision_service.motors.catalog import FINDING_CATALOG
from vision_service.validation_matrix import VALIDATION_TARGETS

BUNDLE_SCHEMA_VERSION = "vision.clinical_evidence_bundle.v1"
_ENGINE_NAME = "dental_ai_panorama_48_v1"
_FDI_ENGINE_NAME = "dental_ai_vision_motor_1"

# Runtime motor aliases that resolve to pinned first-party checkpoints.
_MOTOR_ALIASES = {
    "oralguard4": "impacted_tooth",
}


def _checkpoint_info(motor_key: str | None) -> dict[str, Any]:
    """Best-effort motor -> pinned checkpoint identity mapping."""
    if not motor_key:
        return {"model_id": None, "checkpoint_sha256": None, "release_tag": None, "commercial_use_allowed": None}
    spec = MODEL_ASSETS.get(_MOTOR_ALIASES.get(motor_key, motor_key))
    if spec:
        return {
            "model_id": _MOTOR_ALIASES.get(motor_key, motor_key),
            "checkpoint_sha256": spec["sha256"],
            "release_tag": spec["release_tag"],
            "commercial_use_allowed": True,  # first-party trained/released checkpoints
        }
    return {
        "model_id": motor_key,
        "checkpoint_sha256": None,
        "release_tag": None,
        "commercial_use_allowed": None,
    }


def _code_state(finding_code: str | None, *, modality: str | None, motor_key: str | None) -> dict[str, Any]:
    """Verification/unsupported classification for one canonical finding code.

    CodeRabbit #286: PINNED_DIRECT_BASELINE requires matching provenance — the
    modality must be PANORAMIC (the only lane the pinned panorama motors run on)
    AND the item's motor must resolve to a pinned first-party checkpoint in
    MODEL_ASSETS. Without that identity evidence the status stays unvalidated.
    """
    if not finding_code:
        return {"verification_status": "UNRESOLVED_NO_CODE"}
    if finding_code not in FINDING_CATALOG:
        return {"verification_status": "UNSUPPORTED_CODE"}
    target = VALIDATION_TARGETS.get(finding_code)
    if not target:
        return {"verification_status": "UNSUPPORTED_CODE"}
    if target.lane == "pinned_direct":
        checkpoint = _checkpoint_info(motor_key)
        if modality == "PANORAMIC" and checkpoint["checkpoint_sha256"] is not None:
            return {"verification_status": "PINNED_DIRECT_BASELINE"}
        return {
            "verification_status": "UNVALIDATED_IMPLEMENTED_STRATEGY",
            "pinned_status_withheld_reason": (
                "pinned_direct lane reached, but the producing result lacks matching "
                f"provenance (modality={modality!r}, motor={motor_key!r} resolves to "
                "no pinned checkpoint); a motor name is not execution provenance"
            ),
        }
    return {"verification_status": "UNVALIDATED_IMPLEMENTED_STRATEGY"}


def _uncertainty_for(confidence: float | None, verification_status: str) -> dict[str, Any]:
    """Deterministic, honest uncertainty description; no fabricated probabilities.

    CodeRabbit #286 "Keep the uncertainty field name consistent": the list field is
    always named `uncertainty_reasons`, including the missing-score case, so consumers
    can read one field unconditionally.
    """
    if confidence is None:
        return {"uncertainty": "unknown",
                "uncertainty_reasons": ["no score emitted by motor"],
                "score_is_calibrated_probability": False}
    reasons: list[str] = []
    if verification_status != "PINNED_DIRECT_BASELINE":
        reasons.append("finding strategy not runtime-validated on a locked test pool")
    if confidence < 0.50:
        reasons.append("score below production display threshold 0.50")
    reasons.append("detector score; not a clinically calibrated probability")
    return {
        "uncertainty": "high" if confidence < 0.50 else "moderate",
        "uncertainty_reasons": reasons,
        "score_is_calibrated_probability": False,
    }


def _bundle_item(item: dict[str, Any], image_source: dict[str, Any]) -> dict[str, Any] | None:
    if not isinstance(item, dict):
        return None
    raw_code = item.get("finding_code") or item.get("code")
    motor_key = item.get("source_motor") or item.get("motor")
    code_state = _code_state(raw_code, modality=image_source.get("modality"), motor_key=motor_key)
    confidence = item.get("confidence", item.get("score"))
    try:
        confidence = round(float(confidence), 4) if confidence is not None else None
    except (TypeError, ValueError):
        confidence = None
    checkpoint = _checkpoint_info(motor_key)
    uncertainty = _uncertainty_for(confidence, code_state["verification_status"])
    label, category = FINDING_CATALOG.get(raw_code, (item.get("label"), None))
    return {
        "schema": BUNDLE_SCHEMA_VERSION,
        "modality": image_source.get("modality"),
        "canonical_finding_code": raw_code,
        "finding_label": label,
        "category": category,
        "prediction_score": confidence,
        "bounding_box": item.get("bbox"),
        "segmentation_polygon": item.get("polygon") or item.get("segmentation") or item.get("contour"),
        "tooth_fdi": item.get("tooth_fdi") or item.get("fdi"),
        "surface": item.get("surface"),
        "measurement": item.get("measurement"),
        "model": {
            "engine": image_source.get("engine"),
            "motor": motor_key,
            "model_id": checkpoint["model_id"],
            "checkpoint_sha256": checkpoint["checkpoint_sha256"],
            "release_tag": checkpoint["release_tag"],
            "commercial_use_allowed": checkpoint["commercial_use_allowed"],
        },
        "image_source": image_source.get("image_source"),
        "confidence": confidence,
        "uncertainty": uncertainty,
        "verification_status": code_state["verification_status"],
        # Pinned status withheld for a pinned-lane code is always explained here.
        **({"pinned_status_withheld_reason": code_state["pinned_status_withheld_reason"]}
           if "pinned_status_withheld_reason" in code_state else {}),
        # Master-schema review_state hint (Team 00 bridge maps this key explicitly).
        # All four vision-side states are machine-origin screening evidence that a
        # clinician has not reviewed, so the honest master review_state is always
        # UNREVIEWED; the vision-side lane name travels in verification_status.
        "review_state": "unreviewed",
        "evidence_type": item.get("evidence_type") or "direct",
        "candidate_only": bool(item.get("candidate_only", False)),
        "fusion_supported": bool(item.get("fusion_supported", False)),
        "support_motor": item.get("support_motor"),
        "is_definitive_diagnosis": False,
        "clinical_usage_note": (
            "Screening-level image evidence only. Not a clinical diagnosis. "
            "Must be evaluated by the academic agents / clinical motor together with "
            "clinical context, uncertainty and verification status."
        ),
    }


def clinical_evidence_bundle(structured_payload: dict[str, Any]) -> dict[str, Any]:
    """Convert one structured_vision_payload result into a ClinicalEvidenceBundle.

    Accepts the payload produced by app.vision_llm_context.structured_vision_payload
    (dict with 'images': [...]) or a single image result dict. Unknown/unresolvable
    codes are surfaced explicitly instead of being dropped silently.
    """
    images = structured_payload.get("images") if isinstance(structured_payload, dict) else None
    if images is None and isinstance(structured_payload, dict) and structured_payload.get("modality"):
        # Raw single-image result (CodeRabbit #286 "Require image identity for raw
        # single-image results"): reject results without a source identity so the
        # image and its findings never receive a missing provenance value.
        if not structured_payload.get("source_image_id"):
            raise ValueError(
                "raw single-image result carries no source_image_id; image identity "
                "is mandatory for a ClinicalEvidenceBundle"
            )
        images = [structured_payload]
    images = images or []

    bundle: dict[str, Any] = {
        "schema": BUNDLE_SCHEMA_VERSION,
        "produced_by": "vision_service.clinical_evidence_bundle",
        "is_definitive_diagnosis": False,
        "bundle_policy": (
            "Vision output is probabilistic image evidence with explicit uncertainty and "
            "verification status; it is never a definitive clinical diagnosis."
        ),
        "images": [],
        "unsupported_classes": [],
        "unresolved_classes": [],
    }

    seen_unsupported: set[str] = set()
    seen_unresolved: set[str] = set()

    for image in images:
        if not isinstance(image, dict):
            continue
        image_source = {
            "modality": image.get("modality"),
            "engine": image.get("engine"),
            "image_source": image.get("source_image_id"),
        }
        items: list[dict] = []
        for key in ("findings", "auxiliary_radiographic_findings", "image_level_findings"):
            items.extend(x for x in (image.get(key) or []) if isinstance(x, dict))
        evidence = []
        for item in items:
            raw_code = item.get("finding_code") or item.get("code")
            motor_key = item.get("source_motor") or item.get("motor")
            state = _code_state(raw_code, modality=image_source.get("modality"), motor_key=motor_key)
            if state["verification_status"] == "UNSUPPORTED_CODE" and raw_code and raw_code not in seen_unsupported:
                seen_unsupported.add(raw_code)
                bundle["unsupported_classes"].append({
                    "code": raw_code,
                    "reason": "code not in the 48-finding canonical catalog",
                    "modality": image_source.get("modality"),
                })
            if state["verification_status"] == "UNRESOLVED_NO_CODE":
                label = str(item.get("label") or item.get("finding") or "")
                if label and label not in seen_unresolved:
                    seen_unresolved.add(label)
                    bundle["unresolved_classes"].append({
                        "label": label,
                        "reason": "emitted finding has no canonical code",
                        "modality": image_source.get("modality"),
                    })
            bundled = _bundle_item(item, image_source)
            if bundled:
                evidence.append(bundled)

        teeth = image.get("teeth") or []
        # FDI tooth evidence: the pinned motor1_fdi checkpoint runs on the panoramic
        # lane (vision_service.pipeline.analyze_panorama). A non-panoramic image that
        # still carries a teeth list is NOT execution provenance for the pinned FDI
        # identity (CodeRabbit #286 architecture finding 4): keep the FDI fields but
        # mark the checkpoint identity unknown instead of substituting the pinned SHA.
        fdi_pinned = image_source.get("modality") == "PANORAMIC"
        bundle["images"].append({
            "modality": image_source["modality"],
            "image_source": image_source["image_source"],
            "engine": image_source["engine"],
            "tooth_count": image.get("tooth_count"),
            "unique_fdi_count": image.get("unique_fdi_count"),
            "tooth_evidence": [
                {
                    "tooth_fdi": t.get("fdi") or t.get("tooth_fdi"),
                    "bounding_box": t.get("bbox"),
                    "segmentation_polygon": t.get("polygon") or t.get("segmentation"),
                    "model": ({"engine": _FDI_ENGINE_NAME,
                               "model_id": "motor1_fdi",
                               "checkpoint_sha256": MODEL_ASSETS["motor1_fdi"]["sha256"],
                               "release_tag": MODEL_ASSETS["motor1_fdi"]["release_tag"],
                               "commercial_use_allowed": True}
                              if fdi_pinned else
                              {"engine": image_source.get("engine"),
                               "model_id": "motor1_fdi",
                               "checkpoint_sha256": None,
                               "release_tag": None,
                               "commercial_use_allowed": None,
                               "identity_note": "FDI fields preserved but pinned motor1_fdi identity not asserted: producing modality is not the panoramic lane"}),
                    "verification_status": "PINNED_DIRECT_BASELINE" if fdi_pinned else "UNVALIDATED_IMPLEMENTED_STRATEGY",
                }
                for t in teeth if isinstance(t, dict)
            ],
            "clinical_evidence": evidence,
            # Bridge-compatibility alias: the coordinator bridge
            # (app/unified_engine_bridges.vision_evidence_from_team10_bundle, Team 00)
            # iterates image["findings"]. Same list object, two keys; keep both in sync.
            "findings": evidence,
            "warnings": image.get("warnings") if isinstance(image.get("warnings"), list) else [],
            "status": image.get("status"),
        })

    if structured_payload.get("status"):
        bundle["vision_payload_status"] = structured_payload.get("status")
    if structured_payload.get("partial_failures"):
        bundle["partial_failures"] = structured_payload.get("partial_failures")
    return bundle


def commercial_license_gate() -> dict[str, Any]:
    """Report which optional motors block commercial production use."""
    from vision_service.model_sources import production_license_blockers

    return {
        "schema": BUNDLE_SCHEMA_VERSION,
        "optional_production_license_blockers": production_license_blockers(),
        "policy": (
            "Motors with non-commercial or unverified licensing may run as research "
            "controls/helpers but must not become commercial production dependencies."
        ),
    }
