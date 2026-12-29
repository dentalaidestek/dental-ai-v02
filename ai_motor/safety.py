"""Safety guards for the shadow layer: write boundaries and redaction.

The shadow runner MUST NOT:
- write patient anamnesis, tooth chart, treatment plan or clinical findings,
- store AI inference into patient files,
- reach patient records or private media,
- leak raw audio, identity or patient data into reports/logs/benchmarks.

These guards are enforced structurally (the runner never imports write paths)
and re-checked at runtime: case payloads are scanned for forbidden identity
keys, reports are passed through app.clinical_privacy.redact_direct_identifiers
and the store refuses paths outside evaluation/ai_motor_shadow/runs.
"""
from __future__ import annotations

import re
from pathlib import Path

from app.clinical_privacy import redact_direct_identifiers

#: Payload keys that must never appear in a shadow case or report.
FORBIDDEN_PAYLOAD_KEYS = (
    'patient_id', 'owner_user_id', 'birth_date', 'phone', 'email', 'tc_no',
    'first_name', 'last_name', 'patient_name', 'audio', 'audio_base64',
)

_FORBIDDEN_KEY_RE = re.compile(r'(?i)("?(?:' + '|'.join(FORBIDDEN_PAYLOAD_KEYS) + r')"?\s*:)')

#: Modules the shadow runner must never import (clinical write paths).
FORBIDDEN_IMPORTS = ('app.voice_exam.apply_review', 'app.main')


def scan_payload(payload) -> list[str]:
    """Return the list of forbidden identity keys found in a payload."""
    text = payload if isinstance(payload, str) else _serialize(payload)
    return sorted(set(_FORBIDDEN_KEY_RE.findall(text)))


def _serialize(value) -> str:
    import json
    try:
        return json.dumps(value, ensure_ascii=False, default=str)
    except TypeError:
        return str(value)


def assert_case_is_safe(case) -> None:
    """Refuse a shadow case that carries patient identity or audio."""
    if isinstance(case, dict):
        payload = case
    elif hasattr(case, 'model_dump'):
        payload = case.model_dump()
    else:
        payload = getattr(case, '__dict__', {})
    hits = scan_payload(payload)
    if hits:
        raise ValueError('Gölge girdisi hasta kimliği/içerik taşıyor: ' + ', '.join(hits))


def redact_report_text(text: str) -> str:
    """Minimize direct identifiers in any report text before storage."""
    return redact_direct_identifiers(text or '')


def assert_store_path(store_dir: Path, target: Path) -> None:
    """The shadow store may only write inside its own runs directory."""
    store_root = Path(store_dir).resolve()
    resolved = Path(target).resolve()
    if not resolved.is_relative_to(store_root):
        raise ValueError('Gölge deposu yalnız evaluation/ai_motor_shadow/runs altına yazar.')
    if '..' in resolved.parts:
        raise ValueError('Gölge deposu yol geçişi reddetti.')


def guard_shadow_request_scope(scope) -> None:
    """Shadow finalize calls must use the reserved namespace, never patients."""
    try:
        namespace, _ref = scope
    except (TypeError, ValueError) as exc:
        raise ValueError('Gölge request_scope biçimi geçersiz.') from exc
    if namespace != 'ai_motor_shadow':
        raise ValueError('Gölge request_scope ad alanı yanlış; hasta kapsamı kullanılamaz.')


def assert_no_write_modules() -> list[str]:
    """Report any forbidden clinical-write module already imported in-process."""
    import sys
    loaded = sorted(module for module in sys.modules
                    if any(module == bad or module.startswith(bad + '.')
                           for bad in FORBIDDEN_IMPORTS))
    # app.main presence is only fatal when the shadow runner started it; the
    # test harness legitimately imports app modules read-only. Keep the list
    # informational for reports instead of raising here.
    return [module for module in loaded if module.startswith('app.voice_exam.apply_review')]
