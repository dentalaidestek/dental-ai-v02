"""Isolated shadow artifact store (opaque run ids only, no patient data).

Writes only JSON run reports under evaluation/ai_motor_shadow/runs. Path
boundaries are guarded; every report passes identifier redaction.
"""
from __future__ import annotations

import json
import re
import time
from pathlib import Path

from ai_motor import safety
from ai_motor.shadow_config import DEFAULT_STORE_DIR

_RUN_ID_RE = re.compile(r'^[A-Za-z0-9_.:-]+$')


def new_run_id(prefix: str = 'run') -> str:
    return f'{prefix}-{time.strftime("%Y%m%dT%H%M%SZ")}-{int(time.time() * 1000) % 1000000}'


def _valid_run_id(run_id: str) -> bool:
    return bool(_RUN_ID_RE.fullmatch(run_id or '')) and len(run_id) <= 96


def write_run_report(store_dir: Path, run_id: str, report: dict) -> Path:
    if not _valid_run_id(run_id):
        raise ValueError('Gölge koşu kimliği geçersiz.')
    target = Path(store_dir) / f'{run_id}.json'
    safety.assert_store_path(store_dir, target)
    target.parent.mkdir(parents=True, exist_ok=True)
    text = safety.redact_report_text(json.dumps(report, ensure_ascii=False, sort_keys=True, default=str))
    target.write_text(text, encoding='utf-8')
    return target


def list_run_reports(store_dir: Path = DEFAULT_STORE_DIR) -> list[Path]:
    directory = Path(store_dir)
    if not directory.exists():
        return []
    return sorted(directory.glob('*.json'))
