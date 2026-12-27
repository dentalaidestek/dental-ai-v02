"""[AI-MOTOR 00] Unified Clinical Engine orkestratör regresyonları (offline; sağlayıcı stub'lı)."""
import unittest

from app.clinical_evidence_bundle import (
    AssessmentStatus,
    ClinicalEvidenceBundle,
    ClinicalFact,
    ClinicalEntryKind,
    EncounterContext,
    FactVerification,
    LiteratureEvidence,
    PatientContext,
    VisionEvidence,
)
from app.unified_clinical_engine import (
    FEATURE_FLAG,
    LLMSpecialistAgent,
    MAX_SPECIALIST_CEILING,
    UnifiedClinicalEngine,
    detect_fact_contradictions,
    max_specialists_from_env,
    run_shadow,
    unified_engine_enabled,
)

PASSAGE = "Mikonazol oral jelin sistemik emilimi INR'yi belirgin artırabilir."


def _bundle(**overrides) -> ClinicalEvidenceBundle:
    payload = {
        "encounter": {"case_ref": "case-shadow01", "data_version": 2},
        "facts": [
            {
                "id": "fact-voice-medications",
                "field": "medications",
                "value": "Warfarin 5 mg günlük",
                "quote": "warfarin kullanıyorum",
                "verification": "patient_stated",
            },
            {
                "id": "fact-voice-plan",
                "field": "plan",
                "value": "Mikonazol ağız jeli planlandı",
                "quote": "mantar için jel vereceğiz",
                "verification": "clinician_verified",
            },
        ],
        "patient": {"age": 62},
        "vision": [
            {
                "image_type": "PANORAMIC", "finding_code": "periapical_radiolucency",
                "tooth_fdi": 36, "score": 0.62, "model_version": "vision-findings9-v1",
                "candidate_only": True,
            },
        ],
        "literature": [
            {
                "source_id": "s1", "title": "Warfarin-azol derlemesi",
                "passages": [PASSAGE], "evidence_level": "systematic_review", "clinical_use": True,
            },
        ],
    }
    payload.update(overrides)
    return ClinicalEvidenceBundle.model_validate(payload)


def _good_ask(prompt, schema):
    """Uzman ajanının 'doğru' ürettiği çıktı; alıntı pasajın İÇİNDEN birebir."""
    return {
        "status": "support",
        "summary": "Warfarin + planlı mikonazol jeli kombinasyonu INR izlemi gerektirebilir.",
        "evidence": [{"source_id": "s1", "source_quote": PASSAGE, "note": "derleme bulgusu"}],
        "supported_fact_ids": ["fact-voice-medications", "fact-voice-plan"],
        "questions": ["Son INR değeri kaç?"],
        "uncertainties": ["Jelin uygulama süresi bilinmiyor"],
        "contradictions": [],
    }


def _fabricating_ask(prompt, schema):
    """Kaynakta olmayan alıntı uydurursa motor reddetmeli."""
    return {
        "status": "support",
        "summary": "Kesin kontrendikasyon; tedavi iptal edilmeli.",
        "evidence": [{"source_id": "s1", "source_quote": "bu cümle kaynakta YOK"}],
        "supported_fact_ids": ["fact-yok"],
        "questions": [], "uncertainties": [], "contradictions": [],
    }


class FeatureFlagTests(unittest.TestCase):
    def test_flag_off_by_default(self):
        self.assertFalse(unified_engine_enabled(), "DENTAL_UNIFIED_ENGINE_ENABLED varsayılan KAPALI olmalı")
        self.assertEqual(FEATURE_FLAG, "DENTAL_UNIFIED_ENGINE_ENABLED")

    def test_specialist_ceiling_bounded(self):
        self.assertLessEqual(MAX_SPECIALIST_CEILING, 5, "20 uzman kuralı: üst sınır 5")
        self.assertLessEqual(max_specialists_from_env(), MAX_SPECIALIST_CEILING)


class EngineTests(unittest.TestCase):
    def test_non_fact_voice_entries_are_not_sent_to_specialist_agents(self):
        from app.clinical_evidence_bundle import SpecialistAssessment

        class CaptureAgent:
            specialty = "oral_medicine"

            def __init__(self):
                self.received_ids = []

            def assess(self, facts, vision, literature):
                self.received_ids = [fact.id for fact in facts]
                return SpecialistAssessment(
                    specialty=self.specialty, status="uncertain", summary=""
                )

        payload = _bundle().model_dump(mode="json")
        payload["facts"].extend([
            {
                "id": "risk-1", "field": "allergies",
                "value": "Anafilaksi riski hekim tarafından teyit edilmeli",
                "entry_kind": "RISK_FLAG", "speaker": "family",
                "data_state": "CURRENT", "verification": "model_generated",
            },
            {
                "id": "question-1", "field": "medications",
                "value": "Warfarin dozu nedir?",
                "entry_kind": "CLARIFICATION_QUESTION",
            },
        ])
        bundle = ClinicalEvidenceBundle.model_validate(payload)
        agent = CaptureAgent()
        engine = UnifiedClinicalEngine(specialist_agents=[agent])
        result = engine.assess_case(
            bundle, route={"ranked_specialties": [{"specialty": "oral_medicine"}]}
        )
        self.assertNotIn("risk-1", agent.received_ids)
        self.assertNotIn("question-1", agent.received_ids)
        self.assertIn("fact-voice-medications", agent.received_ids)
        self.assertTrue(any("Risk flag" in item for item in result.engine_result.warnings))
        self.assertIn("Warfarin dozu nedir?", result.engine_result.clarifying_questions)

    def test_specialist_prompt_preserves_voice_temporality_speaker_and_fdi(self):
        from app.clinical_evidence_bundle import (
            ClinicalDataState, ClinicalEntryKind, ClinicalUncertaintyLevel,
            ClinicalVerificationStatus, Speaker, SpeakerAttribution,
        )
        fact = ClinicalFact(
            id="voice-family-36", field="family_history",
            value="Ailemde diyabet öyküsü var", quote="Ailemde diyabet öyküsü var",
            speaker=Speaker.FAMILY, speaker_attribution=SpeakerAttribution.MODEL_INFERRED,
            data_state=ClinicalDataState.HISTORICAL, entry_kind=ClinicalEntryKind.FACT,
            fdi_tooth="36", timestamp="turn:17", source_reference="voice-source-36",
            provenance_note="transkript kaynaklı aile öyküsü",
            verification=FactVerification.MODEL_GENERATED,
            verification_status=ClinicalVerificationStatus.QUOTE_ANCHORED,
            uncertainty_level=ClinicalUncertaintyLevel.HIGH,
            uncertainty_note="konuşmacı bağımsız doğrulanmadı",
        )
        agent = LLMSpecialistAgent("oral_medicine", lambda prompt, schema: {})
        prompt = agent._build_prompt([fact], [], [])
        for expected in (
            "speaker=family", "speaker_attribution=MODEL_INFERRED",
            "data_state=HISTORICAL", "entry_kind=FACT", "FDI=36",
            "timestamp=turn:17", "source_reference=voice-source-36",
            "uncertainty_level=HIGH", "konuşmacı bağımsız doğrulanmadı",
        ):
            self.assertIn(expected, prompt)

    def test_specialist_prompt_preserves_voice_temporality_speaker_and_fdi(self):
        from app.clinical_evidence_bundle import (
            ClinicalDataState, ClinicalEntryKind, ClinicalUncertaintyLevel,
            ClinicalVerificationStatus, Speaker, SpeakerAttribution,
        )
        fact = ClinicalFact(
            id="voice-family-36", field="family_history",
            value="Ailemde diyabet öyküsü var", quote="Ailemde diyabet öyküsü var",
            speaker=Speaker.FAMILY, speaker_attribution=SpeakerAttribution.MODEL_INFERRED,
            data_state=ClinicalDataState.HISTORICAL, entry_kind=ClinicalEntryKind.FACT,
            fdi_tooth="36", timestamp="turn:17", source_reference="voice-source-36",
            provenance_note="transkript kaynaklı aile öyküsü",
            verification=FactVerification.MODEL_GENERATED,
            verification_status=ClinicalVerificationStatus.QUOTE_ANCHORED,
            uncertainty_level=ClinicalUncertaintyLevel.HIGH,
            uncertainty_note="konuşmacı bağımsız doğrulanmadı",
        )
        agent = LLMSpecialistAgent("oral_medicine", lambda prompt, schema: {})
        prompt = agent._build_prompt([fact], [], [])
        for expected in (
            "speaker=family", "speaker_attribution=MODEL_INFERRED",
            "data_state=HISTORICAL", "entry_kind=FACT", "FDI=36",
            "timestamp=turn:17", "source_reference=voice-source-36",
            "uncertainty_level=HIGH", "konuşmacı bağımsız doğrulanmadı",
        ):
            self.assertIn(expected, prompt)

    def test_orchestration_support_with_valid_evidence(self):
        engine = UnifiedClinicalEngine(
            retrieve_fn=lambda query: {"references": []},
            ask_fn=_good_ask,
        )
        result = engine.assess_case(_bundle(), route={"ranked_specialties": [{"specialty": "oral_medicine"}]})
        self.assertEqual(result.engine_result.status, "support")
        self.assertEqual(len(result.specialists), 1)
        specialist = result.specialists[0]
        self.assertEqual(specialist.status, AssessmentStatus.SUPPORT)
        self.assertEqual(specialist.evidence[0].source_id, "s1")
        self.assertEqual(result.engine_result.source_ids, ["s1"])
        self.assertIn("fact-voice-medications", result.engine_result.candidates[0].supported_by)
        self.assertTrue(result.engine_result.physician_review_required)
        self.assertGreaterEqual(result.resource_trace.provider_call_count, 2)  # 1 retrieval + 1 uzman
        self.assertIsNotNone(result.resource_trace.total_latency_ms)

    def test_fabricated_evidence_rejected_and_downgraded(self):
        engine = UnifiedClinicalEngine(ask_fn=_fabricating_ask)
        result = engine.assess_case(_bundle(), route={"ranked_specialties": [{"specialty": "oral_medicine"}]})
        specialist = result.specialists[0]
        self.assertEqual(len(specialist.evidence), 0, "Kaynakta olmayan alıntı kabul edilmez")
        self.assertNotEqual(specialist.status, AssessmentStatus.SUPPORT, "Dayanaksız support uncertain'a düşer")
        self.assertNotIn("fact-yok", specialist.supported_fact_ids, "Olmmayan olguya atıf temizlenir")
        self.assertEqual(result.engine_result.status, "uncertain")

    def test_single_retrieval_shared_across_specialists(self):
        calls = []

        def retrieve_fn(query):
            calls.append(query)
            return {"references": [
                {"id": "s2", "title": "Ek kaynak", "excerpts": ["Genel bilgi."], "clinical_use": True},
            ]}

        engine = UnifiedClinicalEngine(retrieve_fn=retrieve_fn, ask_fn=_good_ask)
        route = {"ranked_specialties": [
            {"specialty": "oral_medicine"}, {"specialty": "periodontology"}, {"specialty": "endodontics"},
        ]}
        result = engine.assess_case(_bundle(), route=route)
        self.assertEqual(len(calls), 1, "Retrieval vaka başına BİR kez çağrılır ve paylaşılır")
        source_ids = {item.source_id for item in result.literature}
        self.assertIn("s2", source_ids, "Getirilen kaynaklar bundle'a eklenir")
        self.assertEqual(len(result.specialists), 3)

    def test_specialist_count_capped(self):
        route = {"ranked_specialties": [
            {"specialty": key} for key in
            ("endodontics", "periodontology", "prosthodontics", "oral_medicine", "oral_surgery", "orthodontics")
        ]}
        engine = UnifiedClinicalEngine(ask_fn=_good_ask, max_specialists=99)
        result = engine.assess_case(_bundle(), route=route)
        self.assertLessEqual(len(result.specialists), MAX_SPECIALIST_CEILING)

    def test_retrieval_failure_is_bounded_fallback(self):
        def broken_retrieve(query):
            raise RuntimeError("provider down")

        engine = UnifiedClinicalEngine(retrieve_fn=broken_retrieve, ask_fn=_good_ask)
        result = engine.assess_case(_bundle(), route={"ranked_specialties": [{"specialty": "oral_medicine"}]})
        self.assertEqual(result.resource_trace.fallback_count, 1)
        self.assertEqual(result.engine_result.status, "support", "Var olan kaynaklarla değerlendirme sürer")

    def test_specialist_agent_failure_becomes_abstain(self):
        def broken_ask(prompt, schema):
            raise RuntimeError("LLM down")

        engine = UnifiedClinicalEngine(ask_fn=broken_ask)
        result = engine.assess_case(_bundle(), route={"ranked_specialties": [{"specialty": "oral_medicine"}]})
        self.assertEqual(result.specialists[0].status, AssessmentStatus.ABSTAIN)
        self.assertEqual(result.engine_result.status, "uncertain")
        self.assertTrue(any("güvenilir değerlendirme" in item for item in result.engine_result.missing_information))

    def test_no_agents_means_abstain(self):
        engine = UnifiedClinicalEngine()  # sağlayıcı yok: üretim yapmadan uzak durur
        result = engine.assess_case(_bundle())
        self.assertEqual(result.engine_result.status, "abstain")
        self.assertIsNotNone(result.engine_result.abstain_reason)
        self.assertEqual(len(result.engine_result.candidates), 0)

    def test_contradiction_detection(self):
        facts = [
            ClinicalFact(id="f1", field="pain", value="ağrım yok", negated=True,
                         verification=FactVerification.PATIENT_STATED, quote="ağrım yok"),
            ClinicalFact(id="f2", field="pain", value="canım yanıyordu",
                         verification=FactVerification.PATIENT_STATED, quote="canım yanıyordu"),
        ]
        contradictions = detect_fact_contradictions(facts)
        self.assertEqual(len(contradictions), 1)

    def test_contradictions_surface_as_warnings(self):
        payload = _bundle().model_dump(mode="json")
        payload["facts"].append({
            "id": "fact-voice-pain-neg",
            "field": "plan",
            "value": "Mikonazol planlanmadı",
            "negated": True,
            "verification": "patient_stated", "quote": "jel yok",
        })
        bundle = ClinicalEvidenceBundle.model_validate(payload)
        engine = UnifiedClinicalEngine(ask_fn=_good_ask)
        result = engine.assess_case(bundle, route={"ranked_specialties": [{"specialty": "oral_medicine"}]})
        self.assertTrue(any("Çelişkili beyan" in warning for warning in result.engine_result.warnings))

    def test_input_bundle_unchanged_and_revalidated(self):
        bundle = _bundle()
        before = bundle.model_dump(mode="json")
        engine = UnifiedClinicalEngine(ask_fn=_good_ask)
        engine.assess_case(bundle, route={"ranked_specialties": [{"specialty": "oral_medicine"}]})
        self.assertEqual(before, bundle.model_dump(mode="json"), "assess_case girdi bundle'ı değiştirmez")

    def test_engine_output_rejects_pii(self):
        def pii_ask(prompt, schema):
            return {
                "status": "uncertain",
                "summary": "Hasta telefonu 0532 123 45 67 aranarak doğrulanmalı.",
                "evidence": [], "questions": [], "uncertainties": [], "contradictions": [],
            }

        engine = UnifiedClinicalEngine(ask_fn=pii_ask)
        with self.assertRaises(Exception):
            engine.assess_case(_bundle(), route={"ranked_specialties": [{"specialty": "oral_medicine"}]})

    def test_llm_agent_unknown_specialty_rejected(self):
        with self.assertRaises(ValueError):
            LLMSpecialistAgent("kardiyoloji", _good_ask)


class ShadowRunTests(unittest.TestCase):
    def test_shadow_comparison_shapes(self):
        legacy = {
            "status": "FINAL", "most_likely": "Pulpit",
            "findings": ["a"], "treatment_options": ["Kanal tedavisi"],
            "treatment_cautions": [], "preferred_approach": "Kanal tedavisi", "differential": [],
        }
        claude = {
            "questions": [{"field": "medications", "text": "INR ne zaman?"}],
            "contradictions": [],
            "clinical_items": [{
                "source_id": "s1", "source_quote": PASSAGE,
                "patient_field": "medications", "patient_quote": "warfarin kullanıyorum",
                "consideration": "INR izlemi gündeme alınmalı.",
                "missing_information": "INR", "alternative": "",
            }],
        }
        report = run_shadow(
            _bundle(),
            legacy_result=legacy,
            claude_review=claude,
            route={"ranked_specialties": [{"specialty": "oral_medicine"}]},
            engine=UnifiedClinicalEngine(ask_fn=_good_ask),
        )
        self.assertEqual(report["case_ref"], "case-shadow01")
        self.assertEqual(report["legacy"]["source_count"], 0)
        self.assertEqual(report["claude"]["source_count"], 1)
        self.assertEqual(report["unified"]["source_count"], 1)
        self.assertTrue(report["unified"]["physician_review_required"])
        self.assertTrue(report["legacy"]["physician_review_required"])
        self.assertFalse(report["feature_flag_default"])
        bundle = report["bundle"]
        self.assertIsInstance(bundle, ClinicalEvidenceBundle)
        self.assertEqual(bundle.engine_result.status, "support")
        # Yeni motor çıktısında model/doğrulanmış ayrımı hala korunuyor
        self.assertEqual(len(bundle.verified_facts()), 2)
        self.assertEqual(len(bundle.model_generated_facts()), 0)


if __name__ == "__main__":
    unittest.main()
