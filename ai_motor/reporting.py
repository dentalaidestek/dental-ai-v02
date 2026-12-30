"""Shadow run reporting: latency, tokens, cost accounting and honest attempts.

Cost model (transparent, no invented prices):
- Latency per path is measured (ms) for every case.
- Provider call counts are recorded per path; a provider failure is an
  attempted call with a failure category, never a success.
- Token usage is reported when the path exposes it. The existing Claude
  final-review provider contract does not return token counts to callers (it
  logs them server-side and must remain untouched), so Path A reports the
  research usage fields finalize() already returns plus call counts, and the
  token capture limitation is stated explicitly instead of being faked.
- An indicative cost is computed ONLY when a unit price table is supplied by
  the operator (SHADOW_COST_TABLE path or explicit dict); by default the
  report contains measured quantities, not invented money.
"""
from __future__ import annotations

import json
import time
from dataclasses import dataclass, field
from pathlib import Path

from ai_motor import safety, store
from ai_motor.comparison import PathMetrics, aggregate
from ai_motor.shadow_config import ShadowConfig

MAX_ATTEMPT_ROWS = 500


@dataclass
class AttemptRecord:
    path: str
    case_id: str
    outcome: str
    failure_category: str = ''
    latency_ms: float = 0.0
    provider_calls: int = 0
    motor_mode: str = ''
    detail: str = ''

    def to_json(self) -> dict:
        return vars(self)


@dataclass
class RunReport:
    run_id: str
    created_at: str
    library_version: str
    case_count: int
    motor_mode: str
    attempts: list[AttemptRecord] = field(default_factory=list)
    metrics: list[PathMetrics] = field(default_factory=list)
    aggregate: dict = field(default_factory=dict)
    cost_table: dict = field(default_factory=dict)
    cost_estimate: dict = field(default_factory=dict)
    notes: list[str] = field(default_factory=list)

    def to_json(self) -> dict:
        return {
            'run_id': self.run_id,
            'created_at': self.created_at,
            'library_version': self.library_version,
            'case_count': self.case_count,
            'motor_mode': self.motor_mode,
            'attempts': [attempt.to_json() for attempt in self.attempts[:MAX_ATTEMPT_ROWS]],
            'attempt_count': len(self.attempts),
            'metrics': [vars(row) for row in self.metrics[:MAX_ATTEMPT_ROWS]],
            'aggregate': self.aggregate,
            'cost_table': self.cost_table,
            'cost_estimate': self.cost_estimate,
            'notes': self.notes,
            'speaker_attribution_disclaimer': 'Konuşmacı atfı MODEL_INFERRED; diarization doğrulaması yoktur.',
        }


def load_cost_table(path: str | Path | None) -> dict:
    """Optional operator-supplied unit prices; never invented."""
    if not path:
        return {}
    data = json.loads(Path(path).read_text(encoding='utf-8'))
    if not isinstance(data, dict) or set(data) - {'anthropic_per_call', 'academic_v2_per_call',
                                                   'anthropic_input_token', 'anthropic_output_token',
                                                   'academic_v2_input_token', 'academic_v2_output_token'}:
        raise ValueError('Maliyet tablosu bilinmeyen birimler içeriyor.')
    return {key: float(value) for key, value in data.items() if isinstance(value, (int, float))}


def estimate_cost(aggregate_summary: dict, cost_table: dict) -> dict:
    """Indicative cost from measured quantities and the supplied table."""
    if not cost_table:
        return {'status': 'not_computed_no_cost_table',
                'note': 'Birim fiyat tablosu verilmedi; yalnız ölçülen miktarlar raporlanır.'}
    estimate = {}
    claude = aggregate_summary.get('claude_final', {})
    motor = aggregate_summary.get('academic_v2_motor', {})
    if 'anthropic_per_call' in cost_table and 'total_provider_calls' in claude:
        estimate['claude_final_calls_cost'] = round(cost_table['anthropic_per_call'] * claude['total_provider_calls'], 4)
    for path, prefix in (('claude_final', 'anthropic'), ('academic_v2_motor', 'academic_v2')):
        usage = (claude if path == 'claude_final' else motor).get('token_usage_total', {})
        for direction in ('input', 'output'):
            key = f'{prefix}_{direction}_token'
            if key in cost_table and direction in usage:
                estimate[f'{path}_{direction}_token_cost'] = round(cost_table[key] * usage[direction], 4)
    if 'academic_v2_per_call' in cost_table and 'successful_attempts' in motor:
        estimate['academic_v2_calls_cost'] = round(cost_table['academic_v2_per_call'] * motor['successful_attempts'], 4)
    return {'status': 'computed_with_supplied_table', 'values': estimate}


def build_report(run_payload: dict, config: ShadowConfig, *, cost_table: dict | None = None) -> RunReport:
    notes = [
        'Gölge sonuçları kullanıcıya gösterilmez; hasta kaydına ve diş şemasına yazılmaz.',
        'Provider hatası başarı sayılmaz; başarısız denemeler kategorileriyle raporlanır.',
        'Path A token kullanımı: mevcut Claude sözleşmesi token döndürmez (değiştirilmedi); '
        'çağrı sayısı ve research_usage raporlanır.',
        'Tüm vakalar sentetik draft; insan hekim onayı yoktur ve iddia edilmez.',
    ]
    attempts = []
    for case_row in run_payload.get('cases', []):
        for path_key, path_name in (('path_a', 'claude_final'), ('path_b', 'academic_v2_motor')):
            path_row = case_row.get(path_key, {})
            attempts.append(AttemptRecord(
                path=path_name, case_id=case_row.get('case_id', ''),
                outcome=path_row.get('outcome', ''),
                failure_category=path_row.get('failure_category', ''),
                latency_ms=path_row.get('latency_ms') or 0.0,
                provider_calls=path_row.get('provider_calls', 0),
                motor_mode=run_payload.get('motor_mode', ''),
                detail=''))
    from ai_motor.comparison import PathMetrics
    metrics = []
    for case_row in run_payload.get('cases', []):
        for path_key in ('path_a', 'path_b'):
            row = dict(case_row.get(path_key, {}))
            row.setdefault('path', 'claude_final' if path_key == 'path_a' else 'academic_v2_motor')
            metrics.append(PathMetrics(
                path=row.get('path', ''), outcome=row.get('outcome', 'failure'),
                failure_category=row.get('failure_category', ''),
                clinical_info_preserved=row.get('clinical_info_preserved'),
                anamnesis_coverage=row.get('anamnesis_coverage'),
                speaker_declaration_accuracy=row.get('speaker_declaration_accuracy'),
                medication_detail_accuracy=row.get('medication_detail_accuracy'),
                negation_temporality_preserved=row.get('negation_temporality_preserved'),
                contradiction_detection=row.get('contradiction_detection'),
                source_availability=row.get('source_availability'),
                unsupported_claims=row.get('unsupported_claims', 0),
                missed_critical_risks=row.get('missed_critical_risks', 0),
                false_positive_warnings=row.get('false_positive_warnings', 0),
                clarification_question_accuracy=row.get('clarification_question_accuracy'),
                latency_ms=row.get('latency_ms'),
                token_usage=row.get('token_usage', {}),
                provider_calls=row.get('provider_calls', 0)))
    aggregate_summary = run_payload.get('aggregate') or aggregate(metrics)
    table = cost_table or {}
    return RunReport(
        run_id=run_payload.get('run_id') or store.new_run_id('shadow'),
        created_at=time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()),
        library_version=run_payload.get('library_version', ''),
        case_count=run_payload.get('case_count', 0),
        motor_mode=run_payload.get('motor_mode', config.motor_mode),
        attempts=attempts, metrics=metrics, aggregate=aggregate_summary,
        cost_table=table, cost_estimate=estimate_cost(aggregate_summary, table),
        notes=notes)


def save_report(report: RunReport, config: ShadowConfig) -> Path:
    return store.write_run_report(config.store_dir, report.run_id, report.to_json())
