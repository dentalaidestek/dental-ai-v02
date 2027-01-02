#!/usr/bin/env python3
"""Kapalı sınav seti (held-out benchmark) üretici — 1000 soru.

Sorular, Yandex Disk ders notlarından üretilmiş 9.646 birimlik
specialists_knowledge/specialties/*/units_full.jsonl verbatim katmanından
DETERMİNİSTİK türetilir (seed=2026). Her soru tek bir kaynak birime bağlıdır;
cevap anahtarı o birimin KELİMESİ KELİMESİNE metnidir — cevap uydurulmaz,
kaynak (dosya/bölüm/sayfa) her anahtar satırında saklanır.

HELD-OUT DISİPLİNİ (kullanıcı kuralı): cevap anahtarı sisteme VE repoya
VERİLMEZ. Sorular dosyası (questions.jsonl) cevap/evidence alanı taşımaz;
bütünlük testi (tests/test_benchmark_integrity.py) bunu kanıtlar. Anahtar
yalnızca --key-out ile belirtilen repo-dışı yola yazılır.

Soru çeşitliliği:
- 17 uzmanlık (paket içinde birim olanlar) — her birinden en az 30 soru.
- İçerik tipine göre 12 soru formu (tanım/sınıflama/endikasyon/kontrendikasyon/
  komplikasyon/tedavi/teşhis/neden/belirti/doz/liste/açıklama) + vaka çerçevesi.
- Hasta dili sadeleştirmesi: teknik terim içeren sorularda bilinen güvenli
  eş anlamlılar ("radyografi"→"röntgen", "molar"→"azı dişi", "karies"→"çürük"
  vb.) uygulanır → sistemin kelime bazlı katmanının gerçek dünya diline
  dayanıklılığı ölçülür (kullanıcının "soru anlama yetersiz" tespiti).
"""
from __future__ import annotations

import argparse
import glob
import hashlib
import json
import os
import random
import re
import sys
from collections import Counter

SEED = 2026
TOTAL_QUESTIONS = 1000
MIN_PER_SPECIALTY = 30
MAX_QUESTION_CHARS = 400
COLLOQUIAL_ROLL = 0.40

_TR_LOWER = str.maketrans("ABCÇDEFGĞHIİJKLMNOÖPRSŞTUÜVYZ", "abcçdefgğhıijklmnoöprsştuüvyz")
_TR_UPPER = str.maketrans("abcçdefgğhıijklmnoöprsştuüvyz", "ABCÇDEFGĞHIİJKLMNOÖPRSŞTUÜVYZ")
_WORD_RE = re.compile(r"[a-zçğıöşü0-9]+")


def tr_lower(text: str) -> str:
    return (text or "").translate(_TR_LOWER)


def pretty(text: str) -> str:
    s = " ".join(tr_lower(text).split())
    if not s:
        return ""
    return s[0].translate(_TR_UPPER) + s[1:]


def strip_numbering(text: str) -> str:
    return re.sub(r"^\s*\d+[a-z]?\s*[-.)]?\s*", "", text).strip()


def clean_heading(text: str, limit: int = 70) -> str:
    """Başlığı soru çekirdeği olarak kullanılabilir hale getirir:
    madde işaretlerini atar, kelime sınırında kırpar, sarkık bağlaçları temizler.
    """
    s = " ".join((text or "").split())
    s = re.sub(r"^[\s\u2022\u00b7\u25aa\u25cf\u25a0\u2023\-\u2013\u2014*.\)0-9\u2043\u00ad]+", "", s)
    s = s.strip(" \t.:;-–—")
    if len(s) > limit:
        cut = s[:limit]
        idx = cut.rfind(" ")
        s = (cut[:idx] if idx > 20 else cut).strip()
    if s.count("(") > s.count(")") and s.rfind("(") > 0:
        s = s[:s.rfind("(")].strip(" \t,:;-–—")  # sarkan parantezi at
    lowered = s.lower()
    for tail in (" ve", " ile", " bu", " gibi", " ancak", " fakat",
                 " veya", " için", " olarak", " sonrası", " Whereas"):
        if lowered.endswith(tail):
            s = s[:-len(tail)].strip()
            lowered = s.lower()
    return s.strip(" \t,:;-–—")


def unit_hash(u: dict) -> str:
    raw = "|".join([u.get("source_file") or "", u.get("source_section") or "",
                    str(u.get("source_page")), u.get("statement") or "",
                    u.get("details") or ""])
    return hashlib.sha1(raw.encode("utf-8")).hexdigest()[:16]


# PDF bölümlendiricinin cümle ortasından kopardığı başlık parçalarını tanır.
_FRAG_STARTERS = {"bunlardan", "bunlar", "buna", "bunlara", "bu", "şu", "o",
                 "daha", "en", "ancak", "fakat", "ayrıca", "böylece", "burada",
                 "yukarıda", "aşağıda", "yukarıdaki", "aşağıdaki", "şekil", "tablo",
                 "grafik", "sol", "sağ", "hangisi", "hangileri", "çeşitli", "bazı",
                 "tüm", "bütün", "erden", "başlıklar", "başlık", "buradan", "şunlar",
                 "soru", "şayet", "eğer", "oysa", "zira", "çünkü", "madem",
                 "halbuki", "hem", "ya", "yani", "dolayısıyla", "sonuçta"}
_FRAG_TAILS = {"bir", "daha", "tepe", "kadar", "göre", "kıyasla", "olarak", "gibi",
               "ve", "ile", "için", "sonra", "önce", "arasında", "bakan", "olan",
               "olanlar", "olduğu", "olanı", "edilen", "yapılan", "kullanılan",
               "etkilenmesini", "hangisi", "hangileri", "bunlar", "ayrıca", "fakat",
               "ancak", "çok", "az", "diğer", "bunun", "bununla", "onun", "erden",
               "en", "ilk", "son"}


# --- Soru formları ------------------------------------------------------------

_FORM_TEMPLATES = {
    "definition": ["{core} nedir?", "{core} kavramını tanımlayın.",
                   "{core} nasıl tanımlanır?"],
    "classification": ["{core} nasıl sınıflandırılır?", "{core} tipleri nelerdir?",
                       "{core} sınıflamasını sıralayın."],
    "contraindication": ["{core} hangi durumlarda kontrendikedir?",
                         "{core} ne zaman uygulanmamalıdır?",
                         "{core} kontrendikasyonları nelerdir?"],
    "indication": ["{core} hangi durumlarda endikedir?", "{core} endikasyonları nelerdir?",
                   "{core} ne zaman uygulanmalıdır?"],
    "complication": ["{core} sonrası hangi komplikasyonlar görülebilir?",
                     "{core} olası komplikasyonları nelerdir?"],
    "treatment": ["{core} nasıl tedavi edilir?", "{core} tedavi basamakları nelerdir?",
                  "{core} tedavisinde hangi yaklaşım izlenir?"],
    "diagnosis": ["{core} nasıl teşhis edilir?", "{core} tanısı nasıl konur?"],
    "etiology": ["{core} neden olur?", "{core} oluşum nedenleri nelerdir?",
                 "{core} etyolojisi nedir?"],
    "symptoms": ["{core} belirtileri nelerdir?", "{core} klinik bulguları nelerdir?"],
    "dosage": ["{core} dozu nasıl olmalıdır?", "{core} kullanım dozu nedir?"],
    "list": ["{core} kapsamında neler yer alır?", "{core} ile ilgili maddeleri sıralayın.",
             "{core} başlığı altındaki maddeleri listeleyin."],
    "explain": ["{core} konusunu açıklayın.", "{core} ile ilgili temel bilgileri aktarın.",
                "{core} hakkında bilgi verin."],
}
_CASE_FORMS_STRONG = {"contraindication", "indication", "complication", "treatment",
                      "diagnosis", "dosage", "symptoms", "etiology"}
_CASE_FORMS_WEAK = {"definition", "explain", "classification", "list"}


def detect_form(u: dict) -> str:
    details = (u.get("details") or "")
    hay = tr_lower(" ".join([u.get("subtopic") or "", u.get("statement") or "", details]))
    cues = [
        ("contraindication", r"kontrendik"),
        ("indication", r"endikas"),
        ("complication", r"komplikasyon"),
        ("classification", r"sınıflama|sınıflandır|tipleri|türleri|çeşitleri"),
        ("treatment", r"\btedavi"),
        ("diagnosis", r"\btanı\b|\bteşhis"),
        ("etiology", r"\bneden\b|etyoloji|etiyo|patogenez"),
        ("symptoms", r"belirti|bulgu|semptom"),
        ("dosage", r"\bdoz\b|dozaj"),
    ]
    for form, pattern in cues:
        if re.search(pattern, hay):
            return form
    # Madde işaretli/numaralı listeler ayrı form: "sıralayın" sorusu.
    lines = [ln for ln in details.splitlines() if ln.strip()]
    if len(lines) >= 3 and sum(1 for ln in lines
                              if re.match(r"\s*[•\-\d]", ln)) >= 3:
        return "list"
    return "definition" if (u.get("statement") or "").strip() == (u.get("subtopic") or "").strip() \
        else "explain"


def clean_topic(text: str) -> str:
    """Dosya adı kalıntılarını temizler ('Ders- ...', 'Final2023', '2 vize ...')."""
    t = clean_heading(text, 60)
    t = re.sub(r"^ders\s*[-\u2013]?\s*", "", t, flags=re.I)
    if re.search(r"final|vize|çıkmi|çıkm|cikmis|toplu|güncel|online|kaos|grup", t.lower()):
        return ""
    t = re.sub(r"\b(19|20)\d{2}\b", "", t).strip(" -\u2013\u2014,")
    return t


def detect_actor(details: str) -> str:
    hay = tr_lower(details or "")
    if "çocuk" in hay or "süt dişi" in hay or "süt diş" in hay:
        return "çocuk bir hasta izliyorsunuz"
    if "gebe" in hay:
        return "gebe bir hasta izliyorsunuz"
    if "yaşlı" in hay or "geriatrik" in hay:
        return "yaşlı bir hasta izliyorsunuz"
    if "erişkin" in hay:
        return "erişkin bir hasta izliyorsunuz"
    return ""


# --- Güvenli eş anlamlı sadeleştirme (hasta dili) ------------------------------

_SYNONYMS_GLOBAL = [
    ("radyografi", "röntgen"),
    ("radyogram", "röntgen"),
    ("radyoloji", "röntgen"),
    ("karies", "çürük"),
    ("ekstraksiyon", "diş çekimi"),
    ("maksilla", "üst çene"),
    ("mandibula", "alt çene"),
    ("apeks", "kök ucu"),
    ("endodontik tedavi", "kanal tedavisi"),
    ("endodonti", "kanal tedavisi"),
    ("dişeti", "diş eti"),
    ("gingival", "diş eti"),
    ("3. molar", "20 yaş dişi"),
    ("üçüncü molar", "20 yaş dişi"),
    ("molar", "azı dişi"),
    ("premolar", "küçük azı dişi"),
    ("rezorpsiyon", "erime"),
    ("kalsifikasyon", "kireçlenme"),
    ("mobilizasyon", "sallanma"),
    ("travma", "darbe"),
    ("amalgam", "gümüş dolgu"),
    ("kompozit", "beyaz dolgu"),
    ("vitalite testi", "canlılık testi"),
    ("periodontoloji", "diş eti hastalıkları"),
    ("skaling", "diş taşı temizliği"),
    ("scaling", "diş taşı temizliği"),
    ("adezyon", "yapışma"),
    ("polimerizasyon", "sertleşme"),
    ("oklüzal", "çiğneme yüzü"),
    ("oklüzyon", "kapanış"),
    ("hijyen", "temizlik"),
    ("anestezi", "uyuşturma"),
    ("protez", "takma diş"),
    ("kron", "kaplama"),
    ("kuron", "kaplama"),
    ("oral", "ağız"),
    ("çekim", "diş çekimi"),
]
_SYNONYMS_ORTHO = [
    ("ortodontik aparey", "diş teli"),
    ("ortodontik tedavi", "diş teli tedavisi"),
    ("retansiyon", "pekiştirme"),
]


def apply_synonyms(question: str, specialty: str, roll: float) -> tuple[str, bool]:
    """roll < COLLOQUIAL_ROLL iken en fazla 2 güvenli sadeleştirme uygular.

    Eşleşme kelime sınırıyla yapılır ("kron" → "kronik"in içini bozmasın).
    """
    if roll >= COLLOQUIAL_ROLL:
        return question, False
    table = list(_SYNONYMS_GLOBAL)
    if specialty == "orthodontics":
        table += _SYNONYMS_ORTHO
    shuffled = table[:]
    random.Random(int(roll * 1e6)).shuffle(shuffled)
    applied = 0
    low = tr_lower(question)
    for src, dst in shuffled:
        match = re.search(rf"\b{re.escape(src)}\b", low)
        if match:
            start, end = match.span()
            question = question[:start] + dst + question[end:]
            low = tr_lower(question)
            applied += 1
            if applied >= 2:
                break
    return question, applied > 0


# --- Anahtar üretimi ------------------------------------------------------------

def verbatim_expected(details: str, limit: int = 550) -> str:
    """Kaynak metnin cümle sınırında kesilmiş verbatim dilimi; uydurma yok."""
    text = " ".join((details or "").split())
    if len(text) <= limit:
        return text
    cut = text[:limit]
    for sep in (". ", "; ", ", ", " • "):
        idx = cut.rfind(sep)
        if idx >= 80:
            return cut[:idx].rstrip(".,; ") + "."
    return cut


def substantive(u: dict) -> bool:
    details = (u.get("details") or "").strip()
    statement = (u.get("statement") or "").strip()
    if len(details) < 60 or len(details) <= len(statement) * 1.5:
        return False
    return len(set(_WORD_RE.findall(tr_lower(details)))) >= 5


def load_units(pack_root: str) -> dict[str, list[dict]]:
    by_specialty: dict[str, list[dict]] = {}
    for path in sorted(glob.glob(os.path.join(pack_root, "specialties", "*", "units_full.jsonl"))):
        key = os.path.basename(os.path.dirname(path))
        units = []
        with open(path, encoding="utf-8") as handle:
            for line in handle:
                line = line.strip()
                if not line:
                    continue
                try:
                    row = json.loads(line)
                except ValueError:
                    continue
                if row.get("specialty") != key or not substantive(row):
                    continue
                units.append(row)
        seen_content: set[str] = set()
        deduped = []
        for u in sorted(units, key=lambda x: (x["source_file"], x.get("source_page") or 0,
                                               x.get("subtopic") or "")):
            sig = tr_lower((u.get("details") or ""))[:160]
            if sig in seen_content:
                continue
            seen_content.add(sig)
            deduped.append(u)
        by_specialty[key] = deduped
    return by_specialty


def allocate(counts: dict[str, int], total: int) -> dict[str, int]:
    floors = {k: min(MIN_PER_SPECIALTY, n) for k, n in counts.items()}
    remaining = total - sum(floors.values())
    weights = {k: counts[k] - floors[k] for k in counts if counts[k] > floors[k]}
    wsum = sum(weights.values()) or 1
    exact = {k: remaining * w / wsum for k, w in weights.items()}
    shares = {k: int(exact[k]) for k in weights}
    leftover = remaining - sum(shares.values())
    order = sorted(weights, key=lambda k: exact[k] - int(exact[k]), reverse=True)
    for i in range(leftover):
        if order:
            shares[order[i % len(order)]] += 1
    alloc = floors.copy()
    for k, v in shares.items():
        alloc[k] += v
    return alloc


def build_question(u: dict, index: int) -> dict | None:
    """Kalite kapılarından geçemeyen birim None döner (soru üretilmez)."""
    rng = random.Random(f"{SEED}:{unit_hash(u)}:{index}")
    topic = pretty(clean_topic(u.get("topic") or ""))
    subtopic = u.get("subtopic") or u.get("statement") or ""
    core = pretty(clean_heading(strip_numbering(subtopic)))
    words = core.lower().replace(",", "").replace(".", "").split()
    if words and words[0] in _FRAG_STARTERS:
        return None  # cümle ortası parça başlık
    if words and words[-1].strip(".,;:") in _FRAG_TAILS:
        return None  # askıda bağlaçla biten parça
    if ". " in core or "?" in core:
        return None  # başlık değil tam cümle
    # Kendi kendini cevaplayan başlık (tanım cümlesi) soruyu cevabı ele verir → atla.
    if len(core) >= 25 and re.search(r"(dir|dır|tir|tır|dır)\.?$", core.lower()):
        return None
    # İçinde cevap gibi duran tam cümle → atla.
    if " nedir" in core.lower() or " tanımı" in core.lower():
        return None
    if not core or len(core) < 4 or len(set(core.split())) < 2:
        if not topic:
            return None
        core = topic
    if len(core) < 20 and topic and topic.casefold() not in core.casefold():
        core = f"{topic} — {core}"
    form = detect_form(u)
    # Yıl içeren tarih/bilgi başlıklarına klinik form yakıştırmayla "açıkla"ya düş.
    if re.search(r"\d{4}", core):
        form = "explain"
    templates = _FORM_TEMPLATES[form]
    question = templates[rng.randrange(len(templates))].format(core=core)
    # Vaka çerçevesi: oyurgatıcıdır, cevabı değiştirmez; aktör notun kendi
    # metninden saptanır (çocuk/gebe/yaşlı/erişkin) — hasta uydurulmaz.
    actor = detect_actor(u.get("details") or "")
    is_case = False
    case_prob = 0.5 if form in _CASE_FORMS_STRONG else 0.25
    if form in _CASE_FORMS_STRONG and not actor:
        actor = "bir hasta izliyorsunuz"  # nötr çerçeve (klinik formlarda güvenli)
    if actor and form in (_CASE_FORMS_STRONG | _CASE_FORMS_WEAK) and rng.random() < case_prob:
        question = f"Kliniğinizde {actor}. {question}"
        is_case = True
    question, is_colloquial = apply_synonyms(question, u["specialty"], rng.random())
    question = " ".join(question.split())[:MAX_QUESTION_CHARS]
    return {"form": form, "case": is_case, "colloquial": is_colloquial,
            "question": question}


def main() -> int:
    repo_root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    parser = argparse.ArgumentParser(description="1000 soruluk kapalı sınav seti üretici")
    parser.add_argument("--pack-root", default=os.path.join(repo_root, "specialists_knowledge"))
    parser.add_argument("--out-questions",
                        default=os.path.join(repo_root, "eval", "benchmark", "questions.jsonl"))
    parser.add_argument("--key-out", required=True,
                        help="Cevap anahtarı JSONL yolu (repo DIŞINA yazılır)")
    args = parser.parse_args()

    pack_root = os.path.abspath(args.pack_root)
    units = load_units(pack_root)
    if not units:
        print("PAKET BULUNAMADI:", pack_root)
        return 1
    counts = {k: len(v) for k, v in units.items()}
    alloc = allocate(counts, TOTAL_QUESTIONS)
    if sum(alloc.values()) != TOTAL_QUESTIONS or any(alloc[k] > counts[k] for k in alloc):
        print("HATA: dağıtım toplamı/aşımı", sum(alloc.values()))
        return 1

    questions: list[dict] = []
    key: list[dict] = []
    seen_q: set[str] = set()
    used_units: set[str] = set()
    produced: dict[str, int] = {}

    def accept(u: dict) -> bool:
        """Birimden soru üret; kalite kapısı/özdeş soru/tekrar birim reddedilir."""
        if unit_hash(u) in used_units:
            return False
        built = build_question(u, len(questions))
        if built is None:
            used_units.add(unit_hash(u))  # kalitesiz başlık: bir daha deneme
            return False
        sig = tr_lower(built["question"])
        if sig in seen_q:
            return False
        seen_q.add(sig)
        used_units.add(unit_hash(u))
        qid = f"B{len(questions) + 1:04d}"
        questions.append({"id": qid, "specialty": u["specialty"],
                          "form": built["form"], "case": built["case"],
                          "colloquial": built["colloquial"], "question": built["question"]})
        key.append({"id": qid, "specialty": u["specialty"], "form": built["form"],
                    "case": built["case"], "colloquial": built["colloquial"],
                    "question": built["question"],
                    "expected_verbatim": verbatim_expected(u.get("details") or ""),
                    "evidence_full": (u.get("details") or "")[:2000],
                    "source": {"file": u.get("source_file"),
                               "section": u.get("source_section"),
                               "page": u.get("source_page")},
                    "topic": u.get("topic"), "subtopic": u.get("subtopic"),
                    "statement": u.get("statement"),
                    "unit_hash": unit_hash(u)})
        produced[u["specialty"]] = produced.get(u["specialty"], 0) + 1
        return True

    shuffled_pools: dict[str, list[dict]] = {}
    for specialty in sorted(alloc):
        pool = units[specialty][:]
        random.Random(f"{SEED}:{specialty}").shuffle(pool)
        shuffled_pools[specialty] = pool
        taken = 0
        for u in pool:
            if taken >= alloc[specialty]:
                break
            if accept(u):
                taken += 1

    # Tam 1000'e tamamlama: kalan havuzdan eksikleri doldur (uzmanlık dengesi korunur).
    if len(questions) < TOTAL_QUESTIONS:
        cursor = {k: alloc.get(k, 0) for k in shuffled_pools}
        while len(questions) < TOTAL_QUESTIONS:
            progressed = False
            for specialty, pool in sorted(shuffled_pools.items(),
                                          key=lambda kv: produced.get(kv[0], 0)):
                while cursor[specialty] < len(pool) and len(questions) < TOTAL_QUESTIONS:
                    u = pool[cursor[specialty]]
                    cursor[specialty] += 1
                    if accept(u):
                        progressed = True
                        break  # kabul edildi: sıradaki uzmanlığa geç
                if len(questions) >= TOTAL_QUESTIONS:
                    break
            if not progressed:
                break  # tüm havuzlar tükendi

    os.makedirs(os.path.dirname(os.path.abspath(args.out_questions)), exist_ok=True)
    os.makedirs(os.path.dirname(os.path.abspath(args.key_out)), exist_ok=True)
    with open(args.out_questions, "w", encoding="utf-8") as handle:
        for row in questions:
            handle.write(json.dumps(row, ensure_ascii=False) + "\n")
    with open(args.key_out, "w", encoding="utf-8") as handle:
        for row in key:
            handle.write(json.dumps(row, ensure_ascii=False) + "\n")

    print(f"Soru sayısı: {len(questions)} (hedef {TOTAL_QUESTIONS})")
    per_spec = Counter(q["specialty"] for q in questions)
    print("Uzmanlık dağılımı:")
    for k in sorted(per_spec):
        print(f"  {k}: {per_spec[k]} (havuz {counts[k]})")
    print("Form dağılımı:", dict(Counter(q["form"] for q in questions)))
    print(f"Vaka çerçeveli: {sum(q['case'] for q in questions)}"
          f" | Hasta dili: {sum(q['colloquial'] for q in questions)}")
    print("Sorular :", os.path.abspath(args.out_questions))
    print("Anahtar :", os.path.abspath(args.key_out), "(repo dışı — sisteme verilmez)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
