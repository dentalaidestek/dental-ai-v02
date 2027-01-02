"""Beyin-eksikleri turu (2027-01-02) kilit testleri — maddeler 3,4,5,6,8,9,10.

Sahibin emri: "test et, testler kaliteli olsun, gerçekten sınasın". Bu dosya
turun DAVRANIŞ sözleşmelerini kilitler; her madde kendi bölüm başlığıyla.

Madde 3 — kendi kendini onaylama yasağı + kaynak bağlama
Madde 4 — retrieval skor şeffaflığı
Madde 5 — sunucu tarafı oturum sürekliliği + ekran template yolu (500 bug'ı)
Madde 6 — aktif soru sorma (eksik muayene eksenleri)
Madde 8 — hekim onaylı görsel kanıt girişi (citation olamaz)
Madde 9 — hekim onayıyla kalıcılaşma
Madde 10 — güven kalibrasyonu + kanıt eskimesi
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


# ===========================================================================
# MADDE 5b — Klinik Arkadaşım ekranı: template yolu (repo kökü değil app/)
# ===========================================================================

def test_klinik_arkadas_template_dir_is_app_templates():
    """Denetim bug'ı: parents[1] (repo kökü) yanlıştı → GET /klinik-arkadas
    TemplateNotFoundError (500). Doğru kök app/templates olmalı."""
    from app import klinik_arkadas_api
    templates = klinik_arkadas_api._templates.env.loader
    # Jinja2 FileSystemLoader listelenmiş arama yollarını taşır
    searchpath = getattr(templates, "searchpath", None) or []
    assert searchpath, "loader arama yolu bulunmalı"
    directory = Path(searchpath[0])
    assert directory.name == "templates"
    assert directory.parent.name == "app"
    assert (directory / "klinik_arkadas.html").is_file(), (
        "klinik_arkadas.html modülün gösterdiği dizinde bulunmalı")


def test_klinik_arkadas_template_renders():
    """Template gerçekten render edilebilmeli (satır 500 regression kilidi)."""
    from app import klinik_arkadas_api
    template = klinik_arkadas_api._templates.get_template("klinik_arkadas.html")
    html = template.render(request=None, user={"username": "sahip"})
    assert "Klinik Arkadaşım" in html
    assert "chat" in html  # mesaj kutusu görünümü yerinde


# ===========================================================================
# MADDE 6 — aktif soru sorma
# ===========================================================================

def test_active_questioner_complaint_gets_missing_axes():
    from app.specialists import active_questioner
    question = "Dişetim kanıyor ne yapmalıyım"
    axes = active_questioner.missing_axes(question)
    assert "süre" in axes
    assert "yer" in axes
    assert "uyaran" in axes
    section = active_questioner.section_text(question)
    assert "Eksik muayene bilgisi" in section
    assert section.count("?") >= 3


def test_active_questioner_complete_complaint_gets_nothing():
    from app.specialists import active_questioner
    question = ("36 numara dişimde üç gündür soğukla tetiklenen ağrım var, "
                "35 yaşındayım")
    assert active_questioner.missing_axes(question) == []
    assert active_questioner.section_text(question) == ""


def test_active_questioner_knowledge_questions_untouched():
    """Bilgi/tanım soruları ASLA tetiklenmez (cevap disiplini korunur)."""
    from app.specialists import active_questioner
    for question in (
            "Apikal periodontit nedir?",
            "Lidokainin maksimum dozu kaç mg'dır?",
            "Kanal tedavisi nasıl yapılır?",
            "Aşağıdakilerden hangisi doğrudur?"):
        assert active_questioner.missing_axes(question) == []
        assert active_questioner.section_text(question) == ""


def test_active_questioner_kill_switch(monkeypatch):
    from app.specialists import active_questioner
    monkeypatch.setenv("SPECIALIST_ACTIVE_QUESTIONER", "0")
    question = "Dişetim kanıyor ne yapmalıyım"
    assert active_questioner.section_text(question) == ""
    assert active_questioner.build_questions(question)  # tespit çalışır, eklenmez


def test_active_questioner_systemic_axis_only_for_treatment_decisions():
    from app.specialists import active_questioner
    # Şikayet + ilaç kararı + sistemik beyan yok → sistemik ekseni sorulur
    axes = active_questioner.missing_axes(
        "Dişim ağrıyor, antibiyotik almalı mıyım?")
    assert "sistemik" in axes
    # Sistemik beyan var → sorulmaz
    axes = active_questioner.missing_axes(
        "Dişim ağrıyor, antibiyotik almalı mıyım? 30 yaşındayım, ilaç kullanmıyorum")
    assert "sistemik" not in axes
    # Saf bilgi sorusu (şikayet yok) → eksen sorulmaz
    axes = active_questioner.missing_axes("Ampisilin dozu kaç mg'dır?")
    assert "sistemik" not in axes


# ===========================================================================
# MADDE 10 — güven kalibrasyonu + kanıt eskimesi
# ===========================================================================

def _draft(confidence, sources):
    return {"specialty": "endodontics", "answer": "x", "key_points": [],
            "sources": sources, "confidence": confidence, "caveats": []}


def test_calibration_caps_model_confidence_by_tier():
    """Model 0.95 derse bile ders-notu kaynağı tavanıyla iner."""
    from app.specialists import calibration
    draft = _draft(0.95, [{"file": "Notlar 4.sınıf ümo/Endo/1.pdf",
                           "section": "", "page": 3}])
    detail = calibration.calibrate_draft(draft)
    assert draft["confidence_raw"] == 0.95
    assert draft["confidence"] < 0.95
    assert draft["confidence"] <= detail["cap"]
    assert detail["tier"] in ("course_notes", "reference", "official",
                              "systematic", "level_1")


def test_calibration_sourceless_draft_capped_hard():
    from app.specialists import calibration
    draft = _draft(0.90, [])
    calibration.calibrate_draft(draft)
    assert draft["confidence"] <= 0.30


def test_calibration_contradiction_penalty():
    from app.specialists import calibration
    draft = _draft(0.95, [{"file": "Notlar a.pdf"}])
    plain = calibration.calibrate_draft(dict(draft))
    draft["confidence"] = 0.95
    penalized = calibration.calibrate_draft(draft, has_contradiction=True)
    assert penalized["calibrated"] < plain["calibrated"]


def test_calibration_kill_switch(monkeypatch):
    from app.specialists import calibration
    monkeypatch.setenv("SPECIALIST_CALIBRATION", "0")
    draft = _draft(0.99, [])
    detail = calibration.calibrate_draft(draft)
    assert draft["confidence"] == 0.99
    assert detail["calibrated"] == 0.99


def test_staleness_warning_for_old_treatment_evidence():
    from app.specialists import calibration
    drafts = [_draft(0.9, [{"file": "eski kılavuz 1998 bölüm 2", "page": 1}])]
    warning = calibration.staleness_warning("Kanal tedavisi nasıl yapılır?",
                                             drafts)
    assert warning and "1998" in warning


def test_staleness_silent_for_recent_or_non_treatment():
    from app.specialists import calibration
    recent = [_draft(0.9, [{"file": "kaynak 2023"}])]
    assert calibration.staleness_warning("Kanal tedavisi nasıl yapılır?",
                                        recent) == ""
    old = [_draft(0.9, [{"file": "kaynak 1998"}])]
    assert calibration.staleness_warning("Apikal periodontit nedir?",
                                         old) == ""


# ===========================================================================
# MADDE 8 — hekim onaylı görsel kanıt
# ===========================================================================

def test_vision_evidence_accepts_clinician_confirmed_only():
    from app.specialists import vision_context
    accepted, rejected = vision_context.validate_vision_evidence([
        {"finding": "36 numara dişte periapikal radyolüsenz",
         "tooth": "36", "confidence": 0.8,
         "review_state": "clinician_confirmed"},
        {"finding": "model adayı bulgu", "review_state": "model_verified"},
        {"finding": "", "review_state": "clinician_confirmed"},
    ])
    assert len(accepted) == 1
    assert accepted[0]["tooth"] == "36"
    assert len(rejected) == 2
    assert any("hekim" in r["reason"] for r in rejected)


def test_vision_evidence_lines_are_labeled_not_citations():
    from app.specialists import vision_context
    accepted, _ = vision_context.validate_vision_evidence([
        {"finding": "periapikal radyolüsenz", "tooth": "36",
         "confidence": 0.9, "review_state": "hekim_onayli"}])
    lines = vision_context.context_lines(accepted)
    assert lines
    assert "hekim onaylı" in lines[0]
    assert "kaynağı DEĞİLDİR" in lines[0]  # citation olamayacağı yazılı
    queries = vision_context.support_queries(accepted)
    assert queries == ["periapikal radyolüsenz"]


def test_vision_evidence_rejects_garbage():
    from app.specialists import vision_context
    accepted, rejected = vision_context.validate_vision_evidence([
        "katar", 47, {"finding": "x" * 500, "review_state": "hekim_onayli"},
    ])
    assert accepted == []
    assert len(rejected) == 3


# ===========================================================================
# MADDE 3 — examiner bağımsız doğrulama (kendi kendini onaylama yasağı)
# ===========================================================================

class _CtxItem:
    """Grounding denetimi için minimal KnowledgeItem taklidi."""

    def __init__(self, source_file, statement, details="", topic=""):
        self.source_file = source_file
        self.statement = statement
        self.details = details
        self.topic = topic
        self.source_section = ""


def test_grounding_rejects_fake_source_attribution():
    from app.specialists import grounding
    items = [_CtxItem("Gerçek Endodonti Notları.pdf",
                      "Apikal periodontit kök ucunda iltihaptır.")]
    # Model uydurma dosya adı vermiş + ifade kaynakta yok
    assert not grounding.unit_grounded(
        "Proton pozitif yüklüdür", "", "Hayali Dosya.pdf", items)
    # İfade gerçek kaynağın İÇİNDEKİLERİYLE köklü + dosya eşleşiyor
    assert grounding.unit_grounded(
        "Apikal periodontit kök ucunda iltihap görülür", "",
        "Gerçek Endodonti Notları.pdf", items)


def test_grounding_finds_honest_reallocation():
    """Model kaynak yazmadıysa/ifade başka gerçek birimde köklüyse atıf o
    birime DÜRÜSTÇE taşınır; bulunamazsa kaynaksız kalır (uydurma atıf yok)."""
    from app.specialists import grounding
    items = [_CtxItem("A.pdf", "İriganasyon sodyum hipoklorit ile yapılır.")]
    best = grounding.best_grounding_item(
        "İriganasyon sodyum hipoklorit solüsyonu ile yapılır", "", items)
    assert best is not None and best.source_file == "A.pdf"
    assert grounding.best_grounding_item(
        "Kuantum dolanıklığı diş hekimliğinde kullanılmaz", "", items) is None


def test_runtime_units_never_become_verified_by_exam():
    """Sınav geçilse bile runtime (öğretilmiş) birim verified OLAMAZ."""
    import tempfile
    from sqlmodel import Session, create_engine, select
    from app.specialists import examiner
    from app.specialists import memory

    fd, db_path = tempfile.mkstemp(suffix=".db")
    os.close(fd)
    engine = create_engine(f"sqlite:///{db_path}")
    try:
        for model in (memory.SpecialistKnowledgeUnit,
                      memory.SpecialistKnowledgeUnitVersion,
                      memory.SpecialistTopicRow):
            model.__table__.create(engine, checkfirst=True)
        with Session(engine) as session:
            runtime_unit, _ = memory.upsert_unit(
                session, specialty="endodontics", topic="öğrenilen",
                unit_kind="definition",
                statement="Öğretilmiş bilgi birimi örneği.",
                details="model öğretimi", origin="runtime")
            notes_unit, _ = memory.upsert_unit(
                session, specialty="endodontics", topic="öğrenilen",
                unit_kind="definition",
                statement="Gerçek ders notu içeriği birimi.",
                details="kaynak", source_file="gerçek.pdf", origin="notes")
            session.commit()
            examiner.mark_units_examined(session, "endodontics",
                                        "öğrenilen", "correct")
            session.commit()
            rows = {r.statement: r for r in session.exec(
                select(memory.SpecialistKnowledgeUnit)).all()}
            assert rows["Öğretilmiş bilgi birimi örneği."].status == "draft"
            assert rows["Öğretilmiş bilgi birimi örneği."].last_exam_outcome == "correct"
            assert rows["Gerçek ders notu içeriği birimi."].status == "verified"
    finally:
        engine.dispose()
        os.unlink(db_path)


# ===========================================================================
# MADDE 9 — hekim onayıyla kalıcılaşma
# ===========================================================================

def test_physician_approval_permanentizes_runtime_unit():
    import tempfile
    from sqlmodel import Session, create_engine, select
    from app.specialists import memory

    fd, db_path = tempfile.mkstemp(suffix=".db")
    os.close(fd)
    engine = create_engine(f"sqlite:///{db_path}")
    try:
        for model in (memory.SpecialistKnowledgeUnit,
                      memory.SpecialistKnowledgeUnitVersion):
            model.__table__.create(engine, checkfirst=True)
        with Session(engine) as session:
            unit, _ = memory.upsert_unit(
                session, specialty="periodontology", topic="onay testi",
                unit_kind="treatment", statement="Hekim onayı bekleyen birim.",
                details="model öğretimi", origin="runtime")
            session.commit()
            assert unit.status == "draft"
            approved_unit, ok = memory.approve_unit(
                session, unit.id, approver="user:1", note="kaynak inceledim")
            session.commit()
            assert ok is True
            assert approved_unit.status == "verified"
            assert approved_unit.version == 2  # sürüm geçmişi yazıldı
            versions = session.exec(select(
                memory.SpecialistKnowledgeUnitVersion)).all()
            assert versions and "physician_approved" in versions[0].change_reason
            # retired birim onaylanamaz
            approved_unit.status = "retired"
            session.add(approved_unit)
            session.commit()
            _, ok2 = memory.approve_unit(session, approved_unit.id,
                                         approver="user:1")
            assert ok2 is False
    finally:
        engine.dispose()
        os.unlink(db_path)


# ===========================================================================
# MADDE 4 — retrieval skor şeffaflığı
# ===========================================================================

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


def test_retrieval_returns_real_scores_and_breakdown(real_pack):
    """Notlar birimleri artık gerçek skor + bileşen dökümü taşır (score=0.0
    opaklığı bitti) — ölçüm çıktıları sıralamayı izlenebilir kılar."""
    items = real_pack.retrieve("endodontics",
                               "Apikal periodontit nedir?", top_k=5)
    assert items, "gerçek paketten birim gelmeli"
    for item in items:
        assert item.score > 0.0, "skor artık gerçek değer"
        assert item.score_debug, "bileşen dökümü dolu olmalı"
        for key in ("base=", "concept=", "origin=", "sem=", "density=",
                    "role="):
            assert key in item.score_debug


def test_retrieval_dedup_ignores_score_differences(real_pack):
    """Aynı birim farklı sorgularda farklı skor alsa da tekilleştirme
    kimliğe göre çalışmalı (kopya bağlam birimi doğurmaz)."""
    queries = ["Apikal periodontit nedir?",
               "apikal periodontit tedavisi nasıl yapılır?"]
    merged = real_pack.retrieve_multi("endodontics", queries, top_k=6)
    identities = [(i.specialty, i.source_file, i.source_section, i.source_page,
                   i.statement) for i in merged]
    assert len(identities) == len(set(identities)), "kopya birim olmamalı"


# ===========================================================================
# MADDE 5 — sunucu tarafı oturum sürekliliği
# ===========================================================================

def test_server_dialogue_fallback_uses_last_consultations():
    import tempfile
    from sqlmodel import Session, create_engine
    from app.specialists import memory
    from app.specialists.session_context import server_dialogue_fallback

    fd, db_path = tempfile.mkstemp(suffix=".db")
    os.close(fd)
    engine = create_engine(f"sqlite:///{db_path}")
    try:
        memory.SpecialistConsultation.__table__.create(engine, checkfirst=True)
        with Session(engine) as session:
            session.add(memory.SpecialistConsultation(
                owner_user_id=7, question="Lidokain dozu nedir?",
                final_answer="4,4 mg/kg.\n\nKullanılan kaynaklar:\n- a.pdf"))
            session.add(memory.SpecialistConsultation(
                owner_user_id=7, question="İmplant bakımı?",
                final_answer="Düzenli kontrol."))
            session.add(memory.SpecialistConsultation(
                owner_user_id=9, question="başkasının sorusu",
                final_answer="farklı kullanıcı"))
            session.commit()
            dialogue = server_dialogue_fallback(session, 7)
            assert "Kullanıcı: Lidokain dozu nedir?" in dialogue
            assert "Asistan: 4,4 mg/kg." in dialogue
            assert "Kullanılan kaynaklar" not in dialogue  # kaynak soyulur
            assert "başkasının sorusu" not in dialogue  # kullanıcı izolasyonu
            # kronolojik sıra: ilk soru önce
            assert dialogue.index("Lidokain") < dialogue.index("İmplant")
            assert server_dialogue_fallback(session, 999) == ""
    finally:
        engine.dispose()
        os.unlink(db_path)
