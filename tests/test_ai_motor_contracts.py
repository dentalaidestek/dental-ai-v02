"""Contract tests: ClinicalEvidenceBundle v1 invariants."""
import pytest

from ai_motor import CONTRACT_VERSION
from ai_motor.contracts import (ClinicalEvidenceBundle, ClinicalEvidenceEntry,
                                DataState, EntryKind, EvidenceSourceKind, SpeakerAttribution,
                                SpeakerKind, UncertaintyLevel, VerificationStatus, is_fdi)


def _entry(**overrides):
    base = dict(entry_id='voice_exam.extraction:0',
                source=EvidenceSourceKind.VOICE_EXAM_EXTRACTION,
                field='medications', quote='Metformin 1000 mg kullanıyorum.',
                speaker=SpeakerKind.PATIENT, data_state=DataState.CURRENT,
                verification_status=VerificationStatus.QUOTE_ANCHORED,
                uncertainty_level=UncertaintyLevel.LOW)
    base.update(overrides)
    return ClinicalEvidenceEntry(**base)


def test_valid_bundle_roundtrips_through_json():
    bundle = ClinicalEvidenceBundle(bundle_id='bundle-x', case_ref='case-x',
                                    generator='unit-test', entries=[_entry()])
    parsed = ClinicalEvidenceBundle.model_validate_json(bundle.model_dump_json())
    assert parsed.contract_version == CONTRACT_VERSION == 'clinical-evidence-bundle/1.0-draft'
    assert parsed.entries[0].quote == 'Metformin 1000 mg kullanıyorum.'
    assert 'MODEL_INFERRED' in parsed.speaker_disclaimer() or 'diarization' in parsed.speaker_disclaimer()


def test_voice_stage_entry_requires_verbatim_quote():
    with pytest.raises(ValueError):
        _entry(quote='   ')


def test_vision_entry_without_quote_is_valid_but_unverified():
    entry = _entry(source=EvidenceSourceKind.VISION_ANALYSIS, quote=None, fdi_tooth='46',
                   verification_status=VerificationStatus.UNVERIFIED,
                   uncertainty_level=UncertaintyLevel.MEDIUM)
    assert entry.fdi_tooth == '46'


def test_source_grounded_requires_reference_and_quote():
    with pytest.raises(ValueError):
        _entry(verification_status=VerificationStatus.SOURCE_GROUNDED)
    with pytest.raises(ValueError):
        _entry(verification_status=VerificationStatus.SOURCE_GROUNDED, quote='Metformin 1000 mg',
               source_reference='   ')


def test_identity_fields_are_rejected():
    with pytest.raises(ValueError):
        _entry(field='first_name')
    with pytest.raises(ValueError):
        _entry(field='patient_id')


def test_diarization_claim_is_rejected():
    with pytest.raises(ValueError):
        _entry(speaker_attribution=SpeakerAttribution.DIARIZATION_VERIFIED)


def test_patient_utterance_cannot_be_clinician_plan():
    with pytest.raises(ValueError):
        _entry(field='plan', speaker=SpeakerKind.PATIENT, data_state=DataState.PLANNED)


def test_fdi_validation():
    assert is_fdi('46') and is_fdi('11') and not is_fdi('99')
    with pytest.raises(ValueError):
        _entry(fdi_tooth='99')
    with pytest.raises(ValueError):
        _entry(field='unknown_field')


def test_duplicate_entry_ids_rejected():
    with pytest.raises(ValueError):
        ClinicalEvidenceBundle(bundle_id='b', case_ref='c', generator='t',
                               entries=[_entry(), _entry()])


def test_contract_version_mismatch_rejected():
    with pytest.raises(ValueError):
        ClinicalEvidenceBundle(bundle_id='b', case_ref='c', generator='t',
                               contract_version='clinical-evidence-bundle/9.9')


def test_uncertainty_states_preserved():
    negated = _entry(field='allergies', data_state=DataState.NEGATED,
                     quote='Alerjim yok.', speaker=SpeakerKind.PATIENT)
    historical = _entry(field='dental_history', data_state=DataState.HISTORICAL,
                        quote='Beş yıl önce kanal tedavisi yaptırdım.')
    planned = _entry(field='plan', speaker=SpeakerKind.CLINICIAN,
                     data_state=DataState.PLANNED, quote='Film çekip değerlendirelim.')
    assert negated.data_state == DataState.NEGATED
    assert historical.data_state == DataState.HISTORICAL
    assert planned.data_state == DataState.PLANNED


def test_special_entry_kinds():
    question = _entry(field='missing_information', entry_kind=EntryKind.CLARIFICATION_QUESTION,
                      quote='Kaç yıldır kullanıyorsunuz?', verification_status=VerificationStatus.QUOTE_ANCHORED)
    contradiction = _entry(field='missing_information', entry_kind=EntryKind.CONTRADICTION,
                           quote='İlaç yok / Karşı ifade: her sabah alıyorum')
    assert question.entry_kind == EntryKind.CLARIFICATION_QUESTION
    assert contradiction.entry_kind == EntryKind.CONTRADICTION
