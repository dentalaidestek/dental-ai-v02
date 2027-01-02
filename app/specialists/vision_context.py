"""Canlı motora hekim-onaylı görsel kanıt girişi (PR #290, madde 8 — 2027-01-02).

Sahibin listesi: "Görsel ve klinik bütünleştirme — röntgen adayları diğer
klinik kanıtlarla ilişkilendirilmeli."

Var olan durum: görsel motorun çıktısı ClinicalEvidenceBundle'a
(unified_engine_adapters.from_vision_payload) yalnız GÖLGE motorda
taşınıyordu; canlı yanıt hattı (orchestrator.answer_question) görsel kanıt
alamıyordu. Kilitli-test kanıtı olmayan görsel bulguların motora girmemesi
bilinçli sınırdı — bu modül o sınırı KORUYARAK köprüyü kurar:

SÖZLEŞME:
1. Yalnız HEKİM-ONAYLI (clinician_confirmed / hekim_onayli) bulgular kabul
   edilir. model_verified / candidate_only KABUL EDİLMEZ — kilitli test
   başarısı kanıtlanana dek görsel model adayı başına klinik karar taşımaz.
2. Kabul edilen bulgu uzman bağlamına AÇIK ETİKETLE girer
   ('[görsel kanıt|hekim onaylı]' satırı) ama KAYNAK (citation) OLAMAZ:
   görsel bulgu bilgi kaynağı değil, hekim tarafından doğrulanmış GÖZLEM.
   citations allowlist'ine girmez; yanlış aktarım/uydurma kaynak engeli aynen
   çalışır.
3. Bulgu terimi (≤2 ayrı terim) destek sorgusu olarak retrieval'a girer —
   soru ilk-sorgu garantisi korunur (retrieve_multi sözleşmesi).
4. Varsayılan (parametre verilmezse) davranış birebir öncekiyle aynıdır.
"""
from __future__ import annotations

import re

from app.specialists.knowledge_pack import retrieve_multi

MAX_VISION_EVIDENCE = 6
MAX_FINDING_CHARS = 300
MAX_QUERIES = 2

_ACCEPTED_STATES = {"clinician_confirmed", "hekim_onayli", "hekim onaylı",
                    "hekim_onaylı"}
_FDI_RX = re.compile(r"^\s*(1[1-8]|2[1-8]|3[1-8]|4[1-8])\s*(numara|numaralı|"
                     r"no'lu|num)?\s*$", re.IGNORECASE)


class VisionEvidenceError(ValueError):
    """Görsel kanıt girişi sözleşmeye uymuyor (istemci hatası)."""


def validate_vision_evidence(entries) -> tuple[list[dict], list[dict]]:
    """Ham girişleri doğrular; (kabul edilenler, ret gerekçeleri) döner.

    Kabul koşulları: dict + finding (1-300 kr) + review_state hekim onaylı;
    tooth varsa FDI numarası ya da kısa serbest etiket; confidence 0-1.
    """
    accepted: list[dict] = []
    rejected: list[dict] = []
    if entries is None:
        return accepted, rejected
    if not isinstance(entries, list):
        raise VisionEvidenceError("vision_evidence liste olmalı")
    for index, raw in enumerate(entries[:MAX_VISION_EVIDENCE]):
        if not isinstance(raw, dict):
            rejected.append({"index": index, "reason": "girdi dict değil"})
            continue
        finding = str(raw.get("finding") or "").strip()
        if not finding or len(finding) > MAX_FINDING_CHARS:
            rejected.append({"index": index, "reason": "finding boş/çok uzun"})
            continue
        state = str(raw.get("review_state") or "").strip().lower()
        if state not in _ACCEPTED_STATES:
            rejected.append({
                "index": index,
                "reason": ("review_state hekim onaylı olmalı "
                           "(clinician_confirmed/hekim_onayli); model adayı "
                           "kabul edilmez")})
            continue
        tooth = str(raw.get("tooth") or "").strip()
        if tooth and not (_FDI_RX.match(tooth) or len(tooth) <= 30):
            rejected.append({"index": index, "reason": "tooth FDI veya kısa etiket olmalı"})
            continue
        try:
            confidence = float(raw.get("confidence", 0.5))
        except (TypeError, ValueError):
            confidence = 0.5
        confidence = max(0.0, min(1.0, confidence))
        accepted.append({
            "finding": finding,
            "tooth": tooth,
            "confidence": confidence,
            "review_state": "clinician_confirmed",
        })
    return accepted, rejected


def context_lines(accepted: list[dict]) -> list[str]:
    """Uzman prompt bağlamına girecek etiketli satırlar (citation DEĞİL)."""
    lines: list[str] = []
    for entry in accepted:
        tooth = f" {entry['tooth']} dişinde" if entry.get("tooth") else ""
        lines.append(
            f"[görsel kanıt|hekim onaylı|güven:{entry['confidence']:.2f}] "
            f"Röntgende{tooth}: {entry['finding']} — bu bir GÖZLEMdir; bilgi "
            f"kaynağı DEĞİLDİR, klinik doğrulama ister.")
    return lines


def support_queries(accepted: list[dict]) -> list[str]:
    """Bulgu terimlerinden destek retrieval sorguları (≤MAX_QUERIES)."""
    queries: list[str] = []
    for entry in accepted:
        term = entry["finding"].strip()
        if term and term not in queries:
            queries.append(term)
    return queries[:MAX_QUERIES]


def enrich_context(specialty: str, queries: list[str], vision_lines: list[str],
                   *, runtime_session=None) -> str:
    """Görsel kanıt satırları + bulgu terimi retrieval'ı: birleşik bağlam.

    Sözleşme: görsel satırlar bağlamın BAŞINDA, net etiketle; bulgu terimi
    için ayrı retrieval (top_k=4) yapılır ve normal bilgi birimleri olarak
    eklenir. Görsel bulgu citation listesine ASLA girmez.
    """
    parts: list[str] = []
    if vision_lines:
        parts.append("GÖRSEL KANIT (hekim onaylı gözlemler):\n"
                     + "\n".join(f"- {line}" for line in vision_lines))
    if queries:
        items = []
        try:
            items = retrieve_multi(specialty, queries, top_k=4,
                                   include_shared=True,
                                   runtime_session=runtime_session)
        except Exception:
            items = []
        if items:
            parts.append("GÖRSEL BULGU İLE İLİŞKİLİ BİLGİ BİRİMLERİ:\n"
                         + "\n".join(f"- {item.as_context_line()}"
                                     for item in items))
    return "\n\n".join(parts)
