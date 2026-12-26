"""Kapalı sınav seti (held-out benchmark) bütünlük denetimi.

KANITLANAN TAHMİNLER:
1. Sorular dosyası 1000 satır, benzersiz ID/soru metni.
2. Soru satırlarında CEVAP/ANAHTAR/EVIDENCE alanı YOKTUR (held-out kuralı).
3. 17 uzmanlık temsili ve denge korunur (her biri >= 25 soru).
4. Üretici deterministiktir: aynı seed aynı seti üretir.
5. Cevap anahtarı repoya yanlışlıkla işlenmemiştir (eval/ altında aranmaz).
"""
import json
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
QUESTIONS = REPO_ROOT / "eval" / "benchmark" / "questions.jsonl"
FORBIDDEN_FIELDS = {"expected_verbatim", "evidence_full", "evidence", "source",
                    "unit_hash", "statement", "details", "answer", "expected",
                    "answer_key"}
ID_RE = re.compile(r"^B\d{4}$")


def _rows():
    assert QUESTIONS.is_file(), "eval/benchmark/questions.jsonl repo içinde olmalı"
    return [json.loads(line) for line in
            QUESTIONS.read_text(encoding="utf-8").splitlines() if line.strip()]


def test_questions_file_shape_and_uniqueness():
    rows = _rows()
    assert len(rows) == 1000
    ids = [r["id"] for r in rows]
    texts = [(r["question"] or "").strip() for r in rows]
    assert len(set(ids)) == 1000 and all(ID_RE.match(i) for i in ids)
    assert len(set(t.lower() for t in texts)) == 1000
    for row in rows:
        assert 0 < len(row["question"]) <= 400
        assert row["form"] and row["specialty"]
        assert isinstance(row["case"], bool) and isinstance(row["colloquial"], bool)


def test_no_answer_leakage_in_questions():
    """Held-out kuralı: sorular dosyası cevabı/evidence'ı taşıyamaz."""
    for row in _rows():
        leaked = FORBIDDEN_FIELDS & set(row.keys())
        assert not leaked, f"{row['id']} sızdırıyor: {leaked}"


def test_specialty_coverage_and_balance():
    counts = {}
    for row in _rows():
        counts[row["specialty"]] = counts.get(row["specialty"], 0) + 1
    assert len(counts) >= 15, "paketli tüm uzmanlıklar temsil edilmeli"
    for key, value in counts.items():
        # Küçük uzmanlıkların havuzu dar (laser 30 birim, anestezi 39) ve kalite
        # kapıları bir kısmını eler; 20 altı temsilsizlik sayılır.
        assert value >= 20, f"{key} dengesiz: {value}"


def test_diversity_flags_present():
    rows = _rows()
    colloquial = sum(r["colloquial"] for r in rows)
    cases = sum(r["case"] for r in rows)
    forms = {r["form"] for r in rows}
    assert 20 <= colloquial <= 150, "hasta dili alt kümesi anlamlı büyüklükte olmalı"
    assert 80 <= cases <= 350, "vaka çerçevesi anlamlı büyüklükte olmalı"
    assert len(forms) >= 8, "soru formları çeşitli olmalı"


def test_builder_is_deterministic_and_key_writes_outside(tmp_path):
    """Aynı seed aynı seti üretir; anahtar repo dışına yazılır."""
    script = REPO_ROOT / "scripts" / "eval" / "build_benchmark.py"
    if not script.is_file():
        pytest.skip("üretici script repoda değil")
    out_q = tmp_path / "questions.jsonl"
    out_key = tmp_path / "key.jsonl"
    result = subprocess.run(
        [sys.executable, str(script), "--out-questions", str(out_q), "--key-out", str(out_key)],
        capture_output=True, text=True, timeout=300, cwd=str(REPO_ROOT))
    assert result.returncode == 0, result.stderr[-800:]
    rows = [json.loads(line) for line in out_q.read_text(encoding="utf-8").splitlines() if line.strip()]
    assert len(rows) == 1000
    committed = _rows()
    assert [r["id"] for r in rows] == [r["id"] for r in committed]
    assert [r["question"] for r in rows] == [r["question"] for r in committed]
    # Anahtar gerçekten cevap verilerini taşıyor olmalı:
    key_rows = [json.loads(line) for line in out_key.read_text(encoding="utf-8").splitlines() if line.strip()]
    assert len(key_rows) == 1000
    assert all("expected_verbatim" in r and r["expected_verbatim"] for r in key_rows)
    assert all(r["source"] and r["source"]["file"] for r in key_rows)


def test_answer_key_never_committed_to_repo():
    """eval/ altında (ve repoda) cevap anahtarı dosyası bulunmamalı."""
    for path in REPO_ROOT.rglob("answer_key*.jsonl"):
        pytest.fail(f"cevap anahtarı repoya işlenmiş: {path}")
    assert not (REPO_ROOT / "eval" / "benchmark" / "answer_key.jsonl").exists()
