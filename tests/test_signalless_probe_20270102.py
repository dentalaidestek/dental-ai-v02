# -*- coding: utf-8 -*-
"""Sinyalsiz soru sondası (beyin geliştirme turu, 2027-01-02) kilit testleri.

Kapsam:
1. probe_specialties: içerikle doğru uzmanlığı bulur, deterministiktir,
   eşik altında dürüst boş döner.
2. orchestrator: sinyalsiz soru artık hata ile DEĞİL, kanıtlı hedefle
   yanıtlanır; kill-switch ile eski davranış; sinyallı soruda probe YOK
   (mevcut yönlendirme davranışı birebir korunur — batarya parite güvencesi).
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


@pytest.fixture()
def real_pack(monkeypatch):
    root = Path(__file__).resolve().parents[1] / "specialists_knowledge"
    if not root.is_dir():  # pragma: no cover
        pytest.skip("gerçek paket yok")
    monkeypatch.setenv("SPECIALIST_PACK_ROOT", str(root))
    monkeypatch.delenv("SPECIALIST_SEMANTIC_WEIGHT", raising=False)
    from app.specialists import embedding, knowledge_pack
    knowledge_pack._CACHE.reset()
    embedding.reset_cache()
    yield knowledge_pack
    knowledge_pack._CACHE.reset()
    embedding.reset_cache()


# ===========================================================================
# 1) probe_specialties sözleşmesi
# ===========================================================================

def test_probe_finds_right_specialty_by_content(real_pack):
    """Sinyalsiz ama İÇERİK TAŞIYAN soru: sonda içeriğiyle en iyi eşleşen
    uzmanlığı kanıt skoruyla bulmalı (ör. SSS farmakoloji)."""
    q = ("Şu bilgi doğru mu: Santral Sinir Sistemi düşünme, öğrenme, algı "
         "ve motor kontrol merkezi olarak beyin ve omurilikten oluşur?")
    probe = real_pack.probe_specialties(q)
    assert probe, "içerikli soruda sonda boş dönmemeli"
    assert probe[0]["specialty"] == "pharmacology"
    assert probe[0]["score"] > 0.5
    assert probe[0]["top_statement"], "kanıt birimi görünür olmalı"


def test_probe_deterministic_and_sorted(real_pack):
    """Sonda sıralaması skora göre iner, iki çağrı birebir aynıdır."""
    q = "Santral Sinir Sistemi düşünme ve öğrenmeden sorumludur"
    p1 = real_pack.probe_specialties(q)
    p2 = real_pack.probe_specialties(q)
    assert p1 == p2
    scores = [c["score"] for c in p1]
    assert scores == sorted(scores, reverse=True)


def test_probe_threshold_keeps_honesty(real_pack):
    """Anlamsız (içeriksiz) soruda sonda uydurma hedef ÜRETMEZ: min_score
    altında kalan uzmanlık aday olamaz; boş dönmesi dürüsttür."""
    q = "zxq vvv qwertyuiop asdf"
    probe = real_pack.probe_specialties(q)
    for cand in probe:
        assert cand["score"] >= 0.5, "eşik altı aday dönmüş — dürüstlük bozuldu"


def test_probe_caps_max_specialties(real_pack):
    q = "Santral Sinir Sistemi düşünme ve öğrenmeden sorumludur"
    probe = real_pack.probe_specialties(q, max_specialties=2)
    assert len(probe) <= 2


# ===========================================================================
# 2) orchestrator bütünlemesi
# ===========================================================================

DRAFT_JSON = ('{"answer": "SSS beyin ve omurilikten oluşur.", '
              '"key_points": ["beyin", "omurilik"], "sources": []}')


@pytest.fixture()
def fake_provider(monkeypatch):
    """Sağlayıcı sınırını sabitler: taslak daimi döner; ağ ÇAĞRISI YOK."""
    monkeypatch.setenv("SPECIALIST_AGENTS_ENABLED", "1")
    monkeypatch.delenv("SPECIALIST_BACKBONE_ENABLED", raising=False)
    from app.specialists import orchestrator, provider

    def fake_generate_text(*, system_prompt, prompt, temperature=0.2,
                           max_output_tokens=2400, purpose="specialist"):
        return DRAFT_JSON, "fake:fake-model"

    monkeypatch.setattr(provider, "generate_text", fake_generate_text)
    monkeypatch.setattr(orchestrator, "generate_text", fake_generate_text)


@pytest.fixture()
def db_session():
    import tempfile
    from sqlmodel import Session, SQLModel, create_engine
    from app.specialists import memory

    fd, db_path = tempfile.mkstemp(suffix=".db")
    os.close(fd)
    engine = create_engine(f"sqlite:///{db_path}")
    SQLModel.metadata.create_all(engine)
    with Session(engine) as session:
        yield session
    os.unlink(db_path)


def test_orchestrator_answers_signalless_question_with_probe(
        real_pack, fake_provider, db_session):
    """KÖK DÜZELTME: sinyalsiz soru eskiden general_dentistry çıkmazıyla
    KAYNAKSIZ taslağa (halüsinasyon riski) düşüyordu. Artık sonda kanıtla
    hedef seçer; taslak gerçek atıflarla gelir; kayıtta probe şeffaftır.

    Soru gerçek sınav bankasından: yönlendirme general_dentistry verir,
    golden uzmanlık dental_anesthesiology'dir (banka kaydı S0.., rank=1)."""
    from app.specialists import orchestrator

    q = "Rutin Olmayan Teknik hakkında bilgi verin"
    record = orchestrator.answer_question(db_session, owner_user_id=1, question=q)

    assert record["routed"][0]["specialty"] == "dental_anesthesiology"
    assert record["probe"], "sonda kullanımı kayıtta görünmeli"
    assert record["drafts"], "taslak üretilmeli"
    assert record["drafts"][0]["sources"], "taslak KAYNAKLI olmalı (kanıt bağlamı)"
    assert record["final_answer"], "yanıt dolu olmalı"


def test_orchestrator_probe_kill_switch_returns_old_behavior(
        real_pack, fake_provider, db_session, monkeypatch):
    """Kill-switch (SPECIALIST_SIGNALLESS_PROBE=0): eski davranış aynen —
    sinyalsiz soru general_dentistry'de kalır, taslak kaynaksızdır (sahibin
    anahtarı ile eski sözleşmeye geri dönüş mümkün)."""
    monkeypatch.setenv("SPECIALIST_SIGNALLESS_PROBE", "0")
    from app.specialists import orchestrator

    q = "Rutin Olmayan Teknik hakkında bilgi verin"
    record = orchestrator.answer_question(db_session, owner_user_id=1, question=q)
    assert record["routed"][0]["specialty"] == "general_dentistry"
    assert record["probe"] == [], "kapalıyken sonda kullanılmaz"
    assert record["drafts"][0]["sources"] == [], "eski davranış: kaynaksız taslak"


def test_orchestrator_probe_not_used_when_signal_present(
        real_pack, fake_provider, db_session):
    """PARİTE GÜVENCESİ: uzmanlık sinyali TAŞIYAN sorularda sonda hiç
    devreye girmez — batarya davranışı birebir korunur."""
    from app.specialists import orchestrator

    q = "Apikal periodontit nedir, tedavisi nasıl olur?"
    record = orchestrator.answer_question(db_session, owner_user_id=1, question=q)
    assert record["probe"] == [], "sinyallı soruda sonda devreye girmemeli"
    assert record["routed"][0]["specialty"] == "endodontics"


def test_orchestrator_probe_record_survives_json(real_pack, fake_provider,
                                                 db_session):
    """Kayıt JSON'a dönüştürülebilir olmalı (API katmanı sözleşmesi)."""
    import json as _json
    from app.specialists import orchestrator

    q = "Rutin Olmayan Teknik hakkında bilgi verin"
    record = orchestrator.answer_question(db_session, owner_user_id=1, question=q)
    _json.dumps(record, ensure_ascii=False)  # exception atmamalı
