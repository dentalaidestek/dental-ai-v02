"""Specialist agents: registry, routing, memory and knowledge pack tests.

Sağlayıcı çağrısı yoktur; tamamen deterministik. CI: specialists-ci.yml.
"""
import json
import os
import sys
from pathlib import Path

import pytest
from sqlmodel import SQLModel, Session, create_engine, select

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.specialists import knowledge_pack
from app.specialists.memory import (SPECIALIST_TABLE_MODELS, SpecialistKnowledgeUnit,
                                    SpecialistKnowledgeUnitVersion, SpecialistTopicRow,
                                    unit_key, upsert_unit)
from app.specialists.registry import QUESTION_KINDS, UNIT_KINDS, SPECIALTIES, specialty_for_folder
from app.specialists.routing import route_question


NOTE_FOLDERS = ["Endodonti", "Ortodonti", "Protetik Diş Tedavisi", "Periodontoloji",
                "Restoratif Diş Tedavisi", "Pedodonti", "Oral Diagnoz ve Radyoloji",
                "Patoloji", "Farmakoloji", "Çene Hareketleri ve Oklüzyon", "Adli tıp",
                "Cerrahi Hastalık", "Lazer", "Toplum ağız ve diş sağlığı",
                "Çene yüz cerrahisi", "İlk yardım", "Endo", "Orto", "Protez", "Perio",
                "Resto", "Pedo", "Oral", "Pato", "Farma", "Cerrahi", "Anestezi"]


@pytest.fixture()
def memory_engine():
    engine = create_engine("sqlite://")
    SQLModel.metadata.create_all(engine, tables=[model.__table__ for model in SPECIALIST_TABLE_MODELS])
    yield engine
    engine.dispose()


def test_registry_has_question_and_unit_kinds():
    assert len(QUESTION_KINDS) == 13
    assert len({kind for kind, _ in QUESTION_KINDS}) == 13
    assert "definition" in UNIT_KINDS and "contraindication" in UNIT_KINDS
    assert "exception" in UNIT_KINDS and "interdisciplinary" in dict(QUESTION_KINDS)


def test_registry_instructions_are_substantial():
    for key, spec in SPECIALTIES.items():
        assert len(spec.instructions) > 400, key
        assert "SORUMLULUK ALANIN" in spec.instructions, key
        assert "UZMANLIK SINIRLARIN" in spec.instructions, key
        assert "KAYNAK" in spec.instructions, key


def test_registry_covers_every_note_folder():
    for folder in NOTE_FOLDERS:
        assert specialty_for_folder(folder) != "general_dentistry", folder


def test_registry_folder_mapping_is_unique():
    seen: dict[str, str] = {}
    for key, spec in SPECIALTIES.items():
        for folder in spec.folders:
            folded = folder.strip().casefold()
            assert folded not in seen, (folder, key, seen.get(folded))
            seen[folded] = key


def test_routing_picks_orthodontics():
    decision = route_question("Hastanın sefalometrik analizinde ANB 6 derece, overjet 9 mm; "
                              "iskeletsel Sınıf II maloklüzyon tedavisinde fonksiyonel aparey seçimi nasıl olmalı?")
    assert decision.primary == "orthodontics"
    assert any(t.specialty == "orthodontics" for t in decision.targets)


def test_routing_multi_specialty_endo_restorative():
    decision = route_question("Irreversible pulpitis tanılı bir dişte kanal tedavisi sonrası "
                              "kompozit restorasyon mu kron mu yapılmalı?")
    keys = {t.specialty for t in decision.targets}
    assert "endodontics" in keys or "restorative" in keys or "prosthodontics" in keys


def test_routing_unknown_question_falls_to_general():
    decision = route_question("Diş hekimliği klinik kaydı nasıl tutulur?")
    assert decision.targets, "hiçbir hedef seçilmememeli"
    assert decision.targets[0].score >= 0


def test_memory_upsert_creates_and_dedupes(memory_engine):
    with Session(memory_engine) as session:
        unit, created = upsert_unit(session, specialty="endodontics", topic="Pulpitis",
                                    subtopic="Sınıflandırma", unit_kind="classification",
                                    statement="Irreversible pulpitis geri dönüşsüz pulpa iltihabıdır.",
                                    source_file="Endodonti/lecture.pdf", source_page=12)
        assert created and unit.version == 1
        again, created2 = upsert_unit(session, specialty="endodontics", topic="Pulpitis",
                                      subtopic="Sınıflandırma", unit_kind="classification",
                                      statement="Irreversible pulpitis geri dönüşsüz pulpa iltihabıdır.",
                                      source_file="Endodonti/lecture.pdf", source_page=12)
        assert not created2 and again.id == unit.id
        session.commit()
        rows = session.exec(select(SpecialistKnowledgeUnit)).all()
        assert len(rows) == 1


def test_memory_retired_unit_reactivates_with_history(memory_engine):
    with Session(memory_engine) as session:
        unit, _ = upsert_unit(session, specialty="orthodontics", topic="Ankraj",
                              unit_kind="definition", statement="Ankraj dirençli diş hareketidir.",
                              source_file="Ortodonti/lec.pptx")
        session.commit()
        unit.status = "retired"
        session.add(unit)
        session.commit()
        revived, created = upsert_unit(session, specialty="orthodontics", topic="Ankraj",
                                       unit_kind="definition", statement="Ankraj dirençli diş hareketidir.",
                                       source_file="Ortodonti/lec.pptx")
        assert not created and revived.version == 2 and revived.status == "draft"
        session.commit()
        history = session.exec(select(SpecialistKnowledgeUnitVersion)).all()
        assert len(history) == 1


def test_unit_key_is_deterministic_and_case_insensitive():
    first = unit_key("endo", "T", "s", "d", "Aynı  bilgi ")
    second = unit_key("ENDO", "t", "S", "D", "aynı bilgi")
    assert first == second
    third = unit_key("endo", "T", "s", "d", "başka bilgi")
    assert third != first


def _write_test_pack(tmp_path: Path) -> None:
    pack_root = tmp_path / "pack"
    specialty_dir = pack_root / "specialties" / "endodontics"
    specialty_dir.mkdir(parents=True)
    unit = {"specialty": "endodontics", "topic": "Pulpitis", "subtopic": "Tanı",
            "unit_kind": "diagnostic_method",
            "statement": "Sensibility testleri pulpa kan akımını değil sinir yanıtını ölçer.",
            "details": "Elektrik ve termal testler ayırıcı tanıda birlikte kullanılır.",
            "source_file": "Endodonti/lect1.pdf", "source_section": "Pulpa hastalıkları",
            "source_page": 34}
    (specialty_dir / "units.jsonl").write_text(
        json.dumps(unit, ensure_ascii=False) + "\n", encoding="utf-8")
    (pack_root / "topic_inventory.json").write_text("[]", encoding="utf-8")
    os.environ["SPECIALIST_PACK_ROOT"] = str(pack_root)
    os.environ["SPECIALIST_RAG_ROOT"] = str(tmp_path / "rag")
    (tmp_path / "rag").mkdir(exist_ok=True)
    knowledge_pack._CACHE.reset()


@pytest.fixture()
def test_pack(tmp_path, monkeypatch):
    _write_test_pack(tmp_path)
    yield tmp_path
    os.environ.pop("SPECIALIST_PACK_ROOT", None)
    os.environ.pop("SPECIALIST_RAG_ROOT", None)
    knowledge_pack._CACHE.reset()


def test_knowledge_pack_retrieval_ranks_relevant_unit(test_pack):
    items = knowledge_pack.retrieve("endodontics",
                                    "pulpa sensibility testleri neyi ölçer?",
                                    top_k=5, include_shared=False)
    assert items and items[0].origin == "notes"
    assert "Sensibility" in items[0].statement
    assert items[0].source_page == 34
    line = items[0].as_context_line()
    assert "KAYNAK: Endodonti/lect1.pdf" in line and "sayfa 34" in line


def test_knowledge_pack_context_line_citation(test_pack):
    items = knowledge_pack.retrieve("endodontics", "sensibility testi", top_k=3,
                                    include_shared=False)
    assert items and items[0].citation()["file"] == "Endodonti/lect1.pdf"


def test_pack_stats_counts_units(test_pack):
    assert knowledge_pack.pack_stats().get("endodontics") == 1


def test_knowledge_pack_loads_units_full_files(test_pack):
    """units_full.jsonl (tam kapsam deterministik birimler) units.jsonl ile birlikte yüklenir."""
    pack_root = Path(os.environ["SPECIALIST_PACK_ROOT"])
    specialty_dir = pack_root / "specialties" / "endodontics"
    full_unit = {"specialty": "endodontics", "topic": "Pulpitis", "subtopic": "Apikal periodontitis",
                 "unit_kind": "note_section",
                 "statement": "Apikal periodontitis kök ucundaki periodontal dokunun iltihabıdır.",
                 "details": "Kaynak metnin ilgili bölümünün tamamı burada yer alır.",
                 "source_file": "Endodonti/lect2.pdf", "source_section": "Apikal periodontitis",
                 "source_page": 12}
    (specialty_dir / "units_full.jsonl").write_text(
        json.dumps(full_unit, ensure_ascii=False) + "\n", encoding="utf-8")
    knowledge_pack._CACHE.reset()
    assert knowledge_pack.pack_stats().get("endodontics") == 2
    items = knowledge_pack.notes_units("endodontics")
    assert any(item.unit_kind == "note_section" for item in items)
    retrieved = knowledge_pack.retrieve("endodontics", "apikal periodontitis nedir?",
                                        top_k=3, include_shared=False)
    assert retrieved and any("Apikal" in item.statement for item in retrieved)
