"""[AI-MOTOR 00] Adaptör regresyonları — mevcut sistem zarfları bundle'a birebir taşınır (offline)."""
import unittest

from app.clinical_evidence_bundle import (
    FactSource,
    FactVerification,
    AssessmentStatus,
)
from app.unified_engine_adapters import (
    from_claude_review,
    from_legacy_analysis,
    from_team30_bundle,
    from_voice_exam,
    from_vision_payload,
    literature_from_references,
    medication_statements_from_value,
    specialties_from_route,
)


def _voice_context():
    return {
        "fields": {
            "first_name": {"value": "Ayşe"},  # kimlik alanı: bundle'a GİRMEMELİ
            "last_name": {"value": "Kaya"},
            "medications": {
                "value": "Warfarin 5 mg",
                "quote": "warfarin kullanıyorum",
                "edited": False,
            },
            "medical_history": {
                "value": "Kalp kapak hastalığı (hekim düzeltmesi)",
                "quote": "kalp rahatsızlığım var",
                "edited": True,
            },
            "plan": {"value": "Mikonazol ağız jeli planlandı", "quote": None, "edited": False},
            "age": {"value": "62", "quote": None, "edited": False},
            "pain": {"value": "Ağrım yok", "quote": "ağrım yok", "edited": False, "negated": False},
        },
        "teeth": [{"tooth": 36}],
    }


class VoiceAdapterTests(unittest.TestCase):
    def test_identity_fields_never_enter_bundle(self):
        facts, patient = from_voice_exam(_voice_context())
        for fact in facts:
            self.assertNotIn(fact.field, {"first_name", "last_name"})
        joined = str(facts)
        self.assertNotIn("Ayşe", joined)
        self.assertNotIn("Kaya", joined)

    def test_verification_mapping(self):
        facts, patient = from_voice_exam(_voice_context())
        by_field = {fact.field: fact for fact in facts}
        self.assertEqual(by_field["medications"].verification, FactVerification.PATIENT_STATED)
        self.assertEqual(by_field["medical_history"].verification, FactVerification.CLINICIAN_VERIFIED)
        self.assertEqual(by_field["plan"].verification, FactVerification.MODEL_GENERATED)
        self.assertEqual(by_field["plan"].quote, None)
        self.assertEqual(patient.age, 62)

    def test_approved_anamnesis_quote_contract(self):
        facts, patient = from_voice_exam(
            _voice_context(),
            approved_fields={"medications": "Warfarin 5 mg (onaylı)"},
        )
        approved = [fact for fact in facts if fact.field == "medications"]
        self.assertEqual(len(approved), 1)
        self.assertEqual(approved[0].source, FactSource.STRUCTURED_ANAMNESIS)
        self.assertIsNone(approved[0].quote, "Onaylı anamnez alıntı taşımaz (quote == '' sözleşmesi)")
        self.assertEqual(approved[0].verification, FactVerification.CLINICIAN_VERIFIED)

    def test_team30_schema_1_1_round_trip_through_voice_adapter(self):
        payload = {
            "entries": [{
                "entry_id": "voice-family-36",
                "source": "voice_exam.extraction",
                "field": "family_history",
                "entry_kind": "FACT",
                "quote": "Annemde diyabet var",
                "source_reference": "voice_exam:entry-42",
                "speaker": "FAMILY",
                "speaker_attribution": "MODEL_INFERRED",
                "timestamp": "00:12.4",
                "fdi_tooth": "36",
                "data_state": "HISTORICAL",
                "verification_status": "UNVERIFIED",
                "uncertainty_level": "HIGH",
                "uncertainty_note": "Hekim teyidi gerekli",
                "provenance_note": "Aile öyküsü beyanı",
            }]
        }
        facts, patient = from_voice_exam(payload)
        self.assertEqual(len(facts), 1)
        fact = facts[0]
        self.assertEqual(fact.speaker.value, "family")
        self.assertEqual(fact.data_state.value, "HISTORICAL")
        self.assertEqual(fact.fdi_tooth, "36")
        self.assertEqual(fact.timestamp, "00:12.4")
        self.assertEqual(fact.source_reference, "voice_exam:entry-42")
        self.assertEqual(fact.uncertainty_level.value, "HIGH")
        self.assertEqual(fact.uncertainty_note, "Hekim teyidi gerekli")

    def test_team30_unknown_enum_fails_closed_in_voice_adapter(self):
        payload = {
            "entries": [{
                "entry_id": "bad-entry", "source": "voice_exam.extraction",
                "field": "family_history", "entry_kind": "UNRECOGNIZED",
                "quote": "Aile öyküsü",
            }]
        }
        with self.assertRaises(ValueError):
            from_voice_exam(payload)

    def test_medication_statement_heuristic(self):
        statements = medication_statements_from_value("Warfarin 5 mg ve Amlodipin 10 mg")
        self.assertEqual(len(statements), 2)
        self.assertEqual(statements[0].drug, "Warfarin")
        self.assertEqual(statements[0].dose, "5 mg")
        self.assertEqual(statements[1].drug, "Amlodipin")
        # Eşleşmeyen metin uydurma ilaç ÜRETMEZ
        self.assertEqual(medication_statements_from_value("bilinen ilacı yok"), [])


class VisionAdapterTests(unittest.TestCase):
    def _payload(self):
        return {
            "status": "ok",
            "route": "PANORAMIC",
            "images": [
                {
                    "ok": True,
                    "engine": "panorama_findings9",
                    "modality": "PANORAMIC",
                    "source_image_id": "analysis_asset:77",
                    "findings": [
                        {
                            "finding_code": "periapical_radiolucency",
                            "label": "Periapikal radyolüsensi",
                            "tooth_fdi": 36,
                            "confidence": 0.62,
                            "candidate_only": True,
                            "bbox": [10.0, 20.0, 30.0, 40.0],
                            "source_motor": "findings9",
                            "review_state": "unreviewed",
                        },
                        {"finding_code": "", "tooth_fdi": 37, "confidence": 0.9},  # kodsuz -> atlanır
                        {"finding_code": "caries", "tooth_fdi": 999, "confidence": 0.9},  # FDI dışı -> atlanır
                        {"finding_code": "impacted_tooth", "confidence": 0.71},  # dişsiz bulgu -> taşınır
                    ],
                    "auxiliary_radiographic_findings": [
                        {"finding_code": "bone_loss", "tooth_fdi": 46, "confidence": 0.55, "candidate_only": True},
                    ],
                    "image_level_findings": [],
                },
                {"ok": False, "status": "unavailable", "findings": []},  # başarısız görüntü -> atlanır
            ],
        }

    def test_vision_findings_mapped_verbatim(self):
        evidence = from_vision_payload(self._payload())
        codes = [item.finding_code for item in evidence]
        self.assertIn("periapical_radiolucency", codes)
        self.assertIn("impacted_tooth", codes)
        self.assertIn("bone_loss", codes)
        self.assertEqual(len(evidence), 3)
        first = evidence[0]
        self.assertEqual(first.tooth_fdi, 36)
        self.assertAlmostEqual(first.score, 0.62)
        self.assertTrue(first.candidate_only)
        self.assertEqual(first.image_type, "PANORAMIC")
        self.assertIn("findings9", first.model_version)
        self.assertEqual(first.review_state.value, "unreviewed")

    def test_vision_motor_not_invented(self):
        """Kod bulunmayan bulgu asla uydurulmaz; başarısız görüntü taşınmaz."""
        evidence = from_vision_payload(self._payload())
        self.assertFalse(any(item.finding_code == "" for item in evidence))
        self.assertEqual(len([item for item in evidence if item.finding_code == "caries"]), 0)


class RouteAndLiteratureTests(unittest.TestCase):
    def test_specialties_bounded_from_route(self):
        route = {"ranked_specialties": [
            {"specialty": "endodontics"}, {"specialty": "prosthodontics"},
            {"specialty": "periodontology"}, {"specialty": "oral_medicine"},
            {"specialty": "oral_surgery"}, {"specialty": "orthodontics"},  # 6. sıradan fazlası atılır
            {"specialty": "kardiyoloji"},  # geçersiz -> hiç girmez
        ]}
        selected = specialties_from_route(route, max_specialists=5)
        self.assertEqual(len(selected), 5)
        self.assertNotIn("kardiyoloji", selected)

    def test_specialties_default_when_route_missing(self):
        self.assertEqual(specialties_from_route(None), ["oral_diagnosis_radiology"])

    def test_literature_references_mapped(self):
        refs = [
            {
                "id": "s1", "title": "Warfarin azol etkileşimi",
                "excerpts": ["Mikonazol oral jel INR'yi artırabilir."],
                "clinical_use": True, "doc_type": "systematic_review",
                "published_on": "2024-03-01", "retrieved_at": "2026-12-01T10:00:00",
            },
            {"id": "s2", "title": "Narrative blog", "excerpts": ["x"], "clinical_use": False},
            {"id": "", "title": "kaynaksız"},  # id'siz -> atlanır
        ]
        items = literature_from_references(refs)
        self.assertEqual(len(items), 2)
        self.assertTrue(items[0].usable_for_clinical_use)
        self.assertFalse(items[1].usable_for_clinical_use)
        self.assertEqual(items[0].evidence_level.value, "systematic_review")

    def test_claude_review_mapping(self):
        finalize_output = {
            "questions": [{"field": "medications", "text": "Son INR ölçümü ne zaman?"}],
            "contradictions": [{"field": "pain", "quotes": ["ağrım yok", "canım yanıyordu"]}],
            "clinical_items": [
                {
                    "source_id": "s1", "source_quote": "Mikonazol INR'yi artırabilir.",
                    "patient_field": "medications", "patient_quote": "warfarin kullanıyorum",
                    "consideration": "Mikonazol jeli INR izlemi gerektirebilir.",
                    "missing_information": "Son INR değeri", "alternative": "",
                },
            ],
            "references": [{"id": "s1", "title": "x", "excerpts": [], "clinical_use": True}],
        }
        result = from_claude_review(finalize_output, fact_ids={"fact-voice-medications"})
        self.assertEqual(result.status, "uncertain")
        self.assertEqual(len(result.candidates), 1)
        self.assertIn("fact-voice-medications", result.candidates[0].supported_by)
        self.assertEqual(result.clarifying_questions[0], "Son INR ölçümü ne zaman?")
        self.assertTrue(any("Çelişki" in warning for warning in result.warnings))
        self.assertEqual(result.source_ids, ["s1"])
        self.assertTrue(result.physician_review_required)

    def test_claude_review_abstain_when_empty(self):
        result = from_claude_review({})
        self.assertEqual(result.status, "abstain")
        self.assertIsNotNone(result.abstain_reason)

    def test_legacy_analysis_mapping_is_source_honest(self):
        legacy = {
            "status": "FINAL",
            "most_likely": "İrigitasyonel pulpit olasılığı",
            "findings": ["a"],
            "treatment_options": ["Kanal tedavisi", "Ekstraksiyon"],
            "treatment_cautions": ["Antibiyotik profilaksisi"],
            "preferred_approach": "Kanal tedavisi",
            "differential": ["b"],
        }
        result = from_legacy_analysis(legacy)
        self.assertEqual(result.status, "uncertain", "Legacy FINAL kesin tanı değildir; hekim onayı şart")
        self.assertEqual(len(result.candidates), 3)
        self.assertEqual(result.source_ids, [], "Legacy akış kaynak bağlamaz; karşılaştırma bunu açık gösterir")
        self.assertTrue(result.physician_review_required)

    def test_legacy_error_maps_to_error(self):
        result = from_legacy_analysis({"status": "AI_ERROR", "error": "provider down"})
        self.assertEqual(result.status, "error")
        self.assertEqual(len(result.candidates), 0)


if __name__ == "__main__":
    unittest.main()
