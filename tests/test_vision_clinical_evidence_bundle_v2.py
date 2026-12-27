from __future__ import annotations

import unittest

from vision_service.clinical_evidence_bundle import (
    BUNDLE_SCHEMA_VERSION,
    clinical_evidence_bundle,
    commercial_license_gate,
)
from vision_service.model_manifest import MODEL_ASSETS
from vision_service.motors.catalog import FINDING_CATALOG
from vision_service.validation_matrix import VALIDATION_TARGETS


SAMPLE_PAYLOAD = {
    "status": "ok",
    "route": "PANORAMIC",
    "images": [
        {
            "ok": True,
            "engine": "dental_ai_panorama_modal_v1",
            "modality": "PANORAMIC",
            "source_image_id": "panoramic:1:pano.jpg",
            "tooth_count": 2,
            "unique_fdi_count": 2,
            "teeth": [
                {"fdi": "36", "bbox": [10, 10, 60, 80], "polygon": [[10, 10], [60, 10], [60, 80], [10, 80]]},
                {"fdi": "46", "bbox": [90, 10, 140, 80]},
            ],
            "findings": [
                {
                    "finding_code": "CARIES",
                    "label": "Çürük şüphesi",
                    "confidence": 0.71,
                    "bbox": [12, 12, 40, 40],
                    "source_motor": "findings9",
                    "evidence_type": "direct",
                },
                {
                    "finding_code": "IMPACTED_TOOTH",
                    "label": "Gömülü diş",
                    "confidence": 0.62,
                    "bbox": [95, 12, 130, 60],
                    "source_motor": "oralguard4",
                },
                {
                    # Not a canonical 48 code -> must surface as unsupported, not silently dropped.
                    "finding_code": "SOME_UNKNOWN_CODE",
                    "label": "Bilinmeyen",
                    "confidence": 0.9,
                    "source_motor": "findings9",
                },
                {
                    # No canonical code at all -> unresolved.
                    "label": "Etiketsiz bulgu",
                    "confidence": 0.4,
                },
            ],
            "auxiliary_radiographic_findings": [],
            "image_level_findings": [],
            "warnings": [],
        }
    ],
    "partial_failures": [],
}


class ClinicalEvidenceBundleTests(unittest.TestCase):
    def test_bundle_wraps_payload_without_losing_fields(self):
        bundle = clinical_evidence_bundle(SAMPLE_PAYLOAD)
        self.assertEqual(bundle["schema"], BUNDLE_SCHEMA_VERSION)
        self.assertEqual(len(bundle["images"]), 1)
        image = bundle["images"][0]
        self.assertEqual(image["modality"], "PANORAMIC")
        self.assertEqual(image["image_source"], "panoramic:1:pano.jpg")
        self.assertEqual(len(image["clinical_evidence"]), 4)

        caries = next(e for e in image["clinical_evidence"] if e["canonical_finding_code"] == "CARIES")
        self.assertEqual(caries["prediction_score"], 0.71)
        self.assertEqual(caries["bounding_box"], [12, 12, 40, 40])
        self.assertEqual(caries["model"]["model_id"], "findings9")
        self.assertEqual(caries["model"]["checkpoint_sha256"], MODEL_ASSETS["findings9"]["sha256"])
        self.assertEqual(caries["model"]["release_tag"], "vision-findings9-v1")
        self.assertTrue(caries["model"]["commercial_use_allowed"])

    def test_motor_alias_resolves_pinned_checkpoint(self):
        bundle = clinical_evidence_bundle(SAMPLE_PAYLOAD)
        image = bundle["images"][0]
        impacted = next(e for e in image["clinical_evidence"] if e["canonical_finding_code"] == "IMPACTED_TOOTH")
        self.assertEqual(impacted["model"]["model_id"], "impacted_tooth")
        self.assertEqual(impacted["model"]["checkpoint_sha256"], MODEL_ASSETS["impacted_tooth"]["sha256"])
        self.assertTrue(impacted["model"]["commercial_use_allowed"])

    def test_never_presents_definitive_diagnosis(self):
        bundle = clinical_evidence_bundle(SAMPLE_PAYLOAD)
        self.assertFalse(bundle["is_definitive_diagnosis"])
        for image in bundle["images"]:
            for evidence in image["clinical_evidence"]:
                self.assertFalse(evidence["is_definitive_diagnosis"])
                self.assertIn("uncertainty", evidence)
                self.assertIn("verification_status", evidence)
                self.assertFalse(evidence["uncertainty"]["score_is_calibrated_probability"])

    def test_unsupported_and_unresolved_classes_are_explicit(self):
        bundle = clinical_evidence_bundle(SAMPLE_PAYLOAD)
        self.assertEqual([x["code"] for x in bundle["unsupported_classes"]], ["SOME_UNKNOWN_CODE"])
        self.assertEqual([x["label"] for x in bundle["unresolved_classes"]], ["Etiketsiz bulgu"])

    def test_verification_status_matches_validation_lanes(self):
        bundle = clinical_evidence_bundle(SAMPLE_PAYLOAD)
        image = bundle["images"][0]
        by_code = {e["canonical_finding_code"] or "": e for e in image["clinical_evidence"]}
        # PANORAMIC modality + pinned motors (findings9 / oralguard4->impacted_tooth)
        # -> pinned status is provenance-backed and allowed.
        self.assertEqual(by_code["CARIES"]["verification_status"], "PINNED_DIRECT_BASELINE")
        self.assertEqual(by_code["IMPACTED_TOOTH"]["verification_status"], "PINNED_DIRECT_BASELINE")

    def test_pinned_status_requires_matching_provenance(self):
        """CodeRabbit #286: a pinned-lane code WITHOUT matching modality+motor
        provenance must NOT receive PINNED_DIRECT_BASELINE; the withheld reason is
        surfaced on the item."""
        payload = {
            "status": "ok",
            "images": [{
                "ok": True, "modality": "INTRAORAL_PHOTO", "engine": "e",
                "source_image_id": "intraoral_photo:1:x.jpg",
                "findings": [
                    # pinned-lane code, but intraoral modality and no pinned motor
                    {"finding_code": "CARIES", "confidence": 0.8, "source_motor": "oral_cancer"},
                ],
            }],
        }
        bundle = clinical_evidence_bundle(payload)
        ev = bundle["images"][0]["clinical_evidence"][0]
        self.assertEqual(ev["verification_status"], "UNVALIDATED_IMPLEMENTED_STRATEGY")
        self.assertIn("pinned_status_withheld_reason", ev)
        self.assertIn("provenance", ev["pinned_status_withheld_reason"])

    def test_pinned_status_withheld_without_motor(self):
        """Pinned-lane code, PANORAMIC modality, but no motor identity at all:
        status stays unvalidated (a lane name alone is not execution provenance)."""
        payload = {
            "status": "ok",
            "images": [{
                "ok": True, "modality": "PANORAMIC", "engine": "e",
                "source_image_id": "panoramic:1:p.jpg",
                "findings": [{"finding_code": "CARIES", "confidence": 0.7}],
            }],
        }
        bundle = clinical_evidence_bundle(payload)
        ev = bundle["images"][0]["clinical_evidence"][0]
        self.assertEqual(ev["verification_status"], "UNVALIDATED_IMPLEMENTED_STRATEGY")
        self.assertIn("pinned_status_withheld_reason", ev)

    def test_uncertainty_high_below_display_threshold(self):
        low = {
            "status": "ok",
            "images": [{
                "ok": True, "modality": "PANORAMIC", "engine": "e", "source_image_id": "panoramic:1:p.jpg",
                "findings": [
                    {"finding_code": "RESIDUAL_ROOT", "confidence": 0.31, "source_motor": "yolo31"},
                ],
            }],
        }
        bundle = clinical_evidence_bundle(low)
        evidence = bundle["images"][0]["clinical_evidence"][0]
        self.assertEqual(evidence["uncertainty"]["uncertainty"], "high")
        self.assertTrue(any("0.50" in r for r in evidence["uncertainty"]["uncertainty_reasons"]))

    def test_missing_score_uses_documented_uncertainty_reasons_list_field(self):
        """CodeRabbit #286: when a motor emits no score, the explanation travels in
        the documented `uncertainty_reasons` LIST field (not a singular variant)."""
        payload = {
            "status": "ok",
            "images": [{
                "ok": True, "modality": "PANORAMIC", "engine": "e", "source_image_id": "panoramic:1:p.jpg",
                "findings": [{"finding_code": "CARIES", "source_motor": "findings9"}],
            }],
        }
        bundle = clinical_evidence_bundle(payload)
        ev = bundle["images"][0]["clinical_evidence"][0]
        self.assertIsNone(ev["prediction_score"])
        self.assertEqual(ev["uncertainty"]["uncertainty"], "unknown")
        self.assertEqual(ev["uncertainty"]["uncertainty_reasons"], ["no score emitted by motor"])
        self.assertNotIn("uncertainty_reason", ev["uncertainty"])

    def test_teeth_carry_pinned_fdi_checkpoint_identity(self):
        bundle = clinical_evidence_bundle(SAMPLE_PAYLOAD)
        tooth = bundle["images"][0]["tooth_evidence"][0]
        self.assertEqual(tooth["tooth_fdi"], "36")
        self.assertEqual(tooth["model"]["checkpoint_sha256"], MODEL_ASSETS["motor1_fdi"]["sha256"])
        self.assertEqual(tooth["verification_status"], "PINNED_DIRECT_BASELINE")

    def test_teeth_identity_withheld_off_panoramic_lane(self):
        """CodeRabbit #286 arch-4: FDI fields on a non-panoramic image keep their
        geometry but must not inherit the pinned motor1_fdi checkpoint identity."""
        payload = {
            "status": "ok",
            "images": [{
                "ok": True, "modality": "INTRAORAL_PHOTO", "engine": "e",
                "source_image_id": "intraoral_photo:1:x.jpg",
                "teeth": [{"fdi": "11", "bbox": [1, 2, 3, 4]}],
            }],
        }
        bundle = clinical_evidence_bundle(payload)
        tooth = bundle["images"][0]["tooth_evidence"][0]
        self.assertEqual(tooth["tooth_fdi"], "11")
        self.assertIsNone(tooth["model"]["checkpoint_sha256"])
        self.assertEqual(tooth["verification_status"], "UNVALIDATED_IMPLEMENTED_STRATEGY")
        self.assertIn("identity_note", tooth["model"])

    def test_single_image_dict_also_accepted(self):
        single = SAMPLE_PAYLOAD["images"][0]
        bundle = clinical_evidence_bundle(single)
        self.assertEqual(len(bundle["images"]), 1)

    def test_raw_single_image_without_identity_is_rejected(self):
        """CodeRabbit #286: a raw single-image result with no source_image_id must be
        rejected instead of silently producing a bundle with missing provenance."""
        single = {k: v for k, v in SAMPLE_PAYLOAD["images"][0].items() if k != "source_image_id"}
        with self.assertRaises(ValueError):
            clinical_evidence_bundle(single)

    def test_every_48_code_maps_to_a_known_verification_status(self):
        for code in FINDING_CATALOG:
            lane = VALIDATION_TARGETS[code].lane
            self.assertIn(lane, {"pinned_direct", "ready_candidate", "composed_candidate", "train_required"})
            payload = {"status": "ok", "images": [{"ok": True, "modality": "PANORAMIC", "engine": "e",
                        "source_image_id": "panoramic:1:p.jpg",
                        "findings": [{"finding_code": code, "confidence": 0.6, "source_motor": "findings9"}]}]}
            bundle = clinical_evidence_bundle(payload)
            status = bundle["images"][0]["clinical_evidence"][0]["verification_status"]
            if lane == "pinned_direct":
                # findings9 is a pinned checkpoint and the modality is PANORAMIC, so
                # pinned status is provenance-backed here.
                self.assertEqual(status, "PINNED_DIRECT_BASELINE")
            else:
                self.assertEqual(status, "UNVALIDATED_IMPLEMENTED_STRATEGY")

    def test_license_gate_reports_non_commercial_blockers(self):
        gate = commercial_license_gate()
        self.assertIn("optional_production_license_blockers", gate)
        # The five TVEM/Liodon non-commercial optional motors must be listed.
        for blocker in ("tvem11", "tvem_bone_loss", "tvem_canal_sinus", "tvem_periapical3", "liodon3"):
            self.assertIn(blocker, gate["optional_production_license_blockers"])


class Team00BridgeCompatTests(unittest.TestCase):
    """Regression guard for the coordinator bridge (app/unified_engine_bridges.py).

    The Team 00 bridge `vision_evidence_from_team10_bundle` iterates
    image["findings"] on our bundle output. Before 2026-12-27 we only emitted
    "clinical_evidence", so the bridge picked up ZERO items — an integration
    contract break found during the cross-team audit. These tests keep the
    bridge's exact item-discovery logic against our real output shape.
    """

    @staticmethod
    def _bridge_items(node):
        # Verbatim item-discovery logic from app/unified_engine_bridges.py (Team 00).
        if isinstance(node, dict):
            images = node.get("images")
            if isinstance(images, list):
                out = []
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

    def test_bridge_discovers_every_bundle_finding(self):
        bundle = clinical_evidence_bundle(SAMPLE_PAYLOAD)
        items = self._bridge_items(bundle)
        # 4 findings in the sample (2 canonical, 1 unsupported, 1 unresolved)
        self.assertEqual(len(items), 4, "bridge must see every finding, unsupported and unresolved included")

    def test_findings_alias_is_same_list_as_clinical_evidence(self):
        bundle = clinical_evidence_bundle(SAMPLE_PAYLOAD)
        image = bundle["images"][0]
        self.assertIs(image["findings"], image["clinical_evidence"])

    def test_bridge_visible_fields_present(self):
        bundle = clinical_evidence_bundle(SAMPLE_PAYLOAD)
        items = self._bridge_items(bundle)
        caries = next(e for e in items if e.get("canonical_finding_code") == "CARIES")
        self.assertIn("prediction_score", caries)
        self.assertIn("bounding_box", caries)
        self.assertIn("model", caries)
        self.assertIn("checkpoint_sha256", caries["model"])
        self.assertIn("review_state", caries)
        # All vision-side machine evidence is clinician-unreviewed in master terms.
        self.assertEqual(caries["review_state"], "unreviewed")
        unsupported = next(e for e in items if e.get("verification_status") == "UNSUPPORTED_CODE")
        self.assertTrue(unsupported["canonical_finding_code"])
        unresolved = next(e for e in items if e.get("verification_status") == "UNRESOLVED_NO_CODE")
        self.assertIsNotNone(unresolved.get("finding_label"))


if __name__ == "__main__":
    unittest.main()
