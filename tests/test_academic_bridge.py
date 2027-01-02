"""Academic AI köprüsü testleri — iki anlama hattı tek beyin gibi çalışır.

Sınanan davranış (sağlayıcı yok, network yok):
- Academic çözümleyici konu ÇÖZÜMLEYEBİLİRDİSE: "academic" kaynağı +
  niyet talimatı ekili ara-soru döner,
- ÇÖZÜMLEYEMEDİYSE: sessiz yedek — deterministik omurga (son somut soru),
- Zincir takipte Academic + omurga birlikte: sarmal temizlenir, takip-only
  satır atlanır, İLK somut konuya inilir,
- orchestrator kaydına resolution_source işlenir.
"""
import sys
from pathlib import Path

import pytest
from sqlmodel import SQLModel, Session, create_engine

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.specialists import academic_bridge, backbone, knowledge_pack, orchestrator
from app.specialists.memory import SPECIALIST_TABLE_MODELS


@pytest.fixture()
def engine(tmp_path, monkeypatch):
    monkeypatch.setenv("SPECIALIST_AGENTS_ENABLED", "1")
    monkeypatch.setenv("SPECIALIST_LEARNING_AUTO_CHAIN", "0")
    monkeypatch.setenv("SPECIALIST_BACKBONE_ENABLED", "0")
    monkeypatch.setenv("SPECIALIST_PACK_ROOT", str(tmp_path / "pack"))
    monkeypatch.setenv("SPECIALIST_RAG_ROOT", str(tmp_path / "rag"))
    (tmp_path / "pack").mkdir(exist_ok=True)
    (tmp_path / "rag").mkdir(exist_ok=True)
    knowledge_pack._CACHE.reset()
    eng = create_engine("sqlite://")
    SQLModel.metadata.create_all(
        eng, tables=[model.__table__ for model in SPECIALIST_TABLE_MODELS])
    yield eng
    knowledge_pack._CACHE.reset()


class StubSession:
    def add(self, *a, **k):
        pass
    def commit(self):
        pass
    def rollback(self):
        pass


def test_dialogue_history_parses_and_caps_window():
    dialogue = ("Kullanıcı: Kanal tedavisi nasıl yapılır?\n"
                "Asistan: adım adım...\n"
                "Hasta: kanal tedavisi sonrası ağrı normal mi?\n"
                "Yanıt: iyileşme...")
    history = academic_bridge.dialogue_history(dialogue)
    assert [h["role"] for h in history] == ["user", "assistant", "user", "assistant"]
    assert "Kanal tedavisi" in history[0]["content"]


def test_dialogue_history_drops_pure_followup_turns():
    # Zincir: takip-only kullanıcı turu + yanıtı ATILIR; yalnız somut
    # kullanıcı soruları Academic'e gider (konu kaynağı bozulmasın).
    dialogue = ("Kullanıcı: Zirkonyum kaplama mı porselen mi?\n"
                "Asistan: yanıt\n"
                "Kullanıcı: Ben bunu anlamadım, daha detaylı anlat\n"
                "Asistan: detaylı yanıt")
    history = academic_bridge.dialogue_history(dialogue)
    users = [h for h in history if h["role"] == "user"]
    assert len(users) == 1
    assert "Zirkonyum" in users[0]["content"]


def test_academic_core_resolves_wrapper_followup():
    dialogue = ("Kullanıcı: İmplant ne kadar sürer, ne zaman dişim takılır?\n"
                "Asistan: (yanıtlandı)")
    resolved, source = academic_bridge.resolve_followup(
        "Peki onun yerine ne var?", dialogue, "followup_alternative")
    assert source in {"academic", "deterministic"}
    # her iki yolda da İMPLANT konusu çözümlenmiş olmalı
    lower = resolved.lower()
    assert "mplant" in lower or "implant" in lower
    assert "ALTERNATİF" in resolved


def test_fallback_when_academic_cannot_resolve():
    # Takip-only son satır: Academic konu ÇIKARAMAZ (girdiyle aynı döner),
    # omurga İLK somut soruya inmeli.
    dialogue = ("Kullanıcı: Yirmi yaş dişim gömülü kalırsa ne olur?\n"
                "Asistan: yanıt\n"
                "Kullanıcı: Ben bunu anlamadım, daha detaylı anlat\n"
                "Asistan: detaylı yanıt")
    resolved, source = academic_bridge.resolve_followup(
        "Peki bunun zararı var mı?", dialogue, "followup_safety")
    assert "Yirmi yaş" in resolved or "20 yaş" in resolved
    assert source in {"academic", "deterministic"}


def test_chain_uses_original_topic_not_followup_line():
    dialogue = ("Kullanıcı: Zirkonyum kaplama mı porselen mi?\n"
                "Asistan: yanıt\n"
                "Kullanıcı: Ben bunu anlamadım, daha detaylı anlat\n"
                "Asistan: detay")
    resolved, _ = academic_bridge.resolve_followup(
        "Bunun maliyeti ne kadar tutar?", dialogue, "followup_cost")
    assert "Zirkonyum" in resolved or "porselen" in resolved.lower()
    # takip-only satır konu OLMAMALI
    assert "anlamadım" not in resolved and "anlamadim" not in resolved


def test_academic_import_failure_is_silent(monkeypatch):
    def boom(*a, **k):
        raise RuntimeError("module gone")
    monkeypatch.setattr("app.study_retrieval_v2.resolve_followup_query", boom)
    dialogue = "Kullanıcı: Diş etim kanıyor neden?\nAsistan: yanıt"
    resolved, source = academic_bridge.resolve_followup(
        "Peki bunun zararı var mı?", dialogue, "followup_safety")
    assert source == "deterministic"
    assert "kanıyor" in resolved or "kanıyor" in resolved.lower()


def test_orchestrator_records_resolution_source(engine, monkeypatch):
    # tam hat: takip sorusu diyalogla → kayıtta resolution_source dolu
    monkeypatch.setattr(orchestrator, "_build_context",
                        lambda spec, queries, session: ("bağlam", ["kaynak1"], []))
    monkeypatch.setattr(orchestrator, "_draft_from_context",
                        lambda spec, q, ctx, cites: {
                            "specialty": spec, "label": "genel",
                            "answer": "taslak", "citations": cites})
    record = orchestrator.answer_question(
        StubSession(), owner_user_id=1,
        question="Peki onun yerine ne var?",
        dialogue="Kullanıcı: İmplant kimlere yapılır?\nAsistan: yanıt")
    assert record.get("followup_intent") == "followup_alternative"
    assert record.get("resolution_source") in {"academic", "deterministic"}
    assert record["resolved_question"]
