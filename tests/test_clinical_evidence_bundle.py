"""[AI-MOTOR 00] ClinicalEvidenceBundle sözleşme regresyonları (offline, ağ yok)."""
import json
import unittest

from app.clinical_evidence_bundle import (
    SCHEMA_VERSION,
    AssessmentStatus,
    BundlePIIError,
    CandidateAssessment,
    ClinicalEvidenceBundle,
    ClinicalFact,
    EncounterContext,
    EngineResult,
    EvidenceLevel,
    EvidenceUnit,
    FactSource,
    FactVerification,
    LiteratureEvidence,
    PatientContext,
    ProviderCall,
    ResourceTrace,
    SpecialistAssessment,
    VisionEvidence,
    VisionReviewState,
    bundle_json_schema,
    find_direct_identifiers,
    parse_bundle,
)


def _base_bundle(**overrides) -> ClinicalEvidenceBundle:
    payload = {
        "encounter": {"case_ref": "case-x7f3a2", "schema_version": SCHEMA_VERSION, "data_version": 3},
        "facts": [
            {
                "id": "fact-med-1",
                "field": "medications",
                "value": "Warfarin 5 mg günlük",
                "speaker": "patient",
                "source": "transcript",
                "quote": "warfarin kullanıyorum",
                "verification": "patient_stated",
            },
            {
                "id": "fact-med-2",
                "field": "medications",
                "value": "Mikonazol ağız jeli planlandı",
                "speaker": "clinician",
                "source": "clinical_record",
                "quote": None,
                "verification": "clinician_verified",
            },
            {
                "id": "fact-allergy-1",
                "field": "allergies",
                "value": "Penisilin alerjisi",
                "negated": False,
                "source": "structured_anamnesis",
                "verification": "clinician_verified",
            },
        ],
        "patient": {
            "medications": [{"drug": "Warfarin", "dose": "5 mg", "negated": False, "fact_id": "fact-med-1"}],
            "allergies": [{"allergen": "Penisilin", "reaction": "döküntü", "fact_id": "fact-allergy-1"}],
            "age": 62,
        },
        "vision": [
            {
                "image_type": "PANORAMIC",
                "finding_code": "periapical_radiolucency",
                "tooth_fdi": 36,
                "score": 0.62,
                "model_version": "vision-findings9-v1",
                "candidate_only": True,
                "review_state": "unreviewed",
            }
        ],
        "literature": [
            {
                "source_id": "src-1",
                "title": "Warfarin-azol etkileşimi derlemesi",
                "doc_type": "systematic_review",
                "passages": ["Mikonazol sistemik emilimi INR'yı belirgin artırabilir."],
                "evidence_level": "systematic_review",
                "clinical_use": True,
            }
        ],
        "specialists": [
            {
                "specialty": "oral_medicine",
                "status": "support",
                "summary": "Warfarin + topikal mikonazol kombinasyonu INR izlemi gerektirebilir.",
                "evidence": [{"source_id": "src-1", "source_quote": "Mikonazol sistemik emilimi INR'yı belirgin artırabilir."}],
                "supported_fact_ids": ["fact-med-1", "fact-med-2"],
            }
        ],
        "engine_result": {
            "status": "uncertain",
            "candidates": [
                {
                    "description": "Planlanan mikonazol jeli INR izlemiyle değerlendirilmeli.",
                    "status": "uncertain",
                    "supported_by": ["fact-med-1", "fact-med-2", "vision:0"],
                }
            ],
            "missing_information": ["Son INR değeri"],
            "clarifying_questions": ["INR ölçümü ne zaman yapıldı?"],
            "warnings": ["Warfarin-azol etkileşim adayı"],
            "source_ids": ["src-1"],
        },
        "resource_trace": {
            "calls": [
                {
                    "provider": "gemini",
                    "model": "gemini-3.5-flash-lite",
                    "purpose": "specialist_assessment",
                    "prompt_tokens": 1200,
                    "output_tokens": 300,
                    "latency_ms": 2100.5,
                }
            ],
            "retrieval_ms": 950.0,
            "orchestration_ms": 3100.0,
            "total_latency_ms": 4200.0,
        },
    }
    payload.update(overrides)
    return parse_bundle(payload)


class BundleContractTests(unittest.TestCase):
    def test_valid_bundle_round_trip(self):
        bundle = _base_bundle()
        restored = parse_bundle(json.dumps(bundle.model_dump(mode="json")))
        self.assertEqual(restored.encounter.case_ref, "case-x7f3a2")
        self.assertEqual(restored.encounter.data_version, 3)
        self.assertEqual(len(restored.facts), 3)
        self.assertEqual(len(restored.vision), 1)
        self.assertEqual(len(restored.specialists), 1)
        self.assertTrue(restored.engine_result.physician_review_required)
        self.assertEqual(restored.resource_trace.provider_call_count, 1)
        self.assertEqual(restored.resource_trace.prompt_tokens, 1200)
        self.assertEqual(restored.resource_trace.output_tokens, 300)

    def test_json_schema_generated(self):
        schema = bundle_json_schema()
        self.assertEqual(schema["$schema"], "https://json-schema.org/draft/2020-12/schema")
        self.assertEqual(schema["schema_version"], SCHEMA_VERSION)
        props = schema["properties"]
        for key in ("encounter", "facts", "patient", "vision", "literature", "specialists", "engine_result", "resource_trace"):
            self.assertIn(key, props)
        defs = schema.get("$defs", {})
        fact_verification = defs["FactVerification"]
        self.assertIn("model_generated", fact_verification["enum"])
        self.assertIn("clinician_verified", fact_verification["enum"])
        # Schema üretimi enum değerleriyle sürümleme yapar (pydantic v2).
        self.assertIn("verification", defs["ClinicalFact"]["properties"])
        for key in ("data_state", "entry_kind", "speaker_attribution", "fdi_tooth", "timestamp", "source_reference", "verification_status", "uncertainty_level", "uncertainty_note", "provenance_note"):
            self.assertIn(key, defs["ClinicalFact"]["properties"])

    def test_pii_phone_rejected(self):
        with self.assertRaises(BundlePIIError):
            _base_bundle(patient={"age": 62, "anamnesis": [{
                "id": "fact-pii", "field": "anamnesis",
                "value": "Bana 0532 123 45 67 numarasından ulaşabilirsiniz",
            }]})

    def test_pii_tc_rejected(self):
        with self.assertRaises(BundlePIIError):
            _base_bundle(patient={"age": 62, "anamnesis": [{
                "id": "fact-pii", "field": "anamnesis",
                "value": "TC kimlik no 12345678901",
            }]})

    def test_pii_identity_label_rejected(self):
        with self.assertRaises(BundlePIIError):
            _base_bundle(patient={"age": 62, "anamnesis": [{
                "id": "fact-pii", "field": "anamnesis",
                "value": "Ad Soyad: Ahmet Yılmaz",
            }]})

    def test_pii_email_rejected(self):
        with self.assertRaises(BundlePIIError):
            _base_bundle(patient={"age": 62, "anamnesis": [{
                "id": "fact-pii", "field": "anamnesis",
                "value": "hasta@ornek.com adresine yazın",
            }]})

    def test_pii_detector_categories(self):
        self.assertEqual(find_direct_identifiers("0532 123 45 67"), ["phone"])
        self.assertEqual(find_direct_identifiers("12345678901"), ["tc_number"])
        self.assertIn("identity_label", find_direct_identifiers("Ad Soyad: Ahmet"))

    def test_pii_deep_guard_also_wrapped_by_pydantic(self):
        """parse_bundle ön-taraması dışında, model seviyesi PII guard'ı da çalışır."""
        import pydantic

        base = _base_bundle()
        payload = base.model_dump(mode="json")
        payload["patient"]["anamnesis"] = [{
            "id": "fact-pii", "field": "anamnesis", "value": "telefon: 0532 000 11 22",
        }]
        with self.assertRaises(pydantic.ValidationError) as caught:
            ClinicalEvidenceBundle.model_validate(payload)
        self.assertIn("PII ihlali", str(caught.exception))

    def test_case_ref_must_be_opaque_anonymous(self):
        with self.assertRaises(Exception):
            _base_bundle(encounter={"case_ref": "Ahmet Yılmaz", "data_version": 1})
        with self.assertRaises(Exception):
            _base_bundle(encounter={"case_ref": "HASTA 42", "data_version": 1})

    def test_verification_separation(self):
        bundle = _base_bundle()
        model_ids = {fact.id for fact in bundle.model_generated_facts()}
        verified_ids = {fact.id for fact in bundle.verified_facts()}
        self.assertFalse(model_ids & verified_ids, "MODEL_GENERATED kümesi doğrulanmış kümeyle KESİŞMEMELİ")
        self.assertIn("fact-allergy-1", verified_ids)
        groups = bundle.facts_by_verification()
        self.assertEqual(len(groups["clinician_verified"]), 2)
        self.assertEqual(len(groups["patient_stated"]), 1)
        self.assertEqual(len(groups["model_generated"]), 0)

    def test_patient_stated_transcript_fact_requires_quote(self):
        with self.assertRaises(Exception):
            ClinicalFact(
                id="f1", field="medications", value="aspirin",
                source=FactSource.TRANSCRIPT, verification=FactVerification.PATIENT_STATED, quote=None,
            )

    def test_unknown_specialty_rejected(self):
        with self.assertRaises(Exception):
            SpecialistAssessment(specialty="kardiyoloji", summary="deneme")

    def test_known_specialty_accepted(self):
        assessment = SpecialistAssessment(specialty="oral_medicine", summary="ok")
        self.assertEqual(assessment.status, AssessmentStatus.UNCERTAIN)

    def test_specialty_registry_extension_ai_motor_20(self):
        """[AI-MOTOR 00 kararı] Ekip 20 registry'sinin 20 anahtarının TAMAMI kanonik.

        Kanonik küme 13 dental_rag anahtarından 23'e genişletildi (9 ek uzmanlık
        + public_health/dental_public_health alias çifti). Adaptörün alan-uyumlu
        yedek-fallback'i artık tetiklenmemelidir.
        """
        from app.clinical_evidence_bundle import SPECIALTY_KEYS as keys
        from app.specialists.registry import SPECIALTIES as registry_20
        self.assertTrue(set(registry_20).issubset(keys),
                        f"Registry eksik kaldı: {sorted(set(registry_20) - keys)}")
        for specialty in ("implantology", "laser_dentistry", "forensic_dentistry",
                          "general_dentistry", "public_health", "surgical_disease"):
            assessment = SpecialistAssessment(specialty=specialty, summary="kanonik")
            self.assertEqual(assessment.specialty, specialty)
        # dental_rag 13 kaynak anahtarın hiçbiri düşürüldü mı?
        for specialty in ("dental_anesthesiology", "oral_medicine", "orofacial_pain",
                          "dental_public_health", "endodontics", "oral_diagnosis_radiology",
                          "oral_pathology", "oral_surgery", "orthodontics", "pedodontics",
                          "periodontology", "prosthodontics", "restorative"):
            self.assertIn(specialty, keys)

    def test_specialty_adaptor_canonical_mode_no_fallback(self):
        """Ekip 20 adaptörü KANONİK modda; yedek shim'e düşmez."""
        from app.specialists import clinical_evidence as ce
        from app.specialists.clinical_evidence import canonical_specialty_key
        self.assertTrue(ce.CANONICAL_CONTRACT)
        self.assertEqual(canonical_specialty_key("public_health"), "dental_public_health")
        self.assertEqual(canonical_specialty_key("endodontics"), "endodontics")

    def test_specialist_evidence_must_reference_literature(self):
        with self.assertRaises(Exception):
            _base_bundle(specialists=[{
                "specialty": "oral_medicine",
                "summary": "Kaynaksız iddia",
                "evidence": [{"source_id": "olmayan-kaynak", "source_quote": "alinti"}],
            }])

    def test_abstain_requires_reason_and_no_candidates(self):
        with self.assertRaises(Exception):
            EngineResult(status="abstain", abstain_reason=None)
        with self.assertRaises(Exception):
            EngineResult(status="abstain", abstain_reason="kanıt yok", candidates=[{
                "description": "yine de aday", "status": "uncertain",
            }])

    def test_physician_review_cannot_be_disabled(self):
        with self.assertRaises(Exception):
            EngineResult(status="support", physician_review_required=False)

    def test_vision_evidence_contract(self):
        vision = _base_bundle().vision[0]
        self.assertTrue(vision.candidate_only)
        self.assertEqual(vision.review_state, VisionReviewState.UNREVIEWED)
        self.assertFalse(vision.is_clinician_confirmed)
        self.assertEqual(vision.model_version, "vision-findings9-v1")
        with self.assertRaises(Exception):
            VisionEvidence(image_type="PANORAMIC", finding_code="x", model_version="v1", bbox=[1, 2, 3])

    def test_duplicate_fact_id_rejected(self):
        base = _base_bundle()
        dup = json.loads(json.dumps(base.model_dump(mode="json")))
        dup["facts"].append(dict(dup["facts"][0]))
        with self.assertRaises(Exception):
            parse_bundle(dup)

    def test_candidate_reference_must_exist(self):
        base = _base_bundle()
        payload = base.model_dump(mode="json")
        payload["engine_result"]["candidates"][0]["supported_by"].append("fact-olmayan")
        with self.assertRaises(Exception):
            parse_bundle(payload)

    def test_confidence_bounds(self):
        with self.assertRaises(Exception):
            ClinicalFact(id="f", field="pain", value="kesin", confidence=1.5)
        fact = ClinicalFact(id="f", field="pain", value="olası", confidence=0.9,
                            verification=FactVerification.MODEL_GENERATED)
        self.assertEqual(fact.verification, FactVerification.MODEL_GENERATED)

    def test_abstain_specialist_cannot_carry_evidence(self):
        with self.assertRaises(Exception):
            SpecialistAssessment(
                specialty="endodontics", status="abstain",
                evidence=[EvidenceUnit(source_id="src-1", source_quote="alinti")],
            )

    def test_patient_context_has_no_identity_fields(self):
        fields = PatientContext.model_fields
        for forbidden in ("first_name", "last_name", "phone", "identity", "tc", "address", "email"):
            self.assertNotIn(forbidden, fields, "PatientContext kimlik alanı içeremez")

    def test_literature_clinical_use_flag(self):
        literature = LiteratureEvidence(source_id="s", clinical_use=False)
        self.assertFalse(literature.usable_for_clinical_use)
        self.assertEqual(literature.evidence_level, EvidenceLevel.UNKNOWN)

    def test_resource_trace_cost_and_fallbacks(self):
        trace = ResourceTrace(calls=[
            ProviderCall(provider="gemini", model="m", purpose="p", fallback=True, estimated_cost_usd=0.0012),
            ProviderCall(provider="claude", model="m", purpose="p", estimated_cost_usd=0.02),
        ])
        self.assertEqual(trace.fallback_count, 1)
        self.assertEqual(trace.estimated_cost_usd, 0.0212)


if __name__ == "__main__":
    unittest.main()
