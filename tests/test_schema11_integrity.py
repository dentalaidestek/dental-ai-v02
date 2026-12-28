"""AI-MOTOR schema 1.1 invariants: no silent voice-semantic loss."""
import unittest
from pydantic import ValidationError

from app.clinical_evidence_bundle import (
    ClinicalDataState,
    ClinicalFact,
    ClinicalUncertaintyLevel,
    ClinicalVerificationStatus,
    EncounterContext,
    FactSource,
    FactVerification,
    Speaker,
    SpeakerAttribution,
)
from app.unified_clinical_engine import LLMSpecialistAgent
from app.unified_engine_bridges import facts_from_team30_bundle


class Schema11InvariantTests(unittest.TestCase):
    def test_legacy_schema_10_is_readable_but_unknown_versions_fail(self):
        self.assertEqual(EncounterContext(case_ref="case-legacy", schema_version="1.0.0").schema_version, "1.0.0")
        self.assertEqual(EncounterContext(case_ref="case-current").schema_version, "1.1.0")
        with self.assertRaises(ValidationError):
            EncounterContext(case_ref="case-future", schema_version="9.9.9")

    def test_family_speaker_cannot_be_marked_patient_verified(self):
        with self.assertRaises(ValidationError):
            ClinicalFact(
                id="family-fact", field="family_history", value="Ailede diyabet öyküsü",
                speaker=Speaker.FAMILY, source=FactSource.TRANSCRIPT,
                quote="Ailemde diyabet var", verification=FactVerification.PATIENT_STATED,
            )

    def test_source_grounded_fact_requires_reference_and_model_generated_status(self):
        with self.assertRaises(ValidationError):
            ClinicalFact(
                id="rag-no-source", field="diagnosis", value="RAG çıkarımı",
                source=FactSource.RAG, verification=FactVerification.MODEL_GENERATED,
                verification_status=ClinicalVerificationStatus.SOURCE_GROUNDED,
            )

    def test_diarization_verified_is_rejected_without_diarization(self):
        with self.assertRaises(ValidationError):
            ClinicalFact(
                id="speaker-claim", field="pain", value="Ağrı",
                speaker_attribution=SpeakerAttribution.DIARIZATION_VERIFIED,
            )

    def test_negated_state_sets_legacy_boolean(self):
        fact = ClinicalFact(
            id="negative", field="allergies", value="Penisilin alerjisi yok",
            data_state=ClinicalDataState.NEGATED,
        )
        self.assertTrue(fact.negated)

    def test_voice_semantics_are_visible_to_specialist_prompt(self):
        fact = ClinicalFact(
            id="family-history", field="family_history", value="Ailede diyabet öyküsü",
            speaker=Speaker.FAMILY, source=FactSource.TRANSCRIPT,
            quote="Ailemde diyabet var", verification=FactVerification.MODEL_GENERATED,
            verification_status=ClinicalVerificationStatus.QUOTE_ANCHORED,
            data_state=ClinicalDataState.HISTORICAL,
            fdi_tooth="36", timestamp="00:02:10",
            source_reference="voice_exam.extraction",
            uncertainty_level=ClinicalUncertaintyLevel.HIGH,
            uncertainty_note="Hekim teyidi gerekli",
        )
        agent = LLMSpecialistAgent("oral_diagnosis_radiology", ask_fn=lambda *_: {})
        prompt = agent._build_prompt([fact], [], [])
        for expected in (
            "speaker=family", "data_state=HISTORICAL", "GEÇMİŞ",
            "AİLE KONUŞMACISI", "FDI=36", "timestamp=00:02:10",
            "source_reference=voice_exam.extraction", "uncertainty_level=HIGH",
            "Hekim teyidi gerekli",
        ):
            self.assertIn(expected, prompt)

    def test_unknown_voice_source_fails_closed_as_unmapped(self):
        raw = {"entries": [{
            "entry_id": "unknown-source:0", "source": "UNRECOGNIZED_SOURCE",
            "field": "medications", "entry_kind": "FACT", "speaker": "PATIENT",
            "data_state": "CURRENT", "verification_status": "UNVERIFIED",
            "uncertainty_level": "UNKNOWN", "quote": "ilaç kullanıyorum",
        }]}
        facts, _, unmapped = facts_from_team30_bundle(raw)
        self.assertEqual(facts, [])
        self.assertTrue(any("tanınmayan source" in item for item in unmapped))


if __name__ == "__main__":
    unittest.main()
