"""Independent dual-path shadow evaluation runner (team 30 core deliverable).

For one registered synthetic case the runner submits the SAME anonymized /
synthetic clinical input to two fully independent evaluation paths:

  Path A — the existing Claude final-review line, unchanged:
           app.voice_exam_final.finalize(context, insights, uncertain,
                                         conversation_text, request_scope).
           request_scope is namespaced to ('ai_motor_shadow', case_id); it can
           never collide with a real (user.id, patient_id) scope.

  Path B — the Academic V2 specialist motor through ai_motor.academic_adapter
           (HTTP endpoint when configured; deterministic offline stand-in
           otherwise).

Both results are kept separately, normalized into ClinicalEvidenceBundle
form, compared with the 12 clinical metrics and reported.

HARD SAFETY INVARIANTS (enforced in code, verified by tests):
- Shadow is OFF unless SHADOW_CLINICAL_ENABLED=1.
- Only registered synthetic cases may enter; production user data cannot be
  copied silently into the shadow path.
- Path results are never shown to users, never written to patient records,
  tooth charts or treatment plans; only opaque JSON artifacts are stored.
- Provider failures are recorded as failures, never as successes.
- The existing Claude provider contract, Gemini STT and source research are
  untouched: the runner only CALLS finalize, it never modifies it.
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Callable

from ai_motor import bundle_adapter, safety
from ai_motor.academic_adapter import (MotorUnavailable, SpecialistEvaluationResult,
                                       build_specialist_request, evaluate_offline,
                                       evaluate_over_http)
from ai_motor.comparison import (CaseExpectations, PathEvaluation, PathMetrics,
                                 compute_path_metrics, path_from_claude_final,
                                 path_from_motor)
from ai_motor.contracts import ClinicalEvidenceBundle
from ai_motor.shadow_config import REQUEST_SCOPE_NAMESPACE, ShadowConfig
from ai_motor import synthetic_cases as cases_lib


@dataclass
class ShadowCaseResult:
    case_id: str
    path_a: PathMetrics
    path_b: PathMetrics
    bundle_entries: int = 0
    attempts: dict = field(default_factory=dict)

    def to_json(self) -> dict:
        return {'case_id': self.case_id,
                'bundle_entries': self.bundle_entries,
                'attempts': self.attempts,
                'path_a': vars(self.path_a),
                'path_b': vars(self.path_b)}


class ShadowNotEnabled(RuntimeError):
    """Raised when any shadow API is called while the mode is disabled."""


def assert_enabled(config: ShadowConfig) -> None:
    if not config.enabled:
        raise ShadowNotEnabled('Gölge kiplik kapalı; SHADOW_CLINICAL_ENABLED=1 olmadan çalışmaz.')


def _run_claude_final(case, config: ShadowConfig) -> tuple[dict | None, str, float, int, dict]:
    """Path A: call the EXISTING Claude final-review line unchanged."""
    from app.voice_exam_final import finalize
    from app import voice_exam_core as core
    started = time.perf_counter()
    provider_calls = 0
    try:
        output = finalize(dict(case.clinical_context), [], '',
                          conversation_text=case.transcript_text,
                          request_scope=(REQUEST_SCOPE_NAMESPACE, case.case_id))
        latency = (time.perf_counter() - started) * 1000
        provider_calls = 1
        research_usage = output.get('research_usage', {}) if isinstance(output, dict) else {}
        return output, 'success', latency, provider_calls, dict(research_usage or {})
    except core.VoiceError as exc:
        category = 'configuration' if 'yapılandırma' in str(exc) else 'provider_or_validation'
        return None, category, (time.perf_counter() - started) * 1000, 0, {}
    except Exception:
        return None, 'unexpected', (time.perf_counter() - started) * 1000, 0, {}


def _run_motor(case, bundle: ClinicalEvidenceBundle, config: ShadowConfig) -> SpecialistEvaluationResult:
    """Path B: Academic V2 motor (HTTP or offline deterministic stand-in)."""
    request = build_specialist_request(bundle, transcript=case.transcript_text)
    if config.academic_v2_url:
        return evaluate_over_http(request, url=config.academic_v2_url,
                                  token=config.academic_v2_token, timeout=config.http_timeout)
    return evaluate_offline(request)


def run_case(case, config: ShadowConfig) -> ShadowCaseResult:
    """Run both independent paths for one registered synthetic case."""
    assert_enabled(config)
    registry = cases_lib.load_registry()
    if not cases_lib.case_is_registered(case.as_dict(), registry):
        raise ValueError('Vaka sentetik kayıt defterinde değil; gölge çalıştırılamaz.')
    safety.assert_case_is_safe(case)
    safety.guard_shadow_request_scope((REQUEST_SCOPE_NAMESPACE, case.case_id))

    bundle = bundle_adapter.bundle_from_case(case, bundle_id='bundle-' + case.case_id)
    # Path A — the existing Claude final-review line. Its preserved clinical
    # content is the extraction passthrough (summary) plus the final review
    # output, so the path-A evaluation combines the extraction-derived bundle
    # with the final-review bundle: the full existing system, unchanged.
    output, outcome_a, latency_a, calls_a, usage_a = _run_claude_final(case, config)
    if outcome_a == 'success' and isinstance(output, dict):
        bundle_final = bundle_adapter.build_from_final_review(
            output, transcript=case.transcript_text,
            case_ref=case.case_id, bundle_id='final-' + case.case_id)
        from ai_motor.contracts import ClinicalEvidenceBundle
        bundle_a = ClinicalEvidenceBundle(
            bundle_id='claude-line-' + case.case_id, case_ref=case.case_id,
            deidentification='synthetic_only', generator='ai_motor.shadow_runner/path_a',
            entries=list(bundle.entries) + list(bundle_final.entries))
        evaluation_a = path_from_claude_final(output, bundle=bundle_a, latency_ms=latency_a,
                                              outcome='success', failure_category='',
                                              transcript=case.transcript_text,
                                              provider_calls=calls_a, research_usage=usage_a)
    else:
        evaluation_a = path_from_claude_final(None, bundle=None, latency_ms=latency_a,
                                              outcome='failure', failure_category=outcome_a,
                                              transcript=case.transcript_text)
    # Path B — Academic V2 motor.
    try:
        motor = _run_motor(case, bundle, config)
        evaluation_b = path_from_motor(motor, bundle=bundle)
    except MotorUnavailable as exc:
        motor = SpecialistEvaluationResult(ok=False, motor_mode=config.motor_mode,
                                            failure=str(exc))
        evaluation_b = path_from_motor(motor, bundle=None)

    expectations = CaseExpectations.from_case(case)
    metrics_a = compute_path_metrics(evaluation_a, expectations)
    metrics_b = compute_path_metrics(evaluation_b, expectations)
    attempts = {
        'claude_final': {'attempted': True, 'outcome': outcome_a, 'provider_calls': calls_a},
        'academic_v2_motor': {'attempted': True, 'outcome': 'success' if evaluation_b.outcome == 'success'
                              else 'failure', 'motor_mode': config.motor_mode},
    }
    return ShadowCaseResult(case_id=case.case_id, path_a=metrics_a, path_b=metrics_b,
                            bundle_entries=len(bundle.entries), attempts=attempts)


def run_library(config: ShadowConfig, *, case_filter: Callable[[str], bool] | None = None,
                limit: int | None = None) -> dict:
    """Run the shadow evaluation over the registered synthetic library."""
    assert_enabled(config)
    library = cases_lib.load_library()
    results = []
    for case_data in library['cases']:
        if case_filter and not case_filter(case_data['case_id']):
            continue
        results.append(run_case(ShadowCase.from_dict(case_data), config))
        if limit and len(results) >= limit:
            break
    metrics = [row for result in results for row in (result.path_a, result.path_b)]
    return {
        'run_id': None,  # filled by reporting
        'library_version': library['library_version'],
        'case_count': len(results),
        'cases': [result.to_json() for result in results],
        'aggregate': _aggregate_public(metrics),
    }


def _aggregate_public(metrics: list[PathMetrics]) -> dict:
    from ai_motor.comparison import aggregate
    return aggregate(metrics)


@dataclass
class ShadowCase:
    """Registered synthetic case payload (all drafts; no human approval)."""
    case_id: str
    label_status: str
    human_approval: bool
    library_version: str
    dialogue: list[dict]
    clinical_context: dict
    expected: dict
    vision_result: dict | None = None
    appointment_agreed: bool | None = None

    @classmethod
    def from_dict(cls, data: dict) -> 'ShadowCase':
        required = {'case_id', 'label_status', 'human_approval', 'library_version',
                    'dialogue', 'clinical_context', 'expected'}
        if not required <= set(data):
            raise ValueError('Sentetik vaka alanları eksik.')
        if data['label_status'] != 'draft' or data['human_approval'] is not False:
            raise ValueError('Vaka draft işaretli değil; insan onayı iddia edilemez.')
        return cls(case_id=data['case_id'], label_status=data['label_status'],
                   human_approval=data['human_approval'],
                   library_version=data['library_version'],
                   dialogue=list(data['dialogue']),
                   clinical_context=dict(data['clinical_context']),
                   expected=dict(data['expected']),
                   vision_result=data.get('vision_result'),
                   appointment_agreed=data.get('appointment_agreed'))

    @property
    def transcript_text(self) -> str:
        return '\n'.join(f"{row['speaker']}: {row['text']}" for row in self.dialogue)

    def as_dict(self) -> dict:
        return {'case_id': self.case_id, 'label_status': self.label_status,
                'human_approval': self.human_approval,
                'library_version': self.library_version,
                'dialogue': self.dialogue, 'clinical_context': self.clinical_context,
                'expected': self.expected, 'vision_result': self.vision_result,
                'appointment_agreed': self.appointment_agreed}
