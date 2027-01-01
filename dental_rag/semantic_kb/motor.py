# -*- coding: utf-8 -*-
"""GENEL MOTOR — soru → örgülü klinik yanıt (uçtan uca, tek boru hattı).

"Bitişik bütün çalışmalar": desen katmanı, konsept örgüsü, uzmanlık çözümlemesi,
şikayet zinciri ve varlık kartları AYNI motorun katmanlarıdır — ayrı prototip yok.

Katman sırası (bir soru geldiğinde izlenen yol):
  1. DESEN YÖNLENDİRME   "nedir / endikasyonları / sonrası ne olur / şikayeti X"
                          → hangi düşünme tarzında yanıt kurulacak (9 desen)
  2. KONSEPT ÇÖZÜMLEME   yazım hatasına dayanıklı (diakritik katlama + önek +
                          edit mesafesi) → 11.415 konseptten eşleşme
  3. ROL-KOVA ÖRGÜSÜ      konseptin ENDİKASYON / KOMPLİKASYON / TEŞHİS ...
                          birimlerinden BÖLÜMÜR bölüm kurar ("rastgele cümle" yok)
  4. UZMANLIK + YEDEK     reasoner uzmanlık sinyalleri; konsept bulunamazsa
                          rol-filtreli BM25 (güven eşikli kademeli gevşetme)
  5. ŞİKAYET ZİNCİRİ      BULGU → konsept → TEDAVİ/KARAR KURALI
  6. VARLIK KARTLARI      sorguda geçen ilaç (ATC) / hastalık (PMID) kartları
  7. DÜRÜST BOŞLUK        kanıt yoksa 'güvenilir bilgi bulunamadı' — UYDURMA YOK

Yapı (dict) hem testlerin puanladığı hem LLM katmanının polisaj yapacağı çıktıdır.
"""
from __future__ import annotations

import gzip
import json
import math
import re
from collections import Counter, defaultdict
from pathlib import Path

from .reasoner import (SPECIALTY_TR, _clip, _display, detect_intents,
                       detect_specialties)
from .store import SemanticKB, QUERY_STOP, norm_tr, raw_tokens, tokens, _stem as _stem_pub

_DIR = Path(__file__).resolve().parent

# --------------------------------------------------------------------------
# Desenler: düşünme tarzı → hangi rol kovalarından yanıt kurulacak
# --------------------------------------------------------------------------
INTENT_STOP = {
    "nedir", "anlat", "anlatır", "açıkla", "özetle", "bilgi", "konusu",
    "demek", "nedendir", "olur", "olurmu", "sonra", "sonrasında", "sonrası",
    "postoperatif", "endikasyon", "endikasyonları", "kontrendikasyon",
    "kontrendikasyonları", "uygulanmaz", "yapılmaz", "sakıncalı",
    "risk", "riskleri", "komplikasyon", "komplikasyonları", "yan", "etki",
    "teşhis", "tanısı", "tanı", "nasıl", "konur", "yapılır", "uygulanır",
    "tekniği", "protokolü", "adımları", "aşamaları", "kimlere", "ne",
    "zaman", "hang", "durumda", "yapılabilir", "yapılabilirler", "hastaya",
    "yapılmalı", "önerilir", "önerir", "mısınız", "var", "mi",
    "yaz", "türü", "çeşit", "çeşitleri", "nelerdir", "hangi", "gösterir",
    "olmalı", "mıdır", "midir", "konusunu", "öğret", "öğrenmek", "istiyorum",
    "hakkında", "ilişkin", "güvenli", "tercih", "tercih edilir", "yönetirim",
    "bekler", "süreç", "sürecim", "dikkat", "şikayet", "şikayeti",
    "yapılmaz", "yapilmaz", "kimlere", "kimler", "nedir", "miyle",
    # sohbet gürültüsü (test gürültü önek/sonekleri tamamen etkisizleşir)
    "tekrar", "sormak", "bilmeliyim", "öğrenirim", "merak", "ettim",
    "sorum", "acil", "şimdiden", "lütfen", "teşekkürler", "teşekkür",
    "uygulanmamalı", "uygulmamalı", "uygulanmalı", "risklidir", "riskli",
    "tercih", "edilir", "olacaktı", "bir", "sor", "de", "mi", "sadece",
    "ile", "ilgili", "ve", "diye", "olarak", "olan", "olanlar", "veriler",
    # noktasız varyantlar (stemmer çıkışına karşı)
    "nasil", "anlatir", "acikla", "ozetle", "sonrasi", "sonrasinda",
    "endikasyonlari", "kontrendikasyonlari", "sakincali", "komplikasyonlari",
    "tani", "tanisi", "yapilir", "uygulanir", "teknigi", "protokolu",
    "adimlari", "asamalari", "yapilabilir", "yapilmali", "onerilir",
    "onerir", "misiniz", "cesitleri", "nelerdir", "gosterir", "olmali",
    "midir", "konur", "guvenli", "tercih", "yonetirim", "bekler", "surec",
    "dikat", "sikayet", "sikayeti", "sorun", "sor", "sorusu", "olacakti",
}
_INTENT_RAW = set(INTENT_STOP)
INTENT_STOP = _INTENT_RAW | {t for w in _INTENT_RAW for t in tokens(w)}

PATTERNS = [
    ("COMPLAINT",  r"şikayeti|hastaya ne yap|şikayetle başvuran|hastam\b|yönetirim|ne yapmalıyım"),
    ("CONTRA",     r"kontrendike|kontrendikasyon|kimlere yapılmaz|uygulanmamalı|sakıncalı|hangi durumlarda yapılmaz|hangi hastalarda riskli|kimlerde riskli|hangi hastada riskli"),
    ("INDICATIONS", r"endikasyon|kimlere uygulan|ne zaman uygulan|hangi durumda yapıl|kimlere yapılır|hangi hastaya"),
    ("AFTER",      r"sonra ne olur|sonrasında ne|sonrası|postoperatif|iyileşme süreci|dikkat edil|sonrasını|sonrası nelere"),
    ("RISKS",      r"risk|komplikasyon|yan etki|sakınca|zarar|güvenli mi|güvenlimi"),
    ("DIAGNOSIS",  r"teşhis|tanı kon|tanısı|nasıl anlaşılır|tanımlanır|ayırıcı tanı|şüphelenilir"),
    ("HOW_DONE",   r"nasıl yapılır|nasıl uygulanır|tekniği|protokolü|adımları|aşamaları|nasıl işler"),
    ("EXPLAIN",    r"nedir|anlat|açıkla|özetle|konusu|ne demek|hakkında bilgi|özetle|nedir kısaca"),
]
PATTERN_LABEL = {
    "EXPLAIN": "Konu anlatımı", "INDICATIONS": "Endikasyonlar",
    "CONTRA": "Kontrendikasyonlar", "AFTER": "İşlem sonrası süreç",
    "DIAGNOSIS": "Teşhis yaklaşımı", "HOW_DONE": "Uygulama tekniği",
    "RISKS": "Risk ve komplikasyonlar", "COMPLAINT": "Şikayet → eylem",
}
PATTERN_ROLES = {
    "EXPLAIN": ["TANIM", "SINIFLAMA", "BULGU", "TEŞHİS", "TEDAVİ", "KOMPLİKASYON", "PROGNOZ", "NOT"],
    "INDICATIONS": ["ENDİKASYON", "KARAR KURALI", "TEDAVİ"],
    "CONTRA": ["KONTRENDİKASYON", "KARAR KURALI"],
    "AFTER": ["KOMPLİKASYON", "PROGNOZ", "KARAR KURALI", "TEDAVİ AŞAMASI", "BULGU"],
    "DIAGNOSIS": ["TEŞHİS", "AYIRICI TANI", "REFERANS DEĞER"],
    "HOW_DONE": ["TEKNİK", "TEDAVİ AŞAMASI", "MATERYAL", "AVANTAJ", "DEZAVANTAJ"],
    "RISKS": ["KOMPLİKASYON", "DEZAVANTAJ"],
    "COMPLAINT": ["TEDAVİ", "KARAR KURALI", "ENDİKASYON", "TEKNİK"],
}
# desen yönlendirme anahtar kelimeleri (token kökleri; regex kaçırırsa devreye
# girer — bozuk fiil çekimleri: "uyuglanmamalı", "yapilaz", "ypilir")
_ROUTE_TOKENS = [
    ("CONTRA", ["kontrendikasyon", "kontrendike", "yapilma", "uygulanmamal",
                "sakincali", "riskl"]),
    ("INDICATIONS", ["endikasyon", "uygulanir", "tercih", "uygulanma"]),
    ("AFTER", ["sonrasi", "postoperatif", "iyilesme", "sonrasindaki"]),
    ("RISKS", ["risk", "riskl", "komplikasyon", "zarar", "guvenli"]),
    ("DIAGNOSIS", ["tani", "tanis", "teshis", "ayirici", "anlasilir"]),
    ("HOW_DONE", ["nasil", "teknigi", "protokolu", "asamalari", "adimlari",
                  "isler", "yapilir"]),
    ("EXPLAIN", ["nedir", "demek", "anlat", "ozetle", "hakkinda", "bilgi"]),
]

# her desen için bölüm başlığı sırası (yanıt örgüsü)
SECTION_TITLES = {
    "TANIM": "Tanım", "SINIFLAMA": "Sınıflandırma", "BULGU": "Bulgular",
    "TEŞHİS": "Teşhis", "AYIRICI TANI": "Ayırıcı tanı", "NEDEN": "Etiyoloji",
    "ENDİKASYON": "Endikasyonlar", "KONTRENDİKASYON": "Kontrendikasyonlar",
    "TEDAVİ": "Tedavi", "TEDAVİ AŞAMASI": "Tedavi aşamaları", "TEKNİK": "Teknik",
    "MATERYAL": "Materyaller", "KOMPLİKASYON": "Riskler / komplikasyonlar",
    "PROGNOZ": "Prognoz", "KARAR KURALI": "Karar kuralları",
    "AVANTAJ": "Avantajlar", "DEZAVANTAJ": "Dezavantajlar",
    "REFERANS DEĞER": "Referans değerler", "NOT": "Notlar",
}


def fold_diacritics(s: str) -> str:
    """Türkçe diakritik katlama: ş→s, ğ→g, ç→c, ı→i, ö→o, ü→u."""
    s = s or ""
    s = s.replace("ş", "s").replace("ğ", "g").replace("ç", "c")
    return s.replace("ı", "i").replace("ö", "o").replace("ü", "u").replace("â", "a")


# gürültülü konsept adı filtresi — ders dosyası kalıntıları, kişi adları,
# tarih/sayı başlıkları, CÜMLE PARÇALARI çözümlemeye GİRMEZ (gerçek klinik
# adları korunur: "Angle Sınıf II Bölüm 1 Malokluzyon", "1p36 Delesyon Sendromu" vb. kalır)
_NOISE_NAME_RE = re.compile(
    r"^\d+$"                                  # salt sayı: "1", "2"
    r"|^\d{4}\b"                              # yılla başlar: "2017 sınıflaması", "2024-03-20"
    r"|\.pptx|\.docx|\.pdf|\.xlsx|pptx\b|docx\b|xlsx\b"  # dosya adı kalıntısı
    r"|\d\s*(sınıf|snf|ders)\b"              # "3 sınıf", "1ders" kalıntıları
    r"|^[a-zçğıöşü]+ [a-zçğıöşü]+ \d+\.? ?(sınıf|snf)"  # "kübra ağırman 3. sınıf..."
    r"|\bvize\b|\bfinal\b \d|\bfinal\b.*online"  # sınav kalıntıları
    r"|ders not|kaynakça|referans listesi|çözülü|cozulu|cikmis|çıkmış"
    r"|prof\.?\s*dr|doç\.?\s*dr|yard\.?\s*doç|\bhocam\b"  # kişi adları
    r"| olarak$"                                  # cümle ortasında kesik adlar
    r"|\|"                                    # çok-parçalı çöp adlar
    r"|,"                                       # virgüllü ad = cümle parçası
    r"|^[A-E]:\s"                               # "B: İyi sınırlı..." seçenek harfi
    r"|\b(için|nasıl|nasil|kadar|göre|ancak|fakat|lakin|ise|böylece|ayrıca|yani|zira|çünkü|daha|sonra|önce|beri|dolayı|halde|halen|müddetçe|iken|ilgili|verilerin|vakalar)\b"  # bağlaç/zarf = cümle parçası ad
    r"|\b(fakülte|üniversite|üniversitesi|hastanesi|hastahanesi|enstitü|enstitüsü|kürsü|rektörlü|dekanlık)\b"  # kurum adı kalıntısı
    r"|\b(19|20)\d{2}\b"                        # "Paatero 1950-51 yıl..." yıllı yazar kalıntısı
    r"|\b(hoca|öğretim üyesi|asistan|doçent)\b"   # akademik unvan kalıntısı
    r"|teşekkür"                                   # "Teşekkür ederim" kartı
    r"|\başağıdakilerden\b|\başağıdaki\b"          # çoktan-seçme soru kökü adı
    r"|\bile ilgili\b|\bihangisi\b|\bhangisi\b",   # soru-metni parçası adlar
    re.I)


def is_noisy_name(name: str) -> bool:
    return bool(_NOISE_NAME_RE.search(name or ""))


# Kapı fonksiyon kelimeleri — niyet/vasıf taşıyan, içerik taşımayan tokenler.
# Bunlar konsept adlarında geçse bile ("İnme Nasıl Anlaşılır", "... için ...")
# TEK BAŞLARINA diş-ilintililiği KANITLAMAZ ("nasıl" ndf=8, "için" ndf=100).
GATE_FUNC = frozenset({
    "nasıl", "nasil", "için", "icin", "kaç", "kac", "en", "iyi", "hangi",
    "hang", "ne", "kim", "kimin", "nerede", "neresi", "marka", "fiyat",
    "fiyatı", "fiyati", "kadar", "göre", "tane", "adet", "şu", "bu", "şey",
    "zaman", "bugün", "yarın", "şimdi", "öğren", "öğrenmek", "yapmak",
    "olmak", "var", "yok", "mi", "mı", "daha", "çok", "az", "her",
    "bazı", "tüm", "hep", "bana", "sana", "hava", "sayı", "sayısı",
    # KÖKLERİ de kapsa (stemmer çıktısı): "altın"→"altı", "neden"→"nede",
    # "zaman"→"zama", "türkiye"→"türkiy", "toplama"→"topla", "tatil"→"tatil"
    "nede", "neden", "zama", "türkiy", "tatil", "film", "filmler",
    "kedi", "topla", "toplama", "basın", "medya", "gazete",
    # fiil/zamir çekimleri ve fiyat-maden kelimeleri ("altın"→"altı")
    "altı", "altın", "yarı", "yarın", "nedir", "kimler", "kimlere",
    "arab", "markası", "modeli", "model",
    "çıkacak", "çıkıca", "çıkmış", "çıkıyor", "girip", "giren", "öğrenir",
})


# türev kartlar: "X Sonrası Komplikasyonlar" gibi ana konseptin alt kartı —
# yalnız AFTER/RISKS desenlerinde birincil aday, diğerlerinde geride durur
_DERIVATIVE_RE = re.compile(r"komplikasyon|sonrası|sonrasinda|sequela", re.I)

# bilgi TAŞIYICI roller (T2 gevşetmesi yalnız bunlara iner — NOT/KAYNAK değil)
CLINICAL_ROLES = {
    "TANIM", "SINIFLAMA", "BULGU", "TEŞHİS", "AYIRICI TANI", "NEDEN",
    "ENDİKASYON", "KONTRENDİKASYON", "TEDAVİ", "TEDAVİ AŞAMASI", "TEKNİK",
    "MATERYAL", "KOMPLİKASYON", "PROGNOZ", "KARAR KURALI", "AVANTAJ",
    "DEZAVANTAJ", "REFERANS DEĞER",
}


# sahipsiz ek-artıkları: "Lipedema'nın" → ["lipedema", "nın"] — "nın" içerik
# taşımaz, ne çözümleme ne güçlülük paydasına girmez
_SUFFIX_NOISE = frozenset({
    "nın", "nin", "nun", "nün", "nın", "un", "ün", "ın", "in",
    "yla", "yle", "la", "le", "ca", "ce", "im", "ım", "um", "üm",
    "sin", "sın", "sun", "sün", "su", "sü", "sı", "si",
})


def edit_distance_within(a: str, b: str, max_d: int = 2) -> bool:
    """Sınırlı Levenshtein (erken kesme): mesafe ≤ max_d ise True."""
    if abs(len(a) - len(b)) > max_d:
        return False
    if a == b:
        return True
    la, lb = len(a), len(b)
    prev = list(range(lb + 1))
    for i in range(1, la + 1):
        cur = [i] + [0] * lb
        for j in range(1, lb + 1):
            cur[j] = min(prev[j] + 1, cur[j - 1] + 1,
                         prev[j - 1] + (a[i - 1] != b[j - 1]))
        if min(cur) > max_d:
            return False
        prev = cur
    return prev[lb] <= max_d


# --------------------------------------------------------------------------
class GeneralMotor:
    """GENEL MOTOR — tek giriş noktası: answer(query)."""

    def __init__(self, data_dir: Path | None = None,
                 concepts_path: Path | None = None):
        data_dir = Path(data_dir) if data_dir else _DIR
        self.kb = SemanticKB(data_dir)
        cpath = Path(concepts_path) if concepts_path else data_dir / "concepts.json.gz"
        self.concepts: dict[str, dict] = {}
        self.unit_concepts: dict[str, list[str]] = {}
        self.noisy_cids: set[str] = set()
        if cpath.exists():
            data = json.load(gzip.open(cpath, "rt", encoding="utf-8"))
            for c in data["concepts"]:
                self.concepts[c["cid"]] = c
                if is_noisy_name(c["name"]):
                    self.noisy_cids.add(c["cid"])
            self.unit_concepts = data.get("unit_concepts", {})
        self.units_by_uid = {u["uid"]: u for u in self.kb.units}
        # konsept adı indeksi (gürültülü adlar İNDEKSE GİRMEZ)
        self._nti: dict[str, list[str]] = defaultdict(list)
        self._name_toks: dict[str, list[str]] = {}
        self._fold_map: dict[str, set[str]] = {}
        for c in self.concepts.values():
            if c["cid"] in self.noisy_cids:
                continue
            ntoks = [t for t in tokens(c["name"]) if len(t) >= 3]
            if not ntoks:
                continue
            self._name_toks[c["cid"]] = ntoks
            for t in set(ntoks):
                self._nti[t].append(c["cid"])
                f = fold_diacritics(t)
                if f != t:
                    self._fold_map.setdefault(f, set()).add(t)
        self._n_names = max(len(self._name_toks), 1)
        # kapı için: uzun ad tokenleri (birleşik yazım ayrıştırması)
        self._long_name_toks = [t for t in self._nti if len(t) >= 6]
        # diş-ilintililik kapısı için: varlık adları + uzmanlık sinyal tokenleri
        from .reasoner import SPECIALTY_SIGNALS
        self._entity_norm = set()
        for d in self.kb.entities.get("drugs", []) + self.kb.entities.get("diseases", []):
            if d.get("name"):
                self._entity_norm.add(norm_tr(d["name"]))
                for t in tokens(d["name"]):
                    if len(t) >= 4:
                        self._entity_norm.add(t)
        self._signal_tokens = set()
        for sigs in SPECIALTY_SIGNALS.values():
            for sig in sigs:
                for t in tokens(sig):
                    if len(t) >= 3:
                        self._signal_tokens.add(t)

    # ================================================================ desen
    _FOLDED_PATTERNS = None   # sınıf kurulurken doldurulur

    def route(self, query: str) -> str:
        """Desen yönlendirme v2 — yazım hatasına dayanıklı:
        (a) DİAKRİTİK KATLAMALI regex ("tanisi"→"tanısı" eşleşir)
        (b) hiçbiri tutmazsa token-düzeyi bulanık anahtar kelimeler
            ("uyuglanmamalı" edit≤1→"uygulanmamalı" → KONTRENDİKASYON)."""
        qn = fold_diacritics(norm_tr(query))
        for pattern, rx in self._folded_patterns():
            if re.search(rx, qn):
                return pattern
        # (b) token-düzeyi: ham/kök tokenleri anahtar-kelime kökleriyle
        qtoks = {fold_diacritics(t) for w in raw_tokens(query)
                 for t in (w, _stem_pub(w))}
        for pattern, kw_stems in _ROUTE_TOKENS:
            for kw in kw_stems:
                for qt in qtoks:
                    if qt == kw:
                        return pattern
                    if len(qt) >= 6 and len(kw) >= 6 and (
                            edit_distance_within(qt, kw, 1)
                            or (len(qt) >= 8 and len(kw) >= 8
                                and edit_distance_within(qt, kw, 2))):
                        # edit≤1 (tek harf hatası) veya ≥8 harfte edit≤2
                        # (harf takası: "uyuglanmamalı"↔"uygulanmamalı")
                        return pattern
        return "EXPLAIN"

    @classmethod
    def _folded_patterns(cls):
        if cls._FOLDED_PATTERNS is None:
            cls._FOLDED_PATTERNS = [
                (p, re.compile(fold_diacritics(rx)))
                for p, rx in PATTERNS]
        return cls._FOLDED_PATTERNS

    # ==================================================== konsept çözümleme
    def _token_hits_weighted(self, q: str) -> dict[str, float]:
        """Sorgu tokeninin ad-indeksi eşleşmeleri AĞIRLIKLI:
        birebir 2.0 / diakritik 1.8 / önek 1.2 / edit≤2 (≥6 harf) 0.8 /
        birleşik-yazım içermesi (≥8 harf token ⊃ ≥6 harf ad) 1.0.
        (kısa kelimede bulanık YASAK — "aldı"→"aldık" sızıntısı)."""
        out: dict[str, float] = {}
        if q in self._nti:
            out[q] = 2.0
        for t in self._fold_map.get(fold_diacritics(q), ()):
            out[t] = 1.8
        if len(q) >= 5:
            qf = fold_diacritics(q)
            for t in self._nti:
                if len(t) < 5:
                    continue
                tf = fold_diacritics(t)   # katlamalı karşılaştırma: "fuzon"→"füzyon"
                if (tf.startswith(qf) or qf.startswith(tf)) and abs(len(t) - len(q)) <= 4:
                    out.setdefault(t, 1.2)
                elif abs(len(t) - len(q)) <= 1 and edit_distance_within(qf, tf, 1):
                    out.setdefault(t, 0.9)   # "djital"→"dijital" (tek harf hatası)
                elif len(q) >= 6 and len(t) >= 6 and abs(len(t) - len(q)) <= 2 \
                        and edit_distance_within(qf, tf, 2):
                    out.setdefault(t, 0.8)
        # birleşik yazım: "lokalanestez" ⊃ "anestez" / "kanaltedavisi" ⊃ "tedavi"
        if len(q) >= 8:
            for t in self._long_name_toks:
                if t in q:
                    out.setdefault(t, 1.0)
        return out

    def _token_name_hits(self, q: str) -> set[str]:
        return set(self._token_hits_weighted(q))

    def _dental_relevant(self, query: str) -> bool:
        """Diş-ilintililiği kapısı v2 — ÜÇ KURAL, hepsi İÇERİK tokeni ister:
        (a) varlık kartı adı (ATC ilaç / PMID hastalık) tam eşleşme
        (b) uzmanlık sinyal tokeni
        (c) konsept ADI tokeni: tam / diakritik-katlanmış / edit≤1 / harf-takası /
            birleşik-yazım eşleşmesi (literatür ve gürültülü kartlar GEÇERSİZ).
        HAM token ile KÖK birlikte denenir (stemmer 'paronsi'→'paro' parçalar).
        Fonksiyon kelimeleri ("nasıl", "için", "iyi"...) KAPIDA KANIT SAYILMAZ —
        alan-dışı sorular dürüstçe boşa çıkar."""
        for w in raw_tokens(query):
            for t in (w, _stem_pub(w)):
                if len(t) < 4 or t in GATE_FUNC or _stem_pub(t) in GATE_FUNC \
                        or t in INTENT_STOP or _stem_pub(t) in INTENT_STOP:
                    continue
                if norm_tr(t) in self._entity_norm:
                    return True
                if t in self._signal_tokens:
                    return True
                if self._gate_hit(t):
                    return True
                if len(t) >= 5 and self._gate_hit_fuzzy1(t):
                    return True
        return False

    def _gate_valid(self, cid: str) -> bool:
        c = self.concepts.get(cid)
        return bool(c) and cid not in self.noisy_cids \
            and c.get("specialty") != "literature"

    def _gate_hit(self, t: str) -> bool:
        """Konsept-adı indeksinde TAM/DİAKRİTİK eşleşme (geçerli kart üzerinde)."""
        toks = {t} | set(self._fold_map.get(fold_diacritics(t), ()))
        for tok in toks:
            for cid in self._nti.get(tok, ()):
                if self._gate_valid(cid):
                    return True
        return False

    def _gate_hit_fuzzy1(self, t: str) -> bool:
        """Yazım hatası toleransı: edit≤1 VEYA komşu-harf takası (Damerau-1:
        "paronsi"→"paronis"→"paroniş") VEYA birleşik-kelime ayrışması
        ("lokalanestezi" ⊃ "anestezi"). Sızıntılar kanıtlandı kapalı:
        "marato→malat1" (edit 2), "öğrenir→öğrenim" (edit 2)."""
        lt = len(t)
        # 1) edit≤1 / uzunluk farkı ≤1 ad tokenleri
        for tok, cids in self._nti.items():
            if abs(len(tok) - lt) > 1 or len(tok) < 6 or lt < 6:
                continue
            if edit_distance_within(t, tok, 1):
                for cid in cids:
                    if self._gate_valid(cid):
                        return True
        # 2) komşu-harf takası varyantları (en sık klavye hatası)
        for i in range(lt - 1):
            v = t[:i] + t[i + 1] + t[i] + t[i + 2:]
            for tok in {v} | set(self._fold_map.get(fold_diacritics(v), ())):
                for cid in self._nti.get(tok, ()):
                    if self._gate_valid(cid):
                        return True
        # 3) birleşik yazım: uzun token bir ad tokenini İÇERİYOR mu
        #    ("lokalanestez" ⊃ "anestez"; "kanaltedavisi" ⊃ "tedavi")
        if lt >= 8:
            for tok in self._long_name_toks:
                if tok in t:
                    for cid in self._nti.get(tok, ()):
                        if self._gate_valid(cid):
                            return True
        return False

    def resolve_concept(self, query: str, top_n: int = 3, pattern: str | None = None):
        """Yazım hatasına dayanıklı konsept çözümleme → [(concept, score)].

        HAM + KÖK token birlikte denenir (stemmer bozuk kısa kelimeyi
        parçalayabiliyor: 'paronsi'→'paro'; ham halinden harf-takası
        eşleşmesi kurtarılır).

        Desen-farkındalıklı: sorgulanan desenin rol kovaları DOLU olan konsept
        öne çıkar (endikasyon sorulurken endikasyon kovalı konsept kazanır);
        'X Sonrası Komplikasyonlar' türev kartları AFTER/RISKS dışında geri durur.
        """
        qt: list[str] = []
        for w in raw_tokens(query):
            for t in (w, _stem_pub(w)):
                if len(t) >= 3 and t not in INTENT_STOP and t not in qt \
                        and t not in _SUFFIX_NOISE:
                    qt.append(t)
        if not qt:
            return []
        cand_scores: Counter = Counter()
        matched_terms: Counter = Counter()
        q_hit_terms: dict[str, set] = {}
        for q in qt:
            hits: list[tuple[str, float]] = []
            for t, w in self._token_hits_weighted(q).items():
                hits.append((t, w))
                matched_terms[t] += len(self._nti.get(t, ()))
            q_hit_terms[q] = {t for t, _ in hits}
            for t, w in hits:
                idf = math.log(1 + self._n_names / (1 + matched_terms[t]))
                for cid in self._nti.get(t, ()):
                    cand_scores[cid] += w * max(idf, 0.3)
        out = []
        pattern_roles = (PATTERN_ROLES.get(pattern) or [])[:3] if pattern else []
        for cid, sc in cand_scores.most_common(60):
            ntoks = set(self._name_toks.get(cid, []))
            if not ntoks:
                continue
            inter = sum(1 for q in qt if q_hit_terms.get(q, set()) & ntoks)
            if inter == 0:
                continue
            cover = inter / max(len(ntoks), 1)
            qcover = inter / max(len(qt), 1)
            score = sc * (0.5 + cover + qcover)
            if self.concepts[cid]["type"] in ("disease", "hastalık", "drug", "ilaç"):
                score *= 1.25
            # desen-farkındalıklı ayarlama
            if pattern_roles:
                c_roles = self.concepts[cid].get("roles") or {}
                if any(c_roles.get(r) for r in pattern_roles):
                    score *= 1.3            # desenin rol kovaları dolu → öne çıkar
            if (_DERIVATIVE_RE.search(self.concepts[cid]["name"])
                    and pattern not in ("AFTER", "RISKS", None)):
                score *= 0.8            # türev kart, ana konseptin ardında dursun
            if self.concepts[cid].get("specialty") == "literature":
                score *= 0.6           # İngilizce yayın kartı Türkçe sorguda geri durur
            out.append((self.concepts[cid], round(score, 3)))
        out.sort(key=lambda x: -x[1])
        # zayıf eşleşme → BM25 yedeği: sorgu birimlerini bul, konsepte haritala.
        # GÜVENLİK: (a) kaynakça/biyografi birimleri elenir, (b) konsept ADI sorguyla
        # en az bir token paylaşmalı — "İstanbul" biyografisinden konsept üremesi engellenir.
        qtok_set = set(qt)
        if not (out and out[0][1] >= 0.8):
            fallback: Counter = Counter()
            for u, s in self.kb.search(query, top_k=20):
                if u["role"] in ("KAYNAK",) or u.get("corpus") == "references":
                    continue
                for cid in self.unit_concepts.get(u["uid"], []):
                    c = self.concepts.get(cid)
                    if not c or cid in self.noisy_cids:
                        continue
                    if c["type"] not in ("disease", "hastalık", "konu/işlem"):
                        continue
                    if c.get("specialty") == "literature":
                        continue
                    nset = set(self._name_toks.get(cid, []))
                    if not (qtok_set & nset):
                        continue   # adıyla sorgu alakasızsa yedek de geçersiz
                    fallback[cid] += s
            for cid, s in fallback.most_common(5):
                if s <= 0:
                    continue
                sc_norm = round(s / 10.0, 3)
                if out and out[0][1] >= sc_norm:
                    break
                out.insert(0, (self.concepts[cid], sc_norm))
        return out[:top_n]

    # ==================================================== konsept rol kovaları
    def concept_units(self, concept: dict, pattern: str, max_per_role: int = 3) -> list[dict]:
        """Konseptin, desenin rol kovalarındaki birimleri — örgülü yanıtın taşıyıcıları."""
        roles = PATTERN_ROLES.get(pattern) or PATTERN_ROLES["EXPLAIN"]
        picked: list[dict] = []
        for role in roles:
            for uid in (concept.get("roles") or {}).get(role) or []:
                if uid in self.units_by_uid:
                    u = self.units_by_uid[uid]
                else:
                    continue
                if pattern == "AFTER" and role in ("BULGU", "NOT") and not re.search(
                        r"sonra|sonrası|takip|kontrol|iyileşme", norm_tr(u.get("statement") or "")):
                    continue
                picked.append(u)
        return picked

    # ==================================================== rol-filtreli BM25 yedeği
    def role_search(self, content: str, roles: list[str], top_k: int = 4):
        """İçerik sorgusu + rol filtresi + GÜVEN eşiği (kademeli gevşetme):
        T1: rol-filtreli — birim, içerik tokenlerinin ≥%40'ını ve ≥2'sini içermeli
        T2: rol-serbest — aynı güven eşiği (rol sınıflaması kusurlu olabilir:
        'ENDİKASYONLARI' başlık birimleri NOT rolünde durabiliyor)
        T3: kısa sorgu nadir token istisnası (idf yüksek tek token yeterli)."""
        if not content:
            return []
        ctoks = set(tokens(content))
        if not ctoks:
            return []

        def confident(u) -> bool:
            utext = " ".join([u.get("statement") or "", u.get("details") or "",
                              u.get("topic") or "", u.get("subtopic") or ""])
            inter = ctoks & set(tokens(utext))
            # NADİRLİK ŞARTI (her katman): en az bir eşleşen token ayırt edici olmalı
            # (idf≥4) — "iyi+hangi" gibi jenerik çift çakışması kanıt SAYILMAZ
            has_rare = any(self.kb.idf.get(t, 0.0) >= 4.0 for t in inter)
            if len(inter) >= 2 and len(inter) >= 0.4 * len(ctoks) and has_rare:
                if role_free:                       # T2: klinik rol + TÜM eşleşenler nadir
                    return (u.get("role") in CLINICAL_ROLES
                            and all(self.kb.idf.get(t, 0.0) >= 4.0 for t in inter))
                return True
            # TEK kelimelik sorguda NADİR token istisnası (idf≥5.5):
            # çok kelimelik sorguda jenerik tek eşleşme ("sendrom" gibi) YETMEZ
            if len(ctoks) == 1 and len(inter) >= 1:
                return (all(self.kb.idf.get(t, 0.0) >= 5.5 for t in inter)
                        and u.get("role") in CLINICAL_ROLES)
            return False

        out = []
        role_free = False
        for role in roles:                                   # T1 — rol-filtreli
            for u, s in self.kb.search(content, top_k=top_k * 3, role=role):
                if confident(u):
                    out.append((u, s))
                if len(out) >= top_k * len(roles):
                    break
        if not out:                                           # T2 — rol-serbest
            role_free = True
            for u, s in self.kb.search(content, top_k=top_k * 6):
                if confident(u):
                    out.append((u, s))
                if len(out) >= top_k * len(roles):
                    break
        return out

    # ==================================================== şikayet → eylem zinciri
    def complaint_action(self, complaint: str, top_concepts: int = 3, units_per: int = 3):
        """'şikayeti X olan hastaya ne yapılabilir' → BULGU→konsept→TEDAVİ zinciri."""
        hits = self.kb.search(complaint, top_k=30)
        concept_scores: Counter = Counter()
        concept_hits: Counter = Counter()
        for u, score in hits:
            if u["role"] not in ("BULGU", "TEŞHİS", "NOT", "TANIM", "NEDEN",
                                 "KOMPLİKASYON", "SINIFLAMA"):
                continue
            for cid in self.unit_concepts.get(u["uid"], []):
                c = self.concepts.get(cid)
                if not c or cid in self.noisy_cids or c.get("specialty") == "literature":
                    continue   # gürültülü ad / İngilizce yayın kartı şikayet zincirine girmez
                if c["type"] in ("disease", "hastalık"):
                    concept_scores[cid] += score
                    concept_hits[cid] += 1
                elif c["type"] == "konu/işlem" and (c["roles"].get("TEDAVİ") or c["roles"].get("KARAR KURALI")):
                    concept_scores[cid] += score * 0.85
                    concept_hits[cid] += 1
        dental_specs = {"periodontology", "oral_medicine", "endodontics", "oral_surgery",
                        "prosthodontics", "restorative", "pedodontics", "orthodontics",
                        "implantology", "oral_pathology", "dental_anesthesiology",
                        "occlusion", "oral_diagnosis_radiology", "laser_dentistry",
                        "forensic_dentistry", "public_health", "surgical_disease",
                        "dental_materials", "emergency_first_aid"}
        ranked = []
        for cid, sc in concept_scores.items():
            c = self.concepts[cid]
            has_tx = 1.6 if (c["roles"].get("TEDAVİ") or c["roles"].get("KARAR KURALI")) else 1.0
            sc *= has_tx * (1.0 + 0.08 * min(concept_hits[cid], 6))
            if c.get("specialty") in dental_specs:
                sc *= 1.25
            ranked.append((cid, sc))
        ranked.sort(key=lambda x: -x[1])
        result = []
        for cid, _ in ranked[:top_concepts]:
            c = self.concepts[cid]
            tx = []
            for role in ("TEDAVİ", "KARAR KURALI", "ENDİKASYON", "TEKNİK"):
                for uid in (c["roles"].get(role) or [])[:units_per]:
                    if uid in self.units_by_uid:
                        tx.append(self.units_by_uid[uid])
            if tx:
                result.append((c, tx))
        return result

    # ================================================================ varlık
    def _entities_in(self, query: str) -> list[str]:
        q = norm_tr(query)
        names = []
        for d in self.kb.entities["drugs"]:
            if d["name"] and norm_tr(d["name"]) in q:
                names.append(d["name"])
        for d in self.kb.entities["diseases"]:
            if d["name"] and norm_tr(d["name"]) in q:
                names.append(d["name"])
        return names

    # ================================================================ ana giriş
    def answer(self, query: str, top_concepts: int = 2) -> dict:
        """SORU → ÖRGÜLÜ YANIT. Tüm katmanlar burada birleşir (tek motor yolu)."""
        pattern = self.route(query)
        specialties = detect_specialties(query)
        resolved: list[dict] = []
        sections: list[dict] = []
        used_uids: set[str] = set()

        def add_section(role: str, units: list[dict], why: str):
            fresh = [u for u in units if u["uid"] not in used_uids]
            if not fresh:
                return
            for u in fresh:
                used_uids.add(u["uid"])
            # aynı rollü bölüm VARSA UZAT (ikinci bölüm açma — örgü bozulmasın)
            for sec in sections:
                if sec["role"] == role:
                    sec["units"].extend(
                        dict(zip(("statement", "details"), _display(u)),
                             uid=u["uid"], topic=u["topic"], specialty=u["specialty"],
                             source=(u.get("source_file") or "")[:120],
                             page=u.get("source_page"),
                             drug_links=u.get("drug_links", []),
                             disease_links=u.get("disease_links", []),
                             why=why)
                        for u in fresh[:4])
                    return
            sections.append({
                "role": role,
                "title": SECTION_TITLES.get(role, role),
                "units": [
                    dict(zip(("statement", "details"), _display(u)),
                         uid=u["uid"], topic=u["topic"], specialty=u["specialty"],
                         source=(u.get("source_file") or "")[:120],
                         page=u.get("source_page"),
                         drug_links=u.get("drug_links", []),
                         disease_links=u.get("disease_links", []),
                         why=why)
                    for u in fresh
                ],
            })

        # ---- 1) ŞİKAYET ZİNCİRİ -------------------------------------------------
        if pattern == "COMPLAINT":
            complaint = re.sub(r"şikayeti|hastaya ne yapılabilir|hastaya ne yap|"
                               r"ne yapılabilir|ne yapmalıyım|yönetirim|şikayetle başvuran|"
                               r"hastam|diye şikayet ediyor", " ", query).strip()
            chain = self.complaint_action(complaint)
            if chain:
                resolved = [c for c, _ in chain]
                for c, tx in chain[:top_concepts]:
                    add_section("TEDAVİ", tx, f"şikayet-zinciri: {c['name'][:60]}")
            if not sections:
                # şikayetten konsept çözümlenemedi: dürüst boşluk
                return self._empty(query, pattern, specialties, resolved)

        # ---- 2) KONSEPT ÇÖZÜMLEME + ROL-KOVA ÖRGÜSÜ -----------------------------
        if not sections:
            cands = self.resolve_concept(query, top_n=5, pattern=pattern)
            qt = [t for t in tokens(query) if len(t) >= 3 and t not in INTENT_STOP]
            content = " ".join(qt)
            roles = PATTERN_ROLES.get(pattern) or PATTERN_ROLES["EXPLAIN"]
            # DİŞ-İLİNTİLİLİK KAPISI: hiçbir token diş kelime bilimine takılmıyorsa
            # ("Galatasaray kaç şampiyonluk aldı") dürüst boşluk — 76 bin ders
            # birimi içinde her kelime bir yerde geçtiği için BM25 tek başına yetmez
            if not self._dental_relevant(query):
                return self._empty(query, pattern, specialties, [])
            # sorgunun KONSEPT-ADINDA çözümlenebilen tokenleri (niyet/gürültü değil)
            # birincil konsept adının ≥%60'ını bulanık eşleşmeli örtmelidir.
            # "Sertralin güvenli bir işlem mi" → çözümlenebilir token {sertralin}
            # → tek token tam örtüşme → GÜÇLÜ. Yazım hatası da burada tolere edilir.
            qtoks = [t for t in tokens(query) if len(t) >= 3 and t not in INTENT_STOP]
            qall: list[str] = []              # HAM + KÖK (yazım hatası kurtarma)
            for w in raw_tokens(query):
                for t in (w, _stem_pub(w)):
                    if len(t) >= 3 and t not in INTENT_STOP and t not in qall \
                            and t not in _SUFFIX_NOISE:
                        qall.append(t)
            resolvable: list[str] = []       # konsept-adı indeksine takılan tokenler
            seen_hitsets: set[frozenset] = set()
            for t in qall:
                h = self._token_name_hits(t)
                if not h:
                    continue
                # ham+kök ikizleri (diazepam/diazep) TEK sayılır: aynı eşleşme
                # kümesi yalnız bir kez paydaya girer
                key = frozenset(h)
                if key in seen_hitsets:
                    continue
                seen_hitsets.add(key)
                resolvable.append(t)
            # JENERİK tokenler (adları ≥26 konseptte geçen: "hasta", "ile"...)
            # güçlülük paydasına GİRMEZ (skora katkısı sürer)
            denom_tokens = [t for t in resolvable
                             if all(len(self._nti.get(x, ())) <= 25
                                    for x in self._token_name_hits(t))]
            denom = max(len(denom_tokens), 1)
            strong_cands, weak_cands = [], []
            for concept, _sc in cands:
                nset = set(self._name_toks.get(concept["cid"], []))
                fuzzy = set()
                for t in resolvable:
                    fuzzy |= (self._token_name_hits(t) & nset) or set()
                    if t in nset:
                        fuzzy.add(t)
                qcover = len(fuzzy) / denom
                # ad-tarafı örtme: "Medulloblastom hangi hastalarda risklidir"
                # → adın TAMAMI eşleşiyor → GÜÇLÜ (qcover'ı gürültü bozmamalı).
                # Jenerik tek-token eşleşmesi ("hasta"...) güçlü yapamaz.
                ncov = len(fuzzy) / max(len(nset), 1)
                ncov_ok = (ncov >= 0.8 and any(
                    len(self._nti.get(x, ())) <= 25 for x in fuzzy))
                if qcover >= 0.6 or ncov_ok:
                    strong_cands.append(concept)
                else:
                    weak_cands.append(concept)
            resolved.extend(strong_cands[:1] + weak_cands[:2])
            picked_units: list[dict] = []
            if strong_cands:      # yalnız GÜÇLÜ konsept birincil olabilir
                concept = strong_cands[0]
                u_ = self.concept_units(concept, pattern)
                # İKİZ KART BİRLEŞTİRME: aynı konunun yazım/bölüm varyantları
                # ("Periodontal Plak Kontrolü" = "— bölüm 8") tek yanıtta toplanır
                def _norm_name(c):
                    n = re.sub(r"\s*—?\s*bölüm\s*\d+\s*$", "",
                               norm_tr(c["name"]))
                    return fold_diacritics(n)
                pn = _norm_name(concept)
                twins = [c2 for c2 in strong_cands[1:] + weak_cands
                         if _norm_name(c2) == pn]
                # aday listesindeki (top-5) ikizler de birleşir
                twins += [c2 for c2, _s in cands[len(strong_cands):]
                          if _norm_name(c2) == pn
                          and all(c2["cid"] != t["cid"] for t in twins)]
                for c2 in twins:
                    seen = {x["uid"] for x in u_}
                    u_.extend(x for x in self.concept_units(c2, pattern)
                              if x["uid"] not in seen)
                if u_:
                    picked_units.extend(u_)
            if picked_units:
                by_role: dict[str, list[dict]] = defaultdict(list)
                for u in picked_units:
                    by_role[u["role"]].append(u)
                for role in roles:
                    if role in by_role:
                        add_section(role, by_role[role][:4],
                                    f"konsept-örgüsü: {resolved[0]['name'][:60]}")
                # BM25 BİRLEŞTİRME: konsept örgüsü geride bıraktığı gerçek içeriği
                # (ör. konsept katmanında kartı olmayan terimler) güven filtresiyle ekler
                role_units = self.role_search(content, roles[:3], top_k=3)
                if role_units:
                    add_section(roles[0], [u for u, _ in role_units],
                                "rol-filtreli BM25 tamamlayıcı")
            else:
                # yol B: konsept yok / kova boş → rol-filtreli BM25 (güvenli)
                role_units = self.role_search(content, roles[:3], top_k=3)
                if role_units:
                    add_section(roles[0], [u for u, _ in role_units], "rol-filtreli BM25")
                elif strong_cands:
                    # yol C: GÜÇLÜ konseptin desen kovaları boşsa EXPLAIN'e genişlet
                    u_ = self.concept_units(strong_cands[0], "EXPLAIN", max_per_role=4)
                    if len(u_) >= 2:
                        add_section("NOT", u_[:6], "genişletilmiş anlatım")
                elif cands and cands[0][1] >= 2.0:
                    # yol D: ZAYIF ama YÜKSEK SKORLU adayın desen kovaları boşsa
                    # EXPLAIN'e genişlet — "apikal rezeksiyon endikasyonları" gibi
                    # gerçek terimler dürüst boşluk yerine anlatım bulur. Skor eşiği
                    # düşük eşleşmeleri (uydurma dönüşü) dışarıda tutar.
                    u_ = self.concept_units(cands[0][0], "EXPLAIN", max_per_role=4)
                    if len(u_) >= 2:
                        add_section("NOT", u_[:6], "genişletilmiş anlatım (zayıf aday)")

            # ---- hiçbir şey bulunamadıysa: DÜRÜST BOŞLUK ------------------------
            if not sections:
                return self._empty(query, pattern, specialties, resolved)

        # ---- 3) VARLIK KARTLARI -------------------------------------------------
        entity_cards = []
        for name in self._entities_in(query):
            d = self.kb.drug(name)
            if d and not any(c["name"] == d["name"] for c in entity_cards):
                entity_cards.append({"type": "ilaç", **d})
            h = self.kb.disease(name)
            if h and not any(c["name"] == h["name"] for c in entity_cards):
                entity_cards.append({"type": "hastalık", **h})

        return {
            "query": query,
            "pattern": pattern,
            "pattern_label": PATTERN_LABEL.get(pattern, pattern),
            "specialties": specialties,
            "specialties_tr": [SPECIALTY_TR.get(s, s) for s in specialties],
            "resolved_concepts": [
                {"cid": c["cid"], "name": c["name"], "type": c["type"]} for c in resolved],
            "sections": sections,
            "entity_cards": entity_cards[:4],
            "honest_empty": False,
            "n_units": len(used_uids),
        }

    def _empty(self, query, pattern, specialties, resolved) -> dict:
        """DÜRÜST BOŞLUK — kanıt yoksa uydurma yok."""
        return {
            "query": query,
            "pattern": pattern,
            "pattern_label": PATTERN_LABEL.get(pattern, pattern),
            "specialties": specialties,
            "specialties_tr": [SPECIALTY_TR.get(s, s) for s in specialties],
            "resolved_concepts": [
                {"cid": c["cid"], "name": c["name"], "type": c["type"]} for c in resolved],
            "sections": [],
            "entity_cards": [],
            "honest_empty": True,
            "notice": ("Bu konuda depoda güvenilir kanıt bulunamadı. "
                       "Uydurma yapılmaz — lütfen terimi kontrol edin."),
            "n_units": 0,
        }

    # ================================================================ metin
    def render(self, query: str) -> str:
        a = self.answer(query)
        lines = [f"SORU: {a['query']}",
                 f"Desen: {a['pattern_label']} | Uzmanlık: {', '.join(a['specialties_tr'])}"]
        if a["resolved_concepts"]:
            lines.append("Konsept: " + " | ".join(c["name"] for c in a["resolved_concepts"][:3]))
        lines.append("")
        if a["honest_empty"]:
            lines.append("(güvenilir kanıt bulunamadı — uydurma yok)")
        for sec in a["sections"]:
            lines.append(f"▸ {sec['title'].upper()}")
            for u in sec["units"]:
                lines.append(f"  • {u['statement']}")
                if u["details"]:
                    lines.append(f"    {_clip(u['details'], 200)}")
            lines.append("")
        for c in a["entity_cards"]:
            if c["type"] == "ilaç":
                lines.append(f"[İLAÇ] {c['name']} — ATC: {c['atc']}")
            else:
                pm = ", ".join(str(p) for p in c.get("pmids", [])[:3])
                lines.append(f"[HASTALIK] {c['name']} — kanıt: {c['evidence_level']}"
                             + (f" | PMID: {pm}" if pm else ""))
        lines.append(f"[{a['n_units']} birim]")
        return "\n".join(lines)


if __name__ == "__main__":
    import sys
    import time
    t0 = time.time()
    m = GeneralMotor(Path(sys.argv[1]) if len(sys.argv) > 1 else None)
    print("motor %.1f sn'de hazır (%d birim, %d konsept)"
          % (time.time() - t0, len(m.kb.units), len(m.concepts)))
    for q in sys.argv[2:] or [
        "periapikal abse nedir, anlatır mısın",
        "apikal rezeksiyonun endikasyonları nelerdir",
        "apikal rezeksiyon yapıldıktan sonra ne olur",
        "şikayeti dişeti kanaması olan hastaya ne yapılabilir",
    ]:
        print("=" * 78)
        print(m.render(q))
