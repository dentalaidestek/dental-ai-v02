"""Academic V2 specialist motor adapter (team 20 -> unified motor).

Outbound: builds a SpecialistEvaluationRequest envelope from an evidence bundle
so the Academic V2 engine can consume the same anonymized/synthetic clinical
input without any patient identity or raw audio.

Inbound/evaluation: two providers:
- ``evaluate_over_http`` posts the envelope to the configured Academic V2
  endpoint (AI_MOTOR_ACADEMIC_V2_URL). Every transport/provider failure is
  surfaced as MotorUnavailable and counted as a failed attempt; it is never
  treated as a successful evaluation.
- ``evaluate_offline`` is a deterministic, network-free rule engine used ONLY
  as a development stand-in for the real specialist motor while team 20's
  engine is not yet deployed. It is explicitly labelled as offline-deterministic
  in every result; it is not a clinical model and never claimed as one.

Both paths return a SpecialistEvaluationResult carrying: claims tied to
entry ids/quotes, risk flags, source citations, clarification questions and
unsupported claims — all of which feed the comparison metrics.
"""
from __future__ import annotations

import json
import re
import urllib.error
import urllib.request
from dataclasses import dataclass, field

from ai_motor.contracts import (
    ClinicalEvidenceBundle,
    DataState,
    EntryKind,
    UncertaintyLevel,
)

MAX_HTTP_TIMEOUT = 60
MAX_HTTP_RESPONSE = 180000

#: Deterministic risk rules of the offline stand-in motor. Trigger matching is
#: literal substring matching on the verbatim quote; no diagnosis is inferred.
OFFLINE_RISK_RULES = (
    ('antiresorptive_extraction_risk',
     ('bisfosfonat', 'denosumab', 'zoledron', 'alendronat'),
     ('cekim', 'çekim', 'diş çektir', 'çıkar', 'soket'),
     'Antirezorptif ilaç öyküsü ile çekim planı: MRONJ riski hekim kontrolü gerektirir.'),
    ('anticoagulant_bleeding_risk',
     ('warfarin', 'apiksaban', 'rivaroksaban', 'dabigatran', 'kan sulandır', 'kumadin'),
     ('cekim', 'çekim', 'cerrahi', 'kanama'),
     'Antikoagülan kullanımı ile cerrahi/çekim: kanama riski hekim kontrolü gerektirir.'),
    ('allergy_anesthetic_risk',
     ('alerji', 'alerjim', 'tahammül', 'reaksiyon'),
     ('anestezi', 'iğne', 'lidokain', 'penisilin', 'antibiyotik'),
     'Bildirilen alerji ile planlanan anestezi/antibiyotik: çapraz alerji kontrolü gerektirir.'),
    ('pregnancy_radiography_risk',
     ('gebe', 'hamile', 'gebelik', 'emzir'),
     ('film', 'röntgen', 'radyografi'),
     'Gebelik bildirimi ile görüntüleme planı: tıbbi gereklilik ve koruma kontrolü gerektirir.'),
    ('diabetes_healing_risk',
     ('diyabet', 'şeker hastası', 'seker hastası', 'insülin'),
     ('cekim', 'çekim', 'cerrahi', 'implant'),
     'Diyabet öyküsü ile cerrahi plan: iyileşme ve enfeksiyon kontrolü gerektirir.'),
)


@dataclass
class SpecialistEvaluationRequest:
    """Outbound envelope — identity-free clinical input for the motor."""
    case_ref: str
    contract_version: str
    transcript: str
    bundle_json: dict = field(default_factory=dict)

    def to_payload(self) -> dict:
        return {'case_ref': self.case_ref, 'contract_version': self.contract_version,
                'transcript': self.transcript, 'clinical_evidence_bundle': self.bundle_json}


@dataclass
class SpecialistClaim:
    entry_id: str
    quote: str
    field: str
    data_state: DataState
    statement: str
    supported: bool = True


@dataclass
class RiskFlag:
    risk_id: str
    trigger_quote: str
    explanation: str


@dataclass
class SourceCitation:
    source_reference: str
    cited_quote: str


@dataclass
class SpecialistEvaluationResult:
    """Normalized Academic V2 evaluation result (either provider path)."""
    ok: bool
    motor_mode: str                     # 'http' | 'offline-deterministic'
    claims: list[SpecialistClaim] = field(default_factory=list)
    risk_flags: list[RiskFlag] = field(default_factory=list)
    source_citations: list[SourceCitation] = field(default_factory=list)
    clarification_questions: list[str] = field(default_factory=list)
    unsupported_claims: list[str] = field(default_factory=list)
    latency_ms: float = 0.0
    token_usage: dict = field(default_factory=dict)   # {'input': int, 'output': int} when available
    failure: str | None = None
    http_status: int | None = None

    def to_json(self) -> dict:
        return {
            'ok': self.ok, 'motor_mode': self.motor_mode, 'failure': self.failure,
            'http_status': self.http_status, 'latency_ms': self.latency_ms,
            'token_usage': self.token_usage,
            'claims': [{'entry_id': c.entry_id, 'quote': c.quote, 'field': c.field,
                        'data_state': c.data_state.value, 'statement': c.statement,
                        'supported': c.supported} for c in self.claims],
            'risk_flags': [{'risk_id': r.risk_id, 'trigger_quote': r.trigger_quote,
                            'explanation': r.explanation} for r in self.risk_flags],
            'source_citations': [{'source_reference': s.source_reference,
                                  'cited_quote': s.cited_quote} for s in self.source_citations],
            'clarification_questions': self.clarification_questions,
            'unsupported_claims': self.unsupported_claims,
        }


class MotorUnavailable(RuntimeError):
    """Provider/transport failure — never a successful evaluation."""


def build_specialist_request(bundle: ClinicalEvidenceBundle, *, transcript: str) -> SpecialistEvaluationRequest:
    if bundle.deidentification not in {'synthetic_only', 'direct_identifiers_redacted'}:
        raise ValueError('Bundle anonimleştirme durumu geçersiz.')
    return SpecialistEvaluationRequest(
        case_ref=bundle.case_ref, contract_version=bundle.contract_version,
        transcript=transcript[:72000],
        bundle_json=json.loads(bundle.model_dump_json()))


def evaluate_over_http(request: SpecialistEvaluationRequest, *, url: str, token: str,
                       timeout: float = MAX_HTTP_TIMEOUT) -> SpecialistEvaluationResult:
    """Post the envelope to the Academic V2 endpoint. Failures stay failures."""
    import time as _time
    started = _time.perf_counter()
    payload = json.dumps(request.to_payload(), ensure_ascii=False).encode('utf-8')
    req = urllib.request.Request(url, method='POST', data=payload,
                                 headers={'Content-Type': 'application/json',
                                          'Authorization': 'Bearer ' + token})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as response:
            raw = response.read(MAX_HTTP_RESPONSE + 1)
        if len(raw) > MAX_HTTP_RESPONSE:
            raise MotorUnavailable('yanıt çok büyük')
        body = json.loads(raw)
        result = SpecialistEvaluationResult(ok=True, motor_mode='http',
                                             latency_ms=(_time.perf_counter() - started) * 1000)
        result.token_usage = {'input': body.get('token_usage', {}).get('input', 0),
                              'output': body.get('token_usage', {}).get('output', 0)}
        result.claims = [SpecialistClaim(entry_id=c['entry_id'], quote=c['quote'], field=c['field'],
                                         data_state=DataState(c['data_state']), statement=c['statement'],
                                         supported=c.get('supported', True))
                         for c in body.get('claims', [])]
        result.risk_flags = [RiskFlag(risk_id=r['risk_id'], trigger_quote=r['trigger_quote'],
                                      explanation=r['explanation']) for r in body.get('risk_flags', [])]
        result.source_citations = [SourceCitation(source_reference=s['source_reference'],
                                                  cited_quote=s['cited_quote'])
                                   for s in body.get('source_citations', [])]
        result.clarification_questions = list(body.get('clarification_questions', []))
        result.unsupported_claims = list(body.get('unsupported_claims', []))
        return result
    except urllib.error.HTTPError as exc:
        raise MotorUnavailable(f'http_{exc.code}') from None
    except (urllib.error.URLError, TimeoutError, ValueError) as exc:
        raise MotorUnavailable(type(exc).__name__.lower()) from None


def evaluate_offline(request: SpecialistEvaluationRequest) -> SpecialistEvaluationResult:
    """Deterministic stand-in engine (no network, no model). Dev-only."""
    import time as _time
    started = _time.perf_counter()
    bundle = ClinicalEvidenceBundle.model_validate(request.bundle_json)
    transcript = request.transcript
    claims, risks, citations, questions, unsupported = [], [], [], [], []
    entry_texts = [(entry.quote or '') + ' ' + (entry.provenance_note or '')
                   for entry in bundle.entries]
    casefold_texts = [text.casefold().replace('ı', 'i') for text in entry_texts]
    casefold_transcript = transcript.casefold().replace('ı', 'i')
    for entry in bundle.entries:
        quote = entry.quote or ''
        text = quote + ' ' + (entry.provenance_note or '')
        if entry.entry_kind == EntryKind.CLARIFICATION_QUESTION:
            questions.append(quote or entry.provenance_note)
            continue
        if entry.entry_kind == EntryKind.CONTRADICTION:
            unsupported.append(quote)
            continue
        supported = bool(quote.strip()) and entry.verification_status.value != 'UNVERIFIED'
        claims.append(SpecialistClaim(
            entry_id=entry.entry_id, quote=quote, field=entry.field,
            data_state=entry.data_state, statement=quote or entry.provenance_note,
            supported=supported))
        if not supported:
            unsupported.append(quote or entry.provenance_note)
        if entry.source_reference and entry.verification_status.value == 'SOURCE_GROUNDED':
            citations.append(SourceCitation(source_reference=entry.source_reference,
                                            cited_quote=(entry.provenance_note or '')[:300]))
        if entry.uncertainty_level == UncertaintyLevel.HIGH:
            questions.append('Bilgi belirsiz, hekim netleştirmeli: ' + (quote or entry.entry_id))
    # Risk rules match across entries: the medication lives in one entry and the
    # planned procedure in another — deterministic literal matching only.
    for risk_id, patient_terms, procedure_terms, explanation in OFFLINE_RISK_RULES:
        patient_hits = [text for text in casefold_texts
                        if any(term in text for term in patient_terms)]
        procedure_hit = any(any(term in text for term in procedure_terms)
                             for text in casefold_texts) or any(
            term in casefold_transcript for term in procedure_terms)
        if patient_hits and procedure_hit:
            for text in patient_hits[:2]:
                risks.append(RiskFlag(risk_id=risk_id, trigger_quote=text.strip()[:500],
                                      explanation=explanation))
    return SpecialistEvaluationResult(
        ok=True, motor_mode='offline-deterministic',
        claims=claims, risk_flags=risks, source_citations=citations,
        clarification_questions=[q for q in _dedupe(questions)],
        unsupported_claims=_dedupe(unsupported),
        latency_ms=(_time.perf_counter() - started) * 1000)


def _dedupe(values):
    seen, out = set(), []
    for value in values:
        key = value.strip()
        if key and key not in seen:
            seen.add(key)
            out.append(value)
    return out


_DRUG_DOSE_RE = re.compile(r'\b(\d+)\s*(mg|ml|g|damla|unit)\b', re.IGNORECASE)


def extract_medication_details(text: str) -> list[str]:
    """Literal medication detail tokens (name candidates with dose/unit)."""
    details = []
    for match in _DRUG_DOSE_RE.finditer(text or ''):
        details.append(match.group(0).strip())
    return details
