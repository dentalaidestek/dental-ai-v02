"""[AI-MOTOR 00] Ekip sözleşme köprüleri — 10 (vision) ve 30 (voice) → master (offline)."""
import unittest

from app.clinical_evidence_bundle import (
    FactSource,
    FactVerification,
    VisionReviewState,
)
from app.unified_engine_bridges import (
    facts_from_team30_bundle,
    vision_evidence_from_team10_bundle,
)


def _team10_bundle():
    return {
        "schema": "vision.clinical_evidence_bundle.v1",
        "is_definitive_diagnosis": False,
        "images": [
            {
                "modality": "PANORAMIC",
                "engine": "dental_ai_panorama_modal_v1",
                "findings": [
                    {
                        "canonical_finding_code": "TOOTH_DISCOLORATION",
                        "finding_label": "Diş renk değişimi",
                        "tooth_fdi": 36,
                        "prediction_score": 0.71,
                        "bounding_box": [10.0, 20.0, 30.0, 40.0],
                        "segmentation_polygon": [[10, 20], [30, 40]],
                        "model": {
                            "motor": "findings9",
                            "release_tag": "vision-findings9-v1",
                            "checkpoint_sha256": "8070505857f354aa",
                            "commercial_use_allowed": True,
                        },
                        "verification_status": "candidate_screening_evidence",
                        "candidate_only": True,
                    },
                    {"canonical_finding_code": "", "tooth_fdi": 37},  # kodsuz -> unmapped
                    {"canonical_finding_code": "x", "tooth_fdi": 999},  # FDI dışı -> unmapped
                ],
            }
        ],
    }


class Team10BridgeTests(unittest.TestCase):
    def test_bundle_items_mapped_to_master(self):
        evidence, unmapped = vision_evidence_from_team10_bundle(_team10_bundle())
        self.assertEqual(len(evidence), 1)
        item = evidence[0]
        self.assertEqual(item.finding_code, "TOOTH_DISCOLORATION")
        self.assertEqual(item.tooth_fdi, 36)
        self.assertAlmostEqual(item.score, 0.71)
        self.assertTrue(item.candidate_only)
        self.assertEqual(item.model_version, "vision-findings9-v1")
        self.assertIn("8070505857f3", item.source_motor)  # checkpoint SHA kimliği taşınır
        self.assertEqual(item.image_type, "PANORAMIC")
        self.assertEqual(item.review_state, VisionReviewState.UNREVIEWED)

    def test_unmapped_reported_not_silently_dropped(self):
        evidence, unmapped = vision_evidence_from_team10_bundle(_team10_bundle())
        self.assertEqual(len(unmapped), 2, "Kodsuz ve FDI-dışı girişler raporda görünür")
        self.assertTrue(any("finding_code yok" in item for item in unmapped))
        self.assertTrue(any("FDI" in item for item in unmapped))

    def test_score_clamped(self):
        payload = {
            "images": [{"modality": "PANORAMIC", "findings": [
                {"canonical_finding_code": "c", "prediction_score": 7.5},
            ]}],
        }
        evidence, unmapped = vision_evidence_from_team10_bundle(payload)
        self.assertEqual(evidence[0].score, 1.0)


def _team30_entry(**overrides):
    from ai_motor.contracts import (
        ClinicalEvidenceEntry,
        DataState,
        EntryKind,
        EvidenceSourceKind,
        SpeakerKind,
        SpeakerAttribution,
        VerificationStatus,
    )

    defaults = dict(
        entry_id="voice_exam.extraction:0",
        source=EvidenceSourceKind.VOICE_EXAM_EXTRACTION,
        field="medications",
        entry_kind=EntryKind.FACT,
        quote="warfarin kullanıyorum",
        speaker=SpeakerKind.PATIENT,
        speaker_attribution=SpeakerAttribution.MODEL_INFERRED,
        data_state=DataState.CURRENT,
        verification_status=VerificationStatus.QUOTE_ANCHORED,
    )
    defaults.update(overrides)
    return ClinicalEvidenceEntry(**defaults)


class Team30BridgeTests(unittest.TestCase):
    def _bundle(self, entries):
        from ai_motor.contracts import ClinicalEvidenceBundle

        return ClinicalEvidenceBundle(
            bundle_id="b1", case_ref="case-t30", generator="test", entries=entries
        )

    def test_patient_quote_anchored_fact_maps_to_patient_stated(self):
        bundle = self._bundle([_team30_entry()])
        facts, patient, unmapped = facts_from_team30_bundle(bundle)
        self.assertEqual(len(facts), 1)
        self.assertEqual(facts[0].verification, FactVerification.PATIENT_STATED)
        self.assertEqual(facts[0].source, FactSource.TRANSCRIPT)
        self.assertEqual(facts[0].quote, "warfarin kullanıyorum")
        self.assertFalse(facts[0].negated)
        self.assertEqual(unmapped, [])

    def test_negated_data_state_maps_to_negated_fact(self):
        from ai_motor.contracts import DataState

        bundle = self._bundle([_team30_entry(data_state=DataState.NEGATED, quote="penisilin alerjim yok")])
        facts, _, unmapped = facts_from_team30_bundle(bundle)
        self.assertTrue(facts[0].negated)
        self.assertEqual(unmapped, [])

    def test_clinician_quote_anchored_maps_to_clinician_verified(self):
        from ai_motor.contracts import SpeakerKind

        bundle = self._bundle([_team30_entry(speaker=SpeakerKind.CLINICIAN, field="plan", quote="mikonazol jeli planlandı")])
        facts, _, _ = facts_from_team30_bundle(bundle)
        self.assertEqual(facts[0].verification, FactVerification.CLINICIAN_VERIFIED)

    def test_unverified_maps_to_model_generated(self):
        from ai_motor.contracts import VerificationStatus

        bundle = self._bundle([_team30_entry(verification_status=VerificationStatus.UNVERIFIED)])
        facts, _, _ = facts_from_team30_bundle(bundle)
        self.assertEqual(facts[0].verification, FactVerification.MODEL_GENERATED)

    def test_source_grounded_maps_to_rag_model_generated(self):
        from ai_motor.contracts import EvidenceSourceKind, VerificationStatus

        bundle = self._bundle([_team30_entry(
            source=EvidenceSourceKind.ACADEMIC_V2_SPECIALIST,
            verification_status=VerificationStatus.SOURCE_GROUNDED,
            source_reference="src-1",
        )])
        facts, _, _ = facts_from_team30_bundle(bundle)
        self.assertEqual(facts[0].source, FactSource.RAG)
        self.assertEqual(facts[0].verification, FactVerification.MODEL_GENERATED)

    def test_unmappable_entries_are_reported_not_lossy(self):
        from ai_motor.contracts import (
            DataState,
            EntryKind,
            EvidenceSourceKind,
            SpeakerKind,
        )

        # Not: Ekip 30 sözleşmesi PATIENT+plan+PLANNED'i kendisi reddeder; PLANNED durumu
        # burada CLINICIAN konuşmacıyla üretilir (sözleşmeye uygun senaryo).
        bundle = self._bundle([
            _team30_entry(entry_id="e:risk", entry_kind=EntryKind.RISK_FLAG),
            _team30_entry(entry_id="e:family", speaker=SpeakerKind.FAMILY),
            _team30_entry(entry_id="e:planned", speaker=SpeakerKind.CLINICIAN,
                         data_state=DataState.PLANNED, field="plan", quote="mikonazol jeli planlandı"),
            _team30_entry(entry_id="e:fdi", quote="36 numaralı dişim ağrıyor", fdi_tooth="36",
                          field="chief_complaint"),
        ])
        facts, _, unmapped = facts_from_team30_bundle(bundle)
        self.assertEqual(len(facts), 0, "Kayıpsız eşlenemeyen girişler master'a zorla sokulmaz")
        self.assertEqual(len(unmapped), 4)
        self.assertTrue(any("entry_kind" in item for item in unmapped))
        self.assertTrue(any("konuşmacı" in item for item in unmapped))
        self.assertTrue(any("data_state" in item for item in unmapped))
        self.assertTrue(any("fdi_tooth" in item for item in unmapped))

    def test_quote_missing_downgrades_to_model_generated(self):
        # Ekip 30 sözleşmesi alıntısız ses girişini üretimde reddeder (ayrıca pydantic
        # bundle'a yerleştirirken yeniden doğrular). Bu test köprünün savunma
        # güvencesini SÖZLÜK yoluyla doğrular: doğrulama iddiası alıntısız kurulmaz.
        raw_bundle = {"entries": [{
            "entry_id": "raw:0",
            "source": "voice_exam.extraction",
            "field": "medications",
            "entry_kind": "FACT",
            "speaker": "PATIENT",
            "data_state": "CURRENT",
            "verification_status": "QUOTE_ANCHORED",
            "quote": None,
            "provenance_note": "model çıkarımı",
        }]}
        facts, _, _ = facts_from_team30_bundle(raw_bundle)
        self.assertEqual(facts[0].verification, FactVerification.MODEL_GENERATED)
        self.assertEqual(facts[0].value, "model çıkarımı")


if __name__ == "__main__":
    unittest.main()
