"""Deterministik kaynak bağlama (grounding) denetimi — PR #290 madde 3.

Sahibin tespiti: "Kendi kendini onaylama problemi çözülmeli. Sorunun beklenen
cevabını da model oluşturuyor, cevabı değerlendiren de model. Aynı yanlış
bilgi hem soru hem cevap hem değerlendirme sürecinde korunabilir. Kaynak
doğrulaması olmadan öğretilmiş bir birimin doğrulanmış bilgiye dönüşmesine
izin verilmemeli."

KURAL (bağlayıcı):
- Model kendi kendini EĞİTEBİLİR ama kendi ürettiği bilgiyi kendi başına
  KLİNİK GERÇEK olarak ONAYLAYAMAZ.
- Öğretim biriminin kaynak etiketi yalnız DETERMİNİSTİK bağlamayla geçer:
  beyan edilen kaynak, öğretim bağlamındaki GERÇEK bir birimle eşleşmeli ve
  öğretilen ifadenin içerik token'ları o birimin metninde köklenmeli.
- Bağlanamayan birim sahte atıf taşımaz: kaynak etiketi boşalır, ifade
  'kaynak bağı doğrulanamadı' işaretiyle yaşar ve 'verified' OLAMAZ;
  yalnız hekim onayıyla kalıcılaşır.

Tamamen deterministik: sağlayıcı çağrısı yok; knowledge_pack ile aynı
katlama (çğıöşü→cgiosu) kullanılır.
"""
from __future__ import annotations

import re

_TURKISH_MAP = str.maketrans("çğıöşü", "cgiosu")
_WORD = re.compile(r"[a-z0-9]+")

# İçerik token'ları: kısa/durak sözcükler sayılmaz.
_STOPWORDS = {
    "ve", "ile", "bir", "bu", "su", "da", "de", "ki", "icin", "gibi",
    "daha", "cok", "ama", "fakat", "veya", "ya", "her", "olan", "olarak",
    "olur", "olur", "var", "yok", "olarak", "gore", "kadar", "sonra",
    "once", "nedir", "nasil", "hangi", "neden", "olur", "olmaz",
}

# Öğretilen ifadenin en az bu oranı kaynak biriminde köklenmeli.
MIN_CONTENT_RATIO = 0.5
# VEYA en az bu sayıda paylaşılan içerik token'ı (kısa ama öz ifadeler için).
MIN_SHARED_TOKENS = 8


def _fold(text: str) -> set[str]:
    lowered = (text or "").casefold().translate(_TURKISH_MAP)
    return set(_WORD.findall(lowered))


def content_tokens(text: str) -> set[str]:
    """Bilgi taşıyan token'lar (durak/çok kısa hariç)."""
    return {t for t in _fold(text) if len(t) >= 3 and t not in _STOPWORDS}


def _same_file(a: str, b: str) -> bool:
    return " ".join((a or "").casefold().split()) == " ".join((b or "").casefold().split())


def unit_grounded(statement: str, details: str, claimed_file: str,
                  context_items) -> bool:
    """Öğretilen birim beyan edilen kaynağa deterministik köklenmiş mi?

    context_items: öğretim bağlamındaki bilgi birimleri (KnowledgeItem).
    Koşul: (1) beyan edilen dosya bağlamdaki bir birimle eşleşir VE
    (2) ifadenin içerik token'larının ≥MIN_CONTENT_RATIO'u (veya ≥8 token)
    o dosyadaki bir birimin metninde bulunur.
    """
    if not claimed_file or not context_items:
        return False
    unit_tokens = content_tokens(f"{statement} {details}")
    if not unit_tokens:
        return False
    for item in context_items:
        if not _same_file(claimed_file, getattr(item, "source_file", "") or ""):
            continue
        source_text = " ".join(str(x or "") for x in (
            getattr(item, "topic", ""), getattr(item, "statement", ""),
            getattr(item, "details", ""), getattr(item, "source_section", "")))
        shared = unit_tokens & content_tokens(source_text)
        if shared and (len(shared) / len(unit_tokens) >= MIN_CONTENT_RATIO
                       or len(shared) >= MIN_SHARED_TOKENS):
            return True
    return False


def best_grounding_item(statement: str, details: str, context_items):
    """Bağlamdaki en iyi köklenme adayı (dosya eşleşmesi olmadan da).

    Model kaynak beyan etmediyse ya da beyan yanlışsa: ifade bağlamdaki
    HANGİ birimde kökleniyorsa onu bul (honest re-attribution). Bulamazsa
    None — birim kaynaksize kalır, asla uydurma atıf yazılmaz.
    """
    unit_tokens = content_tokens(f"{statement} {details}")
    if not unit_tokens or not context_items:
        return None
    best, best_ratio = None, 0.0
    for item in context_items:
        source_text = " ".join(str(x or "") for x in (
            getattr(item, "topic", ""), getattr(item, "statement", ""),
            getattr(item, "details", "")))
        shared = unit_tokens & content_tokens(source_text)
        if not shared:
            continue
        ratio = len(shared) / len(unit_tokens)
        if ratio > best_ratio:
            best, best_ratio = item, ratio
    if best is not None and best_ratio >= MIN_CONTENT_RATIO:
        return best
    return None
