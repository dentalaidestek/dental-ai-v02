"""Shadow-mode configuration. DEFAULT OFF; synthetic test inputs only.

Rules (team 30 safety requirements):
- SHADOW_CLINICAL_ENABLED must be exactly '1' for anything to run.
- The input source policy defaults to 'synthetic_registered_only': shadow
  evaluation may only consume cases registered in the synthetic case
  registry (sha256 of the canonical payload). Production user data may never
  enter the shadow path; there is no flag that silently copies live traffic.
- An explicit dev-only escape hatch (SHADOW_ALLOW_EXTERNAL_INPUT=1 plus an
  attestation file) exists for future authorized trials; it never enables
  production use by itself and every such run is stamped in the report.
"""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_STORE_DIR = REPO_ROOT / 'evaluation' / 'ai_motor_shadow' / 'runs'
REQUEST_SCOPE_NAMESPACE = 'ai_motor_shadow'


@dataclass(frozen=True)
class ShadowConfig:
    enabled: bool = False
    input_source: str = 'synthetic_registered_only'
    allow_external_input: bool = False
    attestation_file: str = ''
    store_dir: Path = DEFAULT_STORE_DIR
    academic_v2_url: str = ''
    academic_v2_token: str = ''
    http_timeout: float = 60.0

    @property
    def motor_mode(self) -> str:
        return 'http' if self.academic_v2_url else 'offline-deterministic'


def load_config(environ=None) -> ShadowConfig:
    """Read shadow configuration from the environment; default everything off."""
    env = os.environ if environ is None else environ
    attestation = env.get('SHADOW_INPUT_ATTESTATION', '')
    return ShadowConfig(
        enabled=env.get('SHADOW_CLINICAL_ENABLED', '0') == '1',
        input_source=env.get('SHADOW_INPUT_SOURCE', 'synthetic_registered_only'),
        allow_external_input=env.get('SHADOW_ALLOW_EXTERNAL_INPUT', '0') == '1' and bool(attestation),
        attestation_file=attestation,
        store_dir=Path(env.get('SHADOW_STORE_DIR') or DEFAULT_STORE_DIR),
        academic_v2_url=env.get('AI_MOTOR_ACADEMIC_V2_URL', '').strip(),
        academic_v2_token=env.get('AI_MOTOR_ACADEMIC_V2_TOKEN', '').strip(),
        http_timeout=float(env.get('AI_MOTOR_ACADEMIC_V2_TIMEOUT', '60') or 60),
    )


def assert_allowed_source(config: ShadowConfig, source: str) -> None:
    if source not in {'synthetic_registered_only', 'attested_external'}:
        raise ValueError('Bilinmeyen gölge girdi kaynağı.')
    if source == 'attested_external' and not config.allow_external_input:
        raise ValueError('Harici gölge girdisi için açık attestation gerekir.')
