"""Hasta dili → uzmanlık sinyali ve klinik terim genişletmesi (app katmanı).

Motor turu 2 bulgusu B2/B5 (2027-01-01, PR #290): sesli muayenede hasta
KLİNİK TERİM KULLANMAZ — 'soğuk su içince sızlıyor', 'dolgam kırıldı',
'elektrik çarpması gibi ağrı' anlatımları yönlendirme sözlüğünde ve retrieval
sorgusunda karşılıksız kalıyordu. Bu modül iki belirleyici katman verir:

1. ``routing_signals(text)``  — hasta dili kalıbı → uzmanlık sinyal puanı
   (app.specialists.routing içinde anahtar kelime sinyaliyle aynı eklemde
   kullanılır; sağlayıcı çağrısı yoktur, tamamen deterministiktir).
2. ``expand_query(text)``     — hasta dili kalıbı → klinik terim genişletme
   listesi (retrieve_multi'nin destek sorgularına eklenir; B5: 'elektrik
   çarpması gibi' ifadesi 'trigeminal nevralji' birimini kelime örtüşmesi
   olmadığı için bulamıyordu).

Kalıplar katlanmış (çğıöşü→cgiosu) ALT DİZE olarak eşleşir; eş anlamlı yazımlar
(dolgu/dolga, tellerim/telim) tek girdide toplanır. Yeni kalıp eklemek için
yalnızca PATIENT_LANGUAGE listesine satır eklenir.
"""
from __future__ import annotations

import unicodedata

_TURKISH_MAP = str.maketrans("çğıöşü", "cgiosu")


def _fold_ascii(text: str) -> str:
    """Büyük 'İ' dahil katlamalı fold: 'ELEKTRİK ÇARPMASI' → 'elektrik carpmasi'.

    Python casefold 'İ'yi 'i̇' (noktalı i + birleştirme noktası) yapar; birleştirme
    işaretleri ayıklanmadan alt dizi eşleşmesi kırılır. Bu modül kendi katlamasını
    kullanır — routing'in paylaşılan fonksiyonu değişmez.
    """
    folded = " ".join(((text or "").casefold()).split()).translate(_TURKISH_MAP)
    return "".join(ch for ch in folded if not unicodedata.combining(ch))

# (kalıp kümesi, {uzmanlık: sinyal}, retrieval genişletme terimleri)
# Sinyal ağırlıkları: 3.0 = güçlü belirleyici (yönlendirmeyi taşır),
# 2.0-2.5 = destekleyici (diğer sinyallerle uzlaşır). Routing'te x1.5
# katsayı ile toplanır (anahtar kelime sinyali min 2.0 x 2.0 ile aynı mertebe).
PATIENT_LANGUAGE: tuple[tuple[tuple[str, ...], dict[str, float], tuple[str, ...]], ...] = (
    # — endodonti: pulpa ağrısı anlatımları (B2: 'soğukta artan sızı'→perio idi) —
    (("soğuk bir şey içince", "soğuk içince", "soğuk su içince", "soğukta artan",
      "soğukta sızlıyor", "soğuk bir şey yiyince", "soğuk hassas"),
     {"endodontics": 3.0}, ("soğuk hassasiyeti", "pulpitis")),
    (("sıcakta artan", "sıcak içince", "sıcak bir şey içince", "sıcak su içince"),
     {"endodontics": 3.0}, ("irreversible pulpitis", "sıcak hassasiyeti")),
    (("gece uykumdan", "uykumdan uyandırıyor", "gece ağrısıyla", "geçmeyen ağrı",
      "kendi kendine ağrıyor", "kendiliğinden ağrıyor"),
     {"endodontics": 2.0}, ("spontan ağrı", "irreversible pulpitis")),
    # — restoratif: dolgu anlatımları (B2: 'kırık dolgu'→restorative yoktu) —
    (("dolgu kırıl", "dolgam kırıl", "dolgu düştü", "dolgum düştü", "dolga kırıl",
      "dolga düştü", "dolgam düştü", "dolgunun bir kısmı", "kısmı kırıldı",
      "eski bir dolgu"),
     {"restorative": 3.0}, ("kırık restorasyon", "restorasyon tamiri")),
    # — oral cerrahi: çekim sonrası (B9: kuru soket birimi retrieval'a düşmüyordu) —
    (("kuru soket", "kuru soketim",),
     {"oral_surgery": 3.0}, ("alveolar osteit",)),
    (("çekimden sonra", "diş çektirdim", "çekim sonrası"),
     {"oral_surgery": 2.5}, ("alveolar osteit", "çekim sonrası bakım")),
    # — tanı/radyoloji: nevralji anlatımı (B5/V35: 'elektrik çarpması gibi' equleşmiyordu) —
    (("elektrik çarpması gibi", "şimşek çarpması gibi", "çarpma gibi ağrı"),
     {"oral_diagnosis_radiology": 3.0}, ("trigeminal nevralji", "nevralji atak")),
    # — periodontoloji: diş eti anlatımları (T4/T12/T21 tur 3 ÖNCE kayıtları) —
    (("fırçalarken kanıyor", "diş etim kanıyor", "diş etlerim kanıyor",
      "diş eti kanaması oluyor"),
     {"periodontology": 3.0}, ("gingivitis", "diş eti kanaması")),
    (("dişim sallanıyor", "dişlerim sallanıyor", "sallanan dişim"),
     {"periodontology": 2.0}, ("mobilite", "periodontal mobilite")),
    (("diş taşı", "taş temizliği", "taşlarımdan kurtulmak", "taşlarımı temizletmek"),
     {"periodontology": 2.5}, ("detertraj", "skaling")),
    # — anestezi: ilaç/uygulama anlatımları (B2: 'lidokain doz'→oral_surgery idi) —
    (("lidokain", "lidokaine", "artikain", "mepivakain", "septanest",
      "anestezi iğnesi", "iğneden korkuyorum", "iğne olmaktan korkuyorum"),
     {"dental_anesthesiology": 3.0}, ("lokal anestezi", "anestezi dozu")),
    (("maksimum doz", "doz kaç", "dozu kaç", "kaç mg", "mg verir", "doz aşımı"),
     {"dental_anesthesiology": 2.0, "pharmacology": 1.5}, ("maksimum doz", "doz")),
    # — farmakoloji: alerji anamnezi (T7: 'penisiline alerjim' farmakolojiye düşsün) —
    (("penisiline alerjim", "penisilin alerjisi", "antibiyotiğe alerjim",
      "ilaç alerjim", "alerjim var"),
     {"pharmacology": 2.5}, ("çapraz alerji", "alerji")),
    # — implantoloji (T15: 'implant yaptırmak'→oral_surgery'e gidiyordu) —
    (("implant yaptır", "implant düşünüyorum", "implant istiyorum",
      "implant taktır", "implant olacağım"),
     {"implantology": 3.0}, ("dental implant", "implant endikasyon kontrendikasyon")),
    # — farmakoloji: ilaç anlatımları (T20: 'ağrı kesici'→oral_diag'a gidiyordu) —
    (("ağrı kesici", "ağrı kesici olarak", "ağrı kesici içebilir miyim"),
     {"pharmacology": 2.5}, ("analjezik", "nonsteroid antiinflamatuar")),
    (("kan sulandırıcı", "kumadin", "kan sulandırıyorum", "varfarin"),
     {"pharmacology": 2.5}, ("antikoagülan", "warfarin")),
    # — oral patoloji: yara/aft anlatımları (T14: 'ağızda yara'→laser'a gidiyordu) —
    (("ağzımda yara", "ağızda yara", "dudak kenarında yara", "tekrar tekrar yara",
      "ağzımda çıkıyor yara", "çıkan yaralar", "yaralar oluyor", "ağzımda aft",
      "aft çıkıyor", "uçuk çıkıyor"),
     {"oral_pathology": 3.0}, ("rekürren aft", "aftöz ülser")),
    # — gebelik planı (T11: 'bebek planımız'→ortodontiye gidiyordu) —
    (("bebek plan", "hamile kalmayı planl", "gebe kalmayı planl"),
     {"oral_diagnosis_radiology": 2.0}, ("gebelik ve dental tedavi", "gebelik")),
    # — ortodonti: relaps anlatımları (T18) —
    (("telim kırıldı", "tellerim vardı", "teller takılıydı", "dişlerim çarpık",
      "çarpıklaştı", "tekrar çarpık"),
     {"orthodontics": 2.5}, ("retansiyon", "ortodontik relaps")),
    # — oklüzyon/TME: sıkma ve eklem anlatımları (T22: 'gece sıkıca'→ortodonti) —
    (("çene eklemim", "çene eklemi ağrı", "gece sıkıca", "dişlerimi sıkıyorum",
      "sıkıcaya kadar", "çene kilitleniyor"),
     {"occlusion": 2.5}, ("temporomandibular eklem", "bruxizm", "oklüzal splint")),
    # — protetik (T17'yi perçinler) —
    (("protezim oynuyor", "protez düşüyor", "takma diş oynuyor"),
     {"prosthodontics": 2.5}, ("tam protez stabilizasyon", "protez retansiyon")),
)

# Kalıplar bir kez katlanır (import sırasında): 'çarpması' → 'carpmasi'.
# Yalnız kalıp DEMETLERİ tutulur; boosts/expansions özgün tablodan alınır.
_FOLDED_PHRASES = tuple(
    tuple(_fold_ascii(p) for p in entry[0]) for entry in PATIENT_LANGUAGE
)


def _matched_entries(text: str):
    """Metinde geçen hasta dili kalıplarını (girdi, eşleşen kalıp) olarak döndürür.

    Kalıplar yüklenirken bir kez katlanır (çğıöşü→cgiosu); metin de aynı
    katlamayla karşılaştırılır — yazımdaki aksan/typosız eşleşme garantisi.
    Görüntü/gerekçe için ÖZGÜN kalıp döner, eşleşme katlanmışla yapılır.
    """
    folded = _fold_ascii(text or "")
    for entry, folded_phrases in zip(PATIENT_LANGUAGE, _FOLDED_PHRASES):
        for phrase, needle in zip(entry[0], folded_phrases):
            if needle in folded:
                yield entry[0], phrase, entry[1], entry[2]
                break


def routing_signals(text: str) -> dict[str, float]:
    """Hasta dili kalıplarından uzmanlık sinyal puanları (deterministik)."""
    scores: dict[str, float] = {}
    for _phrases, _match, boosts, _exp in _matched_entries(text):
        for specialty, weight in boosts.items():
            scores[specialty] = scores.get(specialty, 0.0) + weight
    return scores


def matched_phrases(text: str) -> list[str]:
    """Metinde eşleşen hasta dili kalıpları (gerekçe metni için)."""
    return [match for _phrases, match, _boosts, _exp in _matched_entries(text)]


def expand_query(text: str) -> list[str]:
    """Hasta dili anlatımına karşılık gelen KLİNİK terim genişletmeleri.

    Retrieval destek sorgusu olarak kullanılır (B5): hasta 'elektrik çarpması
    gibi' der, retrieval 'trigeminal nevralji' birimini arar.
    """
    expansions: list[str] = []
    for _phrases, _match, _boosts, exp in _matched_entries(text):
        for term in exp:
            if term not in expansions:
                expansions.append(term)
    return expansions
