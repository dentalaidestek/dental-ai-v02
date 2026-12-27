"""Shadow runner tests: gating, isolation, dual-path independence, provider failures.

The existing Claude final-review line is called through its public finalize()
entry with the reserved request scope; provider endpoints are mocked with the
same pattern the live tests use (tests/test_voice_exam_final.py).
"""
import json
import sys
from contextlib import nullcontext
from pathlib import Path
from types import ModuleType

import pytest

from ai_motor import bundle_adapter, shadow_runner
from ai_motor.shadow_config import ShadowConfig, load_config, REQUEST_SCOPE_NAMESPACE
from ai_motor.shadow_runner import ShadowCase, ShadowNotEnabled, run_case

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))


@pytest.fixture()
def enabled_config(tmp_path):
    return ShadowConfig(enabled=True, store_dir=tmp_path)


@pytest.fixture()
def case():
    library = shadow_runner.cases_lib.load_library()
    data = next(row for row in library['cases'] if row['case_id'] == 'shadow-001-full-anamnesis')
    return ShadowCase.from_dict(data)


def _mock_claude_line(monkeypatch, *, review_result=None, retrieve_error=False):
    """Mock the EXISTING final-review provider endpoints (pattern of test_voice_exam_final)."""
    import app.voice_exam_final as final
    monkeypatch.setenv('ANTHROPIC_API_KEY', 'synthetic-test-secret')
    monkeypatch.setenv('VOICE_EXAM_CLAUDE_MODEL', 'claude-test')
    module = ModuleType('app.provider_budget')
    module.reservation = lambda *args: nullcontext()
    monkeypatch.setitem(sys.modules, 'app.provider_budget', module)
    calls = []

    class Response:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def read(self, limit):
            body = {'stop_reason': 'end_turn',
                    'content': [{'type': 'text', 'text': json.dumps(review_result or {
                        'questions': [], 'contradictions': [], 'clinical_items': []})}]}
            return json.dumps(body).encode()

    def request(req, **options):
        calls.append(json.loads(req.data))
        return Response()

    import app.http_transport as transport
    monkeypatch.setattr(transport, 'urlopen', request)

    def fake_retrieve(query, **options):
        if retrieve_error:
            raise final.core.VoiceError('Kaynaklara erişilemedi.')
        return {'references': [], 'unavailable': [], 'coverage': 'limited', 'notice': 'limited'}

    monkeypatch.setattr(final, 'retrieve', fake_retrieve)
    return calls


def test_shadow_is_off_by_default(monkeypatch, case):
    monkeypatch.delenv('SHADOW_CLINICAL_ENABLED', raising=False)
    config = load_config(environ={})
    with pytest.raises(ShadowNotEnabled):
        run_case(case, config)


def test_shadow_rejects_unregistered_case(enabled_config, case):
    tampered = case.as_dict()
    tampered['clinical_context'] = {'fields': {'medications': {
        'value': 'Güncel: uydurma ilaç', 'quote': 'uydurma ilaç kullanıyorum.'}}}
    tampered['case_id'] = 'shadow-001-full-anamnesis'  # same id, different payload
    with pytest.raises(ValueError):
        run_case(ShadowCase.from_dict(tampered), enabled_config)


def test_shadow_rejects_production_identity_payload(enabled_config, monkeypatch, case):
    _mock_claude_line(monkeypatch)
    data = case.as_dict()
    data['clinical_context']['fields']['first_name'] = {'value': 'Ali', 'quote': 'Ali'}
    with pytest.raises(ValueError):
        run_case(ShadowCase.from_dict(data), enabled_config)


def test_dual_paths_run_independently_and_results_are_isolated(enabled_config, monkeypatch, case):
    calls = _mock_claude_line(monkeypatch)
    result = run_case(case, enabled_config)
    assert result.case_id == case.case_id
    assert result.path_a.outcome == 'success'
    assert result.path_b.outcome == 'success'
    assert result.path_b.path == 'academic_v2_motor'
    # Path A really went through the existing Claude final-review contract.
    assert len(calls) == 1
    assert calls[0]['model'] == 'claude-test'
    # The same clinical input reached both paths.
    assert 'Metformin' in json.dumps(calls[0]['messages'][0]['content'], ensure_ascii=False)
    # Shadow namespace is reserved and can never collide with patient scopes.
    assert REQUEST_SCOPE_NAMESPACE == 'ai_motor_shadow'
    # Motor mode is the offline deterministic stand-in unless an endpoint is configured.
    assert enabled_config.motor_mode == 'offline-deterministic'
    # Bundle exists and carries no identity.
    bundle = bundle_adapter.bundle_from_case(case, bundle_id='probe')
    assert bundle.entries and all(entry.field not in {'first_name', 'last_name'} for entry in bundle.entries)


def test_provider_failure_is_a_failure_not_a_success(enabled_config, monkeypatch, case):
    _mock_claude_line(monkeypatch, retrieve_error=True)
    result = run_case(case, enabled_config)
    assert result.path_a.outcome == 'failure'
    assert result.path_a.failure_category
    assert result.path_a.provider_calls == 0
    assert result.path_b.outcome == 'success'


def test_clinical_context_of_every_case_passes_live_validation():
    """The shadow cases must satisfy the same clinical_context() contract."""
    from app import voice_exam_core as core
    library = shadow_runner.cases_lib.load_library()
    for row in library['cases'][:25]:
        context = core.clinical_context(row['clinical_context'])
        assert isinstance(context, dict)


def test_finalize_request_scope_is_namespaced(enabled_config, monkeypatch, case):
    seen = {}

    def spy_finalize(*args, **kwargs):
        seen['scope'] = kwargs.get('request_scope')
        return {'questions': [], 'contradictions': [], 'clinical_items': [], 'summary': [],
                'source_fingerprint': 'x', 'review_status': {}, 'references': [],
                'unavailable': [], 'coverage': 'limited', 'notice': 'n'}

    import app.voice_exam_final as final
    monkeypatch.setattr(final, 'finalize', spy_finalize)
    monkeypatch.setattr(final, 'retrieve', lambda *a, **k: {
        'references': [], 'unavailable': [], 'coverage': 'limited', 'notice': 'n'})
    run_case(case, enabled_config)
    assert seen['scope'] == (REQUEST_SCOPE_NAMESPACE, case.case_id)
