"""Synthetic case library tests: volume, draft labelling, registry, determinism."""
import hashlib

import pytest

from ai_motor import synthetic_cases as cases_lib


def test_library_has_minimum_volume():
    library = cases_lib.load_library()
    assert len(library['cases']) >= 100
    assert library['minimum_cases'] == cases_lib.MINIMUM_CASES >= 100


def test_every_case_is_draft_without_human_approval():
    library = cases_lib.load_library()
    for case in library['cases']:
        assert case['label_status'] == 'draft'
        assert case['human_approval'] is False


def test_registry_verification_accepts_and_rejects():
    library = cases_lib.load_library()
    registry = cases_lib.registry_entries(library)
    case = library['cases'][0]
    assert cases_lib.case_is_registered(case, registry)
    tampered = dict(case)
    tampered['clinical_context'] = {'fields': {'medications': {
        'value': 'Güncel: başka ilaç', 'quote': 'başka ilaç'}}}
    assert not cases_lib.case_is_registered(tampered, registry)
    unregistered = dict(case)
    unregistered['case_id'] = 'ghost-case'
    assert not cases_lib.case_is_registered(unregistered, registry)


def test_generation_is_deterministic_and_matches_fixture():
    library = cases_lib.generate_library()
    fixture = cases_lib.load_library()
    assert len(library['cases']) == len(fixture['cases'])
    for generated, stored in zip(library['cases'], fixture['cases']):
        assert cases_lib.canonical_payload(generated) == cases_lib.canonical_payload(stored)
    digest = hashlib.sha256(
        cases_lib.canonical_payload(library).encode()).hexdigest()
    assert len(digest) == 64  # stable hash exists


def test_library_covers_required_clinical_dimensions():
    library = cases_lib.load_library()
    cases = library['cases']
    assert any(case['expected'].get('medication_details') for case in cases)
    assert any(case['expected'].get('negations') for case in cases)
    assert any(case['expected'].get('historical') for case in cases)
    assert any(case['expected'].get('contradictions') for case in cases)
    assert any(case['expected'].get('critical_risks') for case in cases)
    assert any(case['clinical_context'].get('teeth') for case in cases)
    assert any(case.get('vision_result') for case in cases)
    assert any(case['clinical_context'].get('appointment') for case in cases)


def test_fixture_payload_is_identity_free():
    library = cases_lib.load_library()
    text = cases_lib.canonical_payload(library)
    for forbidden in ('"patient_id":', '"owner_user_id":', '"first_name":',
                      '"last_name":', '"audio":', '"audio_base64":'):
        assert forbidden not in text


def test_case_ids_unique():
    library = cases_lib.load_library()
    ids = [case['case_id'] for case in library['cases']]
    assert len(ids) == len(set(ids))


@pytest.mark.parametrize('case_index', [0, 1, 2, 5])
def test_selected_cases_have_valid_context_contract(case_index):
    from app import voice_exam_core as core
    library = cases_lib.load_library()
    core.clinical_context(library['cases'][case_index]['clinical_context'])
