"""Voice-exam outputs -> ClinicalEvidenceBundle adapter (read-only, one-way).

Converts the two existing artifacts of the live voice pipeline into the shared
contract WITHOUT touching or re-running the live flow:

1. Extraction output of ``app.voice_exam_core.extract``/``normalize``:
   fields with temporality-labelled values, teeth with quotes and the
   appointment utterance.
2. Final-review output of ``app.voice_exam_final.finalize``:
   questions, contradictions, source-grounded clinical_items and the summary.

Fidelity rules enforced here:
- Values are only preserved through their verbatim quotes; the adapter never
  invents clinical content that is not present in the source artifacts.
- Temporality is recovered from the exact Turkish labels the live
  ``normalize()`` writes ('Güncel: ', 'Geçmiş: ', 'Planlanan: ',
  'Olumsuz beyan: ', 'Belirsiz: '), never re-interpreted semantically.
- Speaker attribution uses only explicit 'Hekim:'/'Hasta:' line labels in the
  transcript (mirrors the live ``_quote_roles`` rule); everything else is
  UNKNOWN and every entry stays MODEL_INFERRED with the bundle disclaimer.
- A clinician plan is never turned into a performed procedure and a patient
  utterance is never turned into a clinician statement (guarded in contracts).
"""
from __future__ import annotations

import re

from ai_motor.contracts import (
    CLINICAL_FIELDS,
    DataState,
    EntryKind,
    EvidenceSourceKind,
    SpeakerAttribution,
    SpeakerKind,
    UncertaintyLevel,
    VerificationStatus,
    ClinicalEvidenceBundle,
    ClinicalEvidenceEntry,
    is_fdi,
)

# Temporality labels written by app.voice_exam_core.normalize().
TEMPORALITY_LABELS = (
    ('Güncel: ', DataState.CURRENT),
    ('Geçmiş: ', DataState.HISTORICAL),
    ('Planlanan: ', DataState.PLANNED),
    ('Olumsuz beyan: ', DataState.NEGATED),
    ('Belirsiz: ', DataState.UNKNOWN),
)

_SPEAKER_LABEL_RE = re.compile(r'(?<!\w)(Hekim|Doktor|Hasta|Asistan)\s*:', re.IGNORECASE)
_LINE_SPLIT_RE = re.compile(r'\n+')
_QUOTE_BOUND = 2000


def _speaker_for_quote(quote: str, transcript: str) -> SpeakerKind:
    """Only an explicit role label on the quote's line establishes a speaker.

    Model-inferred heuristic identical in spirit to the live pipeline's
    ``_quote_roles``; no diarization claim is made anywhere.
    """
    if not quote or not transcript:
        return SpeakerKind.UNKNOWN
    label = SpeakerKind.UNKNOWN
    for occurrence in list(re.finditer(re.escape(quote.strip()), transcript))[:40]:
        line_start = transcript.rfind('\n', 0, occurrence.start()) + 1
        line = transcript[line_start:occurrence.end()]
        markers = list(_SPEAKER_LABEL_RE.finditer(line))
        if not markers:
            continue
        role = markers[0].group(1).casefold()
        if role in {'hekim', 'doktor'}:
            return SpeakerKind.CLINICIAN
        if role == 'hasta':
            return SpeakerKind.PATIENT
        if role == 'asistan':
            label = SpeakerKind.OTHER_PERSON
    return label


def _data_state_for_line(line: str) -> DataState:
    for prefix, state in TEMPORALITY_LABELS:
        if line.startswith(prefix):
            return state
    return DataState.UNKNOWN


def _line_quote(line: str) -> str:
    """Strip the leading temporality label; keep the verbatim remainder."""
    for prefix, _ in TEMPORALITY_LABELS:
        if line.startswith(prefix):
            return line[len(prefix):].strip()
    return line.strip()


def build_from_extraction(*, transcript: str, extraction: dict,
                          case_ref: str, bundle_id: str,
                          deidentification: str = 'synthetic_only') -> ClinicalEvidenceBundle:
    """Extraction output (fields/teeth/appointment) -> evidence bundle."""
    if not isinstance(extraction, dict):
        raise ValueError('Extraction çıktısı dict değil.')
    entries: list[ClinicalEvidenceEntry] = []
    fields = extraction.get('fields', {})
    if not isinstance(fields, dict):
        raise ValueError('Extraction alanları doğrulanamadı.')
    index = 0
    for name in CLINICAL_FIELDS:
        item = fields.get(name)
        if not isinstance(item, dict):
            continue
        if name in {'first_name', 'last_name'}:
            continue
        value, quote = str(item.get('value', '')), str(item.get('quote', ''))
        if not value:
            continue
        for line in _LINE_SPLIT_RE.split(value):
            line = line.strip()
            if not line:
                continue
            state = _data_state_for_line(line)
            line_quote = _line_quote(line)
            anchor = line_quote if quote and line_quote in quote else (quote or None)
            if not anchor:
                # Value lines without a verbatim anchor keep the clinical
                # content but are marked UNVERIFIED — never silently dropped.
                anchor = line_quote
                verification = VerificationStatus.UNVERIFIED
                uncertainty = UncertaintyLevel.MEDIUM
            else:
                verification = VerificationStatus.QUOTE_ANCHORED
                uncertainty = UncertaintyLevel.LOW
            entries.append(ClinicalEvidenceEntry(
                entry_id=f'{EvidenceSourceKind.VOICE_EXAM_EXTRACTION.value}:{index}',
                source=EvidenceSourceKind.VOICE_EXAM_EXTRACTION, field=name,
                entry_kind=EntryKind.FACT, quote=anchor[:_QUOTE_BOUND],
                speaker=_speaker_for_quote(anchor, transcript),
                speaker_attribution=SpeakerAttribution.MODEL_INFERRED,
                data_state=state, verification_status=verification,
                uncertainty_level=uncertainty,
                provenance_note='Sesli muayene çıkarma aşaması (mevcut akış)'))
            index += 1
    for tooth in extraction.get('teeth', []) or []:
        if not isinstance(tooth, dict):
            continue
        number, status, quote = str(tooth.get('tooth', '')), str(tooth.get('status', '')), str(tooth.get('quote', ''))
        if not is_fdi(number) or not quote.strip():
            continue
        entries.append(ClinicalEvidenceEntry(
            entry_id=f'{EvidenceSourceKind.VOICE_EXAM_EXTRACTION.value}:{index}',
            source=EvidenceSourceKind.VOICE_EXAM_EXTRACTION, field='clinical_findings',
            entry_kind=EntryKind.FACT, quote=quote[:_QUOTE_BOUND],
            speaker=_speaker_for_quote(quote, transcript),
            speaker_attribution=SpeakerAttribution.MODEL_INFERRED,
            fdi_tooth=number, data_state=DataState.CURRENT,
            verification_status=VerificationStatus.QUOTE_ANCHORED,
            uncertainty_level=UncertaintyLevel.LOW,
            provenance_note=f'Diş bulgusu: {status} (FDI {number})'))
        index += 1
    appointment = extraction.get('appointment')
    if isinstance(appointment, dict) and appointment.get('quote'):
        entries.append(ClinicalEvidenceEntry(
            entry_id=f'{EvidenceSourceKind.VOICE_EXAM_EXTRACTION.value}:{index}',
            source=EvidenceSourceKind.VOICE_EXAM_EXTRACTION, field='appointment',
            entry_kind=EntryKind.FACT, quote=str(appointment['quote'])[:_QUOTE_BOUND],
            speaker=_speaker_for_quote(str(appointment['quote']), transcript),
            speaker_attribution=SpeakerAttribution.MODEL_INFERRED,
            data_state=DataState.PLANNED,
            verification_status=VerificationStatus.QUOTE_ANCHORED,
            uncertainty_level=UncertaintyLevel.LOW,
            provenance_note=('Randevu kabulü doğrulandı.' if appointment.get('agreed')
                             else 'Randevu zamanı doğrulanmadı.')))
        index += 1
    return ClinicalEvidenceBundle(
        bundle_id=bundle_id, case_ref=case_ref,
        deidentification=deidentification,  # type: ignore[arg-type]
        generator='ai_motor.bundle_adapter/extraction',
        entries=entries)


def build_from_final_review(final_review: dict, *, transcript: str,
                           case_ref: str, bundle_id: str,
                           deidentification: str = 'synthetic_only') -> ClinicalEvidenceBundle:
    """Final-review output (Claude final line) -> evidence bundle."""
    if not isinstance(final_review, dict):
        raise ValueError('Final inceleme çıktısı dict değil.')
    entries: list[ClinicalEvidenceEntry] = []
    index = 0
    for item in final_review.get('questions', []) or []:
        if not isinstance(item, dict) or not item.get('quote'):
            continue
        entries.append(ClinicalEvidenceEntry(
            entry_id=f'{EvidenceSourceKind.CLAUDE_FINAL_REVIEW.value}:{index}',
            source=EvidenceSourceKind.CLAUDE_FINAL_REVIEW, field='missing_information',
            entry_kind=EntryKind.CLARIFICATION_QUESTION,
            quote=str(item['quote'])[:_QUOTE_BOUND],
            speaker=_speaker_for_quote(str(item['quote']), transcript),
            speaker_attribution=SpeakerAttribution.MODEL_INFERRED,
            data_state=DataState.UNKNOWN,
            verification_status=VerificationStatus.QUOTE_ANCHORED,
            uncertainty_level=UncertaintyLevel.MEDIUM,
            provenance_note=str(item.get('text', '') or '')[:1000]))
        index += 1
    for item in final_review.get('contradictions', []) or []:
        if not isinstance(item, dict) or not item.get('quote'):
            continue
        entries.append(ClinicalEvidenceEntry(
            entry_id=f'{EvidenceSourceKind.CLAUDE_FINAL_REVIEW.value}:{index}',
            source=EvidenceSourceKind.CLAUDE_FINAL_REVIEW, field='missing_information',
            entry_kind=EntryKind.CONTRADICTION,
            quote=str(item['quote'])[:_QUOTE_BOUND],
            speaker=_speaker_for_quote(str(item['quote']), transcript),
            speaker_attribution=SpeakerAttribution.MODEL_INFERRED,
            data_state=DataState.UNKNOWN,
            verification_status=VerificationStatus.QUOTE_ANCHORED,
            uncertainty_level=UncertaintyLevel.MEDIUM,
            provenance_note=str(item.get('text', '') or '')[:1000]))
        index += 1
    for item in final_review.get('clinical_items', []) or []:
        if not isinstance(item, dict):
            continue
        patient_field = str(item.get('patient_field', '') or '')
        if patient_field not in CLINICAL_FIELDS:
            patient_field = 'missing_information'
        entries.append(ClinicalEvidenceEntry(
            entry_id=f'{EvidenceSourceKind.CLAUDE_FINAL_REVIEW.value}:{index}',
            source=EvidenceSourceKind.CLAUDE_FINAL_REVIEW, field=patient_field,
            entry_kind=EntryKind.FACT,
            quote=str(item.get('patient_quote', '') or '')[:_QUOTE_BOUND],
            source_reference=str(item.get('source_id', '') or '') or None,
            speaker=SpeakerKind.UNKNOWN,
            speaker_attribution=SpeakerAttribution.MODEL_INFERRED,
            data_state=DataState.CURRENT,
            verification_status=VerificationStatus.SOURCE_GROUNDED,
            uncertainty_level=UncertaintyLevel.LOW,
            provenance_note=('Kaynak alıntısı: ' + str(item.get('source_quote', '') or '')[:300]
                             + ' — ' + str(item.get('consideration', '') or '')[:400]))
        )
        index += 1
    return ClinicalEvidenceBundle(
        bundle_id=bundle_id, case_ref=case_ref,
        deidentification=deidentification,  # type: ignore[arg-type]
        generator='ai_motor.bundle_adapter/final_review',
        entries=entries)


def bundle_from_case(case, bundle_id: str) -> ClinicalEvidenceBundle:
    """Shadow case (transcript + extraction-like context) -> evidence bundle."""
    transcript = case.transcript_text
    extraction = {'fields': case.clinical_context.get('fields', {}),
                  'teeth': case.clinical_context.get('teeth', []),
                  'appointment': case.clinical_context.get('appointment')}
    return build_from_extraction(transcript=transcript, extraction=extraction,
                                 case_ref=case.case_id, bundle_id=bundle_id)
