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
        self.assertEqual(by_code["CARIES"]["verification_status"], "PINNED_DIRECT_BASELINE")
        self.assertEqual(by_code["IMPACTED_TOOTH"]["verification_status"], "PINNED_DIRECT_BASELINE")

    def test_uncertainty_high_below_display_threshold(self):
        low = {
            "status": "ok",
            "images": [{
                "ok": True, "modality": "PANORAMIC", "engine": "e", "findings": [
                    {"finding_code": "RESIDUAL_ROOT", "confidence": 0.31, "source_motor": "yolo31"},
                ],
            }],
        }
        bundle = clinical_evidence_bundle(low)
        evidence = bundle["images"][0]["clinical_evidence"][0]
        self.assertEqual(evidence["uncertainty"]["uncertainty"], "high")
        self.assertTrue(any("0.50" in r for r in evidence["uncertainty"]["uncertainty_reasons"]))

    def test_teeth_carry_pinned_fdi_checkpoint_identity(self):
        bundle = clinical_evidence_bundle(SAMPLE_PAYLOAD)
        tooth = bundle["images"][0]["tooth_evidence"][0]
        self.assertEqual(tooth["tooth_fdi"], "36")
        self.assertEqual(tooth["model"]["checkpoint_sha256"], MODEL_ASSETS["motor1_fdi"]["sha256"])
        self.assertEqual(tooth["verification_status"], "PINNED_DIRECT_BASELINE")

    def test_single_image_dict_also_accepted(self):
        single = SAMPLE_PAYLOAD["images"][0]
        bundle = clinical_evidence_bundle(single)
        self.assertEqual(len(bundle["images"]), 1)

    def test_every_48_code_maps_to_a_known_verification_status(self):
        for code in FINDING_CATALOG:
            lane = VALIDATION_TARGETS[code].lane
            self.assertIn(lane, {"pinned_direct", "ready_candidate", "composed_candidate", "train_required"})
            from vision_service.readiness import PINNED_DIRECT_FINDINGS

            finding = {"finding_code": code, "confidence": 0.6}
            # A pinned status requires this result to carry the actual producing
            # motor identity; a bare finding code is not execution provenance.
            if code in PINNED_DIRECT_FINDINGS:
                finding["source_motor"] = PINNED_DIRECT_FINDINGS[code]
            payload = {"status": "ok", "images": [{"ok": True, "modality": "PANORAMIC", "engine": "e",
"source_image_id": "panoramic:1:p.jpg",
                        "findings": [finding]}]}
            bundle = clinical_evidence_bundle(payload)
            status = bundle["images"][0]["clinical_evidence"][0]["verification_status"]
            if lane == "pinned_direct":
                # Lane adı tek başına doğrulama değildir. Gerçek runtime motoru,
                # manifestteki pinned checkpoint'e çözülmeli ve modality PANORAMIC olmalı.
                from vision_service.clinical_evidence_bundle import _checkpoint_info
                motor = finding.get("source_motor")
                checkpoint = _checkpoint_info(motor)
                expected = (
                    "PINNED_DIRECT_BASELINE"
                    if checkpoint.get("checkpoint_sha256") and motor
                    else "UNVALIDATED_IMPLEMENTED_STRATEGY"
                )
                self.assertEqual(status, expected)
            else:
                self.assertEqual(status, "UNVALIDATED_IMPLEMENTED_STRATEGY")
            # Negatif savunma (koordinatör eklemesi): pinned_direct lane'inde motor
            # provenance'ı YOKSA durum asla PINNED_DIRECT_BASELINE olamaz — motor adı
            # yürütme kanıtı değildir; UNVALIDATED döner.
            payload_no_motor = {"status": "ok", "images": [{"ok": True, "modality": "PANORAMIC",
                                "engine": "e", "source_image_id": "panoramic:1:p.jpg",
                                "findings": [{"finding_code": code, "confidence": 0.6}]}]}
            bundle_no_motor = clinical_evidence_bundle(payload_no_motor)
            item = bundle_no_motor["images"][0]["clinical_evidence"][0]
            if lane == "pinned_direct":
                self.assertEqual(item["verification_status"], "UNVALIDATED_IMPLEMENTED_STRATEGY")

    def test_license_gate_reports_non_commercial_blockers(self):
        gate = commercial_license_gate()
        self.assertIn("optional_production_license_blockers", gate)
        # The five TVEM/Liodon non-commercial optional motors must be listed.
        for blocker in ("tvem11", "tvem_bone_loss", "tvem_canal_sinus", "tvem_periapical3", "liodon3"):
            self.assertIn(blocker, gate["optional_production_license_blockers"])


if __name__ == "__main__":
    unittest.main()
