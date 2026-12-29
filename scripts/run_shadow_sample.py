"""Dev harness: run the shadow evaluation over the synthetic library (offline).

This harness exists ONLY for development evidence. It enables shadow mode in
this process, substitutes the Claude final-review provider endpoints with the
same synthetic mocks the live regression tests use (no real provider call is
made and no real provider result is claimed), runs both independent paths over
the registered synthetic cases and writes a real run report artifact.

Usage: python scripts/run_shadow_sample.py [case_limit]
"""
from __future__ import annotations

import json
import os
import sys
from contextlib import nullcontext
from pathlib import Path
from types import ModuleType

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))

os.environ['SHADOW_CLINICAL_ENABLED'] = '1'
os.environ.setdefault('ANTHROPIC_API_KEY', 'synthetic-dev-harness')
os.environ.setdefault('VOICE_EXAM_CLAUDE_MODEL', 'claude-dev-harness')

from ai_motor import reporting, shadow_runner
from ai_motor.shadow_config import load_config
from ai_motor.store import new_run_id


def _install_synthetic_provider(monkeypatch_like):
    """Same provider mocks as tests/test_voice_exam_final.py — dev only."""
    import app.voice_exam_final as final
    module = ModuleType('app.provider_budget')
    module.reservation = lambda *args: nullcontext()
    monkeypatch_like['app.provider_budget'] = module
    sys.modules['app.provider_budget'] = module

    class Response:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def read(self, limit):
            return json.dumps(body).encode()

    def fake_urlopen(req, **options):
        nonlocal body
        try:
            payload = json.loads(req.data)
            data = json.loads(payload['messages'][0]['content'])
            fields = data.get('clinical_fields', {})
            if fields:
                name, item = sorted(fields.items())[0]
                quote = (item.get('value') or item.get('evidence_quote') or '').split('\n')[0]
                question = {'field': name if name != 'conversation' else 'medications',
                            'quote': quote[:200], 'text': 'Dev harness: alan değerlendirmesi için netleştirme.'}
                body = {'stop_reason': 'end_turn',
                        'content': [{'type': 'text',
                                     'text': json.dumps({'questions': [question],
                                                         'contradictions': [], 'clinical_items': []})}]}
        except Exception:
            body = {'stop_reason': 'end_turn',
                    'content': [{'type': 'text', 'text': json.dumps(
                        {'questions': [], 'contradictions': [], 'clinical_items': []})}]}
        return Response()

    body = {'stop_reason': 'end_turn',
            'content': [{'type': 'text', 'text': json.dumps(
                {'questions': [], 'contradictions': [], 'clinical_items': []})}]}

    import app.http_transport as transport
    monkeypatch_like['transport.urlopen'] = transport.urlopen
    transport.urlopen = fake_urlopen
    monkeypatch_like['final.retrieve'] = final.retrieve
    final.retrieve = lambda *args, **kwargs: {
        'references': [], 'unavailable': [], 'coverage': 'limited', 'notice': 'synthetic-dev-harness'}
    return monkeypatch_like


def main() -> int:
    limit = int(sys.argv[1]) if len(sys.argv) > 1 else 0
    backup = {}
    try:
        _install_synthetic_provider(backup)
        config = load_config()
        assert config.enabled, 'SHADOW_CLINICAL_ENABLED=1 gerekli'
        run = shadow_runner.run_library(config, limit=limit or None)
        run['run_id'] = new_run_id('shadow-sample')
        run['motor_mode'] = config.motor_mode
        report = reporting.build_report(run, config)
        # Honesty marker: the provider endpoints in this harness are synthetic
        # mocks, so path-A latency/token numbers are harness timings, NOT real
        # provider measurements. The offline motor latency is real local compute.
        report.notes.append(
            'Bu koşu dev harness ile üretildi: Claude final sağlayıcı uçları sentetik '
            'mock ile değiştirildi; Path A gecikme/token değerleri gerçek sağlayıcı '
            'ölçümü DEĞİLDİR. Gerçek sağlayıcı ölçümleri için yapılandırılmış '
            'ortamda SHADOW çalıştırması gerekir.')
        target = reporting.save_report(report, config)
        print(f'run_id={report.run_id}')
        print(f'cases={report.case_count} attempts={len(report.attempts)}')
        print(json.dumps(report.aggregate, ensure_ascii=False, indent=2)[:2000])
        print(f'report={target}')
        return 0
    finally:
        import app.http_transport as transport
        import app.voice_exam_final as final
        if 'transport.urlopen' in backup:
            transport.urlopen = backup['transport.urlopen']
        if 'final.retrieve' in backup:
            final.retrieve = backup['final.retrieve']
        sys.modules.pop('app.provider_budget', None)


if __name__ == '__main__':
    raise SystemExit(main())
