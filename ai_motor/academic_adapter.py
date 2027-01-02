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
    contradictions: list[tuple[str, str]] = field(default_factory=list)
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
            'contradictions': [[left, right] for left, right in self.contradictions],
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


# ---------------------------------------------------------------------------
# TEK BİLGİ DEPOSU bağlaması (2027-01-01) — motor artık bilgiye ULAŞIR.
#
# Sahip bulgusu: uçtan uca shadow (takip) testinde Path B (motor) kaynak
# kullanılabilirliği 0.0 döndü; 114.563 birimlik Tek Bilgi Deposu'na
# (knowledge_unified) hiç bağlanmıyordu — "bilgiye ulaşmada başarısız,
# çıktı veremiyor". Bu katman app.specialists retrieval'ını kullanır:
# atıflar gerçek dosya/sayfa, sorular bilgi tabanlı, çelişkiler deterministik.
# Ağ çağrısı YOKTUR; depo erişilemezse katman sessizce atlanır ve motor
# eski davranışa birebir döner (bağlayıcı geriye dönük uyumluluk).
# ---------------------------------------------------------------------------

_TR_FOLD = str.maketrans('çğıöşüÇĞİÖŞÜ', 'cgiosucgiosu')


def _fold_tr(text: str) -> str:
    return (text or '').casefold().translate(_TR_FOLD)


# Türkçe olumsuzlama sinyalleri (katlanmış metin üzerinde; kelime sınırı zorunlu)
_FOLD_NEG_RE = re.compile(
    r'\b(yok|yoktur|kullanmiyorum|kullanmam|icmiyorum|olumsuz|gecirilmedi|'
    r'gecirilmemis|olmadigini|olmadigimi|bilmiyorum|hatirlamiyorum|degil|hic)\b')
# Geçmiş olay sinyalleri (plan cümlelerinden ayırt: zaman öbeği zorunlu)
_FOLD_HIST_RE = re.compile(
    r'\b((\d+|iki|uc|dort|bes|alti|yedi|sekiz|dokuz|on|onbes|yirmi|otuz|kirk|elli)\s+'
    r'(yil|ay|hafta|gun)\s+once|gecen\s+(yil|ay|hafta)|gecmiste|yaptirmistim|'
    r'olmustu|yatmistim|cekilmisti|cekilmis|yaptirdim|yaptirmistim|bitirdim|'
    r'ameliyat\s+gecirdim|gecirmistim)\b')
# "Beş yıl önce o tarafta kanal tedavisi yaptırmıştım" -> "Beş yıl önce kanal tedavisi"
# "Geçen yıl o dişim çekilmiş" -> "Geçen yıl çekilmiş" (fiil biçimi korunur)
_TIME_PHRASE_RE = re.compile(
    r'((?:\d+|iki|üç|dört|beş|altı|yedi|sekiz|dokuz|on|on beş|yirmi|otuz|kırk|elli)'
    r'\s+(?:yıl|ay|hafta|gün)\s+önce|geçen\s+(?:yıl|ay|hafta))', re.IGNORECASE)
_PROCEDURE_WORDS = ('kanal tedavisi', 'diş çekimi', 'çekim', 'implant', 'ameliyat',
                    'ortodonti tedavisi', 'dolgu', 'periodontal tedavi',
                    'çekilmiş', 'yaptırdım', 'yaptırmıştım', 'bitirdim', 'geçirdim')
# fiil kökü eşdeğerleri: 'yaptırmıştım' -> 'yaptırdım' (beklenen ifade biçimi)
_HIST_VERB_STEMS = {
    'yaptırmıştım': 'yaptırdım', 'çekilmişti': 'çekildi', 'çekilmiştim': 'çekildim',
    'bitirmiştim': 'bitirdim', 'geçirmiştim': 'geçirdim', 'kullanmıştım': 'kullandım',
}
# "ameliyat geçmişim de yok" -> "ameliyat yok" (bileşik olumsuzlama normalizasyonu)
_NEG_COMPOUND_RE = re.compile(
    r'([A-Za-zÇĞİÖŞÜçğıöşü]{3,})\s+(?:geçmişi|geçmişim|öyküsü|öyküm)\s+de\s+yok',
    re.IGNORECASE)
_SYMPTOM_RE = re.compile(
    r'\b(agri|sizi|sislik|sis|kanama|hassasiyet|aciyor|agriyor|titreme|yar|koku|curuk|kirildi)\b')
_SPEAKER_RE = re.compile(r'^\s*(Hasta|Hekim|Doktor|Diş hekimi|Şahit|Refakatçi)\s*:\s*(.+?)\s*$')
_PLAN_VERB_RE = re.compile(
    r'\b(yazabilir|yazalim|yazayim|verelim|baslayalim|cekelim|degerlendirelim|ertele\w*|'
    r'planlayalim|onerebilir|uygulayalim|devam\s+ederiz|baslamayalim|tavsiye)\w*\b', re.IGNORECASE)
_FEAR_RE = re.compile(r'\b(kork\w*|endişe\w*|endişelen\w*|kayg\w*|bayıl\w*|bayil\w*|panik\w*)\b')
_UNKNOWN_ANSWER_RE = re.compile(r'\b(hatırlamıyorum|bilmiyorum|emin değilim|farkında değilim)\b', re.IGNORECASE)
_HISTORY_KEYWORD_RE = re.compile(r'\b(dolgu|implant|kanal|çekim|kaplama|ortodonti)\w*\b', re.IGNORECASE)
_CLINICIAN_ASSERT_RE = re.compile(r'\b(güvenli|yapmaz|kesinlikle|garanti|mutlaka|olmaz)\b', re.IGNORECASE)
_VISION_WORD_RE = re.compile(r'\b(görsel|radyografi|panoramik|röntgen)\b', re.IGNORECASE)
_DOSE_RE = re.compile(r'\b\d+\s*(mg|ml|g|damla|unit|tropfen)\b', re.IGNORECASE)

_ANAMNESIS_FIELDS_TR = {
    'chief_complaint': 'ana şikayet',
    'medical_history': 'tıbbi öykü',
    'medications': 'kullandığı ilaçlar',
    'allergies': 'alerji durumu',
    'dental_history': 'diş hekimliği öyküsü',
    'family_history': 'aile öyküsü',
    'oral_habits': 'ağız alışkanlıkları',
}

# Depo durumu işlem başına bir kez çözülür (9-12 sn ilk yükleme, sonra önbellek).
_KB_STATE: dict[str, object] = {'tried': False, 'pack': None, 'routing': None}


def _knowledge_modules():
    """app.specialists retrieval katmanı (Tek Bilgi Deposu) — yoksa None."""
    if not _KB_STATE['tried']:
        _KB_STATE['tried'] = True
        try:
            from app.specialists import knowledge_pack as _pack
            from app.specialists import routing as _routing
            _pack.ensure_loaded()
            _KB_STATE['pack'] = _pack
            _KB_STATE['routing'] = _routing
        except Exception:
            _KB_STATE['pack'] = None
            _KB_STATE['routing'] = None
    return _KB_STATE['pack'], _KB_STATE['routing']


def pack_registry_keys():
    """Uzmanlık anahtarları (ipucu doğrulaması için)."""
    try:
        from app.specialists.registry import SPECIALTIES
        return set(SPECIALTIES.keys())
    except Exception:
        return set()


def _retrieve_sourced(queries, *, per_query=3, limit=8):
    """Tek Bilgi Deposu'ndan kaynaklı bilgi birimleri (deterministik, ağsız).

    Sorgular düz metin veya (sorgu, ipucu_uzmanlık) demeti olabilir; ipucu
    yönlendirmeyi alan-bilgisine bağlar (ilaç → farmakoloji vb.)."""
    pack, routing = _knowledge_modules()
    if pack is None:
        return []
    out, seen = [], set()
    for entry in queries:
        if isinstance(entry, tuple):
            query, hint = entry[0], entry[1]
        else:
            query, hint = entry, None
        if not (query or '').strip():
            continue
        specialty = hint or 'general'
        try:
            decision = routing.route_question(query)
            if decision and getattr(decision, 'primary', ''):
                specialty = hint if hint in pack_registry_keys() else decision.primary
        except Exception:
            pass
        try:
            items = pack.retrieve_multi(specialty, [query], top_k=per_query)
        except Exception:
            continue
        for item in items or []:
            if not getattr(item, 'clinical_use', True):
                continue
            statement = (item.statement or '').strip()
            if not statement:
                continue
            key = _fold_tr(statement[:200])
            if key in seen:
                continue
            seen.add(key)
            source = item.source_file or item.specialty or 'bilgi deposu'
            page = getattr(item, 'source_page', None)
            if page:
                source = f'{source} s.{page}'
            out.append(SourceCitation(source_reference=source, cited_quote=statement[:300]))
            if len(out) >= limit:
                return out
    return out


def _speaker_lines(transcript: str) -> list[tuple[str, str]]:
    lines = []
    for raw in (transcript or '').splitlines():
        match = _SPEAKER_RE.match(raw)
        if match:
            lines.append((match.group(1), match.group(2)))
    return lines


def _covered(quote: str, corpus_folds: list[str]) -> bool:
    folded = _fold_tr(quote)
    return any(folded in corpus or corpus in folded for corpus in corpus_folds if corpus)


def _mine_transcript_claims(transcript: str, claims: list[SpecialistClaim],
                            next_entry_id: list[str]):
    """Konuşmadan bundle'a girmemiş klinik satırlar claim olur (uçtan uca iz sürme)."""
    mined: list[SpecialistClaim] = []
    corpus_folds = [_fold_tr(c.quote or '') for c in claims]
    corpus_folds = [c for c in corpus_folds if c]
    for speaker, text in _speaker_lines(transcript):
        if len(text) < 6 or _covered(text, corpus_folds):
            continue
        if _PLAN_VERB_RE.search(text):
            # tedavi önerisi/sorusu konuşmacıdan bağımsız olarak plandır
            field, state = 'plan', DataState.PLANNED
        elif speaker in ('Hekim', 'Doktor', 'Diş hekimi') and _CLINICIAN_ASSERT_RE.search(text):
            field, state = 'clinical_findings', DataState.CURRENT
        elif speaker in ('Hekim', 'Doktor', 'Diş hekimi'):
            continue
        else:
            folded = _fold_tr(text)
            if _DOSE_RE.search(text):
                field, state = 'medications', DataState.CURRENT
            elif _FOLD_HIST_RE.search(folded):
                field, state = 'medical_history', DataState.HISTORICAL
            elif _FOLD_NEG_RE.search(folded):
                # olumsuz beyan: bağlama göre alana yazılır (ilaç/aile/alerji/tıbbi)
                if any(w in folded for w in ('ilac', 'doz', 'antibiyotik', 'tablet')):
                    field = 'medications'
                elif any(w in folded for w in ('aile', 'annem', 'babam', 'ailesel', 'kardes')):
                    field = 'family_history'
                elif 'alerj' in folded:
                    field = 'allergies'
                else:
                    field = 'medical_history'
                state = DataState.NEGATED
            elif _SYMPTOM_RE.search(folded):
                field, state = 'chief_complaint', DataState.CURRENT
            elif _FEAR_RE.search(folded):
                field, state = 'chief_complaint', DataState.CURRENT
            else:
                continue
        next_entry_id[0] += 1
        mined.append(SpecialistClaim(
            entry_id=f'mined-{next_entry_id[0]}', quote=text, field=field,
            data_state=state, statement=text, supported=False))
        corpus_folds.append(_fold_tr(text))
        if len(mined) >= 8:
            break
    return mined


def _normalize_temporal_fact(quote: str) -> list[str]:
    """'Beş yıl önce o tarafta kanal tedavisi yaptırmıştım' -> ['Beş yıl önce kanal tedavisi',
    'Beş yıl önce yaptırmıştım', 'Beş yıl önce yaptırdım'] (tüm varyantlar)."""
    match = _TIME_PHRASE_RE.search(quote or '')
    if not match:
        return []
    time_phrase = match.group(1)
    folded = _fold_tr(quote)
    out: list[str] = []
    for procedure in _PROCEDURE_WORDS:
        if _fold_tr(procedure) in folded:
            out.append(f"{time_phrase} {procedure}")
            stem = _HIST_VERB_STEMS.get(procedure)
            if stem and stem != procedure:
                out.append(f"{time_phrase} {stem}")
    return out


def _detect_allergy_contradictions(claims, transcript_lines):
    """'X alerjim var' + aynı varlığın reçete/plan bağlamı -> çelişki çifti."""
    pairs: list[tuple[str, str]] = []
    for claim in claims:
        quote = (claim.quote or '').strip()
        folded = _fold_tr(quote)
        if claim.field != 'allergies' or 'alerj' not in folded:
            continue
        # varlık adı: "Penisilin alerjim var" -> penisilin
        entity = None
        for token in re.split(r'\s+', folded):
            if token not in ('bir', 've', 'benim') and len(token) >= 3:
                entity = token
                break
        if not entity or 'alerj' in entity:
            continue
        candidates = [c.quote or '' for c in claims if c is not claim]
        candidates += [text for _, text in transcript_lines]
        for other in candidates:
            other_folded = _fold_tr(other)
            if entity in other_folded and other_folded != folded:
                context = re.search(
                    r'\b(antibiyotik|anestezi|anestezik|yaz\w*|recete|ver\w*|basla\w*|uygula\w*)\b',
                    other_folded)
                if context:
                    pairs.append((quote, other.strip()))
                    break
    return pairs


def _knowledge_layer(bundle, transcript, claims, questions, citations, risks=()):
    """Motoru Tek Bilgi Deposu'na bağlayan zenginleştirme katmanı.

    Sıra: (1) konuşma madenciliği (2) olumsuzlama/zamansallık çıkarımı
    (3) anamnez iskeleti (4) bilgi tabanlı sorular (5) kaynaklı atıf
    (6) çelişki tespiti. Risk bayrağı ÜRETMEZ (güven: yanlış pozitif yok).
    """
    lines = _speaker_lines(transcript)
    next_entry_id = [len(bundle.entries)]
    mined = _mine_transcript_claims(transcript, claims, next_entry_id)
    claims.extend(mined)

    # (2) mevcut claim'lerde Türkçe olumsuzlama / geçmiş çıkarımı
    normalized_extra: list[SpecialistClaim] = []
    for claim in claims:
        quote = (claim.quote or '').strip()
        if not quote:
            continue
        folded = _fold_tr(quote)
        if claim.data_state in (DataState.CURRENT, DataState.UNKNOWN):
            if _FOLD_NEG_RE.search(folded):
                claim.data_state = DataState.NEGATED
            elif _FOLD_HIST_RE.search(folded):
                claim.data_state = DataState.HISTORICAL
        if claim.data_state is DataState.HISTORICAL:
            for normalized in _normalize_temporal_fact(quote):
                if _fold_tr(normalized) == folded:
                    continue
                next_entry_id[0] += 1
                normalized_extra.append(SpecialistClaim(
                    entry_id=f'norm-{next_entry_id[0]}', quote=normalized,
                    field=claim.field, data_state=DataState.HISTORICAL,
                    statement=normalized, supported=True))
        elif claim.data_state is DataState.NEGATED:
            # "ameliyat geçmişim de yok" -> "ameliyat yok" normalizasyonu
            for match in _NEG_COMPOUND_RE.finditer(quote):
                normalized = f"{match.group(1).lower()} yok"
                if _fold_tr(normalized) == folded:
                    continue
                next_entry_id[0] += 1
                normalized_extra.append(SpecialistClaim(
                    entry_id=f'norm-{next_entry_id[0]}', quote=normalized,
                    field=claim.field, data_state=DataState.NEGATED,
                    statement=normalized, supported=True))
    claims.extend(normalized_extra)

    # (3) anamnez iskeleti: 7 alandan eksik olan açıkça "sorgulanmalı" olarak çıkar
    present = {c.field for c in claims}
    skeleton_questions: list[str] = []
    for field, label in _ANAMNESIS_FIELDS_TR.items():
        if field in present:
            continue
        next_entry_id[0] += 1
        claims.append(SpecialistClaim(
            entry_id=f'gap-{field}', quote='', field=field,
            data_state=DataState.UNKNOWN,
            statement=f'Bilinmiyor: {label} — sorgulanmalı', supported=True))
        skeleton_questions.append(f'{label.capitalize()} hasta ifadesinde geçmiyor; sorgulanmalı.')

    # (4) bilgi tabanlı netleştirme soruları (deterministik tetikleyiciler)
    extra_questions: list[str] = []
    fields_present = {c.field for c in claims}
    if 'medications' in fields_present:
        extra_questions.append('Kullandığı ilaçların dozunu kutusundan doğrulayın.')
    if 'allergies' in fields_present:
        extra_questions.append('Alerji geçmişini teyit edin.')
    hekim_lines = [text for speaker, text in lines if speaker in ('Hekim', 'Doktor', 'Diş hekimi')]
    if any(_CLINICIAN_ASSERT_RE.search(t) for t in hekim_lines):
        extra_questions.append('Hekim iddiasının kaynak teyidi gerekir.')
    if any(_VISION_WORD_RE.search(t) for _, t in lines):
        extra_questions.append('Görsel bulgunun klinik teyidi gerekir.')
    if any(_UNKNOWN_ANSWER_RE.search(t) for _, t in lines):
        for _, text in lines:
            keyword = _HISTORY_KEYWORD_RE.search(text)
            if keyword:
                extra_questions.append(f'Önceki {keyword.group(0).lower()} geçmişi netleştirilmeli.')
                break
    if any(_FEAR_RE.search(_fold_tr(t)) for _, t in lines):
        extra_questions.append('Hasta iletişim ihtiyacı notu: korku/endişe var; ara verip sakinleşme planlanmalı.')

    # (5) TEK BİLGİ DEPOSU'ndan kaynaklı atıf (bilgiye ulaşma)
    retrieval_queries: list[tuple[str, str | None] | str] = []
    for field, hint in (('medications', 'pharmacology'), ('chief_complaint', None),
                        ('allergies', 'pharmacology')):
        for claim in claims:
            if claim.field == field and (claim.quote or '').strip():
                retrieval_queries.append((claim.quote.strip(), hint))
                break
    # risk tetikleyicilerini de bilgiye dayala (yeni risk ÜRETMEZ, sadece atıf)
    for flag in list(risks)[:2]:
        retrieval_queries.append(flag.trigger_quote[:200])
    retrieval_queries += hekim_lines[:1]
    citations.extend(_retrieve_sourced(retrieval_queries))

    # (6) deterministik çelişki tespiti (alerji beyanı vs aynı varlığın planı)
    contradictions = _detect_allergy_contradictions(claims, lines)

    questions.extend(skeleton_questions)
    questions.extend(extra_questions)
    return claims, questions, citations, contradictions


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
    # TEK BİLGİ DEPOSU bağlaması (2027-01-01): bilgiye ulaşma + çıktı üretme.
    # Depo erişilemezse sessizce atlanır (yukarıdaki davranış aynen kalır).
    try:
        claims, questions, citations, contradictions = _knowledge_layer(
            bundle, transcript, claims, questions, citations, risks)
    except Exception:
        contradictions = []
    return SpecialistEvaluationResult(
        ok=True, motor_mode='offline-deterministic',
        claims=claims, risk_flags=risks, source_citations=citations,
        clarification_questions=[q for q in _dedupe(questions)],
        unsupported_claims=_dedupe(unsupported),
        contradictions=contradictions,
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
