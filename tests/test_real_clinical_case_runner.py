from __future__ import annotations

import importlib.util
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location(
    "real_clinical_case_runner", ROOT / "scripts" / "run_real_clinical_cases.py"
)
RUNNER = importlib.util.module_from_spec(SPEC)
assert SPEC.loader is not None
SPEC.loader.exec_module(RUNNER)


def test_motor_question_contains_clinical_inputs_but_no_source_metadata():
    case = {
        "id": "R0001",
        "title": "Vaka R0001",
        "question": "8 yaşında bir hastada sol alt süt azı bölgesinde ağrı var. Nasıl değerlendirilir?",
        "patient": {"age_years": 8, "sex": "M"},
        "input": {
            "chief_complaint": "Ağrı ve şişlik",
            "history_present_ill": "Önceden yarım bırakılmış kanal tedavisi.",
            "clinical_findings": ["Bölgede şişlik"],
            "imaging_findings": ["Kökler hizasında radyolüsensi"],
            "indications": "Şişliğin değerlendirilmesi",
            "medical_history": ["Astım"],
            "medications": ["Salbutamol"],
            "allergies": ["Penisilin"],
        },
        "source": {
            "pmid": "12345678",
            "doi": "10.0000/diagnosis-leak",
            "journal": "Journal with diagnosis",
            "url": "https://pubmed.ncbi.nlm.nih.gov/12345678/",
        },
        "gold": {"diagnosis": "MUST NOT LEAK"},
    }
    prompt = RUNNER._case_to_motor_question(case)
    assert "Ağrı ve şişlik" in prompt
    assert "Kökler hizasında radyolüsensi" in prompt
    assert "Yaş: 8" in prompt and "Cinsiyet: M" in prompt
    for secret in ("12345678", "10.0000", "Journal with diagnosis",
                   "MUST NOT LEAK", "Radicular cyst"):
        assert secret not in prompt


def test_default_runner_is_dry_run_and_limited():
    import inspect
    source = (ROOT / "scripts" / "run_real_clinical_cases.py").read_text(encoding="utf-8")
    assert '"--max-cases", type=int, default=10' in source
    assert '"--execute", action="store_true"' in source
    assert 'mode": "dry_run"' in source
    assert "answer_question(session" in source
