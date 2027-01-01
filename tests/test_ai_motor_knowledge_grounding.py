"""TEK BİLGİ DEPOSU bağlama katmanı testleri (2027-01-01).

Sahip bulgusu: uçtan uca shadow (takip) testinde Path B (motor) kaynak
kullanılabilirliği 0.0 döndürüyordu — 114.563 birimlik depoya hiç
bağlanmıyordu. Bu testler bağlamanın gerçekten çalıştığını kanıtlar:
kaynaklı atıf, netleştirme sorusu, anamnez iskeleti, olumsuzlama/
zamansallık çıkarımı ve deterministik çelişki tespiti.
"""
import sys
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

from ai_motor import bundle_adapter
from ai_motor.academic_adapter import (  # noqa: E402
    SpecialistEvaluationResult,
    build_specialist_request,
    evaluate_offline,
)
from ai_motor.comparison import (  # noqa: E402
    CaseExpectations,
    compute_path_metrics,
    path_from_motor,
)
from ai_motor.shadow_runner import ShadowCase  # noqa: E402
from ai_motor import synthetic_cases as cases_lib  # noqa: E402


def _case(case_id):
    library = cases_lib.load_library()
    return ShadowCase.from_dict(
        next(c for c in library['cases'] if c['case_id'] == case_id))


def _evaluate(case):
    bundle = bundle_adapter.bundle_from_case(case, bundle_id='test')
    request = build_specialist_request(bundle, transcript=case.transcript_text)
    return evaluate_offline(request), bundle


class KnowledgeGroundingTests(unittest.TestCase):
    """Motor bilgiye ulaşıyor mu — kaynaklı atıf ve çıktı üretimi."""

    def test_motor_reaches_unified_store_with_real_sources(self):
        # Depo yoksa bu test sessiz geçmesin: repo kökünde knowledge_unified var.
        self.assertTrue((REPO / 'knowledge_unified').is_dir(),
                        'knowledge_unified deposu repo kökünde bulunmalı')
        case = _case('shadow-001-full-anamnesis')
        result, _ = _evaluate(case)
        self.assertTrue(result.ok)
        self.assertGreater(len(result.source_citations), 0,
                           'motor Tek Bilgi Deposu\'ndan en az bir kaynak atfı almalı')
        # atıflar gerçek dosya adları taşımalı (boş/kuralsız olamaz)
        for citation in result.source_citations:
            self.assertTrue(citation.source_reference.strip())
            self.assertTrue(citation.cited_quote.strip())

    def test_source_availability_metric_is_not_zero(self):
        case = _case('shadow-001-full-anamnesis')
        result, bundle = _evaluate(case)
        evaluation = path_from_motor(result, bundle=bundle)
        metrics = compute_path_metrics(evaluation, CaseExpectations.from_case(case))
        self.assertGreater(metrics.source_availability, 0.0)

    def test_anamnesis_skeleton_covers_all_seven_fields(self):
        case = _case('shadow-004-allergy-contradiction')
        result, _ = _evaluate(case)
        anamnesis = {'chief_complaint', 'medical_history', 'medications', 'allergies',
                     'dental_history', 'family_history', 'oral_habits'}
        fields = {claim.field for claim in result.claims}
        self.assertTrue(anamnesis <= fields,
                        f'anamnez iskeleti 7 alanı doldurmalı; eksik: {anamnesis - fields}')

    def test_clarification_questions_generated(self):
        case = _case('shadow-001-full-anamnesis')
        result, _ = _evaluate(case)
        joined = ' '.join(result.clarification_questions)
        self.assertIn('doz', joined.lower())
        self.assertIn('alerji', joined.lower())

    def test_contradiction_detection_between_allergy_and_plan(self):
        case = _case('shadow-004-allergy-contradiction')
        result, _ = _evaluate(case)
        self.assertTrue(result.contradictions)
        left, right = result.contradictions[0]
        self.assertIn('Penisilin alerjim var.', left)
        self.assertIn('penisilin', right.lower())

    def test_negation_and_historical_inference(self):
        case = _case('shadow-016-planned-drug')
        result, _ = _evaluate(case)
        negated = [c for c in result.claims if c.data_state.value == 'NEGATED']
        self.assertTrue(any('kullanmıyorum' in (c.quote or '') for c in negated),
                        '"ilaç kullanmıyorum" NEGATED çıkarılmalı')
        case = _case('shadow-001-full-anamnesis')
        result, _ = _evaluate(case)
        historical = [c.quote for c in result.claims if c.data_state.value == 'HISTORICAL']
        self.assertTrue(any('Beş yıl önce kanal tedavisi' in q for q in historical),
                        'zaman ifadesi + işlem normalizasyonu yapılmalı')

    def test_grounding_never_invents_risk_flags(self):
        """Bilgi deposu bağlaması risk bayrağı ÜRETMEZ (yanlış pozitif yok)."""
        case = _case('shadow-007-restoration-material')
        result, _ = _evaluate(case)
        self.assertEqual(result.risk_flags, [])

    def test_result_json_roundtrip_keeps_contradictions(self):
        result = SpecialistEvaluationResult(ok=True, motor_mode='offline-deterministic')
        result.contradictions = [('a', 'b')]
        data = result.to_json()
        self.assertEqual(data['contradictions'], [['a', 'b']])

    def test_graceful_fallback_without_knowledge_store(self):
        """Depo erişilemezse motor çökmez; eski davranışa düşer."""
        from ai_motor import academic_adapter as adapter
        original = adapter._KB_STATE.copy()
        try:
            adapter._KB_STATE.update({'tried': True, 'pack': None, 'routing': None})
            case = _case('shadow-001-full-anamnesis')
            result, _ = _evaluate(case)
            self.assertTrue(result.ok)
            self.assertTrue(result.claims)
        finally:
            adapter._KB_STATE.update(original)


if __name__ == '__main__':
    unittest.main()
