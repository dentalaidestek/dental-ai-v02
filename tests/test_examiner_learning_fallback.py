from __future__ import annotations

import json
import os
import tempfile

from sqlmodel import Session, create_engine, select


def _teach_gap_with(monkeypatch, payload: dict):
    import app.specialists.examiner as examiner
    import app.specialists.memory as memory

    monkeypatch.setattr(
        examiner,
        "generate_text",
        lambda *args, **kwargs: (json.dumps(payload, ensure_ascii=False), "test"),
    )

    fd, db_path = tempfile.mkstemp(suffix=".db")
    os.close(fd)
    engine = create_engine(f"sqlite:///{db_path}")
    try:
        for model in (
            memory.SpecialistKnowledgeUnit,
            memory.SpecialistKnowledgeUnitVersion,
            memory.SpecialistTopicRow,
            memory.SpecialistGap,
        ):
            model.__table__.create(engine, checkfirst=True)

        with Session(engine) as session:
            gap = examiner.open_gap(
                session,
                specialty_key="orthodontics",
                topic="test konu",
                subtopic="",
                error_kind="no_answer",
                detail="test eksiği",
                evidence={"question": "synthetic"},
            )
            session.commit()
            examiner.teach_gap(session, gap, examiner.SliceBudget())
            session.commit()
            rows = session.exec(select(memory.SpecialistKnowledgeUnit)).all()
            return [
                {
                    "origin": row.origin,
                    "statement": row.statement,
                    "details": row.details,
                    "source_file": row.source_file,
                }
                for row in rows
            ]
    finally:
        engine.dispose()
        os.unlink(db_path)


def test_teach_gap_persists_statement_units(monkeypatch):
    rows = _teach_gap_with(monkeypatch, {
        "teaching_summary": "özet",
        "units": [{
            "unit_kind": "definition",
            "statement": "Proton pozitif yüklüdür.",
            "details": "Atom çekirdeğindeki parçacık.",
            "source_file": "sentetik kaynak",
            "source_section": "bölüm",
            "source_page": 1,
        }],
    })
    assert len(rows) == 1
    assert rows[0]["origin"] == "runtime"
    assert rows[0]["statement"] == "Proton pozitif yüklüdür."
    # MADDE 3 (2027-01-02): bağlamda bulunmayan sahte kaynak atfı YAŞAMAZ —
    # birim köklenme bulunamazsa kaynaksız + dürüst işaretle kalır.
    assert rows[0]["source_file"] == ""
    assert "kaynak bağı doğrulanamadı" in (rows[0]["details"] or "")


def test_teach_gap_falls_back_when_statement_key_is_missing(monkeypatch):
    rows = _teach_gap_with(monkeypatch, {
        "teaching_summary": "öğretim özeti",
        "units": [{
            "unit_kind": "definition",
            "details": "Atom çekirdeğindeki proton pozitif yüklü parçacıktır.",
            "source_file": "sentetik kaynak",
            "source_section": "bölüm",
            "source_page": 1,
        }],
    })
    assert len(rows) == 1, "statement eksik olsa da öğretim birimi sessizce kaybolmamalı"
    assert rows[0]["origin"] == "runtime"
    assert "proton pozitif yüklü" in rows[0]["statement"].lower()
    # MADDE 3: geri düşen ayrıntı da artık dürüst işaret taşır (kaynaksız).
    assert "öğretim özeti" in (rows[0]["details"] or "")
    assert "kaynak bağı doğrulanamadı" in (rows[0]["details"] or "")
    assert rows[0]["source_file"] == ""
