"""Specialist değerlendirme adaptörü — Ekip 00 sözleşmesine uyum + zengin görünüm.

İki katman (2026-12-27 AI-MOTOR koordinasyon sözleşmesi):

1) **Kanonik protokol (Ekip 00, issue #287):** `SpecialistAgent` —
   `assess(facts, vision, literature) -> SpecialistAssessment` (00 branch'i
   `app/unified_clinical_engine.py` içinde tanımlar). Bu modül o protokolün
   GERÇEK uygulamasını sunar: her uzmanlık ajanı, 00'ın orkestratöründen gelen
   olguları/görsel bulguları/literatürü alır, kendi bilgi paketinden kaynaklı
   değerlendirme üretir. `app.clinical_evidence_bundle` (00 branch'i) merge
   edilene kadar import-tolerant shim kullanılır; merge sonrası kanonik model
   otomatik devreye girer (ikinci sözleşme KURULMAZ).

2) **Zengin danışma görünümü:** `to_clinical_evidence_bundle(record)` — bu
   modülün kendi orkestratör kaydını 9 alanda (ilgili uzmanlar, gerekçe,
   kaynaklı birimler, iddialar, belirsizlik, eksik bilgi, çelişkiler, kaynak
   kalitesi, güven) açan görünümdür; `/specialists/ask` tüketicileri içindir.

Güvenlik kuralları (değişmez):
- Bu modül HASTA KAYDI YAZMAZ; salt-okunur değerlendirme üretir. Hekim onayı
  olmadan hasta dosyasına/diş şemasına hiçbir alan aktarılmaz.
- Kanonik sözleşme PII taşıyan bundle'ı reddeder; bu adaptör girdilerinin
  sözleşmece temiz olduğu varsayılır (00 ajanıyla aynı varsayım).
- Kaynak önceliği: ders notu (eğitim) > paylaşılan kanıt > runtime öğrenme.
  Eğitim içeriği klinik kararda güncel kılavuzun ÜSTÜNE konamaz.
- Kaynak bağlamı yoksa ABSTAIN: kanonik kural gereği dayanaksız iddia üretilmez.

İddia destek durumu dürüst üç değerlidir (uydurma boolean yok):
- "sourced": taslağın kullandığı kaynakların bölüm/dosya metniyle terim örtüşmesi var.
- "unverified": taslağın kaynağı var ama örtüşme ölçülemedi (doğrulama hekimde).
- "unsupported": taslağın hiç kaynağı yok (halüsinasyon riski — güven 0'a düşürür).
"""
from __future__ import annotations

import hashlib
from enum import Enum
from typing import Any
import re

from app.specialists import grading

from app.specialists.registry import SPECIALTIES

BUNDLE_VERSION = "1.0"

# ---------------------------------------------------------------------------
# Kanonik sözleşme importu (Ekip 00, app/clinical_evidence_bundle.py).
# Merge edilene kadar duck-typed shim; alan adları birebir aynıdır.
# ---------------------------------------------------------------------------
try:  # pragma: no cover - merge sonrası yürür
    from app.clinical_evidence_bundle import (AssessmentStatus, ClinicalFact,
                                               EvidenceUnit, LiteratureEvidence,
                                               SpecialistAssessment, VisionEvidence)
    CANONICAL_CONTRACT = True
except Exception:  # pragma: no cover - merge öncesi shim yürür
    CANONICAL_CONTRACT = False


class _ShimAssessmentStatus(str, Enum):
    SUPPORT = "support"
    UNCERTAIN = "uncertain"
    ABSTAIN = "abstain"


class _ShimEvidenceUnit:
    """Kanonik alan iskeleti (pydantic yoksa)."""

    def __init__(self, source_id: str, source_quote: str, note: str | None = None):
        self.source_id = source_id
        self.source_quote = source_quote
        self.note = note


class _ShimClinicalFact:
    def __init__(self, *, id: str, field: str, value: str = "", negated: bool = False,
                 speaker: str = "PATIENT", source: str = "TRANSCRIPT",
                 quote: str | None = None, confidence: float | None = None,
                 verification: str = "model_generated", captured_at=None):
        self.id = id
        self.field = field
        self.value = value
        self.negated = negated
        self.speaker = speaker
        self.source = source
        self.quote = quote
        self.confidence = confidence
        self.verification = verification
        self.captured_at = captured_at


class _ShimVisionEvidence:
    def __init__(self, *, image_type: str, finding_code: str, label: str | None = None,
                 tooth_fdi: int | None = None, surface: str | None = None,
                 score: float | None = None, model_version: str = "",
                 source_motor: str | None = None, bbox=None, polygon=None,
                 candidate_only: bool = False, review_state: str = "UNREVIEWED",
                 captured_at=None):
        self.image_type = image_type
        self.finding_code = finding_code
        self.label = label
        self.tooth_fdi = tooth_fdi
        self.surface = surface
        self.score = score
        self.model_version = model_version
        self.source_motor = source_motor
        self.bbox = bbox
        self.polygon = polygon
        self.candidate_only = candidate_only
        self.review_state = review_state
        self.captured_at = captured_at


class _ShimLiteratureEvidence:
    def __init__(self, *, source_id: str, title: str | None = None,
                 doc_type: str | None = None, published_on=None, retrieved_on=None,
                 passages: list | None = None, evidence_level: str = "UNKNOWN",
                 clinical_use: bool = True, patient_applicable: bool | None = None):
        self.source_id = source_id
        self.title = title
        self.doc_type = doc_type
        self.published_on = published_on
        self.retrieved_on = retrieved_on
        self.passages = passages or []
        self.evidence_level = evidence_level
        self.clinical_use = clinical_use
        self.patient_applicable = patient_applicable


class _ShimSpecialistAssessment:
    """Alan-uyumlu yedek; kanonik anahtar reddi durumunda da değerlendirme taşınır."""

    def __init__(self, *, specialty: str, status=None, summary: str = "",
                 evidence: list | None = None, supported_fact_ids: list | None = None,
                 uncertain_fact_ids: list | None = None, uncertainties: list | None = None,
                 contradictions: list | None = None, questions: list | None = None):
        if specialty not in SPECIALTIES:
            raise ValueError(f"Bilinmeyen uzmanlık anahtarı: {specialty!r}")
        self.specialty = specialty
        self.status = status or AssessmentStatus.UNCERTAIN
        self.summary = summary
        self.evidence = evidence or []
        self.supported_fact_ids = supported_fact_ids or []
        self.uncertain_fact_ids = uncertain_fact_ids or []
        self.uncertainties = uncertainties or []
        self.contradictions = contradictions or []
        self.questions = questions or []


if not CANONICAL_CONTRACT:
    AssessmentStatus = _ShimAssessmentStatus
    EvidenceUnit = _ShimEvidenceUnit
    ClinicalFact = _ShimClinicalFact
    VisionEvidence = _ShimVisionEvidence
    LiteratureEvidence = _ShimLiteratureEvidence
    SpecialistAssessment = _ShimSpecialistAssessment


# 00'ın kanonik SPECIALTY_SETI (dental_rag.specialty_router) 13 anahtardır;
# uzman ajan registry'si 20 anahtar taşır. Birebir eşlenenler burada map'lenir,
# kalan 7 anahtar 00'a RAPORLANMIŞ sözleşme açığıdır (bkz. issue #287 yorumu).
_CANONICAL_SPECIALTY_ALIASES = {
    "public_health": "dental_public_health",
}


def canonical_specialty_key(specialty_key: str) -> str:
    """Kanonik sözleşmenin beklediği anahtara çevirir (yalnız birebir eşlenenler)."""
    if CANONICAL_CONTRACT:
        mapped = _CANONICAL_SPECIALTY_ALIASES.get(specialty_key, specialty_key)
        return mapped
    return specialty_key


_ORIGIN_RANK = {"notes": 3, "runtime": 2, "shared": 1}
# Doz/sıklık/kontrendikasyon taşıyan iddialar: kaynaksızsa güven 0'a düşürür.
# '%' karakteri substring olarak da taranır (konsantrasyon iddiaları).
_CRITICAL_CLAIM_HINTS = ("mg", "doz", "dozaj", "miligram", "gram", "tablet",
                         "kapsül", "damla", "günde", "günlük", "defa",
                         "kontrendike", "kesinlikle yasak", "alerjik", "anafilaksi", "%")

_BUNDLE_FIELDS = (
    "bundle_version", "question", "relevant_specialists", "specialty_justifications",
    "sourced_knowledge_units", "clinical_claims", "uncertainties", "missing_information",
    "inter_specialist_contradictions", "source_quality", "overall_confidence",
    "evidence_grading", "source_priority_note", "backbone",
)


_CLAIM_TURKISH_FOLD = str.maketrans("çğıöşü", "cgiosu")
_CLAIM_WORD_RE = re.compile(r"[a-z0-9]+")
_CLAIM_STOPWORDS = frozenset({
    "olan", "olarak", "gerekir", "gerekli", "olabilir", "edilir",
    "edilmesi", "olması", "sonra", "önce", "için", "with", "from",
})


def _claim_tokens(text: str) -> set[str]:
    folded = (text or "").casefold().translate(_CLAIM_TURKISH_FOLD)
    return {token for token in _CLAIM_WORD_RE.findall(folded)
            if len(token) > 3 and token not in _CLAIM_STOPWORDS}


_SOURCE_EXCERPT_CACHE: dict[str, dict[tuple[str, str, str, str], list[str]]] = {}


def reset_source_excerpt_cache() -> None:
    _SOURCE_EXCERPT_CACHE.clear()


def _source_excerpt_for(source: dict) -> str:
    """Resolve actual retrieval-unit text by citation coordinates; metadata alone is not evidence."""
    from app.specialists import knowledge_pack

    root = knowledge_pack.pack_root()
    mapping = _SOURCE_EXCERPT_CACHE.get(root)
    if mapping is None:
        knowledge_pack.ensure_loaded()
        mapping = {}
        for specialty_key in knowledge_pack._CACHE.notes:
            for item in knowledge_pack.notes_units(specialty_key):
                key = (
                    item.source_file or "",
                    item.source_section or "",
                    str(item.source_page or ""),
                    item.origin or "notes",
                )
                excerpt = " ".join(
                    part.strip() for part in (item.statement, item.details)
                    if part and part.strip()
                )
                if excerpt:
                    bucket = mapping.setdefault(key, [])
                    if len(bucket) < 3:
                        bucket.append(excerpt[:600])
        _SOURCE_EXCERPT_CACHE[root] = mapping

    key = (
        str(source.get("file") or ""),
        str(source.get("section") or ""),
        str(source.get("page") or ""),
        str(source.get("origin") or "notes"),
    )
    return " ".join(mapping.get(key, ()))[:1800]


def _with_knowledge_excerpts(sources: list[dict]) -> list[dict]:
    enriched = []
    for source in sources:
        item = dict(source)
        if not item.get("knowledge_excerpt"):
            item["knowledge_excerpt"] = _source_excerpt_for(item)
        enriched.append(item)
    return enriched


def _claim_support(claim: str, sources: list[dict]) -> str:
    """Yalnız retrieval bilgi metniyle iddia ankrajı arar; dosya/bölüm adı kanıt değildir.

    knowledge_excerpt, KnowledgeItem.statement/details alanlarından gelir;
    orijinal yayından birebir alıntı olduğu iddia edilmez. Bu kontrol anlamsal
    doğrulama değildir; yetersiz metin eşleşmesi fail-closed olarak unverified kalır.
    """
    if not sources:
        return "unsupported"
    claim_tokens = _claim_tokens(claim)
    if len(claim_tokens) < 2:
        return "unverified"
    source_tokens: set[str] = set()
    for source in sources:
        excerpt = source.get("knowledge_excerpt")
        if isinstance(excerpt, str) and excerpt.strip():
            source_tokens.update(_claim_tokens(excerpt))
    if not source_tokens:
        return "unverified"
    hits = len(claim_tokens & source_tokens)
    coverage = hits / len(claim_tokens)
    return "sourced" if hits >= 2 and coverage >= 0.60 else "unverified"


def to_clinical_evidence_bundle(record: dict, *, question: str | None = None) -> dict[str, Any]:
    """Orkestratör kaydını ClinicalEvidenceBundle'a dönüştürür (salt-okunur).

    record: orchestrator.answer_question'ın döndürdüğü tam kayıt.
    question: soru metni (record'da yoksa zorunlu).
    """
    if not isinstance(record, dict):
        raise TypeError("record bir orchestrator yanıt sözlüğü olmalı")
    question = question or record.get("question") or ""
    if not question:
        raise ValueError("question alanı boş olamaz")

    drafts = record.get("drafts") or []
    routed = record.get("routed") or []
    contradictions = record.get("contradictions") or []

    relevant_specialists = [d.get("specialty") for d in drafts if d.get("specialty")]
    justifications = [{"specialty": r.get("specialty"),
                       "reasons": r.get("reasons") or []}
                      for r in routed if r.get("specialty")]

    sourced_units: list[dict] = []
    seen_units: set[tuple] = set()
    unit_tier_map = grading.source_file_tier_map()
    for draft in drafts:
        for source in _with_knowledge_excerpts(draft.get("sources") or []):
            key = (source.get("file"), source.get("section"), source.get("page"),
                   source.get("origin"))
            if key in seen_units:
                continue
            seen_units.add(key)
            unit_tier = unit_tier_map.get(source.get("file") or "", "course_notes")
            sourced_units.append({
                "file": source.get("file") or "",
                "section": source.get("section") or "",
                "page": source.get("page"),
                "origin": source.get("origin") or "notes",
                "origin_rank": _ORIGIN_RANK.get(source.get("origin") or "notes", 0),
                "evidence_tier": unit_tier,
                "evidence_tier_label": grading.TIER_LABELS.get(unit_tier, "bilinmiyor"),
            })
    sourced_units.sort(key=lambda u: -u["origin_rank"])

    claims: list[dict] = []
    uncertainties: list[str] = []
    critical_unsupported: list[str] = []
    for draft in drafts:
        draft_sources = _with_knowledge_excerpts(draft.get("sources") or [])
        for point in draft.get("key_points") or []:
            support = _claim_support(point, draft_sources)
            critical = any(hint in (point or "").casefold() for hint in _CRITICAL_CLAIM_HINTS)
            if critical and support != "sourced":
                critical_unsupported.append(f"kaynak metniyle doğrulanmamış kritik iddia: {point} ({support})")
            claims.append({
                "specialty": draft.get("specialty"),
                "claim": point,
                "support": support,
                "critical": critical,
            })
        uncertainties.extend(draft.get("caveats") or [])
    uncertainties = list(dict.fromkeys(u for u in uncertainties if u))

    missing_information = list(record.get("errors") or [])
    missing_information.extend(
        f"{', '.join(c.get('specialties') or [])}: çelişki çözüm kaydı yok"
        for c in contradictions if not c.get("resolution"))
    missing_information.extend(critical_unsupported)

    best_confidence = max((d.get("confidence") or 0.0 for d in drafts), default=0.0)
    if critical_unsupported or not sourced_units:
        overall_confidence = 0.0
        bundle_source_tier = "course_notes"
    else:
        # Madde ⑦ — klinik güven seviyesi tavanı: yalnızca ders notu seviyesindeki
        # kaynaklarla desteklenen klinik değerlendirme en fazla 0.65 güven
        # taşıyabilir; resmi kılavuz desteği 0.95'e kadar serbesttir.
        source_tier, _rank = grading.resolve_tier_precedence(
            [str(u.get("file") or "") for u in sourced_units])
        bundle_source_tier = source_tier
        overall_confidence = round(min(best_confidence, grading.confidence_cap(source_tier)), 3)

    bundle: dict[str, Any] = {
        "bundle_version": BUNDLE_VERSION,
        "question": question,
        "relevant_specialists": relevant_specialists,
        "specialty_justifications": justifications,
        "sourced_knowledge_units": sourced_units,
        "clinical_claims": claims,
        "uncertainties": uncertainties,
        "missing_information": missing_information,
        "inter_specialist_contradictions": [
            {"between": c.get("specialties") or [],
             "left": c.get("left"), "right": c.get("right"),
             "level": "draft",
             "resolution": c.get("resolution") or ""}
            for c in contradictions]
        + [
            {"between": c.get("between") or [],
             "left": c.get("left"), "right": c.get("right"),
             "level": c.get("level", "knowledge"),
             "kind": c.get("kind", ""),
             "shared_terms": c.get("shared_terms") or [],
             "note": c.get("note") or "",
             "resolution": ""}  # bilgi düzeyi çelişkilerde otomatik çözüm YOK
            for c in record.get("knowledge_contradictions") or ()],
        "source_quality": [{
            "file": u["file"], "origin": u["origin"],
            "tier": {3: "ders_notu", 2: "ogrenme_hafizasi", 1: "paylasilan_kanit"}.get(
                u["origin_rank"], "bilinmiyor"),
            "evidence_tier": u.get("evidence_tier", "course_notes"),
            "publication_date_known": False,
        } for u in sourced_units],
        "evidence_grading": {
            "best_tier": bundle_source_tier,
            "best_tier_label": grading.TIER_LABELS.get(bundle_source_tier, "bilinmiyor"),
            "confidence_cap": grading.confidence_cap(bundle_source_tier),
            "rules": grading.grading_rules(),
        },
        "overall_confidence": overall_confidence,
        "source_priority_note": (
            "Ders notları eğitim/sınav amaçlıdır; gerçek hasta kararlarında güncel "
            "resmi kılavuz ve sistematik incelemeler daha üst önceliklidir. Çelişkilerde "
            "iki görüş de bundle içinde korunur."),
        "backbone": record.get("backbone") or {},
    }
    assert all(field in bundle for field in _BUNDLE_FIELDS)
    return bundle


# ---------------------------------------------------------------------------
# Ekip 00 kanonik SpecialistAgent protokolü uygulaması
# (assess(facts, vision, literature) -> SpecialistAssessment).
# ---------------------------------------------------------------------------

_MAX_EVIDENCE_UNITS = 8
_SOURCE_QUOTE_LIMIT = 1800
_SUMMARY_LIMIT = 4000
_VERIFIED_FACT_STATES = frozenset({"PATIENT_STATED", "CLINICIAN_VERIFIED"})


def _is_verified_fact(fact) -> bool:
    """Doğrulama durumunu enum/str ve büyük/küçük harf farkından bağımsız okur."""
    verification = getattr(fact, "verification", "") or ""
    value = getattr(verification, "value", verification)
    return str(value).upper() in _VERIFIED_FACT_STATES


def _fact_lines(facts: list) -> list[str]:
    """Doğrulama yanında zaman, konuşmacı, FDI ve kaynak provenance bilgisini korur."""
    def _enum_text(fact, name: str, default: str = "") -> str:
        raw = getattr(fact, name, default)
        return str(getattr(raw, "value", raw) or default)

    def _context(fact) -> str:
        parts = []
        speaker = _enum_text(fact, "speaker", "unknown")
        state = _enum_text(fact, "data_state", "unknown")
        attribution = _enum_text(fact, "speaker_attribution", "unknown")
        verification_status = _enum_text(fact, "verification_status", "unverified")
        uncertainty = _enum_text(fact, "uncertainty_level", "unknown")
        if speaker:
            parts.append(f"konuşmacı={speaker}")
        if state:
            parts.append(f"zaman_durumu={state}")
            if state == "HISTORICAL":
                parts.append("GEÇMİŞ — güncel hasta durumu olarak kabul etme")
            elif state == "PLANNED":
                parts.append("PLANLANMIŞ — yapılmış işlem olarak kabul etme")
            elif state == "NEGATED":
                parts.append("OLUMSUZ BEYAN — pozitif bulguya çevirme")
            elif state == "UNKNOWN":
                parts.append("ZAMANSAL DURUM BELİRSİZ")
        if speaker == "family":
            parts.append("AİLE KONUŞMACISI — hastanın kendi beyanı değildir")
        elif speaker == "other_person":
            parts.append("DİĞER KİŞİ KONUŞMACISI — hastaya ait olgu değildir")
        elif speaker == "unknown":
            parts.append("KONUŞMACI BELİRSİZ — hastaya atfetme")
        if attribution:
            parts.append(f"konuşmacı_atfı={attribution}")
        if verification_status:
            parts.append(f"kanıt_durumu={verification_status}")
        fdi = getattr(fact, "fdi_tooth", None)
        if fdi:
            parts.append(f"FDI={fdi}")
        timestamp = getattr(fact, "timestamp", None)
        if timestamp:
            parts.append(f"timestamp={timestamp}")
        source_reference = getattr(fact, "source_reference", None)
        if source_reference:
            parts.append(f"source_reference={source_reference}")
        if uncertainty and uncertainty != "UNKNOWN":
            parts.append(f"uncertainty_level={uncertainty}")
        uncertainty_note = getattr(fact, "uncertainty_note", None)
        if uncertainty_note:
            parts.append(f"belirsizlik_notu={uncertainty_note}")
        provenance_note = getattr(fact, "provenance_note", None)
        if provenance_note:
            parts.append(f"provenance={provenance_note}")
        return " [" + "; ".join(parts) + "]" if parts else ""

    verified = [f for f in (facts or []) if _is_verified_fact(f)]
    generated = [f for f in (facts or []) if not _is_verified_fact(f)]
    lines: list[str] = ["DOĞRULANMIŞ OLGULAR (hasta/hekim onaylı):"]
    if verified:
        for f in verified:
            negation = " (OLUMSUZ BEYAN)" if getattr(f, "negated", False) else ""
            quote = f" | alıntı: {f.quote}" if getattr(f, "quote", None) else ""
            lines.append(f"- {f.field}: {f.value}{negation}{quote}{_context(f)}")
    else:
        lines.append("- (yok)")
    if generated:
        lines.append("ONAYSIZ / MODEL-ÇIKIMLI VEYA BAŞKA KONUŞMACI OLGULARI (hasta/hekim onayı değildir; ihtiyatla ele al):")
        lines.extend(
            f"- {f.field}: {f.value}"
            + (" (OLUMSUZ BEYAN)" if getattr(f, "negated", False) else "")
            + _context(f)
            for f in generated
        )
    return lines


def _vision_lines(vision: list) -> list[str]:
    if not vision:
        return []
    lines = ["GÖRSEL MOTOR BULGULARI (candidate_only kesin tanı değildir):"]
    for v in vision:
        tooth = f" (diş {v.tooth_fdi})" if getattr(v, "tooth_fdi", None) else ""
        score = f" skor={v.score:.2f}" if isinstance(getattr(v, "score", None), float) else ""
        candidate = " [aday]" if getattr(v, "candidate_only", False) else ""
        lines.append(f"- {v.finding_code}{tooth}{score}{candidate}")
    return lines


def _literature_lines(literature: list) -> list[str]:
    usable = [l for l in (literature or []) if getattr(l, "clinical_use", True)]
    blocked = len(literature or []) - len(usable)
    if not usable and not blocked:
        return []
    lines = ["LİTERATÜR (birebir alıntı yapılabilir kaynaklar):"]
    for l in usable:
        for passage in (getattr(l, "passages", None) or [])[:3]:
            lines.append(f"- [{l.source_id}] {str(passage)[:500]}")
        if not (getattr(l, "passages", None) or []):
            lines.append(f"- [{l.source_id}] {getattr(l, 'title', '') or '(pasaj yok)'}")
    if blocked:
        lines.append(f"- ({blocked} kaynak clinical_use=false — klinik dayanak YAPILMAZ)")
    return lines


def _pack_unit_source_id(specialty: str, file: str, section: str, page) -> str:
    """Sözleşme sınırına uyan deterministik opak kaynak kimliği (≤80 karakter)."""
    raw = "|".join([specialty, file or "", section or "", str(page)])
    digest = hashlib.sha1(raw.encode("utf-8")).hexdigest()[:16]
    return f"pk-{digest}"


def _fact_value_tokens(value: str) -> set[str]:
    from app.specialists.routing import _tokens
    return _tokens(value or "")


class SpecialistAgentAdapter:
    """Ekip 00 SpecialistAgent protokolünün uzman-ajan motoru uygulaması.

    - `specialty`: 20 uzmanlık anahtarından biri (registry doğrulaması).
    - `assess(facts, vision, literature)`: tek uzmanlık için SAĞLAYICI BÜTÇELİ,
      kaynaklı değerlendirme. Kanonik kural: ABSTAIN iken evidence taşınmaz.
    - Girdi olgularının sözleşmece PII-temiz olduğu varsayılır (00 ajanıyla aynı).
    - Hasta kaydı YAZMAZ; çıktı hekim onayına sunulacak aday değerlendirmedir.
    """

    def __init__(self, specialty: str):
        if specialty not in SPECIALTIES:
            raise ValueError(f"Bilinmeyen uzmanlık anahtarı: {specialty!r}")
        self.specialty = specialty
        self.label = SPECIALTIES[specialty].label

    def _question_from(self, facts: list, vision: list, literature: list) -> str:
        parts: list[str] = [f"{self.label} uzmanlığı açısından bu klinik olgunun değerlendirmesini yap:"]
        parts.extend(_fact_lines(facts))
        parts.extend(_vision_lines(vision))
        parts.extend(_literature_lines(literature))
        return "\n".join(parts)

    def _assessment(self, **kwargs) -> "SpecialistAssessment":
        """Kanonik modelle kur; anahtar sözleşmede yoksa alan-uyumlu yedekle düş.

        00'ın kanonik SPECIALTY_SETI şimdilik 13 anahtar (dental_rag kaynağı);
        registry 20 anahtar taşır. Birebir eşlenenler map'lenir; kalanlar için
        değerlendirme KAYBOLMAZ — alan-uyumlu yedek nesne döner ve belirsizlik
        notu eklenir (sözleşme açığı 00'a raporlanmıştır).
        """
        kwargs["specialty"] = canonical_specialty_key(self.specialty)
        try:
            return SpecialistAssessment(**kwargs)
        except Exception:
            kwargs["specialty"] = self.specialty
            kwargs.setdefault("uncertainties", []).insert(
                0, "Kanonik sözleşme bu uzmanlık anahtarını henüz tanımiyor; "
                   "alan-uyumlu yedek tipte döndürüldü (00'a raporlandı).")
            return _ShimSpecialistAssessment(**kwargs)

    def assess(self, facts: list, vision: list, literature: list) -> "SpecialistAssessment":
        from app.specialists import knowledge_pack
        from app.specialists.orchestrator import specialist_draft
        from app.specialists.provider import SpecialistUnavailable, agents_enabled

        def _abstain(summary: str) -> "SpecialistAssessment":
            return self._assessment(status=AssessmentStatus.ABSTAIN,
                                    summary=summary[:_SUMMARY_LIMIT],
                                    evidence=[],
                                    questions=[])

        if not agents_enabled():
            return _abstain("Uzmanlık ajanları bu dağıtımda kapalı "
                            "(SPECIALIST_AGENTS_ENABLED=0); dayanaksız değerlendirme üretilmedi.")
        prompt = self._question_from(facts, vision, literature)
        try:
            items = knowledge_pack.retrieve(self.specialty, prompt, top_k=_MAX_EVIDENCE_UNITS,
                                            include_shared=True)
        except Exception:
            items = []
        if not items:
            return _abstain("Bu uzmanlık için bilgi paketinde ilgili kaynak bulunamadı; "
                            "kaynaksız iddia üretilmez.")
        try:
            draft = specialist_draft(self.specialty, prompt,
                                     retrieval_queries=[prompt],
                                     retrieved_items=items)
        except SpecialistUnavailable as exc:
            return _abstain(f"Sağlayıcı zinciri yanıt veremedi ({exc}); değerlendirme üretilemedi.")

        evidence: list[EvidenceUnit] = []
        for item in items[:_MAX_EVIDENCE_UNITS]:
            source_id = _pack_unit_source_id(item.specialty, item.source_file,
                                             item.source_section, item.source_page)
            note = (f"dosya: {item.source_file} > {item.source_section}"
                    + (f", s.{item.source_page}" if item.source_page else "")
                    + f" | köken: {item.origin}")[:800]
            evidence.append(EvidenceUnit(source_id=source_id,
                                         source_quote=(item.statement or "")[:_SOURCE_QUOTE_LIMIT],
                                         note=note))

        answer_text = f"{draft.get('answer') or ''} {' '.join(draft.get('key_points') or [])}"
        answer_tokens = _fact_value_tokens(answer_text)
        supported: list[str] = []
        uncertain: list[str] = []
        for fact in facts or []:
            overlap = _fact_value_tokens(getattr(fact, "value", "")) & answer_tokens
            if answer_tokens and len(overlap) >= 2:
                supported.append(fact.id)
            else:
                uncertain.append(fact.id)

        uncertainties: list[str] = list(draft.get("caveats") or [])[:6]
        if any(not _is_verified_fact(f) for f in (facts or [])):
            uncertainties.append("Model-üretimi (onaysız) olgular değerlendirmeye girdi; "
                                 "hasta/hekim onayıyla teyit gerekir.")

        # items boşken yukarıda ABSTAIN döndürülür; burada evidence daima doludur.
        status = AssessmentStatus.SUPPORT
        if draft.get("confidence", 0.0) < 0.5 or not draft.get("sources"):
            status = AssessmentStatus.UNCERTAIN

        return self._assessment(status=status,
                                summary=(draft.get("answer") or "")[:_SUMMARY_LIMIT],
                                evidence=evidence,
                                supported_fact_ids=supported,
                                uncertain_fact_ids=uncertain,
                                uncertainties=uncertainties,
                                questions=[])


def specialist_agents_for(keys: list[str]) -> list[SpecialistAgentAdapter]:
    """Verilen uzmanlık anahtarları için protokole uyan ajan listesi."""
    return [SpecialistAgentAdapter(key) for key in keys if key in SPECIALTIES]
