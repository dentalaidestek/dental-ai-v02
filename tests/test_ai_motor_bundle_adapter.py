"""Bundle adapter tests: existing voice-exam outputs -> ClinicalEvidenceBundle."""
from ai_motor import bundle_adapter
from ai_motor.contracts import (DataState, EntryKind, EvidenceSourceKind, SpeakerKind,
                                UncertaintyLevel, VerificationStatus)


TRANSCRIPT = (
    'Hasta: Metformin 1000 mg günde iki kez kullanıyorum.\n'
    'Hekim: Önce film çekip değerlendirelim.\n'
    'Bildiğim bir alerjim yok.\n'
    'Hasta: Beş yıl önce kanal tedavisi yaptırdım.'
)

EXTRACTION = {
    'fields': {
        'medications': {'value': 'Güncel: Metformin 1000 mg günde iki kez',
                        'quote': 'Metformin 1000 mg günde iki kez kullanıyorum.'},
        'allergies': {'value': 'Olumsuz beyan: alerjim yok', 'quote': 'Bildiğim bir alerjim yok.'},
        'dental_history': {'value': 'Geçmiş: kanal tedavisi beş yıl önce',
                            'quote': 'Beş yıl önce kanal tedavisi yaptırdım.'},
        'plan': {'value': 'Planlanan: film ve değerlendirme',
                 'quote': 'Önce film çekip değerlendirelim.'},
    },
    'teeth': [{'tooth': '46', 'status': 'EXTRACTED', 'quote': '46 numaralı diş çekildi.'}],
    'appointment': {'quote': 'Salı saat on dörtte kontrol', 'acceptance_quote': 'Tamam, uygun.',
                    'agreed': True},
}


def test_temporality_is_recovered_from_live_labels_not_reinterpreted():
    bundle = bundle_adapter.build_from_extraction(transcript=TRANSCRIPT, extraction=EXTRACTION,
                                                  case_ref='case-1', bundle_id='b-1')
    by_state = {entry.data_state: entry for entry in bundle.entries if entry.entry_kind.value == 'FACT'
                and entry.field == 'medications' or (entry.field in {'allergies', 'dental_history', 'plan'}
                                                      and entry.data_state != DataState.UNKNOWN)}
    current = [entry for entry in bundle.entries if entry.field == 'medications'][0]
    negated = [entry for entry in bundle.entries if entry.field == 'allergies'][0]
    historical = [entry for entry in bundle.entries if entry.field == 'dental_history'][0]
    planned = [entry for entry in bundle.entries if entry.field == 'plan'][0]
    assert current.data_state == DataState.CURRENT
    assert negated.data_state == DataState.NEGATED
    assert historical.data_state == DataState.HISTORICAL
    assert planned.data_state == DataState.PLANNED
    assert by_state  # dictionary smoke


def test_speaker_attribution_uses_only_explicit_labels():
    bundle = bundle_adapter.build_from_extraction(transcript=TRANSCRIPT, extraction=EXTRACTION,
                                                  case_ref='case-1', bundle_id='b-1')
    medications = [entry for entry in bundle.entries if entry.field == 'medications'][0]
    plan = [entry for entry in bundle.entries if entry.field == 'plan'][0]
    allergies = [entry for entry in bundle.entries if entry.field == 'allergies'][0]
    assert medications.speaker == SpeakerKind.PATIENT
    assert plan.speaker == SpeakerKind.CLINICIAN
    assert allergies.speaker == SpeakerKind.UNKNOWN  # unlabeled line: no diarization claim
    assert all(entry.speaker_attribution.value == 'MODEL_INFERRED' for entry in bundle.entries)


def test_teeth_become_fdi_linked_findings():
    bundle = bundle_adapter.build_from_extraction(transcript=TRANSCRIPT, extraction=EXTRACTION,
                                                  case_ref='case-1', bundle_id='b-1')
    tooth = [entry for entry in bundle.entries if entry.fdi_tooth == '46'][0]
    assert tooth.field == 'clinical_findings'
    assert tooth.data_state == DataState.CURRENT
    assert tooth.verification_status == VerificationStatus.QUOTE_ANCHORED


def test_appointment_becomes_planned_entry_with_agreement_note():
    bundle = bundle_adapter.build_from_extraction(transcript=TRANSCRIPT, extraction=EXTRACTION,
                                                  case_ref='case-1', bundle_id='b-1')
    appointment = [entry for entry in bundle.entries if entry.field == 'appointment'][0]
    assert appointment.data_state == DataState.PLANNED
    assert 'doğrulandı' in appointment.provenance_note


def test_unanchored_values_are_kept_as_unverified_never_dropped():
    extraction = {'fields': {'chief_complaint': {'value': 'Güncel: ağrı', 'quote': ''}}}
    bundle = bundle_adapter.build_from_extraction(transcript='Hasta: ağrıyor', extraction=extraction,
                                                  case_ref='c', bundle_id='b')
    entry = bundle.entries[0]
    assert entry.verification_status == VerificationStatus.UNVERIFIED
    assert entry.uncertainty_level == UncertaintyLevel.MEDIUM
    assert entry.quote  # content preserved, not silently discarded


def test_final_review_output_maps_to_grounded_entries():
    final_review = {
        'questions': [{'field': 'medications', 'quote': 'Metformin 1000 mg', 'text': 'Dozu kutudan doğrulayın.'}],
        'contradictions': [{'field': 'allergies', 'quote': 'alerjim yok / Karşı ifade: döküntü', 'text': 'Teyit'}],
        'clinical_items': [{'source_id': 'sdcep-drug-interactions', 'source_quote': 'interaction',
                             'patient_field': 'medications', 'patient_quote': 'Metformin 1000 mg',
                             'consideration': 'Diyabet kontrolü', 'missing_information': '',
                             'alternative': '', 'review_topic': 'other'}],
    }
    bundle = bundle_adapter.build_from_final_review(final_review, transcript=TRANSCRIPT,
                                                    case_ref='case-1', bundle_id='final-1')
    questions = [entry for entry in bundle.entries if entry.entry_kind == EntryKind.CLARIFICATION_QUESTION]
    contradictions = [entry for entry in bundle.entries if entry.entry_kind == EntryKind.CONTRADICTION]
    grounded = [entry for entry in bundle.entries if entry.verification_status == VerificationStatus.SOURCE_GROUNDED]
    assert len(questions) == 1 and questions[0].field == 'missing_information'
    assert len(contradictions) == 1
    assert len(grounded) == 1
    assert grounded[0].source_reference == 'sdcep-drug-interactions'
    assert grounded[0].source == EvidenceSourceKind.CLAUDE_FINAL_REVIEW


def test_bundle_contains_no_identity():
    bundle = bundle_adapter.build_from_extraction(
        transcript=TRANSCRIPT, extraction=EXTRACTION, case_ref='case-1', bundle_id='b-1')
    assert all('first_name' != entry.field and 'last_name' != entry.field for entry in bundle.entries)
