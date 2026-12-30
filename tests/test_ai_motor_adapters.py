"""Vision (Kaggle) and Academic V2 adapter tests."""
import pytest

from ai_motor import vision_adapter
from ai_motor.academic_adapter import (MotorUnavailable, SpecialistEvaluationResult,
                                       build_specialist_request, evaluate_offline,
                                       evaluate_over_http)
from ai_motor.bundle_adapter import bundle_from_case
from ai_motor.contracts import UncertaintyLevel
from ai_motor.shadow_runner import ShadowCase
from ai_motor import synthetic_cases as cases_lib


def test_vision_result_validation_and_bundle():
    payload = {'model_version': 'kaggle-vision-2026.12',
               'findings': [{'fdi_tooth': '36', 'condition': 'derin çürük şüphesi',
                             'confidence': 0.82, 'state': 'CARIES'}]}
    bundle = vision_adapter.build_from_vision_result(payload, case_ref='case-v', bundle_id='b-v')
    assert len(bundle.entries) == 1
    entry = bundle.entries[0]
    assert entry.fdi_tooth == '36'
    assert entry.uncertainty_level == UncertaintyLevel.MEDIUM
    assert entry.quote is None  # vision has no conversation quote
    assert entry.provenance_note.startswith('Görsel analiz bulgusu')


def test_vision_result_rejects_invalid_fdi_and_unknown_fields():
    with pytest.raises(ValueError):
        vision_adapter.validate_vision_result({'model_version': 'v1',
                                               'findings': [{'fdi_tooth': '99', 'condition': 'x'}]})
    with pytest.raises(ValueError):
        vision_adapter.validate_vision_result({'model_version': 'v1', 'extra': 1})


def test_confidence_to_uncertainty_mapping():
    assert vision_adapter.uncertainty_from_confidence(0.95) == UncertaintyLevel.LOW
    assert vision_adapter.uncertainty_from_confidence(0.75) == UncertaintyLevel.MEDIUM
    assert vision_adapter.uncertainty_from_confidence(0.3) == UncertaintyLevel.HIGH
    with pytest.raises(ValueError):
        vision_adapter.uncertainty_from_confidence(1.5)


def _case(case_id):
    library = cases_lib.load_library()
    row = next(item for item in library['cases'] if item['case_id'] == case_id)
    return ShadowCase.from_dict(row)


def test_offline_motor_evaluates_bundle_with_expected_risks():
    case = _case('shadow-002-mronj-risk')
    bundle = bundle_from_case(case, bundle_id='b-2')
    request = build_specialist_request(bundle, transcript=case.transcript_text)
    result = evaluate_offline(request)
    assert result.ok and result.motor_mode == 'offline-deterministic'
    risk_ids = {flag.risk_id for flag in result.risk_flags}
    assert 'antiresorptive_extraction_risk' in risk_ids
    assert 'allergy_anesthetic_risk' in risk_ids
    assert any(claim.quote for claim in result.claims)


def test_offline_motor_does_not_invent_risks_for_plain_cases():
    case = _case('shadow-007-restoration-material')
    bundle = bundle_from_case(case, bundle_id='b-7')
    result = evaluate_offline(build_specialist_request(bundle, transcript=case.transcript_text))
    assert result.risk_flags == []


def test_http_motor_failure_is_never_success(monkeypatch):
    import urllib.request
    import urllib.error

    case = _case('shadow-001-full-anamnesis')
    bundle = bundle_from_case(case, bundle_id='b-1')
    request = build_specialist_request(bundle, transcript=case.transcript_text)

    class FailingHandler(urllib.request.HTTPSHandler):
        def https_open(self, req, **kwargs):
            raise urllib.error.HTTPError(req.full_url, 503, 'unavailable', {}, None)

    monkeypatch.setattr(urllib.request, '_opener', urllib.request.build_opener(FailingHandler))
    with pytest.raises(MotorUnavailable):
        evaluate_over_http(request, url='https://motor.invalid/evaluate', token='t')


def test_specialist_request_is_identity_free():
    case = _case('shadow-003-anticoagulant-risk')
    bundle = bundle_from_case(case, bundle_id='b-3')
    request = build_specialist_request(bundle, transcript=case.transcript_text)
    payload = request.to_payload()
    assert set(payload) == {'case_ref', 'contract_version', 'transcript', 'clinical_evidence_bundle'}
    import json
    text = json.dumps(payload, ensure_ascii=False)
    for forbidden in ('"patient_id"', '"owner_user_id"', '"first_name"'):
        assert forbidden not in text


def test_motor_result_json_roundtrip():
    result = SpecialistEvaluationResult(ok=True, motor_mode='offline-deterministic',
                                        clarification_questions=['x'])
    data = result.to_json()
    assert data['ok'] is True
    assert data['clarification_questions'] == ['x']
    assert data['motor_mode'] == 'offline-deterministic'
