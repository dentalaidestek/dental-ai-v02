"""Safety tests: write boundaries, PHI guards and report redaction."""
from pathlib import Path

import pytest

from ai_motor import safety
from ai_motor.shadow_config import REQUEST_SCOPE_NAMESPACE
from ai_motor.store import new_run_id, write_run_report


def test_forbidden_identity_keys_are_detected():
    payload = {'patient_id': 12, 'clinical': {'note': 'ağrı'}}
    hits = safety.scan_payload(payload)
    assert hits == ['"patient_id":']
    assert safety.scan_payload({'note': 'ağrı'}) == []


def test_case_with_identity_is_refused():
    class FakeCase:
        def __init__(self):
            self.payload = {'patient_id': 3}

        def model_dump(self):
            return self.payload

    with pytest.raises(ValueError):
        safety.assert_case_is_safe(FakeCase())


def test_case_with_audio_is_refused():
    with pytest.raises(ValueError):
        safety.assert_case_is_safe({'audio_base64': 'AAAA'})


def test_store_path_is_restricted(tmp_path):
    inside = tmp_path / 'runs'
    with pytest.raises(ValueError):
        safety.assert_store_path(inside, Path('/tmp/escape.json'))
    with pytest.raises(ValueError):
        safety.assert_store_path(inside, inside.parent / 'other.json')
    safety.assert_store_path(inside, inside / 'run-1.json')  # in-bounds is allowed


def test_request_scope_guard():
    safety.guard_shadow_request_scope((REQUEST_SCOPE_NAMESPACE, 'case-1'))
    with pytest.raises(ValueError):
        safety.guard_shadow_request_scope((42, 7))
    with pytest.raises(ValueError):
        safety.guard_shadow_request_scope('not-a-tuple')


def test_report_text_redaction_removes_direct_identifiers():
    text = 'Hasta ahmet.yilmaz@example.com 05321234567 ve 12345678901 idi; Metformin 1000 mg aldı.'
    redacted = safety.redact_report_text(text)
    assert 'ahmet.yilmaz' not in redacted
    assert '05321234567' not in redacted
    assert '12345678901' not in redacted
    assert 'Metformin 1000 mg' in redacted  # clinical values survive


def test_run_report_write_and_redaction(tmp_path):
    report = {'case_id': 'x', 'note': 'tc 12345678901; Metformin 5 mg'}
    path = write_run_report(tmp_path, new_run_id(), report)
    assert path.exists()
    written = path.read_text(encoding='utf-8')
    assert '12345678901' not in written
    assert 'Metformin 5 mg' in written


def test_run_id_is_opaque_and_bounded(tmp_path):
    run_id = new_run_id()
    assert run_id.startswith('run-')
    with pytest.raises(ValueError):
        write_run_report(tmp_path, '../escape', {'x': 1})
    with pytest.raises(ValueError):
        write_run_report(tmp_path, 'run with space', {'x': 1})
    write_run_report(tmp_path, 'run-valid-1', {'x': 1})  # in-bounds accepted


def test_shadow_never_imports_write_paths():
    """The live clinical write path must not be loaded by the shadow layer."""
    loaded = safety.assert_no_write_modules()
    assert loaded == []
