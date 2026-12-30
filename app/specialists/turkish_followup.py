"""Türkçe devam (takip) sorusu tespiti ve çözümlemesi.

Kaynak kalıp sözlüğü: download/turkce_soru_kaliplari_bilgi_tabani.md
(TDK + forum dili + AI anlama mantığı şartnamesi). Yalnızca TÜRKÇE.

Sözleşme:
- detect_followup(text) -> str | None
    Güçlü devam işaretlerinden biri geçiyorsa niyet anahtarı döner
    (followup_detail, followup_summary, followup_example, followup_simplify,
     followup_alternative); yoksa None. Zayıf tek başına işaretler
    ("peki", "sonra") YALNIZCA güçlü işaretle birlikte niyeti inceltir;
    tek başlarına yanlış pozitif üretmesinler diye tespitte KULLANILMAZ.
- last_user_question(dialogue) -> str
    "Kullanıcı: ... / Asistan: ..." biçimli yakın konuşmadan son SOMUT
    kullanıcı sorusunu çıkarır (referans çözümlemenin deterministik omurgası).
- resolve_followup(question, dialogue, intent) -> str
    Devam niyetini, somut önceki konuyla birleştirip ARA-SORU üretir;
    yönlendirme + erişim + taslak bu ara-soruyla çalışır.

Tasarım ilkesi (şartname madde 2-3): devam niyeti + bağlam → konu çözümle;
devam niyeti + bağlam YOK → netleştirme sorusu (uydurma konuya yönlendirme YOK).
"""
from __future__ import annotations

import re

# --- Güçlü devam işaretleri (yalnızca bunlar tespit tetikler) -----------------
# Sıra önemli: önce eşlenen niyet döner ("daha detay" önce "detay anlat"tan).
_STRONG_MARKERS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("followup_detail", (
        "daha detay", "detaylı anlat", "detayli anlat", "detaylı aç",
        "anlamadım", "anlamadim", "anlayamadım", "anlayamadim",
        "tekrar anlat", "tekrar açıkla", "hangi kısımdan", "ne demek istedin",
        "neyi kastediyorsun", "açıklar mısın bunu",
    )),
    ("followup_summary", (
        "özetle", "ozetle", "kısaca anlat", "kisaca anlat", "kısa kes",
        "çok uzun", "cok uzun", "başlık başlık", "madde madde özet",
    )),
    ("followup_example", (
        "örnek ver", "ornek ver", "örneklerle", "orneklerle", "bir örnek ver",
        "bir ornek ver", "vaka örneği", "vaka ornegi", "örnekler göster",
    )),
    ("followup_simplify", (
        "basitçe anlat", "basitce anlat", "basit anlat", "sade dille",
        "sade bir dille", "çok karmaşık", "cok karmasik", "çocuk anlasın",
    )),
    ("followup_alternative", (
        "onun yerine", "bunun yerine", "başka seçenek", "baska secenek",
        "başka bir yöntem", "alternatifi var mı", "alternatif var mı",
    )),
)

# Zamir işaretleri: tek başına niyet vermez ama "referans var" kanıtıdır.
_REFERENCE_PRONOUNS = (
    "bunu", "onu", "şunu", "buna", "bunda", "bundan", "onunla", "şuna",
)

# Niyet → ara-soru talimatı (taslak/senteze "ne isteniyor" bilgisini taşır)
_INTENT_INSTRUCTIONS = {
    "followup_detail": "kullanıcı bu konuyu DAHA DETAYLI, adım adım anlatılmasını istiyor",
    "followup_summary": "kullanıcı bu konunun KISA ÖZETİNİ istiyor",
    "followup_example": "kullanıcı bu konunun ÖRNEK/VAKA ile anlatılmasını istiyor",
    "followup_simplify": "kullanıcı bu konunun BASİT, GÜNLÜK dille anlatılmasını istiyor",
    "followup_alternative": "kullanıcı bu konunun ALTERNATİF seçeneklerini istiyor",
}

# Bağlamsız devam sorusuna verilen netleştirme yanıtı (uydurma konu YOK).
CLARIFICATION_TEMPLATE = (
    "Hangi konuyu {talep} istediğinizi netleştirebilir miyim? "
    "Bu sohbete daha yeni başladığım için önceki konuşmanızı göremiyorum; "
    "kısaça konuyu yazarsanız (örn. \"kanal tedavisi\", \"implant\") hemen devam ederim."
)
_CLARIF_TALEP = {
    "followup_detail": "daha detaylı anlatmamı",
    "followup_summary": "özetlememi",
    "followup_example": "örneklendirmemi",
    "followup_simplify": "basitçe anlatmamı",
    "followup_alternative": "alternatiflerini anlatmamı",
    "followup_reference": "anlatmamı",
}

_DIALOGUE_USER_LINE = re.compile(r"^\s*(?:kullanıcı|kullanici|k|hasta)\s*[:\-]\s*(.+)$",
                                 re.IGNORECASE | re.MULTILINE)
_HAS_TOPIC_HINT = re.compile(
    r"\b(dis|diş|kanal|implant|dolgu|çekim|cekim|kök|kok|ağız|agiz|eti|ağrı|agri"
    r"|tedavi|dolgu|kaplama|zirkon|porselen|ortodonti|plak|beyazlatma|taş|tas"
    r"|çürük|curuk|abse|20 yaş|20 yas|yirmi|süt diş|sut dis|anestezi|ameliyat"
    r"|cerrah|x-ışını|x isini|röntgen|rontgen|tomografi|flor|fissür|fissur)\b",
    re.IGNORECASE)


def detect_followup(text: str) -> str | None:
    """Güçlü devam işareti varsa niyet anahtarını döndür, yoksa None.

    Dikkat: "dolgu acıtır mı" gibi BAŞLI BAŞINA anlamlı sorular takip sorusu
    DEĞİLDİR — güçlü işaret listesi başlı başına konu içeren ifadeleri
    ("implant yerine köprü" gibi) kapsamaz; yalnızca bağlam gerektiren
    ifadeler ("onun yerine", "bunu anlamadım", "özetle"...) tetikler.
    Konu kelimesi GEÇSE BİLE "bunu/onu/onun yerine/özetle" gibi ifadeler
    bağlam istediği için takip niyeti korunur ("onun yerine köprü olsam mı" daki
    "onun yerine" gibi).
    """
    normalized = (text or "").strip().lower()
    if not normalized:
        return None
    for intent, markers in _STRONG_MARKERS:
        for marker in markers:
            if marker in normalized:
                return intent
    return None


def is_reference_pronoun_present(text: str) -> bool:
    normalized = (text or "").lower()
    return any(p in f" {normalized} " or f" {p}" in normalized or f"{p} " in normalized
               for p in _REFERENCE_PRONOUNS)


def parse_dialogue(dialogue: str) -> list[tuple[str, str]]:
    """Yakın konuşmayı (rol, metin) satırlarına ayırır. Bilinmeyen biçim → boş."""
    turns: list[tuple[str, str]] = []
    if not dialogue or not dialogue.strip():
        return turns
    for raw_line in dialogue.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        if _DIALOGUE_USER_LINE.match(line):
            turns.append(("user", _DIALOGUE_USER_LINE.match(line).group(1).strip()))
        elif line.lower().startswith(("asistan", "sistem", "cevap", "yanıt", "yanit", "a:")):
            turns.append(("assistant", line.split(":", 1)[-1].strip()))
    return turns


def last_user_question(dialogue: str) -> str:
    """Son SOMUT kullanıcı sorusunu döndürür (mevcut soru buna işaret eder)."""
    turns = parse_dialogue(dialogue)
    for role, text in reversed(turns):
        if role == "user" and text.strip():
            return text.strip()
    return ""


def has_topic_hint(text: str) -> bool:
    """Soruda somut diş-hekimliği konusu ipucu var mı (netleştirme kararı için)."""
    return bool(_HAS_TOPIC_HINT.search((text or "").lower()))


def resolve_followup(question: str, dialogue: str, intent: str) -> str:
    """Devam sorusunu önceki somut konuyla birleştirip ara-soru üretir.

    Şartname madde 3: çözümleme GİZLİDİR — ara-soru yalnızca iç hattın
    (yönlendirme/erişim/taslak) girdisidir; kullanıcıya gösterilmez.
    """
    topic = last_user_question(dialogue)
    instruction = _INTENT_INSTRUCTIONS.get(intent, "kullanıcı bu konuyu tekrar ele almayı istiyor")
    if not topic:
        # Bağlam çözümlenemedi (bozuk biçim): soruyu olduğu gibi bırak;
        # tespit katmanı bu noktaya bağlamsız yolu (netleştirme) zaten
        # ele almış olmalı — burası savunma satırıdır.
        return question.strip()
    return f"{topic} ({instruction})"


def clarification_text(intent: str | None) -> str:
    key = intent if intent in _CLARIF_TALEP else "followup_reference"
    return CLARIFICATION_TEMPLATE.format(talep=_CLARIF_TALEP[key])
