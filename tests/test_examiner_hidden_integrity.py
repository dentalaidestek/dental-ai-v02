"""Gizli-başlık sınav seti (questions_hidden.jsonl) bütünlük denetimi.

KANITLANANLAR (CI koşullarında, cevap anahtarı repo DIŞINDA olduğundan):
1. Soru satırlarında cevap/anahtar/evidence/birim hash/başlık alanı YOKTUR.
2. Her soru 'heading_hidden' bayrağını taşır (başlık gizleme sözleşmesi).
3. Günlük dil (colloquial) ve yazım hatası (typo) stilleri fiilen mevcuttur.
4. ID'ler H\d{6} biçiminde ve tektir.
5. Sorular gizli-başlık manifestindeki hacimle uyumludur (yapıcı sızıntı
   reddi üreticide çalışır; bağımsız leak denetimi üretim raporunda
   heading_leak_questions=0 olarak kanıtlanır — manifestte saklanır).
"""
import json
import re
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
QUESTIONS = REPO_ROOT / "eval" / "benchmark" / "examiner" / "questions_hidden.jsonl"
MANIFEST = REPO_ROOT / "eval" / "benchmark" / "examiner" / "hidden_bank_manifest.json"

REGEN = ("gizli-başlık soruları repo dışı; üreticiyle yeniden üretün: "
         "python scripts/eval/build_examiner_hidden.py --key-out <dış yol>")

FORBIDDEN_FIELDS = {"expected_verbatim", "final_answer", "retest_answer", "taught_units",
                    "runtime_hit_statements", "evidence_full", "evidence", "source",
                    "unit_hash", "golden_unit", "statement", "details", "answer",
                    "expected", "answer_key", "expected_answer", "golden_answer",
                    "answer_text", "heading", "topic", "subtopic", "core"}
ID_RE = re.compile(r"^H\d{6}$")
STYLES = {"clue", "colloquial", "typo", "verify", "cloze", "detail", "assoc", "source"}


def _rows():
    assert QUESTIONS.is_file(), "gizli-başlık soruları eksik — " + REGEN
    return [json.loads(line) for line in
            QUESTIONS.read_text(encoding="utf-8").splitlines() if line.strip()]


def test_hidden_questions_have_no_answer_leakage():
    if not QUESTIONS.is_file():
        pytest.skip(REGEN)
    for row in _rows():
        bad = FORBIDDEN_FIELDS & set(row.keys())
        assert not bad, f"gizli-başlık soruları sızdırıyor: {bad}"


def test_hidden_questions_carry_heading_hidden_contract():
    if not QUESTIONS.is_file():
        pytest.skip(REGEN)
    rows = _rows()
    assert all(r.get("heading_hidden") is True for r in rows), (
        "heading_hidden sözleşmesi bozuldu")
    assert all(r.get("form") == "hidden" for r in rows), "form=hidden sözleşmesi bozuldu"


def test_hidden_scale_and_uniqueness():
    if not QUESTIONS.is_file():
        pytest.skip(REGEN)
    rows = _rows()
    assert len(rows) >= 70_000, "gizli-başlık seti hedef hacmin altında"
    ids = [r["id"] for r in rows]
    assert len(set(ids)) == len(ids) and all(ID_RE.match(i) for i in ids)
    for row in rows[:2000]:
        assert 0 < len(row["question"]) <= 420
        assert row["specialty"] and row["style"] in STYLES


def test_hidden_daily_language_and_typos_present():
    if not QUESTIONS.is_file():
        pytest.skip(REGEN)
    rows = _rows()
    styles = {}
    for r in rows:
        styles[r["style"]] = styles.get(r["style"], 0) + 1
    assert styles.get("colloquial", 0) >= 10_000, "günlük konuşma dili soruları eksik"
    assert styles.get("typo", 0) >= 10_000, "yazım hatalı sorular eksik"
    assert styles.get("clue", 0) >= 10_000, "ters-tanıma soruları eksik"
    assert styles.get("verify", 0) >= 10_000, "doğrulama soruları eksik"


def test_hidden_manifest_matches_bank_and_zero_leaks():
    if not MANIFEST.is_file():
        pytest.skip("manifest yok — üreticiyi yeniden çalıştırın")
    payload = json.loads(MANIFEST.read_text(encoding="utf-8"))
    # yapıcı sızıntı reddinin bağımsız doğrulaması: 0 OLMALI
    assert payload.get("sizinti") == 0, (
        "başlık sızıntısı tespit edildi — set yeniden üretilmeli")
    if QUESTIONS.is_file():
        assert payload.get("gizli_soru") == len(_rows()), (
            "manifest ile soru hacmi uyumsuz")
    assert payload.get("birlesim") == payload.get("paket_toplam_birim") == 18_834, (
        "birleşim kapsamı tüm bilgi birimlerini kapsamıyor")
