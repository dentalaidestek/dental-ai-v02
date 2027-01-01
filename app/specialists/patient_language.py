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
    # — endodonti: pulpa ağrısı anlatımları (B2: 'soğukta artan sızı'→perio idi;
    #    Tur4 dersi: 'SoğukLA artan' ek değişimi — çıkarım çekimi  -la/-ta —
    #    tek biçim yeterli değildi; ek değişimleri açık listelenir) —
    (("soğuk bir şey içince", "soğuk içince", "soğuk su içince", "soğukta artan",
      "soğukla artan", "soğukla başlayan", "soğuk bir şey yiyince", "soğuk hassas",
      "soğukta sızlıyor", "soğukla sızlıyor"),
     {"endodontics": 3.0}, ("soğuk hassasiyeti", "pulpitis")),
    (("sıcakta artan", "sıcak içince", "sıcak bir şey içince", "sıcak su içince"),
     {"endodontics": 3.0}, ("irreversible pulpitis", "sıcak hassasiyeti")),
    (("gece uykumdan", "uykumdan uyandırıyor", "gece ağrısıyla", "geçmeyen ağrı",
      "kendi kendine ağrıyor", "kendiliğinden ağrıyor"),
     {"endodontics": 2.0}, ("spontan ağrı", "irreversible pulpitis")),
    # — restoratif: dolgu anlatımları (B2: 'kırık dolgu'→restorative yoktu;
    #    Tur3-4/4: 'dolgu yaptırdıktan sonra' sonekleri TS0025 için eklendi;
    #    Tur4 dersi T2-S07: SÖZ DİZİMİ ters çevrilince — 'Kırılan bir dolgunun' —
    #    'dolgu kırıl' alt dizesi tutmuyor; ters dizimler ayrıca listelenir) —
    (("dolgu kırıl", "dolgam kırıl", "dolgu düştü", "dolgum düştü", "dolga kırıl",
      "dolga düştü", "dolgam düştü", "dolgunun bir kısmı", "kısmı kırıldı",
      "eski bir dolgu", "dolgu yaptırd", "dolgu sonrası", "dolgu yaptırınca",
      "kırılan bir dolgu", "kırılan dolgu", "dolgunun kırıl", "dolgu bozuldu"),
     {"restorative": 3.0}, ("kırık restorasyon", "restorasyon tamiri")),
    # — oral cerrahi: çekim sonrası (B9: kuru soket birimi retrieval'a düşmüyordu) —
    (("kuru soket", "kuru soketim",),
     {"oral_surgery": 3.0}, ("alveolar osteit",)),
    (("çekimden sonra", "diş çektirdim", "çekim sonrası"),
     {"oral_surgery": 2.5}, ("alveolar osteit", "çekim sonrası bakım")),
    # — tanı/radyoloji: nevralji anlatımı (B5/V35: 'elektrik çarpması gibi' equleşmiyordu) —
    (("elektrik çarpması gibi", "şimşek çarpması gibi", "çarpma gibi ağrı"),
     {"oral_diagnosis_radiology": 3.0}, ("trigeminal nevralji", "nevralji atak")),
    # — periodontoloji: diş eti anlatımları (T4/T12/T21 tur 3 ÖNCE kayıtları;
    #    Tur4 dersi T2-V26: 'kanama DA oluyor' araya kelime girebiliyor —
    #    gerçek konuşmadaki kesikli anlatım da kalıp listesinde) —
    (("fırçalarken kanıyor", "diş etim kanıyor", "diş etlerim kanıyor",
      "diş eti kanaması oluyor", "kanama da oluyor", "kanama oluyor"),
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

    # ============================================================
    # TUR 3 (4/4) — 20 yeni kalıp ailesi. Kaynak: ÖLÇÜM (2027-01-02,
    # scripts/analiz_hasta_dili_mayin.py): 734+4445 soruluk gerçekçi setin
    # standalone sorularında 29 'kalıpsız yanlış yönlendirme' tespit edildi;
    # aşağıdaki her aile bu yanlışlardan en az birini düzeltir (kanıt
    # ID'leri yorumlarda; doğrulama turu3_baglama_dogrulama_v2.json).
    # ============================================================
    # — protetik: kron/kaplama anlatımları (TS0016/17/18/22 → general/perio idi) —
    (("kaplama yaptır", "kaplamam", "kaplama dişim", "kaplamanın altı",
      "geçici kaplam", "kaplama üstünde", "kaplama düş"),
     {"prosthodontics": 3.0}, ("kron", "sabit protez")),
    (("post-core", "post core", "post ve core", "kök içi post"),
     {"prosthodontics": 3.0}, ("post-core", "kron retansiyonu")),
    (("all-on-four", "all on four", "hepsi dörtte"),
     {"prosthodontics": 2.5, "implantology": 2.0}, ("all-on-four", "implant destekli protez")),
    # — ortodonti: plak/tel/aralık anlatımları (TS0037/39/40/41 → occlusion/general) —
    (("telsiz tedavi", "şeffaf plak", "seffaf plak", "invisalign", "plakla tedavi"),
     {"orthodontics": 3.0}, ("şeffaf aligner", "ortodontik aparey")),
    (("tel takınca", "tel takinca", "tel taktırdım", "braket", "tellere takılıyor"),
     {"orthodontics": 3.0}, ("sabit ortodontik aparey", "braket bakımı")),
    (("dişleri aralık", "arasında boşluk", "aralık var aralarında", "dişler arasında boşluk"),
     {"orthodontics": 2.5}, ("diastema", "ortodontik değerlendirme")),
    # — implantoloji: süre/süreç anlatımları (TS0060/63, TV0129 → oral_surgery/endo) —
    (("implant ne kadar", "implant kaç gün", "implant ne zaman",
      "implant vida", "kemige vida", "kemikte vida"),
     {"implantology": 3.0}, ("implant iyileşme süresi", "osseointegrasyon")),
    (("yerleştirme torku", "primer stabilite", "tork değeri"),
     {"implantology": 3.0}, ("implant yerleştirme torku", "primer stabilite")),
    # — estetik: beyazlatma/lamine anlatımları (TS0069/70/71/72 → general/prosth;
    #    'cosmetic' uzmanlık anahtarı yok → içeriğin evi restoratif) —
    (("beyazlatma", "beyazlattım", "beyazlatma şeridi", "ofis tipi beyazlatma",
      "dişlerim sarı", "rengi sarardı", "rengini açtır"),
     {"restorative": 3.0}, ("diş beyazlatma", "bleaching")),
    (("lamine", "laminate", "veneer", "yaprak porselen"),
     {"restorative": 3.0, "prosthodontics": 2.0}, ("lamine venear", "estetik restorasyon")),
    # — pedodonti: çocuk/davranış anlatımları (TS0045 → restorative; TS0052 civarı) —
    (("korkusundan muayene olmuyor", "muayeneye gelmiyor", "koltuğa oturmuyor",
      "tedaviye ikna edemiyorum"),
     {"pedodontics": 3.0}, ("davranış yönlendirme", "çocuk tedavi kabulü")),
    (("çocuğum", "oğlum", "kızım", "süt dişim", "süt dişi düştü"),
     {"pedodontics": 1.5}, ("pediatrik hasta", "süt dişi")),
    (("mta", "formokrezol", "süt molar pulpotomi"),
     {"pedodontics": 3.0}, ("vital pulpa tedavisi çocuk", "pulpotomi")),
    # — oral patoloji: mukoza lezyonu anlatımları (TS0057/59, TV0120 → prosth/occlusion) —
    (("dilimde beyaz leke", "dilimde yara", "dilinde beyaz", "yanağımda yara",
      "yanağımın içi", "ağzımın içinde yara", "damakta beyaz"),
     {"oral_pathology": 3.0}, ("oral lezyon", "mukozal lezyon")),
    (("kanser mi olabilirim", "kanser mi bu", "kötü huylu mu", "habis mi"),
     {"oral_pathology": 3.0}, ("oral kanser taraması",)),
    (("lichen planus", "oral lichen"),
     {"oral_pathology": 3.0}, ("oral lichen planus",)),
    # — tanı/radyoloji: radyasyon kaygısı (TS0053, TV0111 → occlusion).
    #    Çekim ailesindeki 'çektirme' ile çakışmayı radyoloji kazanır (4.5>3.75);
    #    TS0053 dersi: 'röntgenİ çektirmek' ek almış hâli de eşleşmeli. —
    (("röntgen çektirmek", "röntgeni çektirmek", "röntgen çektirdim", "röntgen çektirt",
      "röntgen zararlı", "film çektirmek", "filmi çektirmek", "radyasyona maruz"),
     {"oral_diagnosis_radiology": 3.0}, ("radyografik doz", "radyasyon güvenliği")),
    # — anestezi/farmakoloji: güvenlik anlatımları (TS0050/52, TS0065) —
    (("lokal anestezik", "anestezikler", "anestezi güvenli", "anestezi zararlı"),
     {"dental_anesthesiology": 3.0}, ("lokal anestezi güvenliği",)),
    (("igneden bayılır", "bayılıyorum iğneden", "panik oluyorum", "iğne yüzünden bayıl"),
     {"dental_anesthesiology": 2.5}, ("vazovagal senkop", "iğne fobisi")),
    (("antikoagülan", "kan sulandırıcı kullanıyorum", "pıhtılaşma ilacı"),
     {"pharmacology": 3.0}, ("antikoagülan yönetimi",)),
    # — acil: dental travma anlatımları (TV0165 → prosthodontics) —
    (("dişini çarptı", "dişi yerinden", "dişi söküldü", "dişini düşürdü",
      "dişi kırıldı hemen", "avulse"),
     {"emergency_first_aid": 3.0}, ("avülsiyon", "dental travma")),
    # — oklüzyon: sabah kilitlenmesi (TV0161 → general; 'kilitlenmiş' eski kalıp değil) —
    (("sabahları çenem", "kilitlenmiş", "çenem kilitli", "sabah kilitli"),
     {"occlusion": 3.0}, ("temporomandibular bozukluk", "sabah kilitlenmesi")),
    # — genel/hijyen: ağız bakımı anlatımları (TS0067, TV0148 → occlusion).
    #    'diş ipi' bilinçli DIŞARIDA: dolgu/klinik bağlamlı diş ipi soruları
    #    restoratif sinyali ezer (TS0025 dersi: hijyen kalıbı klinik bağlamı
    #    geçmemeli). —
    (("diş fırçası", "hangi macun", "arayüz fırçası", "fırça seçimi"),
     {"general_dentistry": 2.5}, ("ağız hijyeni", "plak kontrolü")),
    (("ağız kokusu", "nefesim kokuyor", "ağızdan koku"),
     {"general_dentistry": 2.5}, ("halitozis",)),
    # — implantoloji: çevre hastalık/ileri anlatımlar (kavram grafi hatası:
    #    'implant çevresi hastalık' → oral_surgery'e gidiyordu; kanıt: eski
    #    davranış ölçümü 2027-01-02) —
    (("implant çevresi", "peri-implant", "implantın çevresi", "implant civarı"),
     {"implantology": 3.0}, ("peri-implantit", "implant bakımı")),
    # — halk sağlığı: flor (TV0170 → pedodontics). 'flor' anahtar sözcüğü
    #    pedodontiye 4.8 taşıyordu; SU FLORLAMASI sorusu halk sağlığının
    #    konusudur — bilinçli 3.5 güçlü sinyal (x1.5=5.25 > 4.8). —
    (("şebeke suyu", "sudaki flor", "suyundaki flor", "florlama", "florlu su"),
     {"public_health": 3.5}, ("toplum flor programları",)),
    # — farmakoloji/perio: antiepileptik kaynaklı diş eti büyümesi (T2-V26:
    #    'fenitoin kullanıyorum, diş etlerim büyüdü' → ortodontiye gidiyordu;
    #    Tur4 dersi: TAMLAYAN EKİ — 'diş etlerimİN ... büyüdüğünü' sahiplik
    #    eki kalıba girmez; ek değişimleri açıkça listelenir) —
    (("fenitoin", "epilepsi ilacı", "antiepileptik", "karbamazepin",
      "siklosporin kullanıyorum", "diş etlerim büyü", "diş etlerimin büyü",
      "diş etim büyü", "diş etimin büyü", "diş etlerinde büyüme",
      "diş etlerimde büyüme", "diş etlerimdeki büyüme",
      "diş etlerinin belirgin", "diş etlerimin belirgin"),
     {"pharmacology": 3.0, "periodontology": 2.0},
     ("fenitoin diş eti büyümesi", "ilaça bağlı gingival büyüme")),
    # — materyal: amalgam/cıva kaygısı (TV0168 → restorative) —
    (("amalgam", "cıva", "amalgam dolgunun"),
     {"dental_materials": 3.0}, ("amalgam materyali", "biyouyumluluk")),
    # — cerrahi: çekim sonrası çene ağrısı (TS0003: 'dişimi çektirdim' eski kalıpta
    #    'diş çektirdim' alt dizesi olarak GEÇMİYORDU → surgical_disease'e sapmıştı) —
    (("çektirdim", "çektirdik", "çektirme", "çene kemiğimde ağrı"),
     {"oral_surgery": 2.5}, ("ekstraksiyon sonrası", "kuru soket")),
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
