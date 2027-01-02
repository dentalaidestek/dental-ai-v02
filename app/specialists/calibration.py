"""Güven kalibrasyonu ve kanıt eskimesi — deterministik, sağlayıcısız.

Sahibin beyin-eksikleri listesi (2027-01-02), madde 10: "Güven kalibrasyonu
ve güncel literatür — belirsizlik ve kanıt eskimesi ölçülmeli."

PROBLEM: uzman taslaklarının confidence alanı MODELİN KENDİ BEYANIDIR
(bozuk kalırsa 0.5'e düşer). Model kendine 0.95 verirse bu %95 doğruluk
DEĞİLDİR. grading.py'deki klinik güven katmanı (TIER_CONFIDENCE_CAPS:
official 0.95 → course_notes 0.55) taslaklara HİÇ uygulanmıyordu.

ÇÖZÜM (bu modül):
1. KALİBRASYON: draft confidence = min(model beyanı, kaynakların en iyi
   katmanının güven tavanı). Kaynağı yoksa tavan 0.30 (kanıtsız iddia).
   Uzmanlar-arası çelişki ×0.70; bilgi-düzeyi çelişki adayı ×0.85 (bir kez).
2. KANIT ESKİMESİ: kaynak metinlerinden yıl çıkarılır (19xx/20xx). Tedavi
   kararı desenleri (HOW_DONE/INDICATIONS/CONTRA/AFTER) için TÜM kaynaklar
   eskiyse (eşik: STALENESS_YEARS) uyarı üretilir; yanıt metnine taşınır.

Hiçbir sağlayıcı çağrısı yapılmaz; mevcut akışa yalnızız DEĞİL — bayrak
SPECIALIST_CALIBRATION=0 ile kapatılabilir (davranış öncekiyle birebir).
"""
from __future__ import annotations

import os
import re

from app.specialists.grading import (
    TIER_LABELS, confidence_cap, resolve_tier_precedence)

# Güven tavanları kaynak katmanından; kanıtsız taslak için ayrı tavan.
_NO_SOURCE_CAP = 0.30
_CONTRADICTION_FACTOR = 0.70
_KNOWLEDGE_CONTRADICTION_FACTOR = 0.85

# Tedavi kararlarında kanıt eskimesi eşiği (yıl).
STALENESS_YEARS = 2015

_YEAR_RX = re.compile(r"\b(19\d{2}|20[0-2]\d)\b")

# Tedavi kararı soru desenleri (retrieval_quality.question_pattern ile aynı
# eksen: bu desenlerde güncellik klinik olarak anlamlıdır).
_TREATMENT_PATTERNS = {"HOW_DONE", "INDICATIONS", "CONTRA", "AFTER"}


def calibration_enabled() -> bool:
    raw = (os.getenv("SPECIALIST_CALIBRATION") or "1").strip().lower()
    return raw in {"1", "true", "yes", "on"}


def _source_years(sources: list[dict]) -> list[int]:
    years: list[int] = []
    for source in sources or ():
        text = " ".join(str(source.get(key) or "") for key in
                        ("file", "section", "quote", "evidence_hint"))
        years.extend(int(m) for m in _YEAR_RX.findall(text))
    return years


def calibrate_draft(draft: dict, *, has_contradiction: bool = False,
                    has_knowledge_contradiction: bool = False) -> dict:
    """Taslağın güvenini kanıt katmanına göre kalibre eder; detay döner.

    draft yerinde güncellenir: confidence_raw (model beyanı) saklanır,
    confidence kalibre edilmiş değer olur. Kalibrasyon kapalıysa dokunulmaz.
    """
    detail = {
        "specialty": draft.get("specialty", ""),
        "raw": float(draft.get("confidence") or 0.5),
        "cap": None,
        "tier": "",
        "factors": [],
    }
    if not calibration_enabled():
        detail["calibrated"] = detail["raw"]
        return detail
    sources = draft.get("sources") or ()
    if sources:
        tier, tier_rank = resolve_tier_precedence(
            [str(s.get("file") or "") for s in sources])
        cap = confidence_cap(tier)
        detail["cap"] = cap
        detail["tier"] = tier
        detail["tier_label"] = TIER_LABELS.get(tier, tier)
    else:
        cap = _NO_SOURCE_CAP
        detail["cap"] = cap
        detail["tier"] = "kaynaksız"
        detail["factors"].append("kaynak yok: tavan 0.30")
    calibrated = min(detail["raw"], cap)
    if has_contradiction:
        calibrated *= _CONTRADICTION_FACTOR
        detail["factors"].append("uzmanlar-arası çelişki ×0.70")
    if has_knowledge_contradiction:
        calibrated *= _KNOWLEDGE_CONTRADICTION_FACTOR
        detail["factors"].append("bilgi-düzeyi çelişki adayı ×0.85")
    calibrated = max(0.0, min(1.0, round(calibrated, 3)))
    draft["confidence_raw"] = detail["raw"]
    draft["confidence"] = calibrated
    detail["calibrated"] = calibrated
    return detail


def staleness_warning(question: str, drafts: list[dict]) -> str:
    """Tedavi kararında TÜM kaynaklar eskiyse uyarı metni; yoksa boş.

    Yıl çıkarımı yalnız kaynak etiketlerinden yapılır (dosya/bölüm adları,
    alıntı metni); model beyanı kullanılmaz.
    """
    if not calibration_enabled():
        return ""
    from app.specialists.retrieval_quality import question_pattern
    if question_pattern(question or "") not in _TREATMENT_PATTERNS:
        return ""
    years: list[int] = []
    for draft in drafts or ():
        years.extend(_source_years(draft.get("sources") or ()))
    if not years:
        return ""
    newest = max(years)
    if newest >= STALENESS_YEARS:
        return ""
    return (f"Kanıt eskimesi uyarısı: bu tedavi kararındaki en yeni kaynak "
            f"{newest} yılına ait; güncel kılavuzlarla karşılaştırılması önerilir.")


def summarize(record_drafts_details: list[dict], staleness: str) -> dict:
    """API/denetim görünümü: taslak bazlı kalibrasyon + eskimesi."""
    return {
        "enabled": calibration_enabled(),
        "drafts": [
            {"specialty": d.get("specialty", ""),
             "raw": d.get("raw"),
             "cap": d.get("cap"),
             "tier": d.get("tier", ""),
             "calibrated": d.get("calibrated"),
             "factors": d.get("factors", [])}
            for d in record_drafts_details
        ],
        "staleness_warning": staleness,
    }
