"""ClinicalEvidenceBundle adaptörü — diğer motorlar için uzman değerlendirme çıktısı.

Amaç (2026-12-27 AI-MOTOR koordinasyon sözleşmesi): başmimarın ortak
"ClinicalEvidenceBundle" veri sözleşmesi repo'ya ulaşana kadar, uzman ajan
motorunun çağrılabilir VE KENDİ KENDİNE YETERLİ çıktısını sabit alanlarla
tanımlamak. Görsel motor (bulgu listesi) ve sesli muayene motoru
(transkript/anamnez yapılandırması) bu adaptörü çağırarak bir hastanın klinik
sorusu için uzman kurul değerlendirmesi alabilir; alan adları sözleşme
sağlandığında birebir eşlenebilir.

Güvenlik kuralları (değişmez):
- Bu modül HASTA KAYDI YAZMAZ; salt-okunur değerlendirme üretir. Hekim onayı
  olmadan hasta dosyasına/diş şemasına hiçbir alan aktarılmaz.
- Kaynak önceliği: ders notu (eğitim) > paylaşılan kanıt > runtime öğrenme.
  Eğitim içeriği klinik kararda güncel kılavuzun ÜSTÜNE konamaz; bundle bu
  ayrımı "source_priority_note" ile açıkça taşır.
- Kaynak bağlamı hiç olmayan kritik iddia (doz/kontrendike vb.) hallucination
  riski taşır: overall_confidence 0'a çekilir ve iddia "unsupported" işaretlenir.

İddia destek durumu dürüst üç değerlidir (uydurma boolean yok):
- "sourced": taslağın kullandığı kaynakların bölüm/dosya metniyle terim örtüşmesi var.
- "unverified": taslağın kaynağı var ama örtüşme ölçülemedi (doğrulama hekimde).
- "unsupported": taslağın hiç kaynağı yok (halüsinasyon riski — güven 0'a düşürür).
"""
from __future__ import annotations

from typing import Any

BUNDLE_VERSION = "1.0"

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
    "source_priority_note", "backbone",
)


def _claim_support(claim: str, sources: list[dict]) -> str:
    """İddianın destek durumunu deterministik ölçer (sourced/unverified/unsupported)."""
    if not sources:
        return "unsupported"
    claim_tokens = {t for t in "".join(c if c.isalnum() else " " for c in
                                       (claim or "").casefold()).split() if len(t) > 3}
    haystack = " ".join(f"{s.get('file', '')} {s.get('section', '')} {s.get('topic', '')}"
                        for s in sources).casefold()
    hits = sum(1 for t in claim_tokens if t and t in haystack)
    if claim_tokens and hits >= max(1, len(claim_tokens) // 3):
        return "sourced"
    return "unverified"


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
    for draft in drafts:
        for source in draft.get("sources") or []:
            key = (source.get("file"), source.get("section"), source.get("page"),
                   source.get("origin"))
            if key in seen_units:
                continue
            seen_units.add(key)
            sourced_units.append({
                "file": source.get("file") or "",
                "section": source.get("section") or "",
                "page": source.get("page"),
                "origin": source.get("origin") or "notes",
                "origin_rank": _ORIGIN_RANK.get(source.get("origin") or "notes", 0),
            })
    sourced_units.sort(key=lambda u: -u["origin_rank"])

    claims: list[dict] = []
    uncertainties: list[str] = []
    critical_unsupported: list[str] = []
    for draft in drafts:
        draft_sources = draft.get("sources") or []
        for point in draft.get("key_points") or []:
            support = _claim_support(point, draft_sources)
            critical = any(hint in (point or "").casefold() for hint in _CRITICAL_CLAIM_HINTS)
            if critical and support == "unsupported":
                critical_unsupported.append(f"kaynaksız kritik iddia: {point}")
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
    else:
        overall_confidence = round(best_confidence, 3)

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
             "resolution": c.get("resolution") or ""}
            for c in contradictions],
        "source_quality": [{
            "file": u["file"], "origin": u["origin"],
            "tier": {3: "ders_notu", 2: "ogrenme_hafizasi", 1: "paylasilan_kanit"}.get(
                u["origin_rank"], "bilinmiyor"),
            "publication_date_known": False,
        } for u in sourced_units],
        "overall_confidence": overall_confidence,
        "source_priority_note": (
            "Ders notları eğitim/sınav amaçlıdır; gerçek hasta kararlarında güncel "
            "resmi kılavuz ve sistematik incelemeler daha üst önceliklidir. Çelişkilerde "
            "iki görüş de bundle içinde korunur."),
        "backbone": record.get("backbone") or {},
    }
    assert all(field in bundle for field in _BUNDLE_FIELDS)
    return bundle
