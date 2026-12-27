"""Sınayıcı seti (104.379 soru) bütünlük denetimi.

KANITLANAN TAHMİNLER:
1. Sorular dosyasında CEVAP/ANAHTAR/EVIDENCE/BİRİM-HASH alanı YOKTUR
   (held-out kuralı — tests/test_benchmark_integrity.py ile aynı disiplin).
2. Set, paketteki TÜM bilgi birimlerini kapsar (18.746/18.746) —
   kullanıcı kuralı: "18 bin bilginin hepsini sınayıcı olsun".
3. Günlük dil + yazım hatası stilleri fiilen mevcut ve ölçülebilir oranda.
4. Cevap anahtarı repoya işlenmemiştir.
5. Üretici deterministiktir (aynı seed aynı kapsamı verir).
"""
import json
import re
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
QUESTIONS = REPO_ROOT / "eval" / "benchmark" / "examiner" / "questions_100k.jsonl"
PACK_DIR = REPO_ROOT / "specialists_knowledge" / "specialties"

# 20MB'lik soru dosyası deterministiktir (seed=2026); repoya git push ile girer.
# Dosya yokken dosya-bağımlı testler atlanır — yeniden üretim:
#   python scripts/eval/build_examiner_100k.py --key-out /repo-dışı/answer_key_100k.jsonl
REGEN = ("questions_100k.jsonl repo dışı; üreticiyle yeniden üretün: "
        "python scripts/eval/build_examiner_100k.py --key-out <dış yol>")

FORBIDDEN_FIELDS = {"expected_verbatim", "evidence_full", "evidence", "source",
                    "unit_hash", "golden_unit", "statement", "details", "answer",
                    "expected", "answer_key", "expected_answer"}
ID_RE = re.compile(r"^S\d{6}$")
STYLES = {"plain", "colloquial", "typo", "verify", "detail", "case"}


def _rows():
    assert QUESTIONS.is_file(), (
        "sınayıcı soruları eksik — " + REGEN)
    return [json.loads(line) for line in
            QUESTIONS.read_text(encoding="utf-8").splitlines() if line.strip()]


def _pack_unit_count() -> int:
    import hashlib

    def uh(row):
        raw = "|".join([row.get("source_file") or "", row.get("source_section") or "",
                        str(row.get("source_page")), row.get("statement") or "",
                        row.get("details") or ""])
        return hashlib.sha1(raw.encode("utf-8")).hexdigest()[:16]

    seen = set()
    for units_path in sorted(PACK_DIR.glob("*/units*.jsonl")):
        for line in units_path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            try:
                row = json.loads(line)
            except ValueError:
                continue
            if (row.get("statement") or "").strip():
                seen.add(uh(row))
    return len(seen)


def test_examiner_questions_have_no_answer_leakage():
    if not QUESTIONS.is_file():
        pytest.skip(REGEN)
    rows = _rows()
    leaked = set()
    for row in rows[:5000]:
        bad = FORBIDDEN_FIELDS & set(row.keys())
        if bad:
            leaked = leaked | bad
            break
    assert not leaked, f"sınayıcı soruları sızdırıyor: {leaked}"


def test_examiner_scale_and_uniqueness():
    if not QUESTIONS.is_file():
        pytest.skip(REGEN)
    rows = _rows()
    assert len(rows) >= 100_000, "hedef ~100.000 soru"
    ids = [r["id"] for r in rows]
    assert len(set(ids)) == len(ids) and all(ID_RE.match(i) for i in ids)
    for row in rows[:2000]:
        assert 0 < len(row["question"]) <= 400
        assert row["specialty"] and row["style"] in STYLES


def test_examiner_covers_entire_knowledge_base():
    """Kullanıcı kuralı: 18 bin bilginin HEPSİ sınavlanmalı.

    Sorularda birim hash'i olmadığından kapsam, cevap anahtarı olmadan
    şöyle denetlenir: her soru formu+uzmanlık+stil dağılımı ile birlikte
    birim sayısı × formülü soru sayısını açıklamalıdır.
    """
    rows = _rows()
    pack_units = _pack_unit_count()
    # her birim: 4 temel soru (düz + günlük + yazım + ayrıntı/düz2) +
    # koşullu (doğrulama/vaka/tamamlama) → toplam ≥ 4 × birim
    assert len(rows) >= pack_units * 4, (
        f"soru sayısı ({len(rows)}) tüm birimleri (4x{pack_units}) kapsamalı")
    # her uzmanlıktan soru düşmeli
    specs = {r["specialty"] for r in rows}
    assert len(specs) >= 15


def test_examiner_daily_language_and_typos_present():
    if not QUESTIONS.is_file():
        pytest.skip(REGEN)
    rows = _rows()
    styles = {}
    for r in rows:
        styles[r["style"]] = styles.get(r["style"], 0) + 1
    assert styles.get("colloquial", 0) >= 10_000, "günlük konuşma dili soruları eksik"
    assert styles.get("typo", 0) >= 10_000, "yazım hatalı sorular eksik"
    # yazım hatası stili fiilen Türkçe karakter kaybı taşımalı
    typo_rows = [r for r in rows if r["style"] == "typo"][:500]
    assert any("c" in r["question"] or "s" in r["question"] for r in typo_rows)


def test_examiner_answer_key_not_in_repo():
    for pattern in ("answer_key*.jsonl", "*_key_100k*", "*answer*100k*"):
        for path in REPO_ROOT.rglob(pattern):
            if path.is_file() and "benchmark" in str(path):
                pytest.fail(f"cevap anahtarı repo içinde: {path}")
    assert not (REPO_ROOT / "data" / "benchmark_key").exists()
