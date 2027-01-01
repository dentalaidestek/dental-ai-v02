"""Retrieval sıralama kalitesi — bilgi yoğunluğu + soru-desen rol filtresi.

Denetim raporu (PR #290, 2027-01-02) sonraki adım 3: "'Nasıl oluşur Nasıl
büyür' tipi gürültü birimlerinin sıralamayı işgal etmesi" — canlı koşuda
görüldü. İki deterministik mekanizma:

1. BİLGİ YOĞUNLUĞU (density): içerik-token oranı düşük, soru-sözcüğü
   ağırlıklı başlık artıkları ('Nasıl oluşur', 'Hangi bulgular acildir?')
   sıralamada demote edilir (hariç tutulmaz — korumacı demotion).
   Kısa ama İÇERİKLİ birimler ('Çocuğun yanına diz çöker.') etkilenmez.

2. SORU-DESEN ROL UYUMU (role alignment): soru deseni (nasıl yapılır/
   kontrendikasyon/risk/teşhis...) tespit edilir; birimin rol ipuçları
   (kontrendik/tedavi/aşama/belirti...) desenle UYUŞUYORSA bonus alır.
   Desen sistemi GeneralMotor'un (dental_rag/semantic_kb) v9'da
   2.171 vakada %95,7 doğrulanmış PATTERN_ROLES tablosundan gelir —
   burada canlı retrieval'a aynı disiplin taşınır.

Tamamen deterministik; sağlayıcı çağrısı yok; w_sem=0'da bile çalışır.
"""
from __future__ import annotations

import re

# Türkçe durak-sözcükleri (bilgi yoğunluğu paydasında sayılmaz).
_STOPWORDS = {
    "ve", "ile", "bir", "bu", "şu", "da", "de", "ki", "mi", "mı", "mu", "mü",
    "için", "gibi", "daha", "çok", "ama", "fakat", "veya", "ya", "her",
    "hangi", "nasıl", "neden", "ne", "kim", "nerede", "nereden", "kaç",
    "olan", "olarak", "olan", "olur", "olur", "var", "yok", "olan",
    "mıdır", "midir", "nedir", "kadar", "sonra", "önce", "göre",
}

# Rol ipuçları: birim cümlesindeki klinik-rol sinyalleri.
_ROLE_CUES = {
    "KONTRENDİKASYON": ("kontrendik", "sakıncalı", "uygulanmamalı", "kaçınılmalı",
                        "yasak", "istememelidir"),
    "KOMPLİKASYON": ("komplikasyon", "yan etki", "risk", "zarar görebilir",
                     "hasar", "yıkım"),
    "TEŞHİS": ("teşhis", "tanı konur", "tanısı", "belirti", "bulgu",
               "görülür", "izlenir", "sezgözcülük", "vitalite testi"),
    "AYIRICI TANI": ("ayırıcı tanı", "ayırt edil", "karıştırılmalı",
                     "ayrımı", "farkı"),
    "TEDAVİ": ("tedavi", "terapötik", "protokol", "uygulama", "müdahale",
               "kanal tedavisi", "restorasyon yapılır", "çekilir"),
    "TEDAVİ AŞAMASI": ("aşama", "adım", "sırasıyla", "önce ... sonra",
                       "evre", "protokol basamak"),
    "TEKNİK": ("teknik", "yöntem", "materyal", "instrüman", "alet",
               "preparasyon", "bonding", "siman"),
    "ENDİKASYON": ("endikasyon", "gerektiğinde", "uygundur", "seçilir"),
    "KARAR KURALI": ("önerilir", "önerilen", "kılavuz", "rehber", "standart",
                     "kabul edilir", "dikkat"),
    "PROGNOZ": ("prognosis", "prognoz", "iyileşme", "başarı oranı",
                "sağkalım", "sonuçları"),
    "TANIM": ("nedir", "tanımı", "olarak tanımlanır", "denir", "dır",
              "dir"),
}

# Soru deseni → istenen roller (GeneralMotor PATTERN_ROLES; v9 kanıtlı).
PATTERN_ROLES = {
    "EXPLAIN": ("TANIM", "SINIFLAMA", "BULGU", "TEŞHİS", "TEDAVİ",
                "KOMPLİKASYON", "PROGNOZ"),
    "INDICATIONS": ("ENDİKASYON", "KARAR KURALI", "TEDAVİ"),
    "CONTRA": ("KONTRENDİKASYON", "KARAR KURALI"),
    "AFTER": ("KOMPLİKASYON", "PROGNOZ", "KARAR KURALI", "TEDAVİ AŞAMASI"),
    "DIAGNOSIS": ("TEŞHİS", "AYIRICI TANI"),
    "HOW_DONE": ("TEKNİK", "TEDAVİ AŞAMASI", "TEDAVİ"),
    "RISKS": ("KOMPLİKASYON",),
    "COMPLAINT": ("TEDAVİ", "KARAR KURALI", "ENDİKASYON", "TEKNİK"),
}

# Soru deseni tespiti (önce regex kökleri, sonra token kökleri —
# GeneralMotor _ROUTE_TOKENS'un birebir taşıması değil, HIZLI alt kümesi;
# tam desen motoru dental_rag'da yaşamaya devam eder).
_PATTERN_RX = [
    ("CONTRA", re.compile(r"(kontrendik|sakıncal|yap\w*?ma(malı|z)|uygulanmamalı|kimlere\s+uygul?)", re.I)),
    ("INDICATIONS", re.compile(r"(endikasyon|kimler\s+uygulan|ne\s+zaman\s+tercih)", re.I)),
    ("AFTER", re.compile(r"(sonras\w|postoperatif|iyileşme\s+süreci|iyilesme)", re.I)),
    ("RISKS", re.compile(r"(risk|zarar|tehlike|güvenli\s+mi|guvenli\s+mi)", re.I)),
    ("DIAGNOSIS", re.compile(r"(nasıl\s+(anlaşılır|anlasilir|konulur|teşhis)|teşhis|ayırıcı)", re.I)),
    ("HOW_DONE", re.compile(r"(nasıl\s+(yapılır|yapilir|uygulanır|uygulanir|işlenir|islenir)|adım\s+adım|asama|aşama|teknik|protokol)", re.I)),
    ("EXPLAIN", re.compile(r"(nedir|ne\s+demek|özetle|anlat)", re.I)),
]


def question_pattern(question: str) -> str:
    """Soru deseni: EXPLAIN/CONTRA/HOW_DONE/... (deterministik; boşsa EXPLAIN)."""
    text = question or ""
    for pattern, rx in _PATTERN_RX:
        if rx.search(text):
            return pattern
    return "EXPLAIN"


def _tokens(text: str) -> list[str]:
    return [t for t in re.split(r"[^0-9a-zçğıöşü]+", (text or "").lower()) if t]


def info_density(statement: str) -> float:
    """İçerik-token oranı; başlık artıkları ~0, dolu cümleler ~1'e yakın.

    'Nasıl oluşur' → 2 token, 0 içerik → 0.0
    'Çocuğun yanına diz çöker.' → içerik oranı yüksek → 1.0
    """
    tokens = _tokens(statement)
    if not tokens:
        return 0.0
    content = sum(1 for t in tokens
                  if len(t) >= 3 and t not in _STOPWORDS)
    return content / len(tokens)


def density_factor(statement: str) -> float:
    """Koruyucu demotion çarpanı (0.2-1.0): gürültü sıralamayı işgal edemez.

    Soru-BİRİMİ cevap taşımaz: depo birimleri bildirici bilgi olmalı. Başlık
    artığı soruları ('Nasıl oluşur', 'Hangi bulgular acildir?') ve kısa
    soru-ledeli kalıntıları demote eder. Kısa ama İÇERİKLİ bildirici
    birimler ('Çocuğun yanına diz çöker.') dokunulmaz.

    - soru sözcüğüyle BAŞLAYAN ≤6 kelimelik kalıntı (nokta/soru işareti
      fark etmez) → 0.2  ('Nasıl oluşur', 'Hangi Hasta Gruplarına Bakar?')
    - '?' ile biten ≤12 kelimelik soru-birimi → 0.35 (yanıtsız soru)
    - ≤5 kelime VE içerik oranı <0.5 → 0.5 (zayıf kalıntı)
    - diğer → 1.0
    """
    raw = (statement or "").strip()
    tokens = _tokens(raw)
    if not tokens:
        return 1.0
    # OCR KOPUĞU: iki+ tek harfli token ('a ırı', 'ş ş') bozuk tarama
    # satırıdır — kanıt: blog motor taslak testi (motor_draft_post'un kendi
    # _usable filtresiyle aynı ders, tur-4'e çekildi; tüm tüketiciler için).
    # SAYILAR muaf: '4.4 mg/kg' → '4','4' tek-harf değil, doz gösterimidir.
    singles = [t for t in tokens
               if len(t.strip(".,;:")) == 1 and not t.isdigit()]
    if len(singles) >= 2:
        return 0.2
    lowered = raw.lower()
    # SINAV SORUSU birimi: kanıt T2-B16/B18/B19 (tur-2 batarya) — not
    # arasına karışmış çıkmış-soru PDF satırları cevap bağlamı DEĞİLDİR.
    if "aşağıdakilerden hangisi" in lowered or "aşağıdakilerden, hangisi" in lowered:
        return 0.2
    if raw.startswith(("A)", "B)", "C)", "D)", "E)", "a)", "b)", "c)", "d)", "e)")):
        return 0.25   # seçenek satırı
    if tokens[0] in ("nasıl", "hangi", "neden", "kim", "ne") and len(tokens) <= 6:
        return 0.2
    if raw.endswith("?") and len(tokens) <= 12:
        return 0.35
    if raw.endswith(":") and len(tokens) <= 6:
        return 0.4    # başlık kalıntısı ('Çevresel kroşelerin çeşitleri :')
    if len(tokens) <= 5 and info_density(raw) < 0.5:
        return 0.5
    return 1.0


def unit_roles(statement: str) -> set[str]:
    """Birimin rol ipuçları (birden çok rol taşıyabilir)."""
    text = (statement or "").lower()
    roles: set[str] = set()
    for role, cues in _ROLE_CUES.items():
        for cue in cues:
            if cue in text:
                roles.add(role)
                break
    return roles


def role_bonus(question: str, statement: str, *, weight: float = 0.35) -> float:
    """Soru deseni ile birim rolü uyumluysa bonus (additif, sınırlı).

    Bonus yalnızca YÖNÜnde çalışır: uyumsuz roller cezalandırılmaz —
    bir EXPLAIN sorusu yanıtına bulgu + tedavi + prognoz karışabilir
    (GeneralMotor EXPLAIN rol listesi de bu genişliktedir).
    """
    pattern = question_pattern(question)
    wanted = PATTERN_ROLES.get(pattern) or PATTERN_ROLES["EXPLAIN"]
    roles = unit_roles(statement)
    if roles & set(wanted):
        return weight
    return 0.0


def quality_score(question: str, statement: str) -> float:
    """[0,1.35] kalite çarpanı-bonus bileşeni: yoğunluk demotion + rol bonusu.

    knowledge_pack.retrieve içinde skora ÇARPAN + EKLEME olarak uygulanır:
    final = (base + concept + origin + sem) * density_factor + role_bonus
    """
    return density_factor(statement) + role_bonus(question, statement)
