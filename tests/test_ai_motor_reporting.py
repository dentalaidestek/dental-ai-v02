"""Reporting tests: attempts, failures, honest cost accounting."""
import json

import pytest

from ai_motor.reporting import build_report, estimate_cost, load_cost_table, save_report
from ai_motor.shadow_config import ShadowConfig


def _run_payload():
    return {
        'run_id': 'shadow-test-run',
        'library_version': 'synthetic-shadow-cases/1.0',
        'motor_mode': 'offline-deterministic',
        'case_count': 2,
        'cases': [
            {'case_id': 'case-a',
             'path_a': {'path': 'claude_final', 'outcome': 'success', 'failure_category': '',
                        'latency_ms': 210.5, 'provider_calls': 1, 'token_usage': {},
                        'clinical_info_preserved': 1.0, 'anamnesis_coverage': 0.57,
                        'medication_detail_accuracy': 1.0},
             'path_b': {'path': 'academic_v2_motor', 'outcome': 'success', 'failure_category': '',
                        'latency_ms': 4.2, 'provider_calls': 0, 'token_usage': {},
                        'clinical_info_preserved': 1.0}},
            {'case_id': 'case-b',
             'path_a': {'path': 'claude_final', 'outcome': 'failure', 'failure_category': 'configuration',
                        'latency_ms': 0.0, 'provider_calls': 0, 'token_usage': {}},
             'path_b': {'path': 'academic_v2_motor', 'outcome': 'failure', 'failure_category': 'http_503',
                        'latency_ms': 0.0, 'provider_calls': 0, 'token_usage': {}}},
        ],
        'aggregate': {},
    }


def test_report_counts_real_attempts_and_failures(tmp_path):
    config = ShadowConfig(enabled=True, store_dir=tmp_path)
    report = build_report(_run_payload(), config)
    assert report.case_count == 2
    attempts = {(row.path, row.outcome) for row in report.attempts}
    assert ('claude_final', 'success') in attempts
    assert ('claude_final', 'failure') in attempts
    assert ('academic_v2_motor', 'failure') in attempts
    failures = [row for row in report.attempts if row.outcome != 'success']
    assert {row.failure_category for row in failures} == {'configuration', 'http_503'}


def test_aggregate_never_treats_failures_as_success():
    config = ShadowConfig(enabled=True)
    payload = _run_payload()
    payload['aggregate'] = {
        'claude_final': {'attempts': 2, 'successful_attempts': 1, 'failed_attempts': 1,
                         'failure_categories': ['configuration']},
        'academic_v2_motor': {'attempts': 2, 'successful_attempts': 1, 'failed_attempts': 1,
                              'failure_categories': ['http_503']}}
    report = build_report(payload, config)
    assert report.aggregate['claude_final']['failed_attempts'] == 1
    assert 'configuration' in report.aggregate['claude_final']['failure_categories']


def test_cost_is_not_invented_without_a_table():
    estimate = estimate_cost({'claude_final': {'total_provider_calls': 3}}, {})
    assert estimate['status'] == 'not_computed_no_cost_table'


def test_cost_computed_only_from_supplied_table():
    table = {'anthropic_per_call': 0.01, 'academic_v2_per_call': 0.002}
    estimate = estimate_cost({'claude_final': {'total_provider_calls': 3, 'token_usage_total': {}},
                               'academic_v2_motor': {'successful_attempts': 2}}, table)
    assert estimate['status'] == 'computed_with_supplied_table'
    values = estimate['values']
    assert values['claude_final_calls_cost'] == 0.03
    assert values['academic_v2_calls_cost'] == 0.004


def test_load_cost_table_rejects_unknown_units(tmp_path):
    path = tmp_path / 'cost.json'
    path.write_text(json.dumps({'gold_per_gram': 12.5}), encoding='utf-8')
    with pytest.raises(ValueError):
        load_cost_table(path)


def test_save_report_writes_redacted_json(tmp_path):
    config = ShadowConfig(enabled=True, store_dir=tmp_path)
    report = build_report(_run_payload(), config)
    target = save_report(report, config)
    assert target.exists()
    text = target.read_text(encoding='utf-8')
    data = json.loads(text)
    assert data['case_count'] == 2
    assert data['notes']
    assert data['speaker_attribution_disclaimer']


def test_report_notes_state_hard_safety_facts():
    config = ShadowConfig(enabled=True)
    report = build_report(_run_payload(), config)
    joined = ' '.join(report.notes)
    assert 'kullanıcıya gösterilmez' in joined
    assert 'Provider hatası başarı sayılmaz' in joined
    assert 'sentetik draft' in joined
    assert 'insan hekim onayı yoktur' in joined
