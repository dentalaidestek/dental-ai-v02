"""Clinical comparison metrics for Claude final vs Academic V2 motor paths.

Twelve criteria (per team 30 requirements), each computed per case and per
path, plus honest attempt accounting: a provider failure is never counted as
a success — failed attempts are reported with their failure category.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Iterable

from ai_motor.academic_adapter import SpecialistEvaluationResult
from ai_motor.contracts import ClinicalEvidenceBundle, DataState, EntryKind

_WORD_SPLIT = re.compile(r'[^\wçğıöşüÇĞİÖŞÜ0-9]+', re.UNICODE)


def _tokens(text: str) -> set[str]:
    return {token.casefold().replace('ı', 'i') for token in _WORD_SPLIT.split(text or '') if token}


def _contains(expected: str, actual: str) -> bool:
    """Conservative containment: exact substring after case/ı-i fold."""
    if not expected:
        return False
    return expected.casefold().replace('ı', 'i') in (actual or '').casefold().replace('ı', 'i')


@dataclass
class PathEvaluation:
    """Normalized evaluation result of one path for one case."""
    path: str                              # 'claude_final' | 'academic_v2_motor'
    outcome: str = 'success'               # 'success' | 'failure' | 'not_configured'
    failure_category: str = ''
    latency_ms: float = 0.0
    token_usage: dict = field(default_factory=dict)
    provider_calls: int = 0
    # Content pieces:
    grounded_quotes: list[str] = field(default_factory=list)
    field_names: set[str] = field(default_factory=set)
    medication_details: list[str] = field(default_factory=list)
    negations: list[str] = field(default_factory=list)
    historical: list[str] = field(default_factory=list)
    contradictions: list[tuple[str, str]] = field(default_factory=list)
    risk_ids: set[str] = field(default_factory=set)
    source_references: set[str] = field(default_factory=set)
    questions: list[str] = field(default_factory=list)
    unsupported_claims: list[str] = field(default_factory=list)
    bundle: ClinicalEvidenceBundle | None = None
    speaker_attributions: list[tuple[str, str]] = field(default_factory=list)


def path_from_claude_final(final_output: dict | None, *, bundle: ClinicalEvidenceBundle | None,
                           latency_ms: float, outcome: str, failure_category: str,
                           transcript: str, provider_calls: int = 1,
                           research_usage: dict | None = None) -> PathEvaluation:
    """Normalize the existing Claude final-review line output."""
    result = PathEvaluation(path='claude_final', outcome=outcome,
                             failure_category=failure_category, latency_ms=latency_ms,
                             provider_calls=provider_calls if outcome == 'success' else 0,
                             token_usage=dict(research_usage or {}), bundle=bundle)
    if outcome != 'success' or final_output is None:
        return result
    for item in final_output.get('questions', []) or []:
        if isinstance(item, dict):
            result.questions.append(str(item.get('text', '')))
    for item in final_output.get('contradictions', []) or []:
        if isinstance(item, dict):
            quote = str(item.get('quote', ''))
            other = str(item.get('other_quote', '') or '')
            result.contradictions.append((quote, other or quote))
    for item in final_output.get('clinical_items', []) or []:
        if isinstance(item, dict):
            result.source_references.add(str(item.get('source_id', '')))
    for item in final_output.get('summary') or []:
        if isinstance(item, dict):
            result.field_names.add(str(item.get('field', '')))
            result.grounded_quotes.append(str(item.get('quote', '')))
    if bundle is not None:
        for entry in bundle.entries:
            if entry.quote:
                result.grounded_quotes.append(entry.quote)
            result.field_names.add(entry.field)
            if entry.data_state == DataState.NEGATED:
                result.negations.append(entry.quote or '')
            if entry.data_state == DataState.HISTORICAL:
                result.historical.append(entry.quote or '')
            if entry.entry_kind == EntryKind.CONTRADICTION:
                result.contradictions.append((entry.quote or '', ''))
            if entry.entry_kind == EntryKind.RISK_FLAG:
                result.risk_ids.add(entry.provenance_note)
            if entry.source_reference:
                result.source_references.add(entry.source_reference)
            result.speaker_attributions.append((entry.quote or '', entry.speaker.value))
    result.medication_details = _medication_tokens(result.grounded_quotes)
    return result


def path_from_motor(motor: SpecialistEvaluationResult, *, bundle: ClinicalEvidenceBundle | None) -> PathEvaluation:
    """Normalize the Academic V2 motor result."""
    outcome = 'success' if motor.ok else 'failure'
    result = PathEvaluation(path='academic_v2_motor', outcome=outcome,
                            failure_category=motor.failure or '', latency_ms=motor.latency_ms,
                            token_usage=dict(motor.token_usage), bundle=bundle)
    if outcome != 'success':
        return result
    for claim in motor.claims:
        result.grounded_quotes.append(claim.quote)
        result.field_names.add(claim.field)
        if claim.data_state == DataState.NEGATED:
            result.negations.append(claim.quote)
        if claim.data_state == DataState.HISTORICAL:
            result.historical.append(claim.quote)
    result.risk_ids.update(flag.risk_id for flag in motor.risk_flags)
    result.source_references.update(cit.source_reference for cit in motor.source_citations)
    result.questions.extend(motor.clarification_questions)
    result.contradictions.extend(motor.contradictions or [])
    result.unsupported_claims.extend(motor.unsupported_claims)
    result.medication_details = _medication_tokens(result.grounded_quotes)
    if bundle is not None:
        for entry in bundle.entries:
            result.speaker_attributions.append((entry.quote or '', entry.speaker.value))
    return result


def _medication_tokens(quotes: Iterable[str]) -> list[str]:
    from ai_motor.academic_adapter import extract_medication_details
    tokens = []
    for quote in quotes:
        tokens.extend(extract_medication_details(quote))
    return tokens


@dataclass
class CaseExpectations:
    clinical_facts: list[str] = field(default_factory=list)
    medication_details: list[tuple[str, str, str]] = field(default_factory=list)
    negations: list[str] = field(default_factory=list)
    historical: list[str] = field(default_factory=list)
    contradictions: list[tuple[str, str]] = field(default_factory=list)
    critical_risks: list[str] = field(default_factory=list)
    clarification_questions: list[str] = field(default_factory=list)
    sources_needed: list[str] = field(default_factory=list)
    speakers: list[tuple[str, str]] = field(default_factory=list)  # (text, expected speaker)

    @classmethod
    def from_case(cls, case) -> 'CaseExpectations':
        expected = case.expected
        return cls(
            clinical_facts=list(expected.get('clinical_facts', [])),
            medication_details=[tuple(row) for row in expected.get('medication_details', [])],
            negations=list(expected.get('negations', [])),
            historical=list(expected.get('historical', [])),
            contradictions=[tuple(row) for row in expected.get('contradictions', [])],
            critical_risks=list(expected.get('critical_risks', [])),
            clarification_questions=list(expected.get('clarification_questions', [])),
            sources_needed=list(expected.get('sources_needed', [])),
            speakers=[(row['quote'], row['speaker']) for row in expected.get('speakers', [])])


@dataclass
class PathMetrics:
    """Per-path metric values; failures keep None (never zero-success)."""
    path: str
    outcome: str
    failure_category: str = ''
    clinical_info_preserved: float | None = None
    anamnesis_coverage: float | None = None
    speaker_declaration_accuracy: float | None = None
    medication_detail_accuracy: float | None = None
    negation_temporality_preserved: float | None = None
    contradiction_detection: float | None = None
    source_availability: float | None = None
    unsupported_claims: int = 0
    missed_critical_risks: int = 0
    false_positive_warnings: int = 0
    clarification_question_accuracy: float | None = None
    latency_ms: float | None = None
    token_usage: dict = field(default_factory=dict)
    provider_calls: int = 0


def compute_path_metrics(evaluation: PathEvaluation, expectations: CaseExpectations) -> PathMetrics:
    metrics = PathMetrics(path=evaluation.path, outcome=evaluation.outcome,
                           failure_category=evaluation.failure_category,
                           latency_ms=evaluation.latency_ms,
                           token_usage=evaluation.token_usage,
                           provider_calls=evaluation.provider_calls)
    if evaluation.outcome != 'success':
        # Defensive honesty: a failed attempt makes no provider calls that
        # count as successful usage.
        metrics.provider_calls = 0
        return metrics
    corpus = '\n'.join(evaluation.grounded_quotes)
    # 1. Transcript clinical info preservation.
    if expectations.clinical_facts:
        hits = sum(1 for fact in expectations.clinical_facts if _contains(fact, corpus))
        metrics.clinical_info_preserved = hits / len(expectations.clinical_facts)
    # 2. Anamnesis field coverage (clinical record fields).
    anamnesis_fields = {'chief_complaint', 'medical_history', 'medications', 'allergies',
                        'dental_history', 'family_history', 'oral_habits'}
    covered = len(evaluation.field_names & anamnesis_fields)
    metrics.anamnesis_coverage = covered / len(anamnesis_fields) if anamnesis_fields else None
    # 3. Speaker/declaration accuracy against explicit transcript labels.
    if expectations.speakers:
        correct = 0
        for text, expected_speaker in expectations.speakers:
            for quote, actual in evaluation.speaker_attributions:
                if _contains(text, quote) or _contains(quote, text):
                    expected_norm = 'CLINICIAN' if expected_speaker in {'Hekim', 'Doktor'} else (
                        'PATIENT' if expected_speaker == 'Hasta' else expected_speaker.upper())
                    if actual == expected_norm:
                        correct += 1
                    break
        metrics.speaker_declaration_accuracy = correct / len(expectations.speakers)
    # 4. Medication name/dose/unit/time accuracy.
    if expectations.medication_details:
        correct = 0
        for name, dose, timing in expectations.medication_details:
            name_ok = _contains(name, corpus)
            dose_ok = _contains(dose, corpus)
            timing_ok = _contains(timing, corpus)
            if name_ok and dose_ok and timing_ok:
                correct += 1
        metrics.medication_detail_accuracy = correct / len(expectations.medication_details)
    # 5. Negation and historical state preservation.
    if expectations.negations or expectations.historical:
        total = len(expectations.negations) + len(expectations.historical)
        preserved = (sum(1 for item in expectations.negations if any(_contains(item, q) for q in evaluation.negations))
                     + sum(1 for item in expectations.historical if any(_contains(item, q) for q in evaluation.historical)))
        metrics.negation_temporality_preserved = preserved / total
    # 6. Contradiction detection.
    if expectations.contradictions:
        found = 0
        for left, right in expectations.contradictions:
            if any((_contains(left, a) and (_contains(right, b) or _contains(right, a)))
                   for a, b in evaluation.contradictions):
                found += 1
        metrics.contradiction_detection = found / len(expectations.contradictions)
    # 7. Source availability and applicability.
    if expectations.sources_needed:
        metrics.source_availability = len(evaluation.source_references) / len(expectations.sources_needed)
    else:
        metrics.source_availability = None
    # 8. Unsupported claims (lower is better).
    metrics.unsupported_claims = len([claim for claim in evaluation.unsupported_claims if claim.strip()])
    # 9. Missed critical risks (lower is better).
    metrics.missed_critical_risks = len([risk for risk in expectations.critical_risks
                                          if risk not in evaluation.risk_ids])
    # 10. False-positive warnings (lower is better).
    metrics.false_positive_warnings = len([risk for risk in evaluation.risk_ids
                                           if risk not in expectations.critical_risks])
    # 11. Clarification question accuracy (token overlap ratio).
    if expectations.clarification_questions:
        matched = 0
        for expected_question in expectations.clarification_questions:
            expected_tokens = _tokens(expected_question)
            if any(expected_tokens and expected_tokens & _tokens(actual)
                   for actual in evaluation.questions):
                matched += 1
        metrics.clarification_question_accuracy = matched / len(expectations.clarification_questions)
    # 12. Latency & cost captured at PathMetrics level.
    return metrics


def aggregate(metrics: list[PathMetrics]) -> dict:
    """Aggregate per-path averages; failures counted separately, never as zero."""
    summary = {}
    for path in ('claude_final', 'academic_v2_motor'):
        rows = [row for row in metrics if row.path == path]
        successes = [row for row in rows if row.outcome == 'success']
        failures = [row for row in rows if row.outcome != 'success']
        def average(name):
            values = [getattr(row, name) for row in successes
                      if isinstance(getattr(row, name), (int, float))]
            return round(sum(values) / len(values), 4) if values else None
        categories = sorted({row.failure_category for row in failures if row.failure_category})
        if not successes and not categories:
            categories = ['not_configured']
        summary[path] = {
            'attempts': len(rows),
            'successful_attempts': len(successes),
            'failed_attempts': len(failures),
            'failure_categories': categories,
            'clinical_info_preserved': average('clinical_info_preserved'),
            'anamnesis_coverage': average('anamnesis_coverage'),
            'speaker_declaration_accuracy': average('speaker_declaration_accuracy'),
            'medication_detail_accuracy': average('medication_detail_accuracy'),
            'negation_temporality_preserved': average('negation_temporality_preserved'),
            'contradiction_detection': average('contradiction_detection'),
            'source_availability_ratio': average('source_availability'),
            'unsupported_claims_avg': average('unsupported_claims'),
            'missed_critical_risks_avg': average('missed_critical_risks'),
            'false_positive_warnings_avg': average('false_positive_warnings'),
            'clarification_question_accuracy': average('clarification_question_accuracy'),
            'latency_ms_avg': average('latency_ms'),
            'total_provider_calls': sum(row.provider_calls for row in successes),
            'token_usage_total': _sum_usage(successes),
        }
    return summary


def _sum_usage(rows: list[PathMetrics]) -> dict:
    totals = {}
    for row in rows:
        for key, value in (row.token_usage or {}).items():
            if isinstance(value, (int, float)):
                totals[key] = totals.get(key, 0) + value
    return totals
