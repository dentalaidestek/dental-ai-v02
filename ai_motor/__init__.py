"""DentalAI unified AI-motor adapter package — isolated shadow layer (team 30).

This package is deliberately OUTSIDE the FastAPI application package: nothing
under ``app/`` imports it, so no live route, worker, deployment or user-facing
flow depends on it. It reads the existing voice-exam modules one-way and never
writes patient records, tooth charts or treatment plans.

Subsystems:
    contracts       — ClinicalEvidenceBundle data contract (versioned, additive).
    bundle_adapter  — existing voice-exam outputs -> ClinicalEvidenceBundle.
    vision_adapter  — Kaggle/Vision team result + model-version intake.
    academic_adapter— Academic V2 specialist motor request/result envelopes.
    shadow_config   — shadow-mode gating (default OFF, synthetic inputs only).
    shadow_runner  — independent dual-path evaluation (Claude final + motor).
    comparison     — clinical comparison metrics between the two paths.
    reporting      — latency/token/cost and real attempt/failure reporting.
    synthetic_cases— registered synthetic golden scenarios (all drafts).
    safety         — write-boundary guards and identifier redaction.
    store          — isolated run artifact store (opaque ids only).
"""

__all__ = ['CONTRACT_VERSION', 'contract_version']

#: Versioned identifier of the shared evidence contract implemented here.
#: '1.0-draft' is proposed by team 30 for ratification by the integration
#: coordinator (branch ai-motor/00-integration-coordinator-20261227).
#: Once ratified, additive fields keep this version; breaking changes require
#: a new minor/major version and coordination-issue agreement.
CONTRACT_VERSION = 'clinical-evidence-bundle/1.0-draft'


def contract_version() -> str:
    return CONTRACT_VERSION
