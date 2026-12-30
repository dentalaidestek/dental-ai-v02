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
    2026-12-31 genişletme 1: KONU-UYUMLU niyetler (followup_safety,
    followup_cost, followup_continuation) — "yan etkisi / kaç para /
    sonrası ne olacak" gibi ifadeler SOMUT konulu başlı başına sorular da
    olabilir; bu yüzden ek kanıt isterler: referans zamiri (bunun/onu/...),
    VEYA devam bağlacı (peki/bir de/acaba...) + somut konu ipucu yok,
    VEYA soruda hiç somut konu ipucu yok.
    2026-12-31 genişletme 2: geniş ifade yelpazesi (diakritiksiz yazım,
    yazım hatası, BAĞIRMA, emoji, harf koşturma) — tüm eşleşme kanonik
    katlanmış biçimde yapılır (_fold_for_match).
- last_user_question(dialogue) -> str
    "Kullanıcı: ... / Asistan: ..." biçimli yakın konuşmadan son SOMUT
    kullanıcı sorusunu çıkarır (referans çözümlemenin deterministik omurgası).
    Zincir takiplerde takip-only satırlar ATLANIR, ilk somut soruya gidilir.
- resolve_followup(question, dialogue, intent) -> str
    Devam niyetini, somut önceki konuyla birleştirip ARA-SORU üretir;
    yönlendirme + erişim + taslak bu ara-soruyla çalışır.

Tasarım ilkesi (şartname madde 2-3): devam niyeti + bağlam → konu çözümle;
devam niyeti + bağlam YOK → netleştirme sorusu (uydurma konuya yönlendirme YOK).
"""
from __future__ import annotations

import re

# --- Normalizasyon (2026-12-31, geniş ifade yelpazesi için) --------------------
# Gerçek insan yazımı: diakritiksiz ("dis agriyorum"), yazım hatası,
# harf koşturma ("çooook"), emoji, noktalama kaybı, BAĞIRMA. Tüm kalıp
# eşleşmesi bu kanonik kat üzerinde yapılır; kalıplar da aynı dönüşümden
# geçirilip modül yüklenirken katlanır (tek biçim, çift kayıt yok).
_FOLD_MAP = str.maketrans("çğıöşü", "cgiosu")


def _fold_soft(text: str) -> str:
    """Yumuşak katlama (harf koşturması ÇÖKERTMESİZ): konu ipucu araması
    bunu kullanır — çökertme "cerrahi" gibi gerçek çift harfli kelimeleri
    ("cerahi" yaparak) yanlışlıkla bozuyordu."""
    if not text:
        return ""
    t = text.replace("İ", "i").replace("I", "i").lower().translate(_FOLD_MAP)
    t = re.sub(r"[^a-z0-9\s]", " ", t)
    return " ".join(t.split())


def _fold_for_match(text: str) -> str:
    """Kanonik eşleşme biçimi: küçük harf + diakritiksiz + yalnız harf/rakam
    + 3+ harf koşturmasını tekleme + boşluk normalizasyonu."""
    if not text:
        return ""
    t = text.replace("İ", "i").replace("I", "i").lower().translate(_FOLD_MAP)
    t = re.sub(r"[^a-z0-9\s]", " ", t)
    t = re.sub(r"(.)\1+", r"\1", t)  # "hicbiiir"/"zarrari" -> "hicbir"/"zarari"
    return " ".join(t.split())


# --- Güçlü devam işaretleri (yalnızca bunlar tespit tetikler) -----------------
# Sıra önemli: önce eşlenen niyet döner ("daha detay" önce "detay anlat"tan).
_STRONG_MARKERS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("followup_detail", (
        "daha detay", "detaylı anlat", "detaylı aç", "detaya gir",
        "anlamadım", "anlayamadım", "bir türlü anlayamadım", "çözemedim",
        "tekrar anlat", "tekrar açıkla", "tekrar eder misin", "hangi kısımdan",
        "ne demek istedin", "neyi kastediyorsun", "açıklar mısın bunu",
        "biraz daha aç", "daha açar mısın", "biraz daha anlat", "daha açık anlat",
        "biraz daha detay", "biraz daha uzun anlat", "uzun anlat", "genişçe anlat",
        "kafam karıştı", "kafam allak bullak", "allak bullak", "tam çözemedim",
        "hiçbir şey anlamadım", "neydi bu", "noluyor burada", "nokta atışı",
        "orayı atladın", "burada takıldım", "yüzeysel geçtin", "adım adım",
        "kafamda canlanmadı", "atlayarak geçtin", "madde madde açıkla",
    )),
    ("followup_summary", (
        "özetle", "tldr", "tl dr", "ana fikri", "kısaca anlat", "kısaca ne",
        "kısa kes", "çok uzun", "uzun geldi", "başlık başlık", "madde madde özet",
        "iki cümle", "tek cümle", "lafın özü", "en kritik", "kısa özet", "kısaca",
    )),
    ("followup_example", (
        "örnek ver", "örneklerle", "bir örnek ver", "vaka örneği",
        "örnekler göster", "gerçek bir vaka", "bir vaka anlat", "vaka üzerinden",
        "kimlere uygulanmış", "hayal etmem zor", "sınavında nasıl sorulur",
        "gerçekten olmuş", "örnek yok mu", "örnekler misin", "örnek desene",
        "örneklermisin", "örnek üzerinden", "örnekle gel", "örnekle",
        "benim durumum gibi", "bir tane desene", "bir tane versene",
    )),
    ("followup_simplify", (
        "basitçe anlat", "basit anlat", "sade dille", "günlük dille",
        "çok karmaşık", "çocuk anlasın", "çocuk gibi anlat", "sokak diliyle",
        "terimleri bırak", "tıp terimi", "tıp okumadım", "anneme anlatır",
        "anneneme anlatır", "sadeleştir", "en basit haliyle", "normal insan dili",
        "aptal gibi", "yaşındaymışım gibi", "terim kullanma", "basit dille",
        "basitçe lütfen", "terimleri bırakıp",
    )),
    ("followup_alternative", (
        "onun yerine", "bunun yerine", "başka seçenek", "başka bir yöntem",
        "alternatifi var mı", "alternatif var mı", "başka çare", "en az invaziv",
        "ameliyatsız çözüm", "ikinci görüş", "en ucuzu", "ekonomik bir şey",
        "doğal yöntem", "invaziv olmayan", "hafif bir şey", "en az maliyetli",
        "başka yol yok", "başka ne yapılabilir", "başka bir teknik", "onun dışında",
        "seçenek yok", "seçenek yok mu",
        "alternatifi nedir", "alternatifleri neler", "başka seçenek yok mu",
    )),
)
# Kanonik (katlanmış) kopyalar — eşleşme bunlarla yapılır.
_STRONG_MARKERS_FOLDED = tuple(
    (intent, tuple(_fold_for_match(m) for m in marks))
    for intent, marks in _STRONG_MARKERS)

# Çıplak işaret sıfatları (bu/şu/o): YALNIZCA kendi başına kelime olarak.
# "bu ağrı" → referans; "burnumda" → kelime devam ediyor, DEĞİL.
_BARE_DEMONSTRATIVE = re.compile(r"(?:^|\s)(?:bu|su|o)(?:\s|$)")

# Devam konuşma bağlaçları: konu-uyumlu niyetler (aşağıda) için ek kanıt.
# Tek başına HİÇBİR niyet tetiklemez. Yaygın dolgu kelimeleri ("ya", "şey")
# bilinçli olarak YOK. (katlanmış metin üzerinde çalışır)
_CONTINUATION_DISCOURSE = re.compile(
    r"(?:^|\s)(?:peki|bir de|acaba|o zaman|hani|falan|filan|yoksa)(?:\s|$)")

# Konu-uyumlu güçlü işaretler (2026-12-31 genişletme): bu ifadeler BAŞLI
# BAŞINA sorularda da geçebilir ("İmplantın yan etkileri nelerdir?" gibi
# SOMUT konulu sorular takip DEĞİLDİR). Tespit için EK KANIT şartı:
#   a) referans zamiri (bunun/onu/...); veya
#   b) devam konuşma bağlacı (peki/bir de/...) + soruda somut konu YOK; veya
#   c) soruda HİÇ somut konu ipucu yok ("Ne zaman düzelirim?" gibi
#      antecedent'siz anlamsız kalan ifadeler).
_STRONG_TOPICAL_MARKERS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("followup_safety", (
        "yan etkisi", "yan etkiler", "yan etki", "zararı var", "zararı dokunur",
        "zarar görür mü", "zararı neler", "risk eder", "risk var mı", "riski var",
        "risk alır mı", "risk taşıyor", "riskli", "tehlikeli mi", "güvenli mi",
        "sakıncası var", "sıkıntı olur mu", "problem olur mu",
        "kötü bir yanı var mı", "kötü yanı var", "pişman olur muyum",
        "başarısız olursa", "terslik olur", "sonradan felaket",
        "enfeksiyon kapma", "enfeksiyon riski", "sorun çıkar", "acıtır mı",
    )),
    ("followup_cost", (
        "kaç para", "kaç tl", "maliyet", "ücret", "fiyat", "sigorta",
        "pahalı", "ne kadar tutar", "cüzdan", "cebe yazı",
        "cebinden çıkar", "masraf", "kapsar mı", "kapsıyor mu",
        "karşılıyor mu", "karşılar mı", "geri öder", "öder mi", "taksit",
        "ekonomik", "ucuz", "devlet karşıl",
    )),
    ("followup_continuation", (
        "sonrası", "sonrasında", "ya sonrası", "ne olacak o zaman",
        "sonra ne olacak", "kaç gün sürer", "kaç gün sonra", "ne kadar sürer",
        "neye dikkat", "ne zaman geçer", "doktora mı gitmem",
        "gitmem gerek", "iyileşme ne kadar", "iyileşme sürecim", "ne zaman düzelirim",
        "ne zaman normal", "normal haline", "normal hayatıma", "normal hayata",
        "işten izin", "iyileşinceye kadar",
    )),
)
# Kanonik (katlanmış) kopyalar.
_STRONG_TOPICAL_MARKERS_FOLDED = tuple(
    (intent, tuple(_fold_for_match(m) for m in marks))
    for intent, marks in _STRONG_TOPICAL_MARKERS)

# Niyet → ara-soru talimatı (taslak/senteze "ne isteniyor" bilgisini taşır)
_INTENT_INSTRUCTIONS = {
    "followup_detail": "kullanıcı bu konuyu DAHA DETAYLI, adım adım anlatılmasını istiyor",
    "followup_summary": "kullanıcı bu konunun KISA ÖZETİNİ istiyor",
    "followup_example": "kullanıcı bu konunun ÖRNEK/VAKA ile anlatılmasını istiyor",
    "followup_simplify": "kullanıcı bu konunun BASİT, GÜNLÜK dille anlatılmasını istiyor",
    "followup_alternative": "kullanıcı bu konunun ALTERNATİF seçeneklerini istiyor",
    "followup_safety": "kullanıcı bu konunun RİSK/YAN ETKİ/GÜVENLİK boyutunu soruyor",
    "followup_cost": "kullanıcı bu konunun ÜCRET/MALİYET/SİGORTA boyutunu soruyor",
    "followup_continuation": "kullanıcı bu konunun SONRASINI (iyileşme süreci, dikkat edilecekler, ne zaman geçeceği) soruyor",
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
    "followup_safety": "olası risklerini anlatmamı",
    "followup_cost": "maliyetini anlatmamı",
    "followup_continuation": "sonrasını anlatmamı",
    "followup_reference": "anlatmamı",
}

_DIALOGUE_USER_LINE = re.compile(r"^\s*(?:kullanıcı|kullanici|k|hasta)\s*[:\-]\s*(.+)$",
                                 re.IGNORECASE | re.MULTILINE)
# Konu ipucu kalıpları KATLANMIŞ biçimde yazılır (arama da katlanmış metinde).
_HAS_TOPIC_HINT = re.compile(
    r"\b(dis|kanal|implant|dolgu|cekim|kok|agiz|agri|tedavi|kaplama|zirkon"
    r"|porselen|ortodonti|plak|beyazlatma|tasi temiz|curuk|abse|20 yas|yirmi|sut"
    r"|anestezi|ameliyat|cerrah|isini|rontgen|tomografi|flor|fissur"
    r"|sigorta|devlet|sgk|bagkur|esnaf odasi|kamu|tel|aligner|kopr|protez"
    r"|diset|rct|opg|cbct|laminate|veneer|igne|splint|bruksizm|cene|dil|uyus"
    # kod-switch (İngilizce diş terimleri) — hint'siz kalmasın
    r"|tooth|teeth|gum|pain|ache|crown|filling|braces|whitening|cleaning"
    r"|root|surgery|anesthesia|numbness|wisdom|veneer|denture|tartar)")
# Not: son \b YOK — Türkçe eklemeli dil: "implantın/disim/agriyor/currugu"
# gibi çekimli biçimler önek eşleşmesiyle ipucu verir.


def detect_followup(text: str) -> str | None:
    """Güçlü devam işareti varsa niyet anahtarını döndürür, yoksa None.

    Girdi önce kanonik biçime katlanır (küçük harf, diakritiksiz, noktalama/
    emoji temiz, koşturma teklenmiş): "bn bunu anlamadm daha detay anlat"
    gibi bozuk yazımlar da eşleşir. "dolgu acıtır mı" gibi BAŞLI BAŞINA
    anlamlı sorular takip DEĞİLDİR: güçlü işaret listesi yalnızca bağlam
    gerektiren ifadeleri içerir; konu-uyumlu ifadeler (risk/ücret/sonrası)
    ek kanıt ister (zamir VEYA bağlaç+ipucu-yok VEYA ipucu-yok).
    """
    normalized = _fold_for_match(text)
    if not normalized:
        return None
    for intent, markers in _STRONG_MARKERS_FOLDED:
        for marker in markers:
            if marker and marker in normalized:
                return intent
    # Not: has_topic_hint ÖZGÜN metinle çağrılır — katlanmış metni tekrar
    # katlamak "cerrahi"->"cerahi" gibi çift harf kelimeleri bozardı.
    if (is_reference_pronoun_present(text)
            or (_CONTINUATION_DISCOURSE.search(normalized)
                and not has_topic_hint(text))
            or not has_topic_hint(text)):
        for intent, markers in _STRONG_TOPICAL_MARKERS_FOLDED:
            for marker in markers:
                if marker and marker in normalized:
                    return intent
    return None


def is_reference_pronoun_present(text: str) -> bool:
    """Metinde (katlanmış) referans zamiri var mı: bunu/onu/şunu + bu/şu/o
    (yalnızca kendi başına kelime olarak; "burnumda" DEĞİL)."""
    normalized = _fold_for_match(text)
    for p in ("bunu", "onu", "sunu", "buna", "bunda", "bundan", "onunla",
              "suna", "bunun", "onun", "bunlari", "onlari", "bunlarin",
              "onlarin", "bununla"):
        if f" {p} " in f" {normalized} ":
            return True
    return bool(_BARE_DEMONSTRATIVE.search(normalized))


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
    """Son SOMUT kullanıcı sorusunu döndürür (mevcut soru buna işaret eder).

    Zincir takiplerde (2026-12-31): son kullanıcı satırı da bir takip sorusu
    olabilir ("Ben bunu anlamadım, daha detaylı anlat"). Takip-only satır
    BAŞLI BAŞINA konu içermez; atlanır ve geriye doğru ilk SOMUT soruya
    (takip işareti taşımayan VEYA somut konu ipucu içeren) gidilir.
    """
    turns = parse_dialogue(dialogue)
    for role, text in reversed(turns):
        if role != "user" or not text.strip():
            continue
        pure_followup = detect_followup(text) is not None and not has_topic_hint(text)
        if not pure_followup:
            return text.strip()
    # Tüm kullanıcı satırları takip-only: somut konu YOK → boş dön;
    # netleştirme savunma hattı (orchestrator) devreye girer.
    return ""


def has_topic_hint(text: str) -> bool:
    """Soruda somut diş-hekimliği konusu ipucu var mı (netleştirme kararı için).

    Katlanmış metin üzerinde ASCII ipucu kalıpları aranır.
    """
    if not (text or "").strip():
        return False
    return bool(_HAS_TOPIC_HINT.search(_fold_soft(text)))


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
