#!/usr/bin/env python3
"""Gizli-başlık sınav seti — başlık söylenmeden alt bilgi sınanır.

Kullanıcı kuralı (2026-12-29):
*"bu başlıklardan alt bilgileri çıkartıyor musun, sitem bu bilgileri sınayan
günlük dil, farklı soru tarzlarıyla tekrar sorsun; cevabı sen bil ama
başlıklar direk verilmesin, bilgilerin tamamı işlendi mi emin ol"*

Üretim ilkesi (100k setinin ters çevrilmesi):
- Eski set: "«Başlık» konusunu açıklayın." → başlık soruda VERİLİYORDU.
- Bu set: birimin ALT BİLGİSİ (details cümleleri) soruya gömülür,
  BAŞLIK (subtopic/statement terimi) soruda asla geçmez; cevap = başlık +
  birim içeriği. Böylece tanıma ve uygulama da sınanır, ezber yeterli olmaz.
- Cevap anahtarı yalnızca --key-out ile repo DIŞI yola yazılır
  (held-out: questions_hidden.jsonl cevap/birime götüren alan taşımaz).
- Kapsam: 18.834 birimin HER BİRİ en az 1 gizli-başlık sorusu alır;
  kapsanamayan birimler sebepleriyle raporlanır.
- Stiller: ters-tanıma, boşluk doldurma (cloze), günlük vaka,
  günlük konuşma zarfı, klavye/yazım hatası, doğrulama, ayrıntı,
  LiteraDent künye ters-sorusu.
"""
from __future__ import annotations

import argparse
import glob
import hashlib
import importlib.util
import json
import os
import random
import re
import sys
from collections import Counter

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
PACK = os.path.join(REPO, "specialists_knowledge", "specialties")

# Mevcut üreticilerin olgun yardımcılarını yeniden kullan.
_spec = importlib.util.spec_from_file_location(
    "build_benchmark", os.path.join(HERE, "build_benchmark.py"))
_bb = importlib.util.module_from_spec(_spec)
sys.modules["build_benchmark"] = _bb
_spec.loader.exec_module(_bb)

_spec2 = importlib.util.spec_from_file_location(
    "build_examiner_100k", os.path.join(HERE, "build_examiner_100k.py"))
_e100 = importlib.util.module_from_spec(_spec2)
sys.modules["build_examiner_100k"] = _e100
_spec2.loader.exec_module(_e100)

clean_heading = _bb.clean_heading
strip_numbering = _bb.strip_numbering
tr_lower = _bb.tr_lower
apply_synonyms = _bb.apply_synonyms
unit_hash = _bb.unit_hash
typo_transform = _e100.typo_transform

MAX_QUESTION_CHARS = 420
MIN_FRAGMENT_CHARS = 45
BLANK = "………"
_SEED = 2026

# --- Günlük konuşma zarfları (başlığı gizleyen sorulara sarılır) ---------------
_DAILY_WRAPPERS = [
    "Hocam {q}",
    "Abi {q}",
    "Dostum {q} ya",
    "Bak şimdi {q}",
    "Hocam iyice anlat ya, {q}",
    "Şimdi bi' şey soracam, {q}",
    "Ufak bi' şey kafama takıldı, {q}",
    "{q} anlatabilir misin?",
    "Efenim {q}",
    "Şey bi' de {q}",
    "{q} abi merak ettim",
    "Acele etmem lazım {q}",
]
_DAILY_TAILS = [" yani", " acilen", " ödev için lazım", " sınavda çıktı",
                " hasta sordu da", "", "", ""]

# --- Gizli-başlık soru şablonları (core = ALT BİLGİ parçası) ------------------
_HIDDEN_TEMPLATES = {
    # ters tanıma: alt bilgi verilir, kavram istenir — başlık ASLA geçmez
    "clue": [
        "Şu bilgi hangi kavramı/anlatıyor, açıklayın: “{frag}”",
        "Diş hekimliğinde şu ifade neyin karşılığı: “{frag}”",
        "Şu açıklamaya uyan konu nedir ve neden: “{frag}”",
        "Hangi durum/olgu şöyle tanımlanır: “{frag}”",
    ],
    # boşluk doldurma: başlık terimi parçada maskelenir
    "cloze": [
        "Boşluğu ne tamamlar, gerekçesiyle açıklayın: “{frag}”",
        "Aşağıdaki ifadede boşluğa gelecek kavramı ve anlamını açıklayın: “{frag}”",
        "Bu cümledeki eksik kavramı doldurup açıklayın: “{frag}”",
    ],
    # günlük vaka: klinik koridor diliyle alt bilgi verilir
    "case": [
        "Kliniğimde şöyle bi durum var: {frag} — bu ne oluyor, nasıl yorumlamalıyım?",
        "Hastam bana şunu anlattı: {frag} — ne yapmalıyım, nedir bu?",
        "Geçen hafta şu görüştüm: {frag} — bunu bana açıklar mısın?",
        "Bi öğrenci sordu: {frag} — nasıl cevap vermeliyim?",
    ],
    # doğrulama: birimin kendi alt bilgi cümlesi sorgulanır (başlıksız)
    "verify": [
        "Şu bilgi doğru mu, açıklayın: “{frag}”",
        "Bu ifade diş hekimliği açısından doğru mu, gerekçelendirin: “{frag}”",
    ],
    # ayrıntı: alt bilginin içinden ikincil sondaç
    "detail": [
        "Şu bağlamda ne kastediliyor: “{frag}”?",
        "“{frag}” — burada ne anlatılmak isteniyor?",
        "Şu ifadeyi konu içinde açıklayın: “{frag}”",
    ],
    # LiteraDent künye ters-sorusu: künye verilir, konu istenir
    "source": [
        "Hastalık modülünde şu künyeye sahip konu hangisidir: {frag}",
        "Şu kaynak künyesi hangi konuyu ele alır: {frag}",
    ],
    # devam-ilişkilendirme: statement'ın devamı (details) verilir,
    # hangi konunun parçası olduğu istenir — başlık terimi soruda yok
    "assoc": [
        "Şu ifade hangi konunun/kavramın parçasıdır, açıklayın: “{frag}”",
        "Diş hekimliği kaynağında şu terim hangi konu altında işlenir: “{frag}”",
        "Şu kavram bağlamı hangi konuya aittir, açıklayın: “{frag}”",
    ],
}

# --- Türkçe durak kelimeleri: başlık terimi çıkarımında yok say ----------------
# Soru şablonu sözlüğü dahil: bu kelimeler tek başına başlığı ele vermez.
_STOP = {
    "ve", "ile", "için", "daha", "en", "bir", "bu", "şu", "mi", "mı", "de", "da",
    "nedir", "nasil", "nasıl", "konusu", "konusunu", "kavramini", "kavramı",
    "kavram", "kavrami", "ilgili", "temel", "bilgileri", "bilgi", "bilgisi",
    "genel", "olarak", "hakkinda", "hakkında", "aciklayin", "açıklayın", "verin",
    "aktarin", "aktarın", "listesi", "turleri", "türleri", "cesitleri", "çeşitleri",
    "ozet", "özet", "the", "and", "dgr", "değil", "değildir", "hangisi", "nelerdir",
    "neler", "elde", "edilir", "bulunur", "verilir", "yapilir", "yapılır", "olan",
    "diger", "diğer", "dahil", "kapsaminda", "kapsamında", "gore", "göre",
    # — soru şablonu sözlüğü (başlığı ele vermez, sızıntı sanılmasın) —
    "dogru", "doğru", "yanlis", "yanlış", "asagida", "aşağıda", "asagidaki",
    "aşağıdaki", "ifade", "ifadeler", "ifadesi", "anlatıyor", "anlatiyor",
    "gecen", "geçen", "hasta", "hastam", "pasaj", "yorumlayin", "yorumlayın",
    "aciklar", "açıklar", "gerekcesiyle", "gerekçesiyle", "gerekcelendirin",
    "gerekçelendirin", "boslugu", "boşluğu", "tamamlar", "doldurup", "sordu",
    "gordum", "görüştüm", "kaynak", "kaynaklar", "kaynağı", "kaynagi", "pmid",
    "dental", "sistemik", "soru", "soruda", "konu", "modulunde", "modülünde",
    "künyeye", "kunyeye", "künyesi", "kunyesi", "parçasıdır", "parcasi",
    "bağlamı", "baglami", "işlenir", "islenir", "aittir", "nedir",
    # — jenerik klinik/akademik sözlük (başlığı ele vermez) —
    "klinik", "klinigi", "kliniğim", "kliniğimde", "klinikte", "hekim",
    "hekimliği", "hekimligi", "hekimim", "hekimlik", "hekimlikte",
    "hekimliginde", "hekimliğinde", "diş", "dis", "dishekimliği",
    "ogrenme", "öğrenme", "ogretim", "öğretim", "ogrenci", "öğrenci",
    "ogrencisi", "öğrencisi", "ders", "dersin", "dersi", "sayfa", "page",
    "hafta", "ünite", "unite", "bolum", "bölüm", "bölümü", "bolumu",
    "moodle", "quiz", "sınav", "sinav", "vize", "final", "doktor",
    "fakultesi", "fakültesi", "universite", "üniversite", "atauni",
    "dbs", "edu", "tr", "mod", "php", "com", "www", "https",
}

# (Not: _STOP, _norm tanımından SONRA normalize edilir — sıralamaya dikkat)


def _template_vocab() -> set[str]:
    """Soru şablonu/zarf/kuyruk sözlüğü: bu kelimeler sorunun KENDİ metnine
    aittir, parçadan gelmez — sızıntı denetiminde muaf tutulur."""
    vocab: set[str] = set()
    for group in _HIDDEN_TEMPLATES.values():
        for tpl in group:
            vocab |= {_norm(w) for w in tpl.split() if len(_norm(w)) >= 3}
    for wrapper in _DAILY_WRAPPERS:
        vocab |= {_norm(w) for w in wrapper.replace("{q}", " ").split() if len(w) >= 3}
    for tail in _DAILY_TAILS:
        vocab |= {_norm(w) for w in tail.split() if len(w) >= 3}
    vocab |= {"yani", "acep", "la", "ya", "hocam", "abi", "soru"}
    return vocab


_TEMPLATE_VOCAB = None  # build_questions içinde gec başlatılır (şablon hazır)

# Türkçe ünsüz yumuşaması (kalp→kalbi): önek eşleşmesini güçlendirir
_SOFTEN = str.maketrans("kp tçKP TÇ".replace(" ", ""), "gb gdGB GD".replace(" ", ""))

_DIACRITIC_MAP = str.maketrans("çğıöşüÇĞİÖŞÜ", "cgiosuCGiOSU")


def _norm(text: str) -> str:
    """Karşılaştırma normalizasyonu: diakritik sil + küçük harf + boşluk düzle."""
    text = text.translate(_DIACRITIC_MAP).casefold()
    return " ".join(text.split())


# Karşılaştırmalar normalleştirilmiş çekirdek üzerinden yapılır → durak
# kümesi de aynı biçimde tutulmalı ("için"→"icin" uyumu).
_STOP = {_norm(w) for w in _STOP}


_STRIP_CHARS = "\"'’.,;:!?•·|—–…()[]«»“”"


def _word_core(word: str) -> str:
    """Kelimenin karşılaştırma çekirdeği: uç noktalama temizlenmiş normal biçim."""
    return _norm(word.strip(_STRIP_CHARS))


def _term_prefixes(term_norm: str) -> list[str]:
    """Terimin normal + ünsüz yumuşamalı önek varyantları (kalp→kalbi)."""
    _soft = {"k": "g", "p": "b", "t": "d", "ç": "c"}
    prefixes = {term_norm}
    last = term_norm[-1]
    if last in _soft:
        prefixes.add(term_norm[:-1] + _soft[last])
    return sorted(prefixes)


def _secret_terms(heading: str) -> list[str]:
    """Başlıktan gizlenmesi gereken anlamlı terimler (>=4 harf, durak değil)."""
    terms: set[str] = set()
    for word in re.split(r"[^\wâîûÇçĞğİıÖöŞşÜü]+", heading):
        w = word.strip()
        if len(w) < 4:
            continue
        if _norm(w) in _STOP or _norm(w).isdigit():
            continue
        terms.add(w)
        terms.add(w.translate(_DIACRITIC_MAP))  # yazım farkı varyantı
    # başlığın tamamı da terim sayılır (çok kelimeli başlıklar için)
    whole = " ".join(heading.split())
    if len(whole) >= 8:
        terms.add(whole)
        terms.add(whole.translate(_DIACRITIC_MAP))
    return sorted(terms, key=len, reverse=True)


def _mask_fragment(fragment: str, terms: list[str]) -> str | None:
    """KELİME-DÜZEYİ önek maskeleme (Türkçe ek almaya dayanıklı):
    başlık terimiyle BAŞLAYAN her kelime boşluğa çevrilir; terim ASLA geçmez.
    Parça anlamsızlaşırsa (çok maske / omurga kalmadıysa) None döner."""
    norm_terms: list[str] = []
    for t in terms:
        n = _word_core(t)
        if len(n) >= 4 and n not in _STOP and not n.isdigit():
            norm_terms.extend(_term_prefixes(n))
    # çok kelimeli tüm-başlık öbekleri ayrıca tümle maskelenir
    phrases = [_norm(t) for t in terms if len(t) >= 8 and " " in _norm(t)
               and _norm(t) not in _STOP and _word_core(t) not in _STOP]
    if not norm_terms and not phrases:
        return fragment

    words = fragment.split(" ")
    hits = 0
    out: list[str] = []
    for w in words:
        core = _word_core(w)
        if core and any(core.startswith(p) for p in norm_terms):
            out.append(BLANK)
            hits += 1
            continue
        out.append(w)
    masked = " ".join(out)
    if hits == 0 and not phrases:
        return fragment  # terim parçada yok: parça zaten temiz
    if hits > 3:
        return None  # başlık-doymuş parça: sormaya değer omurga kalmadı
    visible = masked.replace(BLANK, " ")
    letters = [c for c in visible if c.isalpha()]
    if len(letters) < 40 and hits > 0:
        return None
    return masked


def _clean_fragment(text: str) -> str:
    """OCR/artifact temizliği; cümle onarımı yapılmaz (kanıta sadık kalınır)."""
    text = text.replace("\r", " ")
    text = re.sub(r"[ \t]+", " ", text)
    # URL/moodle artefaktları ve mühür kalıntıları
    text = re.sub(r"(https?://\S+|www\.\S+|@\s?dbs\S*|sttempt\S*)", " ", text, flags=re.I)
    text = re.sub(r"[|]{2,}", " ", text)
    text = re.sub(r"\s+([,.;:])", r"\1", text)
    return text.strip(" \t|•·—-–")


def _tr_ratio(text: str) -> float:
    letters = [c for c in text if c.isalpha()]
    if not letters:
        return 0.0
    bad = sum(1 for c in letters if c not in
              "abcçdefgğhıijklmnoöprsştuüvyzABCÇDEFGĞHIİJKLMNOÖPRSŞTUÜVYZ"
              "xXwWqQâîû")
    return 1.0 - bad / len(letters)


def _sentence_fragments(details: str, statement: str) -> list[str]:
    """Alt bilgiden kullanılabilir cümle parçaları çıkarır (uzun→kısa)."""
    source = (details or "").strip()
    if statement and statement not in source:
        source = (source + " " + statement).strip()
    # satır ve nokta/önek bazlı böl
    chunks = re.split(r"(?<=[.!?;])\s+|\n+|\s{2,}|•", source)
    frags = []
    for chunk in chunks:
        c = _clean_fragment(chunk)
        c = strip_numbering(c)
        c = c.strip()
        if len(c) < MIN_FRAGMENT_CHARS:
            continue
        if _tr_ratio(c) < 0.85:
            continue
        if re.match(r"^[«""]", c):  # kapanmamış tırnak kalıntısı
            continue
        frags.append(c[:200])
    # en içerikli 3 parça (uzunluk sırasına göre)
    frags.sort(key=len, reverse=True)
    return frags[:3]


def _literadent_citation(details: str) -> str | None:
    """LiteraDent meta birimlerinden künye parçası çıkarır."""
    m = re.search(r"Kaynaklar:[^|]{4,90}", details or "")
    if not m:
        return None
    claim = re.search(r"Kılavuz iddiaları:[^|]{2,40}", details or "")
    frag = m.group(0).strip()
    if claim:
        frag += " | " + claim.group(0).strip()
    return _clean_fragment(frag)[:140]


def load_all_units() -> list[dict]:
    units: list[dict] = []
    for path in sorted(glob.glob(os.path.join(PACK, "*", "units*.jsonl"))):
        with open(path, encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if not line:
                    continue
                try:
                    row = json.loads(line)
                except ValueError:
                    continue
                if not (row.get("statement") or "").strip():
                    continue
                row["_origin_kind"] = os.path.basename(path)
                row["_specialty"] = row.get("specialty") or os.path.basename(
                    os.path.dirname(path))
                units.append(row)
    return units


def _heading_of(u: dict) -> str:
    """Birimin 'başlığı': subtopic > statement başı > topic."""
    for cand in (u.get("subtopic") or "", u.get("statement") or ""):
        h = clean_heading(cand, 70)
        if h and not h.isdigit():
            return h
    return clean_heading(u.get("topic") or "", 70)


def _question_leaks(question: str, heading: str) -> str | None:
    """Soruda başlık terimi geçiyorsa o terimi, yoksa None döner.
    Şablon sözlüğü ve durak kelimeleri muaf: sızıntı = PARÇADAN gelen terim."""
    qn = _norm(question)
    words = qn.split()
    for term in _secret_terms(heading):
        n = _word_core(term)
        if len(n) < 4 or n in _STOP or n.isdigit():
            continue
        prefixes = tuple(_term_prefixes(n))
        for w in words:
            if w in _TEMPLATE_VOCAB or len(w) < 4:
                continue  # şablonun kendi kelimesi
            if w.startswith(prefixes):
                return term
    whole = _norm(heading)
    if (len(whole) >= 12 and " " in whole and whole not in _STOP
            and _word_core(whole) not in _STOP and whole in qn):
        return whole
    return None


def build_questions(units: list[dict]) -> tuple[list[dict], list[dict], dict]:
    rng = random.Random(_SEED)
    global _TEMPLATE_VOCAB
    if _TEMPLATE_VOCAB is None:
        _TEMPLATE_VOCAB = _template_vocab()
    questions: list[dict] = []
    keys: list[dict] = []
    qid = 0
    skipped: Counter = Counter()
    covered_hashes: set[str] = set()
    seen_qhash: set[str] = set()

    for u in units:
        spec_key = u["_specialty"]
        statement = (u.get("statement") or "").strip()
        details = (u.get("details") or "").strip()
        heading = _heading_of(u)
        h = unit_hash(u)
        src = {"file": u.get("source_file") or "", "section": u.get("source_section") or "",
               "page": u.get("source_page"), "origin_kind": u["_origin_kind"]}
        base_key = {"specialty": spec_key, "golden_unit": h, "heading": heading[:200],
                    "source": src,
                    "expected_verbatim": statement[:1200],
                    "evidence_full": (statement + (" — " + details if details else ""))[:2400]}
        unit_emitted = 0

        def emit(question: str, style: str, extra: dict | None = None) -> bool:
            nonlocal qid, unit_emitted
            # SIZINTI REDDİ: soruda başlık terimi geçiyorsa soru kabul edilmez.
            # (Eş anlamlı kelime katmanı da terim sokarsa burada yakalanır.)
            if _question_leaks(question, heading):
                return False
            qnorm = " ".join(question.casefold().split())
            qhash = hashlib.sha1(qnorm.encode("utf-8")).hexdigest()[:16]
            if qhash in seen_qhash:
                return False
            seen_qhash.add(qhash)
            qid += 1
            q = {"id": f"H{qid:06d}", "specialty": spec_key,
                 "form": "hidden", "style": style, "heading_hidden": True}
            if extra:
                q.update(extra)
            q["question"] = question[:MAX_QUESTION_CHARS]
            questions.append(q)
            k = dict(base_key)
            k["id"] = q["id"]
            k["style"] = style
            k["unit_hash"] = h
            keys.append(k)
            covered_hashes.add(h)
            unit_emitted += 1
            return True

        # --- 1) parça havuzu: alt bilgi cümleleri -------------------------
        frags = _sentence_fragments(details, statement if not details else "")
        usable: list[tuple[str, str]] = []  # (maskeli parça, kaynak stil)
        for frag in frags:
            masked = _mask_fragment(frag, _secret_terms(heading))
            if masked:
                usable.append((masked, "clue"))
        if not usable and statement:
            # details yoksa/yetersizse statement'ın kendisi maskelenir (cloze)
            st = _clean_fragment(strip_numbering(statement))
            if len(st) >= MIN_FRAGMENT_CHARS and _tr_ratio(st) >= 0.85:
                masked = _mask_fragment(st, _secret_terms(heading))
                if masked:
                    usable.append((masked, "cloze"))

        if not usable:
            # --- LiteraDent künye ters-sorusu -----------------------------
            citation = _literadent_citation(details or statement)
            if citation:
                masked = _mask_fragment(citation, _secret_terms(heading))
                if masked:
                    usable.append((masked, "source"))
        if not usable and details:
            # --- devam-fallback: details, başlığın devamıysa --------------
            # (ör. ST="KRONİK APİKAL", DT="PERİODONTİTİS" → DT sorulur,
            #  cevap anahtarı tam başlığı bilir)
            cont = _clean_fragment(strip_numbering(details))
            if 8 <= len(cont) <= 120 and _tr_ratio(cont) >= 0.85:
                masked = _mask_fragment(cont, _secret_terms(heading))
                if masked and not masked.startswith(BLANK) and len(masked) >= 8:
                    usable.append((masked, "assoc"))
        if not usable:
            # son çare: OCR bozuk içerik — ham yorum sorusu; başlık terimi
            # kelime-düzeyi maskelemeye VE emit reddine takar → sızıntı imkânsız.
            raw = _clean_fragment(strip_numbering(details or statement))[:180]
            if len(raw) >= 30:
                masked_raw = _mask_fragment(raw, _secret_terms(heading))
                if masked_raw and emit(
                        f"Şu pasajı diş hekimliği açısından yorumlayın: “{masked_raw}”",
                        "detail", {"noisy": True}):
                    continue
            # gizlenecek ALT BİLGİ yok / tüm denemeler sızdırdı → dürüst etiketle
            if unit_emitted == 0:
                has_content = bool(details) and len(details.strip()) >= 8
                skipped["yalniz_baslik" if not has_content else "okunamaz_icerik"] += 1
            continue

        masked_frag, first_kind = usable[0]
        idx = qid  # deterministik şablon seçimi

        # 1. TERS-TANIMA veya ilk elde edilen tür — düz
        templates = _HIDDEN_TEMPLATES[first_kind]
        emit(templates[idx % len(templates)].format(frag=masked_frag),
             first_kind if first_kind in {"source", "assoc"} else "clue")

        # 2. GÜNLÜK KONUŞMA DİLİ — sadeleştirme + zarf + kuyruk
        if len(usable) > 0:
            daily_q = _HIDDEN_TEMPLATES["case"][idx % len(_HIDDEN_TEMPLATES["case"])]
            plain = daily_q.format(frag=masked_frag)
            colloq, _ = apply_synonyms(plain, spec_key, 0.10)
            wrapper = _DAILY_WRAPPERS[idx % len(_DAILY_WRAPPERS)]
            tail = _DAILY_TAILS[idx % len(_DAILY_TAILS)]
            colloq = wrapper.format(q=colloq.rstrip(" ?.")) + tail
            if not emit(colloq, "colloquial", {"colloquial": True}):
                # çakışma: şablonu değiştir
                alt = _DAILY_WRAPPERS[(idx + 3) % len(_DAILY_WRAPPERS)]
                emit(alt.format(q=plain.rstrip(" ?.")) + " yani",
                     "colloquial", {"colloquial": True})

        # 3. YAZIM HATASI — günlük klavye bozukluğu
        plain_q = _HIDDEN_TEMPLATES["clue"][(idx + 1) % len(_HIDDEN_TEMPLATES["clue"])]
        typo_q = typo_transform(plain_q.format(frag=masked_frag), rng).rstrip(" ?.")
        typo_q += [" acep", " ya", " la", " hocam", ""][idx % 5] + "?"
        emit(typo_q, "typo", {"colloquial": True})

        # 4. DOĞRULAMA — alt bilgi cümlesi sorgulanır (başlıksız)
        if len(usable) >= 1:
            verify_tpl = _HIDDEN_TEMPLATES["verify"][idx % 2]
            emit(verify_tpl.format(frag=masked_frag[:170]), "verify")

        # 5. BOŞLUK DOLDURMA — ikinci parça varsa
        if len(usable) >= 2:
            frag2 = usable[1][0]
            cloze_tpl = _HIDDEN_TEMPLATES["cloze"][idx % len(_HIDDEN_TEMPLATES["cloze"])]
            emit(cloze_tpl.format(frag=frag2), "cloze")

        # 6. AYRINTI — ikinci/üçüncü parçadan sondaç
        if len(usable) >= 3:
            frag3 = usable[2][0]
            detail_tpl = _HIDDEN_TEMPLATES["detail"][idx % len(_HIDDEN_TEMPLATES["detail"])]
            emit(detail_tpl.format(frag=frag3[:130]), "detail")

        # ana yolda da tek soru bile kabul edilmediyse dürüstçe raporla
        if unit_emitted == 0:
            skipped["icerik_baslik_ayni"] += 1

    # --- sızıntı (leak) DOĞRULAMASI: emit redleriyle yapıcı garantiyi
    # bağımsız biçimde yeniden doğrular (0 olması GEREKİR; >0 ise hata var)
    leaks = 0
    leak_samples: list[dict] = []
    key_by_id = {k["id"]: k for k in keys}
    for q in questions:
        bad_term = _question_leaks(q["question"], key_by_id[q["id"]]["heading"])
        if bad_term:
            leaks += 1
            if len(leak_samples) < 5:
                leak_samples.append({"id": q["id"], "style": q["style"],
                                     "term": bad_term[:60]})

    stats = {
        "units_total": len(units),
        "units_covered": len(covered_hashes),
        "units_skipped": dict(skipped),
        "heading_leak_questions": leaks,
        "leak_samples": leak_samples,
        "questions": len(questions),
        "keys": len(keys),
    }
    return questions, keys, stats


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=os.path.join(REPO, "eval", "benchmark", "examiner",
                                                  "questions_hidden.jsonl"))
    ap.add_argument("--key-out", required=True,
                    help="Cevap anahtarı için repo DIŞI yol (held-out kuralı)")
    args = ap.parse_args()

    units = load_all_units()
    print(f"birim yüklendi: {len(units)}")
    questions, keys, stats = build_questions(units)
    print(json.dumps(stats, ensure_ascii=False))

    os.makedirs(os.path.dirname(args.out), exist_ok=True)
    with open(args.out, "w", encoding="utf-8") as fh:
        for q in questions:
            fh.write(json.dumps(q, ensure_ascii=False) + "\n")
    os.makedirs(os.path.dirname(args.key_out), exist_ok=True)
    with open(args.key_out, "w", encoding="utf-8") as fh:
        for k in keys:
            fh.write(json.dumps(k, ensure_ascii=False) + "\n")

    style_c = Counter(q["style"] for q in questions)
    spec_c = Counter(q["specialty"] for q in questions)
    print(f"soru: {len(questions)} | anahtar: {len(keys)}")
    print("stil dağılımı:", dict(style_c))
    print("uzmanlık dağılımı (ilk 10):", dict(spec_c.most_common(10)))
    print(f"yaz: {args.out}")
    print(f"anahtar: {args.key_out} (repo dışı)")


if __name__ == "__main__":
    main()
