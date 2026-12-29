#!/usr/bin/env python3
"""Sınayıcı seti — ~100.000 soru, 18.7k bilgi biriminin TAMAMI kapsanır.

Kullanıcı kuralı (2026-12-27):
*"yaklaşık 100000 tane soru üret cevaplarını önce sen bil sonra sistemden
geçir bakalım hepsine doğru yanıt geliyor mu günlük yazım hatalari günlük
dil kullanımı da içinde olsun 18 bin bilginin hepsini sınayıcı olsun"*

Üretim ilkesi:
- Her soru TEK bir kaynak birime bağlıdır; cevap anahtarı o birimin KELİMESİ
  KELİMESİNE metnidir (önce BİLİNEN cevap — anahtar kaynak içerikten türetilir,
  sisteme asla verilmez).
- 18.746 birimin HER BİRİ en az 4, çoğu 5-6 soru alır → ~100.000.
- Stiller: düz (form tabanlı), günlük konuşma dili (hasta dili sadeleştirme +
  konuşma zarfları), KLAVYE/YAZIM HATASI (Türkçe karakter kaybı, ünlü düşmesi,
  sohbet kısaltmaları), doğrulama, ayrıntı sorusu, vaka çerçevesi.

Held-out disiplini: questions_100k.jsonl cevap/evidence alanı TAŞIMAZ
(unit_hash dahil — yalnızca anahtarda yaşar); cevap anahtarı yalnızca
--key-out ile belirtilen repo DIŞI yola yazılır
(tests/test_examiner_integrity.py bunu denetler).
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

# Mevcut 1000'lik üreticinin olgunlaşmış yardımcılarını yeniden kullan.
_spec = importlib.util.spec_from_file_location(
    "build_benchmark", os.path.join(HERE, "build_benchmark.py"))
_bb = importlib.util.module_from_spec(_spec)
sys.modules["build_benchmark"] = _bb
_spec.loader.exec_module(_bb)

detect_form = _bb.detect_form
apply_synonyms = _bb.apply_synonyms
clean_heading = _bb.clean_heading
clean_topic = _bb.clean_topic
detect_actor = _bb.detect_actor
tr_lower = _bb.tr_lower
pretty = _bb.pretty
strip_numbering = _bb.strip_numbering
unit_hash = _bb.unit_hash
_FORM_TEMPLATES = _bb._FORM_TEMPLATES
_SEED = 2026

TARGET = 100_000
MAX_QUESTION_CHARS = 400

# --- Günlük konuşma dili zarfları (kullanıcının yazışma üslubundan) -----------
_COLLOQ_WRAPPERS = [
    "Hocam {q}",
    "Abi {q}",
    "Dostum {q} ya",
    "Kral {q}",
    "Bak şimdi {q}",
    "Hocam iyice anlat ya, {q}",
    "Şimdi bi' şey soracam, {q}",
    "Ufak bi' şey kafama takıldı, {q}",
    "{q} anlatabilir misin?",
    "Efenim {q}",
    "Şey bi' de {q}",
    "{q} abi merak ettim",
]

_COLLOQ_TAILS = [" yani", " acilen", " ödev için lazım", " sınavda çıktı", " hasta sordu da",
                 "", "", ""]

# --- Klavye / günlük yazım hatası dönüşümleri ---------------------------------
_TYPO_CHAR = str.maketrans("çğıöşüÇĞİÖŞÜ", "cgiosuCGiOSU")  # Türkçe karakter yazmamak
_CHAT_ABBR = [
    (r"\bdeğil\b", "deil"),
    (r"\bdeğil mi\b", "deilmi"),
    (r"\bhiç\b", "hic"),
    (r"\bşey\b", "sey"),
    (r"\bhangi\b", "hangı"),
    (r"\bnasıl\b", "nsl"),
    (r"\biçin\b", "icin"),
    (r"\bgibi\b", "gib"),
    (r"\bolarak\b", "olarl"),
    (r"\bherhangi\b", "herhangbi"),
    (r"\bbir\b", "bi"),
    (r"\bve\b", "v"),
    (r"\bdaha\b", "daa"),
    (r"\bçok\b", "cok"),
    (r"\bne demek\b", "ne diom"),
    (r"\bnedir\b", "ne"),
    (r"\bneden\b", "nıdn"),
    (r"\btedavi\b", "tedvi"),
    (r"\bdiş\b", "dis"),
    (r"\bağız\b", "agiz"),
]

_TYPO_TAILS = [" acep", " ya", " la", " hocam", ""]


def typo_transform(text: str, rng: random.Random) -> str:
    """Günlük yazım hataları: Türkçe karakter kaybı + sohbet kısaltmaları."""
    out = text.translate(_TYPO_CHAR)
    n_apply = rng.randint(2, 5)
    picks = rng.sample(_CHAT_ABBR, min(n_apply, len(_CHAT_ABBR)))
    for pattern, repl in picks:
        out = re.sub(pattern, repl, out, count=1, flags=re.I)
    return out


def make_core(u: dict) -> str:
    """Birimden soru çekirdeği: subtopic > topic > statement başı."""
    for cand in (u.get("subtopic") or "", u.get("topic") or ""):
        c = clean_heading(cand, 70)
        if c and not c.isdigit():
            return c
    s = strip_numbering(u.get("statement") or "")
    return clean_heading(s, 70)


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


def build_questions(units: list[dict]) -> tuple[list[dict], list[dict]]:
    """Her birim için 4-6 soru; [sorular repo'ya], [anahtar repo dışına]."""
    rng = random.Random(_SEED)
    questions: list[dict] = []
    keys: list[dict] = []
    qid = 0

    for u in units:
        spec_key = u["_specialty"]
        statement = (u.get("statement") or "").strip()
        details = (u.get("details") or "").strip()
        core = make_core(u)
        if not core and statement:
            core = clean_heading(statement, 60)
        if not core:
            continue
        form = detect_form(u)
        actor = detect_actor(details or statement)
        h = unit_hash(u)
        src = {"file": u.get("source_file") or "", "section": u.get("source_section") or "",
               "page": u.get("source_page"), "origin_kind": u["_origin_kind"]}

        base_key = {"specialty": spec_key, "golden_unit": h, "source": src,
                    "expected_verbatim": statement[:1200],
                    "evidence_full": (statement + (" — " + details if details else ""))[:2400]}

        def emit(question: str, style: str, extra: dict | None = None) -> None:
            nonlocal qid
            qid += 1
            q = {"id": f"S{qid:06d}", "specialty": spec_key, "form": form,
                 "style": style}
            if extra:
                q.update(extra)
            q["question"] = question[:MAX_QUESTION_CHARS]
            questions.append(q)
            # unit_hash YALNIZCA anahtarda yaşar (held-out: sorular dosyası
            # cevapa/birime götüren hiçbir alan taşımayabilir)
            k = dict(base_key)
            k["id"] = q["id"]
            k["style"] = style
            k["unit_hash"] = h
            keys.append(k)

        # 1) DÜZ soru — form tabanlı, şablon havuzundan deterministik seçim.
        templates = _FORM_TEMPLATES.get(form) or _FORM_TEMPLATES["explain"]
        emit(templates[qid % len(templates)].format(core=core), "plain")

        # 2) GÜNLÜK KONUŞMA DİLİ — sadeleştirme + konuşma zarfı + kuyruk.
        plain = templates[(qid + 1) % len(templates)].format(core=core)
        colloq, _used = apply_synonyms(plain, spec_key, 0.10)  # %90 sadeleştirilir
        wrapper = _COLLOQ_WRAPPERS[qid % len(_COLLOQ_WRAPPERS)]
        tail = _COLLOQ_TAILS[qid % len(_COLLOQ_TAILS)]
        colloq = wrapper.format(q=colloq.rstrip(" ?.")) + tail
        if colloq.strip():
            emit(colloq, "colloquial", {"colloquial": True})

        # 3) YAZIM HATASI (klavye) — dönüşüm uygulanmış hastane-koridoru sorusu.
        typo_q = typo_transform(plain, rng).rstrip(" ?.")
        typo_q += _TYPO_TAILS[qid % len(_TYPO_TAILS)] + "?"
        emit(typo_q, "typo", {"colloquial": True})

        # 4) DOĞRULAMA — birimin kendi cümlesi sorulur; anahtar aynı birim.
        verify_stmt = clean_heading(statement, 150)
        if len(verify_stmt) >= 25:
            emit(f"Şu bilgi doğru mu, açıklayın: “{verify_stmt}”", "verify")

        # 5) AYRINTI — details katmanı varsa ondan sondaç.
        if details:
            first = strip_numbering(details.splitlines()[0].strip())
            probe = clean_heading(first, 110)
            if len(probe) >= 15:
                tail_forms = [
                    f"{probe} — burada ne kastediliyor?",
                    f"Şu bağlamda ne anlama gelir: {probe}?",
                    f"{probe} ifadesini konu içinde açıklayın.",
                ]
                emit(tail_forms[qid % len(tail_forms)], "detail")
            else:
                emit(_FORM_TEMPLATES["list"][qid % 3].format(core=core), "plain")
        else:
            emit(_FORM_TEMPLATES["explain"][qid % 3].format(core=core), "plain")

        # 6) VAKA — aktör ipucu varsa klinik çerçeve.
        if actor and len(questions) < TARGET:
            case_q = f"Kliniğinizde {actor}. {templates[(qid + 2) % len(templates)].format(core=core)}"
            emit(case_q, "case", {"case": True})

        # 7) TAMAMLAMA — hedefe ulaşana dek dönüşümlü ek şablon (her 2 birimden 1'i).
        if len(questions) < TARGET and qid % 2 == 0:
            extra_templates = _FORM_TEMPLATES.get(form) or _FORM_TEMPLATES["explain"]
            alt = extra_templates[(qid + 2) % len(extra_templates)]
            if alt != templates[qid % len(templates)]:
                emit(alt.format(core=core), "plain")
            else:
                listq = _FORM_TEMPLATES["list"][(qid + 1) % 3].format(core=core)
                emit(listq, "plain")

    # Kapsam kuralı: her birimin soruları korunur — hedefe kesme yapılarak
    # ulaşılmaz (son birimlerin sorusu düşürülemez). "yaklaşık 100000" hedefi
    # üst-tamamlama adımıyla sağlanır; toplam hedefin hafif altında/üstünde kalabilir.
    return questions, keys


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=os.path.join(REPO, "eval", "benchmark", "examiner",
                                                  "questions_100k.jsonl"))
    ap.add_argument("--key-out", required=True,
                    help="Cevap anahtarı için repo DIŞI yol (held-out kuralı)")
    ap.add_argument("--target", type=int, default=TARGET)
    args = ap.parse_args()

    units = load_all_units()
    print(f"birim yüklendi: {len(units)}")
    questions, keys = build_questions(units)

    # kapsam denetimi: her birim en az 1 soru aldı mı? (anahtar üzerinden)
    covered = {k["unit_hash"] for k in keys}
    unit_hashes = {unit_hash(u) for u in units if make_core(u) or (u.get("statement") or "").strip()}
    print(f"kapsanan birim: {len(covered)}/{len(unit_hashes)}")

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
    print("uzmanlık dağılımı (ilk 10):", dict(Counter(spec_c).most_common(10)))
    print(f"yaz: {args.out}")
    print(f"anahtar: {args.key_out} (repo dışı)")


if __name__ == "__main__":
    main()
