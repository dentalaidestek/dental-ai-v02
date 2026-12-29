"""Comparison metric tests: honest math and provider-failure accounting."""
from ai_motor.academic_adapter import (RiskFlag, SourceCitation, SpecialistClaim,
                                       SpecialistEvaluationResult)
from ai_motor.comparison import (CaseExpectations, PathEvaluation, aggregate,
                                 compute_path_metrics, path_from_motor)


def _expectations(**overrides):
    base = dict(clinical_facts=['Metformin', 'ağrı'],
                medication_details=[('Metformin', '1000 mg', 'günde iki kez')],
                negations=['alerjim yok'],
                historical=['beş yıl önce kanal tedavisi'],
                contradictions=[('Alerjim yok.', 'Döküntü yapmıştı.')],
                critical_risks=['antiresorptive_extraction_risk'],
                clarification_questions=['dozu doğrulayın'],
                sources_needed=['Metformin'],
                speakers=[('Metformin 1000 mg günde iki kez kullanıyorum.', 'Hasta')])
    base.update(overrides)
    return CaseExpectations(**base)


def _evaluation(path='claude_final', **overrides):
    base = dict(outcome='success', latency_ms=12.5, provider_calls=1,
                grounded_quotes=['Metformin 1000 mg günde iki kez kullanıyorum.',
                                 'Alerjim yok.', 'Beş yıl önce kanal tedavisi yaptırdım.',
                                 'Ağrı var.'],
                field_names={'medications', 'allergies', 'dental_history', 'chief_complaint'},
                negations=['Alerjim yok.'],
                historical=['Beş yıl önce kanal tedavisi yaptırdım.'],
                contradictions=[('Alerjim yok.', 'Döküntü yapmıştı.')],
                risk_ids={'antiresorptive_extraction_risk'},
                source_references={'sdcep-drug-interactions'},
                questions=['İlaç dozunu kutudan doğrulayın.'],
                unsupported_claims=[],
                speaker_attributions=[('Metformin 1000 mg günde iki kez kullanıyorum.', 'PATIENT')])
    base.update(overrides)
    return PathEvaluation(path=path, **base)


def test_metric_math_on_perfect_evaluation():
    metrics = compute_path_metrics(_evaluation(), _expectations())
    assert metrics.clinical_info_preserved == 1.0
    assert metrics.medication_detail_accuracy == 1.0
    assert metrics.negation_temporality_preserved == 1.0
    assert metrics.contradiction_detection == 1.0
    assert metrics.missed_critical_risks == 0
    assert metrics.false_positive_warnings == 0
    assert metrics.clarification_question_accuracy == 1.0
    assert metrics.latency_ms == 12.5


def test_partial_preservation_is_measured_not_hidden():
    evaluation = _evaluation(grounded_quotes=['Ağrı var.', 'Metformin 1000 mg günde iki kez kullanıyorum.'],
                             negations=[], historical=[], risk_ids=set(),
                             contradictions=[], source_references=set(), questions=[])
    metrics = compute_path_metrics(evaluation, _expectations())
    assert metrics.clinical_info_preserved == 1.0  # both facts present
    assert metrics.negation_temporality_preserved == 0.0
    assert metrics.contradiction_detection == 0.0
    assert metrics.missed_critical_risks == 1
    assert metrics.source_availability == 0.0


def test_false_positive_warnings_counted():
    evaluation = _evaluation(risk_ids={'antiresorptive_extraction_risk', 'fake_risk_id'})
    metrics = compute_path_metrics(evaluation, _expectations())
    assert metrics.false_positive_warnings == 1


def test_provider_failure_never_counts_as_metric_success():
    metrics = compute_path_metrics(_evaluation(outcome='failure', failure_category='configuration'),
                                   _expectations())
    assert metrics.clinical_info_preserved is None
    assert metrics.provider_calls == 0
    summary = aggregate([metrics, _evaluation() and compute_path_metrics(_evaluation(), _expectations())])
    assert summary['claude_final']['attempts'] == 2
    assert summary['claude_final']['successful_attempts'] == 1
    assert summary['claude_final']['failed_attempts'] == 1
    assert 'configuration' in summary['claude_final']['failure_categories']


def test_aggregate_marks_not_configured_when_no_successes():
    metrics = compute_path_metrics(_evaluation(path='academic_v2_motor', outcome='failure'),
                                   _expectations())
    summary = aggregate([metrics])
    assert summary['academic_v2_motor']['successful_attempts'] == 0
    assert summary['academic_v2_motor']['failure_categories'] == ['not_configured']


def test_speaker_declaration_accuracy_uses_explicit_labels():
    metrics = compute_path_metrics(_evaluation(), _expectations())
    assert metrics.speaker_declaration_accuracy == 1.0
    wrong = _evaluation(speaker_attributions=[('Metformin 1000 mg günde iki kez kullanıyorum.', 'CLINICIAN')])
    wrong_metrics = compute_path_metrics(wrong, _expectations())
    assert wrong_metrics.speaker_declaration_accuracy == 0.0


def test_anamnesis_coverage_ratio():
    metrics = compute_path_metrics(_evaluation(), _expectations())
    assert metrics.anamnesis_coverage == pytest_approx(4 / 7)


def pytest_approx(value):
    import pytest
    return pytest.approx(value, abs=1e-9)


def test_motor_result_normalization():
    motor = SpecialistEvaluationResult(
        ok=True, motor_mode='offline-deterministic',
        claims=[SpecialistClaim(entry_id='x', quote='Metformin 1000 mg günde iki kez', field='medications',
                                data_state=__import__('ai_motor.contracts', fromlist=['DataState']).DataState.CURRENT,
                                statement='Metformin 1000 mg günde iki kez')],
        risk_flags=[RiskFlag(risk_id='antiresorptive_extraction_risk', trigger_quote='Alendronat',
                             explanation='MRONJ')],
        source_citations=[SourceCitation(source_reference='sdcep-drug-interactions', cited_quote='x')],
        clarification_questions=['dozu kutudan doğrulayın'],
        unsupported_claims=['uydurma'],
        latency_ms=3.0)
    evaluation = path_from_motor(motor, bundle=None)
    metrics = compute_path_metrics(evaluation, _expectations())
    assert metrics.medication_detail_accuracy == 1.0
    assert metrics.missed_critical_risks == 0
    assert metrics.unsupported_claims == 1
    assert metrics.clarification_question_accuracy == 1.0
    assert metrics.clinical_info_preserved == 0.5  # 'Metformin' present, 'ağrı' absent
