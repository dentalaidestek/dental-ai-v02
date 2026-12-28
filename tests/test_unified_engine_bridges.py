"""[AI-MOTOR 00] Ekip sözleşme köprüleri — 10 (vision) ve 30 (voice) → master (offline)."""
import unittest

from app.clinical_evidence_bundle import (
    ClinicalDataState,
    ClinicalEntryKind,
    ClinicalVerificationStatus,
    ClinicalUncertaintyLevel,
    EncounterContext,
    FactSource,
    FactVerification,
    Speaker,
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
        self.assertEqual(facts[0].data_state, ClinicalDataState.NEGATED)
        self.assertEqual(unmapped, [])

    def test_clinician_role_label_is_not_clinician_approval(self):
        from ai_motor.contracts import SpeakerKind, SpeakerAttribution

        bundle = self._bundle([_team30_entry(speaker=SpeakerKind.CLINICIAN, field="plan", quote="mikonazol jeli planlandı")])
        facts, _, unmapped = facts_from_team30_bundle(bundle)
        self.assertEqual(unmapped, [])
        self.assertEqual(facts[0].speaker, Speaker.CLINICIAN)
        self.assertEqual(facts[0].speaker_attribution, SpeakerAttribution.MODEL_INFERRED)
        self.assertEqual(facts[0].verification, FactVerification.MODEL_GENERATED)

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

    def test_schema_1_1_round_trips_risk_speaker_temporality_and_fdi(self):
        from ai_motor.contracts import DataState, EntryKind, SpeakerKind, UncertaintyLevel

        bundle = self._bundle([
            _team30_entry(entry_id="e:risk", field="allergies",
                          entry_kind=EntryKind.RISK_FLAG,
                          quote="Penisilin alerjisi riski bildirildi",
                          source_reference="voice_exam.extraction",
                          uncertainty_level=UncertaintyLevel.HIGH,
                          uncertainty_note="Hekim teyidi gerekli",
                          provenance_note="Risk etiketi kaynak alıntısına bağlı"),
            _team30_entry(entry_id="e:family", field="family_history",
                          speaker=SpeakerKind.FAMILY,
                          quote="Ailemde diyabet öyküsü var"),
            _team30_entry(entry_id="e:other", field="family_history",
                          speaker=SpeakerKind.OTHER_PERSON,
                          quote="Asistan ek bilgi verdi"),
            _team30_entry(entry_id="e:contradiction", field="clinical_findings",
                          entry_kind=EntryKind.CONTRADICTION,
                          quote="Önceki beyanla çelişiyor"),
            _team30_entry(entry_id="e:question", field="missing_information",
                          entry_kind=EntryKind.CLARIFICATION_QUESTION,
                          quote="Son INR değeri nedir?"),
            _team30_entry(entry_id="e:missing", field="missing_information",
                          entry_kind=EntryKind.MISSING_INFORMATION,
                          quote="Alerji reaksiyonu belirtilmedi"),
            _team30_entry(entry_id="e:planned", field="plan",
                          speaker=SpeakerKind.CLINICIAN,
                          data_state=DataState.PLANNED,
                          quote="Gelecek hafta kanal tedavisi planlandı",
                          timestamp="00:01:23"),
            _team30_entry(entry_id="e:fdi", field="clinical_findings",
                          fdi_tooth="36", quote="36 numaralı dişim ağrıyor",
                          source_reference="voice-source-36"),
            _team30_entry(entry_id="e:history", field="dental_history",
                          data_state=DataState.HISTORICAL,
                          quote="Daha önce 46 numaralı dişe kanal yapıldı"),
        ])
        facts, _, unmapped = facts_from_team30_bundle(bundle)
        self.assertEqual(unmapped, [])
        by_id = {fact.id: fact for fact in facts}
        self.assertEqual(by_id["e:risk"].entry_kind, ClinicalEntryKind.RISK_FLAG)
        self.assertEqual(by_id["e:risk"].source_reference, "voice_exam.extraction")
        self.assertEqual(by_id["e:risk"].uncertainty_level, ClinicalUncertaintyLevel.HIGH)
        self.assertEqual(by_id["e:risk"].uncertainty_note, "Hekim teyidi gerekli")
        self.assertEqual(by_id["e:risk"].verification_status, ClinicalVerificationStatus.QUOTE_ANCHORED)
        self.assertEqual(by_id["e:risk"].provenance_note, "Risk etiketi kaynak alıntısına bağlı")
        self.assertEqual(by_id["e:family"].speaker, Speaker.FAMILY)
        self.assertEqual(by_id["e:other"].speaker, Speaker.OTHER_PERSON)
        self.assertEqual(by_id["e:contradiction"].entry_kind, ClinicalEntryKind.CONTRADICTION)
        self.assertEqual(by_id["e:question"].entry_kind, ClinicalEntryKind.CLARIFICATION_QUESTION)
        self.assertEqual(by_id["e:missing"].entry_kind, ClinicalEntryKind.MISSING_INFORMATION)
        self.assertEqual(by_id["e:planned"].data_state, ClinicalDataState.PLANNED)
        self.assertEqual(by_id["e:planned"].timestamp, "00:01:23")
        self.assertEqual(by_id["e:fdi"].fdi_tooth, "36")
        self.assertEqual(by_id["e:fdi"].source_reference, "voice-source-36")
        self.assertEqual(by_id["e:history"].data_state, ClinicalDataState.HISTORICAL)

    def test_diarization_verified_is_blocked_not_fabricated(self):
        # İki katmanlı savunmanın bütünü doğrulanır:
        # (1) PYDANTİC YAPIM-ANI validator'ü DIARIZATION_VERIFIED'ı reddeder
        #     (ai_motor/contracts.py — aynı iddia test_schema11_integrity'te ayrıca
        #     sabittir; burada tekrar kanıtlanır).
        # (2) Girdi herhangi bir doğrulamasız yoldan (ör. deserializasyon/dict)
        #     bundle'a sızarsa KÖPRÜ katmanı kendisi savunur: fact üretmez,
        #     gerekçeyle unmapped listesine yazar.
        from pydantic import ValidationError

        from ai_motor.contracts import SpeakerAttribution

        with self.assertRaises(ValidationError):
            _team30_entry(speaker_attribution=SpeakerAttribution.DIARIZATION_VERIFIED)

        entry_dict = dict(
            entry_id="voice_exam.extraction:0",
            source="VOICE_EXAM_EXTRACTION",
            field="medications",
            entry_kind="FACT",
            quote="warfarin kullanıyorum",
            speaker="PATIENT",
            speaker_attribution="DIARIZATION_VERIFIED",
            data_state="CURRENT",
            verification_status="QUOTE_ANCHORED",
        )
        facts, _, unmapped = facts_from_team30_bundle({"entries": [entry_dict]})
        self.assertEqual(facts, [])
        self.assertEqual(len(unmapped), 1)
        self.assertIn("speaker_attribution", unmapped[0])

    def test_master_schema_1_1_is_additive_and_reads_legacy_1_0(self):
        current = EncounterContext(case_ref="case-current")
        legacy = EncounterContext(case_ref="case-legacy", schema_version="1.0.0")
        self.assertEqual(current.schema_version, "1.1.0")
        self.assertEqual(legacy.schema_version, "1.0.0")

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
