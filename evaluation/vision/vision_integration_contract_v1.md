# Vision Engine Integration Contract — PROPOSAL v1

**Schema id:** `vision.clinical_evidence_bundle.v1`
**Status:** PROPOSAL from the Kaggle/Vision team (Team 10) to the Unified Clinical Engine coordination record.
**Hard dependency:** the integration coordinator (Team 00) publishes the authoritative
`ClinicalEvidenceBundle` schema. **As of 2026-12-27 that schema is NOT in the repository**
(`repo:dentalaidestek/dental-ai-v02` search for `ClinicalEvidenceBundle` returns 0 code
results) and no `ai-motor/00-*` branch or coordination issue exists yet. This document
proposes the vision-side fields **based on the coordination brief's required field list**;
when Team 00's schema lands, `vision_service/clinical_evidence_bundle.py` will be adapted to
it and this document updated with a diff.

---

## 1. Contract principles (non-negotiable)

1. **A vision finding is evidence, never a diagnosis.** Every emitted item carries
   `is_definitive_diagnosis=false` and a clinical usage note. Downstream academic agents and
   the clinical motor must treat this as binding.
2. **Detector scores are not calibrated probabilities.** `score_is_calibrated_probability=false`
   everywhere; uncertainty is described qualitatively plus explicit reasons.
3. **No silent dropping.** Codes outside the 48-finding canonical catalog surface in
   `unsupported_classes`; findings with no canonical code surface in `unresolved_classes`.
4. **Provenance is mandatory.** Every item carries the motor id, checkpoint SHA-256, release
   tag, commercial-use flag and image source identity.
5. **Existing inference contracts do not change.** This adapter is add-only; it wraps the
   existing `structured_vision_payload` output. Modal service, web and mobile contracts are
   untouched. Candidate-model integration must use a separate adapter (this one), never a
   contract change.

## 2. Top-level bundle

```jsonc
{
  "schema": "vision.clinical_evidence_bundle.v1",
  "produced_by": "vision_service.clinical_evidence_bundle",
  "is_definitive_diagnosis": false,                     // always false
  "bundle_policy": "…never a definitive clinical diagnosis…",
  "vision_payload_status": "ok|partial|vision_motor_unavailable",
  "partial_failures": [ … ],                             // per-image transport/motor failures
  "images": [ … image bundles … ],
  "unsupported_classes": [ {"code","reason","modality"} ],
  "unresolved_classes": [ {"label","reason","modality"} ]
}
```

## 3. Per-image bundle

```jsonc
{
  "modality": "PANORAMIC|BITEWING|PERIAPICAL|INTRAORAL_PHOTO",
  "image_source": "panoramic:1:pano.jpg",             // source_image_id from the vision payload
  "engine": "dental_ai_panorama_modal_v1",
  "tooth_count": 14,
  "unique_fdi_count": 13,
  "tooth_evidence": [ {                                // structural localization (3D viewer etc.)
      "tooth_fdi": "36",
      "bounding_box": [x1,y1,x2,y2],                   // pixel coordinates in source image space
      "segmentation_polygon": [[x,y],…],
      "model": { "engine":"dental_ai_vision_motor_1", "model_id":"motor1_fdi",
                 "checkpoint_sha256":"2d0c07b8…", "release_tag":"vision-model-v1",
                 "commercial_use_allowed": true },
      "verification_status": "PINNED_DIRECT_BASELINE"
  } ],
  "clinical_evidence": [ … finding items … ],
  "warnings": [],                                       // motor execution warnings
  "status": "ok"
}
```

## 4. Per-finding evidence item (the required field list)

| Coordination brief requirement | Bundle field | Notes |
|---|---|---|
| Modality | `modality` | per-image modality of the finding |
| Canonical finding code | `canonical_finding_code` | **scope (honest, 2026-12-28):** `_code_state()` currently checks ONLY the 48-code panoramic catalog (`FINDING_CATALOG`). Intraoral/periapical canonical sets are NOT implemented yet: codes such as `VISIBLE_CARIES` or `APICAL_PERIODONTITIS_PAI` are classified `UNSUPPORTED_CODE` and listed in `unsupported_classes` until modality-specific classification is implemented. Unknown codes → `unsupported_classes` |
| Prediction score | `prediction_score` (alias `confidence`) | raw detector score, rounded 4 dp; NOT calibrated |
| Bounding box / segmentation | `bounding_box`, `segmentation_polygon` | pixel xyxy + polygon points; may be `null` for image-level findings |
| Model + checkpoint version | `model.engine`, `model.motor`, `model.model_id`, `model.checkpoint_sha256`, `model.release_tag`, `model.commercial_use_allowed` | motor alias `oralguard4` resolves to pinned `impacted_tooth` asset |
| Image source | `image_source` | image identity, not patient identity (PII stays out) |
| Confidence & uncertainty | `confidence`, `uncertainty` | `uncertainty = {uncertainty: high\|moderate\|unknown, uncertainty_reasons: [...], score_is_calibrated_probability: false}` |
| Verification status | `verification_status` | `PINNED_DIRECT_BASELINE` \| `UNVALIDATED_IMPLEMENTED_STRATEGY` \| `UNSUPPORTED_CODE` \| `UNRESOLVED_NO_CODE` — aligned 1:1 with `validation_matrix` lanes |
| Supported/unresolved classes | `unsupported_classes`, `unresolved_classes` (bundle level) | explicit, never dropped silently |

Additional integrity fields: `tooth_fdi`, `surface`, `measurement`, `evidence_type`
(`direct|derived`), `candidate_only`, `fusion_supported`, `support_motor`, and a fixed
`clinical_usage_note`.

## 5. Verification status semantics (source of truth: `vision_service/validation_matrix.py`)

| Lane | finding codes (count) | Bundle `verification_status` |
|---|---|---|
| `pinned_direct` (9) | MISSING_TOOTH, IMPACTED_TOOTH, FILLING, CROWN, BRIDGE, IMPLANT, ROOT_CANAL_TREATED, CARIES, PERIAPICAL_RADIOLUCENCY | `PINNED_DIRECT_BASELINE` |
| everything else (39 of 48) | ready_candidate / composed_candidate / train_required | `UNVALIDATED_IMPLEMENTED_STRATEGY` |

The 15+15 screening results from the 80x80 line are **not** clinical validation and do not
flip any lane. `clinical_evidence_bundle.commercial_license_gate()` also exposes the optional
non-commercial motors (liodon3, tvem*) that must never enter commercial production.

## 6. How other teams consume it

```python
from app.vision_llm_context import structured_vision_payload
from vision_service.clinical_evidence_bundle import clinical_evidence_bundle

payload = structured_vision_payload([image_path], modality_hint="PANORAMIC")
bundle = clinical_evidence_bundle(payload)   # add-only; existing payload contract unchanged
```

- **Academic agents (Team 20):** weigh findings together with `verification_status` and
  `uncertainty`; treat `UNVALIDATED_IMPLEMENTED_STRATEGY` items as weak/auxiliary input only.
- **Voice/clinical motor (Team 30):** may read `tooth_fdi`/`measurement` for exam narrative,
  but must not assert diagnoses; bundle text never claims one.
- **Integration coordinator (Team 00):** confirm or amend field names; the adapter lives in
  one file (`vision_service/clinical_evidence_bundle.py`) with 10 unit tests
  (`tests/test_clinical_evidence_bundle.py`) pinning this behavior.

## 7. Open items for Team 00

1. Publish the authoritative `ClinicalEvidenceBundle` schema (field names, versioning, error
   envelope) — this proposal adapts to it.
2. Confirm whether `prediction_score` should be normalized to [0,1] already (it is) and
   whether Wilson lower bounds belong per-item or in a separate run report (vision team
   recommendation: separate run report; per-item bounds mislead at n=30).
3. Confirm the modality vocabulary (vision emits PANORAMIC/BITEWING/PERIAPICAL/INTRAORAL_PHOTO).
4. Decide whether `unsupported_classes` should be a hard contract error for unlisted
   modalities or advisory (vision team: advisory + log).
