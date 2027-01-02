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
    assert '"dry_run"' in source
    assert "answer_question(session" in source


def test_dry_run_prepares_without_provider_output():
    case = {
        "id": "R0001",
        "question": "Diş ağrısı nasıl değerlendirilir?",
        "patient": {"age_years": 30, "sex": "F"},
        "input": {"chief_complaint": "Diş ağrısı"},
        "source": {"pmid": "11111111"},
    }
    rows = RUNNER.run_cases([case], execute=False, max_targets=1)
    assert len(rows) == 1
    assert rows[0]["case_id"] == "R0001"
    assert rows[0]["mode"] == "dry_run"
    assert rows[0]["status"] == "prepared"
    assert "answer" not in rows[0]
    assert rows[0]["prompt_chars"] > 0


def test_large_live_run_requires_separate_confirmation(monkeypatch):
    import sys
    import pytest

    monkeypatch.setattr(sys, "argv", [
        "run_real_clinical_cases.py", "--execute", "--max-cases", "51"
    ])
    with pytest.raises(SystemExit) as error:
        RUNNER.main()
    assert error.value.code == 2


def test_all_500_motor_prompts_exclude_pubmed_source_metadata():
    cases = RUNNER.load_cases(500)
    assert len(cases) == 500
    for case in cases:
        prompt = RUNNER._case_to_motor_question(case)
        source = case.get("source") or {}
        # Bibliographic identifiers/titles must not reach the model. A MeSH
        # tag is a broad clinical concept (e.g. "implant") and may naturally
        # occur in the anonymized case narrative; test that it is not serialized
        # as metadata instead of banning ordinary clinical vocabulary.
        for key in ("pmid", "doi", "journal", "url"):
            value = source.get(key)
            if value:
                assert str(value) not in prompt, f"{case['id']} leaked source field {key}"
        assert "mesh_tag:" not in prompt.casefold()
        assert "mesh_tag=" not in prompt.casefold()
        assert "pmid:" not in prompt.casefold()
        assert "doi:" not in prompt.casefold()
        assert case["title"] == "Vaka " + case["id"]
        assert case["title"] not in prompt
