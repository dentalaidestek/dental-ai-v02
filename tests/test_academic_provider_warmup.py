"""Isıtma sözleşmesi: olay-tetikli, tek seferlik/aralıklı, sessizce başarısız.

Canlı ölçüm (V53): servis açılışından sonraki ilk sağlayıcı çağrısı ~50 sn
soğuk ceza öder. Isıtma, kullanıcı sohbet ekranını açtığı GET'lerde arka
planda tetiklenir; yanıt gecikmesine etkisi sıfır olmalı, sağlayıcı hatası
kullanıcıya asla sızmamalı, boşta zamanlayıcı olmamalı.
"""
from pathlib import Path

from app.academic_provider_warmup import warm_from_user_event, _reset_for_tests
from app.study_provider import ProviderTarget


class _FakeProvider:
    """Isıtmanın kullandığı sağlayıcı yüzeyi; çağrıları kaydeder."""
    calls = []

    def __init__(self):
        self.api_key = 'test-key'
        self.timeout = None
        self.max_attempts = None
        self.response_schema = None

    def generate(self, **kwargs):
        _FakeProvider.calls.append({'model': kwargs.get('model'),
                                    'max_output_tokens': kwargs.get('max_output_tokens'),
                                    'schema': self.response_schema is not None,
                                    'timeout': self.timeout,
                                    'attempts': self.max_attempts})
        return '{}'


class _FailingProvider(_FakeProvider):
    def generate(self, **kwargs):
        raise RuntimeError('sağlayıcı düşük')


def _setup(monkeypatch, provider_cls=_FakeProvider, target=None):
    _reset_for_tests()
    _FakeProvider.calls = []
    monkeypatch.setattr('app.study_provider.GeminiStudyProvider', provider_cls)
    monkeypatch.setattr('app.academic_provider_config.academic_target',
                        lambda stage: target or ProviderTarget('gemini', 'gemini-test-model'))


def test_warmup_fires_once_per_interval(monkeypatch):
    _setup(monkeypatch)
    warm_from_user_event()
    warm_from_user_event()
    warm_from_user_event()
    assert len(_FakeProvider.calls) == 1
    _reset_for_tests()
    warm_from_user_event()
    assert len(_FakeProvider.calls) == 2


def test_warmup_uses_planner_route_with_tiny_output(monkeypatch):
    _setup(monkeypatch)
    warm_from_user_event()
    call = _FakeProvider.calls[0]
    assert call['model'] == 'gemini-test-model'
    # Isıtma minik kalır: tek deneme, sınırlı çıktı, planlayıcı şeması.
    assert call['max_output_tokens'] <= 256
    assert call['attempts'] == 1
    assert call['schema'] is True


def test_warmup_swallows_provider_failures(monkeypatch):
    _setup(monkeypatch, provider_cls=_FailingProvider)
    warm_from_user_event()  # fırlatmamalı
    assert _FakeProvider.calls == []


def test_warmup_requires_api_key(monkeypatch):
    _reset_for_tests()
    _FakeProvider.calls = []

    class _NoKeyProvider(_FakeProvider):
        def __init__(self):
            super().__init__()
            self.api_key = ''

    monkeypatch.setattr('app.study_provider.GeminiStudyProvider', _NoKeyProvider)
    monkeypatch.setattr('app.academic_provider_config.academic_target',
                        lambda stage: ProviderTarget('gemini', 'gemini-test-model'))
    warm_from_user_event()
    assert _FakeProvider.calls == []


def test_warmup_skips_unmeasured_providers(monkeypatch):
    _setup(monkeypatch, target=ProviderTarget('anthropic', 'claude-test'))
    warm_from_user_event()
    assert _FakeProvider.calls == []


def test_timeline_endpoint_queues_and_runs_the_warmup(monkeypatch):
    """Mobil timeline GET'i davranışsal olarak testi eder: görev kuyruğa
    girer ve Starlette onu çalıştırdığında sağlayıcı çağrısı yapılır."""
    from types import SimpleNamespace
    from fastapi import BackgroundTasks
    import app.main  # önce ana uygulama: döngüsel içe aktarmayı önler
    from app import mobile_academic_api

    _setup(monkeypatch)
    # Fonksiyon DB'ye girmeden önce görevi ekler; sonraki DB adımı patlar.
    monkeypatch.setattr('app.main.engine', SimpleNamespace(connect=None))
    tasks = BackgroundTasks()
    try:
        mobile_academic_api.timeline(course_id=1, before=None,
                                     background_tasks=tasks,
                                     user=SimpleNamespace(id=1, role='USER'))
    except Exception:
        pass  # DB bağlantısı yok — ısıtma görevi bundan bağımsız eklenmiş olmalı
    assert tasks.tasks, 'timeline ısıtma görevini kuyruğa eklemedi'
    for task in tasks.tasks:
        task.func(*task.args, **task.kwargs) if hasattr(task, 'func') else task.callable(*task.args, **task.kwargs)
    assert len(_FakeProvider.calls) == 1


def test_user_facing_gets_schedule_the_warmup():
    """Isıtma kullanıcı ekran GET'lerine bağlanır: mobil timeline (sohbet
    ekranı açılır) ve aktif çalışma yoklaması. Hazır olma yoklaması
    (index-status) sözleşme gereği görev planlamaz; boşta zamanlayıcı yok."""
    web = Path('app/main.py').read_text(encoding='utf-8')
    assert web.count('background_tasks.add_task(warm_from_user_event)') == 1
    start = web.index('def study_run_active')
    body = web[start:web.index('\n@app.', start)]
    assert 'warm_from_user_event' in body
    assert 'warm_from_user_event' not in web[web.index('def study_ai_index_status'):web.index('\n@app.', web.index('def study_ai_index_status'))]
    mobile = Path('app/mobile_academic_api.py').read_text(encoding='utf-8')
    start = mobile.index("def timeline(")
    body = mobile[start:mobile.index('\n@router.', start)]
    assert 'warm_from_user_event' in body
