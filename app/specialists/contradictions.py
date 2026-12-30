"""Bilgi birimleri arasında deterministik çelişki tespiti.

Prompt madde ③ (hibrit retrieval: çelişki tespiti): retrieval aynı anda birden
çok birim döndürür; aynı konu terimlerini paylaşan ama zıt yön taşıyan birimler
(ders notu sürümleri, farklı yıl/otorite farkları) tespit edilip bundle'a
taşınmadan önce işaretlenir.

Yöntem (tümü kural tabanlı, sağlayıcı çağrısız):
1. İki birimin konu/iddia terim örtüşmesi eşik değeri geçmeli (aynı konu).
2. Yön tespiti: olumsuzluk belirteci listesi ("kontrendike", "yapılmamalı",
   "sakıncalı"...) ile olumlu/endikasyon belirteci listesi ("endikedir",
   "uygulanır", "tercih edilir"...) zıt işaretliyse çelişki adayıdır.
3. Sayısal değer çelişkisi: aynı terim kümesinde farklı sayısal doz/oran
   iddiaları (ör. "%25" vs "%50") ayrı çelişki türü olarak işaretlenir.

Bu tespit "çelişki VARDIR" kararı değildir; bağlam farkı (farklı hasta grubu,
farklı endikasyon) olabilir. Adaylar bundle'a "knowledge" seviyesinde taşınır
ve hekimin değerlendirmesine sunulur; otomatik çözüm uygulanmaz.
"""
from __future__ import annotations

import re

_WORD = re.compile(r"[a-zçğıöşü0-9]+")
_TURKISH_MAP = str.maketrans("çğıöşü", "cgiosu")
_NUMBER_RE = re.compile(r"%\s*\d+|\d+\s*(?:mg|ml|gr|g|units?)\b", re.IGNORECASE)

_NEGATIVE_MARKERS = (
    "kontrendike", "kontrendikasyon", "yapılmamalı", "uygulanmaz", "uygulanmamalı",
    "sakıncalı", "kaçınılmalı", "yasak", "kesinlikle yasak", "zararlı", "önerilmez",
    "kullanılmaz", "kullanılmamalı", "risklidir", "olumsuz",
)
_POSITIVE_MARKERS = (
    "endikedir", "endikasyon", "uygulanır", "uygulanabilir", "tercih edilir",
    "önerilir", "güvenlidir", "kullanılır", "kullanılabilir", "etkilidir",
    "uygundur", "yapılır",
)

_TOPIC_OVERLAP_MIN = 4
_MAX_CONFLICTS = 8


def _tokens(text: str) -> set[str]:
    return set(_WORD.findall((text or "").casefold().translate(_TURKISH_MAP)))


def _polarity(text: str) -> int:
    """-1 olumsuz, +1 olumlu, 0 yönsüz."""
    lowered = (text or "").casefold()
    if any(marker in lowered for marker in _NEGATIVE_MARKERS):
        return -1
    if any(marker in lowered for marker in _POSITIVE_MARKERS):
        return 1
    return 0


def _numbers(text: str) -> set[str]:
    return set(_NUMBER_RE.findall(text or ""))


def _citation(item) -> dict:
    return {"file": getattr(item, "source_file", "") or "",
            "section": getattr(item, "source_section", "") or "",
            "page": getattr(item, "source_page", None),
            "origin": getattr(item, "origin", "") or ""}


def detect_unit_contradictions(items) -> list[dict]:
    """Retrieval çıktısındaki birimler arası çelişki adayları (deterministik)."""
    prepared = []
    for item in items:
        statement = getattr(item, "statement", "") or ""
        topic = getattr(item, "topic", "") or ""
        if not statement:
            continue
        prepared.append({
            "tokens": _tokens(f"{topic} {statement}"),
            "topic_tokens": _tokens(topic),
            "polarity": _polarity(statement),
            "numbers": _numbers(statement),
            "item": item,
        })
    conflicts: list[dict] = []
    for i in range(len(prepared)):
        for j in range(i + 1, len(prepared)):
            left, right = prepared[i], prepared[j]
            overlap = left["tokens"] & right["tokens"]
            if len(overlap) < _TOPIC_OVERLAP_MIN:
                continue
            topic_overlap = left["topic_tokens"] & right["topic_tokens"]
            shared_numbers = left["numbers"] & right["numbers"]
            kind = None
            if left["polarity"] and right["polarity"] and \
                    left["polarity"] != right["polarity"]:
                kind = "polarity" if topic_overlap else "polarity_weak_topic"
            elif (left["numbers"] and right["numbers"]
                  and len(left["tokens"] & right["tokens"]) >= _TOPIC_OVERLAP_MIN + 2
                  and not shared_numbers and topic_overlap):
                # Aynı konu, farklı sayısal değer iddiaları (doz/oran).
                kind = "numeric"
            if not kind:
                continue
            conflicts.append({
                "level": "knowledge",
                "kind": kind,
                "between": [
                    _citation(left["item"]),
                    _citation(right["item"]),
                ],
                "left": (getattr(left["item"], "statement", "") or "")[:300],
                "right": (getattr(right["item"], "statement", "") or "")[:300],
                "shared_terms": sorted(overlap)[:8],
                "note": ("aynı konu terimleri üzerinde zıt yönlü iddialar"
                         if kind.startswith("polarity") else
                         "aynı konuda farklı sayısal değer iddiaları"),
            })
            if len(conflicts) >= _MAX_CONFLICTS:
                return conflicts
    return conflicts
