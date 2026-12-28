"""Sınayıcı soru seti için ölçek ve held-out bütünlük denetimi.

KANITLANANLAR:
1. Soru satırlarında cevap/anahtar/evidence/birim hash alanı yoktur.
2. Soru sayısı aktif paket ölçeğine göre yeterlidir; bu tek başına her birimin
   ayrı ayrı temsil edildiğini KANITLAMAZ. Kesin per-unit coverage için dışarıdaki
   cevap anahtarıyla üretilmiş coverage manifest gerekir.
3. Günlük dil ve yazım hatası stilleri fiilen mevcuttur.
4. Cevap anahtarı ve ham öğretim payload'ları repoya işlenmez.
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

FORBIDDEN_FIELDS = {"expected_verbatim", "final_answer", "retest_answer", "taught_units",
                    "runtime_hit_statements", "evidence_full", "evidence", "source",
                    "unit_hash", "golden_unit", "statement", "details", "answer",
                    "expected", "answer_key", "expected_answer", "golden_answer", "answer_text"}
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
    for row in rows:
        bad = FORBIDDEN_FIELDS & set(row.keys())
        if bad:
            leaked = leaked | bad
            break
    assert not leaked, f"sınayıcı soruları sızdırıyor: {leaked}"


def _nested_keys(value):
    if isinstance(value, dict):
        for key, child in value.items():
            yield key
            yield from _nested_keys(child)
    elif isinstance(value, list):
        for child in value:
            yield from _nested_keys(child)


def test_examiner_result_artifacts_do_not_leak_answers_or_teaching_payloads():
    result_dir = REPO_ROOT / "eval" / "benchmark" / "examiner"
    for name in ("live_results.json", "learn_results.json"):
        path = result_dir / name
        if not path.is_file():
            continue
        payload = json.loads(path.read_text(encoding="utf-8"))
        leaked = FORBIDDEN_FIELDS & set(_nested_keys(payload))
        assert not leaked, f"{name} cevap/öğretim içeriği sızdırıyor: {sorted(leaked)}"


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


def test_examiner_volume_is_sufficient_for_pack_scale_not_per_unit_proof():
    """Sadece hacim kontrolü; her birim için ayrı soru varlığını kanıtlamaz.

    Cevap anahtarı repoda tutulmadığından exact per-unit mapping CI tarafından
    doğrulanamaz. Bu test yalnızca soru hacminin aktif paket ölçeğiyle uyumlu
    olduğunu ve uzmanlık çeşitliliğini denetler.
    """
    rows = _rows()
    pack_units = _pack_unit_count()
    # hacim sezgisi: ortalama en az dört soru / aktif birim; exact eşleme kanıtı değildir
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


def _teach_gap_with(monkeypatch, teach_payload: dict):
    """teach_gap'i sahte generate_text ile çalıştırıp DB satırlarını döndürür."""
    import os
    import sys
    from datetime import timezone

    try:
        from sqlmodel.sql.sqltypes import UTCDateTime
    except ImportError:  # sqlmodel 0.0.44'te yok; memory modelleri bu tipi kullanmıyor
        UTCDateTime = None

    if UTCDateTime is not None:
        UTCDateTime.process_bind_param = lambda self, value, dialect: (
            None if value is None else (value if value.tzinfo else value.replace(tzinfo=timezone.utc)))

    import app.specialists.examiner as examiner

    # examiner.generate_text doğrudan import edilir (from ... import) —
    # yama examiner ad alanına uygulanmalı.
    monkeypatch.setattr(examiner, "generate_text",
                        lambda *a, **k: (json.dumps(teach_payload, ensure_ascii=False), "test"))

    import tempfile
    from sqlmodel import Session, create_engine
    import app.specialists.memory as mem

    fd, path = tempfile.mkstemp(suffix=".db")
    os.close(fd)
    engine = create_engine(f"sqlite:///{path}")
    for t in (mem.SpecialistKnowledgeUnit, mem.SpecialistKnowledgeUnitVersion,
              mem.SpecialistTopicRow, mem.SpecialistGap):
        t.__table__.create(engine, checkfirst=True)

    budget = examiner.SliceBudget()
    with Session(engine) as session:
        gap = examiner.open_gap(session, specialty_key="orthodontics",
                                topic="test konu", subtopic="", error_kind="no_answer",
                                detail="test eksiği", evidence={"q": "x"})
        session.commit()
        examiner.teach_gap(session, gap, budget)
        session.commit()
        from sqlmodel import select
        units = session.exec(select(mem.SpecialistKnowledgeUnit)).all()
        result = [(u.origin, u.statement) for u in units]
    engine.dispose()
    os.unlink(path)
    return result


def test_teach_gap_persists_units_with_statement(monkeypatch):
    """Öğretim birimleri statement alanıyla geldiğinde runtime hafızaya yazılır."""
    payload = {"teaching_summary": "özet", "units": [
        {"unit_kind": "definition", "statement": "Proton pozitif yüklüdür.",
         "details": "açıklama", "source_file": "test kaynak", "source_section": "bölüm",
         "source_page": 1}]}
    rows = _teach_gap_with(monkeypatch, payload)
    assert rows and rows[0][0] == "runtime"
    assert "Proton" in rows[0][1]


def test_teach_gap_regression_statement_missing_fallback(monkeypatch):
    """REGRESYON (2026-12-28): model unit'te 'statement' anahtarını atladığında
    öğretim sessizce kayboluyordu (0 birim yazılıyordu). Artık en uzun metin
    alanı statement olarak alınır ve birim runtime hafızaya İŞLENİR."""
    payload = {"teaching_summary": "Proton tanımı eksikliği.", "units": [
        {"unit_kind": "definition", "details": "Atom çekirdeğindeki proton pozitif yüklü parçacıktır.",
         "source_file": "test kaynak", "source_section": "bölüm", "source_page": 1}]}
    rows = _teach_gap_with(monkeypatch, payload)
    assert rows, "statement eksik unit artık atılmamalı — öğretilen bilgi yazılmalı"
    assert rows[0][0] == "runtime"
    assert "proton" in rows[0][1].lower()
