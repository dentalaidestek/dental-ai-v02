"""Türkçe devam (takip) sorusu anlama testleri.

Kalıp kaynağı: download/turkce_soru_kaliplari_bilgi_tabani.md
Sözleşme kaynağı: download/ai_anlama_mantigi_sartnamesi.md

Sağlayıcı katmanı stub'lanır (monkeypatch); network çağrısı yapılmaz.
Sınanan davranış:
- güçlü devam işaretlerinin niyete dönüşmesi; yanlış pozitif yok,
- bağlamsız devam sorusu → netleştirme (tam tur HARCANMAZ),
- bağlamlı devam sorusu → önceki somut konuyla ARA-SORU çözümlemesi,
- dialogue'un anlama (understand) promptuna iletilmesi,
- netleştirme kaydının API sözleşmesiyle uyumu (public_answer).
"""
import json
import sys
from pathlib import Path

import pytest
from sqlmodel import SQLModel, Session, create_engine

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.specialists import backbone, knowledge_pack, orchestrator
from app.specialists.memory import SPECIALIST_TABLE_MODELS
from app.specialists import turkish_followup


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


# --- 1) detect_followup ------------------------------------------------------

@pytest.mark.parametrize("text,intent", [
    ("Ben bunu anlamadım, daha detaylı anlat", "followup_detail"),
    ("Anlamadım ben bunu, tekrar anlat", "followup_detail"),
    ("Bunu özetler misin, çok uzun oldu?", "followup_summary"),
    ("Özetle bunu lütfen", "followup_summary"),
    ("Bir örnek verir misin?", "followup_example"),
    ("Bunu basitçe anlat, çok karmaşık", "followup_simplify"),
    ("Peki onun yerine ne var?", "followup_alternative"),
    ("Bunun yerine daha kolay bir yöntem olsa?", "followup_alternative"),
    ("özetle bunu", "followup_summary"),
    ("dis agriyorum bu yuzden anlamadim tekrar anlat", "followup_detail"),
])
def test_detect_followup_positive(text, intent):
    assert turkish_followup.detect_followup(text) == intent


@pytest.mark.parametrize("text", [
    "Kanal tedavisi nasıl yapılır?",
    "Diş çekimi acıtır mı?",
    "İmplant nedir, kimlere yapılır?",
    "20 yaş dişim gömülü, ağrıyor ne yapmalıyım?",
    "Diş etim fırçalarken kanıyor",
    "Peki" + " " * 0,  # tek başına zayıf işaret: tetiklememeli
])
def test_detect_followup_negative(text):
    if text == "Peki":
        assert turkish_followup.detect_followup("Peki") is None
        return
    assert turkish_followup.detect_followup(text) is None


def test_detect_followup_empty():
    assert turkish_followup.detect_followup("") is None
    assert turkish_followup.detect_followup(None) is None


# --- 2) parse_dialogue + last_user_question ----------------------------------

def test_last_user_question():
    dialogue = ("Kullanıcı: Kanal tedavisi nasıl yapılır?\n"
                "Asistan: Kanal tedavisi pulpanın çıkarılmasıdır.\n"
                "Kullanıcı: Kaç seans sürer?")
    assert turkish_followup.last_user_question(dialogue) == "Kaç seans sürer?"


def test_last_user_question_empty():
    assert turkish_followup.last_user_question("") == ""
    assert turkish_followup.last_user_question("bozuk biçim") == ""


# --- 3) resolve_followup ------------------------------------------------------

def test_resolve_followup_combines_topic_and_intent():
    dialogue = "Kullanıcı: Kanal tedavisi nasıl yapılır, adım adım?"
    resolved = turkish_followup.resolve_followup(
        "Ben bunu anlamadım, daha detaylı anlat", dialogue, "followup_detail")
    assert "Kanal tedavisi" in resolved
    assert "detaylı" in resolved or "DETAYLI" in resolved


def test_resolve_followup_without_dialogue_returns_question():
    resolved = turkish_followup.resolve_followup(
        "Bunu özetler misin?", "", "followup_summary")
    assert resolved == "Bunu özetler misin?"


# --- 4) Bağlamsız devam sorusu → netleştirme (tam tur YOK) -------------------

def test_contextless_followup_returns_clarification(engine, monkeypatch):
    calls = {"n": 0}

    def fail_generate(**kwargs):
        calls["n"] += 1
        raise AssertionError("netleştirme yolunda sağlayıcı ÇAĞRILMAMALI")

    import app.specialists.provider as provider
    monkeypatch.setattr(provider, "generate_text", fail_generate)
    with Session(engine) as session:
        record = orchestrator.answer_question(
            StubSession(), owner_user_id=1,
            question="Ben bunu anlamadım, daha detaylı anlat")
    assert record["clarification"] is True
    assert record["followup_intent"] == "followup_detail"
    assert "hangi konuyu" in record["final_answer"].lower()
    assert calls["n"] == 0


def test_clarification_public_answer_contract(engine, monkeypatch):
    with Session(engine) as session:
        record = orchestrator.answer_question(
            StubSession(), owner_user_id=1, question="Peki onun yerine ne var?")
    public = orchestrator.public_answer(record)
    assert public["clarification"] is True
    assert public["reasoning"]["mode"] == "followup_clarification"
    assert isinstance(public["answer"], str) and public["answer"].strip()


# --- 5) Bağlamlı devam sorusu → ara-soru çözümlemesi --------------------------

def test_dialogue_reaches_understand_prompt(tmp_path, monkeypatch):
    captured = {"prompts": []}

    def fake_generate(*, system_prompt, prompt, temperature=0.2,
                      max_output_tokens=2400, purpose="specialist"):
        captured["prompts"].append(prompt)
        return json.dumps({
            "intent": "followup_detail",
            "specialties": [{"key": "endodontics", "reason": "kanal tedavisi",
                             "confidence": 0.9}],
            "retrieval_queries": ["kanal tedavisi adımları"],
            "clarification": "", "language": "tr"}, ensure_ascii=False), "stub"

    monkeypatch.setattr(backbone, "generate_text", fake_generate)
    dialogue = "Kullanıcı: Kanal tedavisi nasıl yapılır, adım adım?\nAsistan: ..."

    u = backbone.understand("Bunu anlamadım, daha detaylı anlat", dialogue=dialogue)
    # Anlama promptunda YAKIN KONUŞMA bağlamı görünmeli ve çözümlü niyet dönmeli
    assert any("YAKIN KONUŞMA" in p for p in captured["prompts"])
    assert u.intent == "followup_detail"
    assert u.ranked_keys() == ["endodontics"]


def test_answer_question_followup_resolved_question_flows(engine, monkeypatch):
    """Bağlamlı devam: deterministik yolda bile ara-soru konuyla kurulmalı."""
    routed_q = {}

    def fake_route(question, *, max_targets=3, min_score=1.0):
        routed_q["q"] = question
        from app.specialists.routing import RouteDecision, RouteTarget
        return RouteDecision(
            primary="endodontics",
            targets=(RouteTarget(specialty="endodontics", label="Endodonti",
                                score=2.0, reasons=["kanal tedavisi terim sinyali"]),),
            multi=False)

    monkeypatch.setattr(orchestrator, "route_question", fake_route)

    def fake_build_context(specialty, queries, session):
        return "bağlam", [{"file": "Endodonti/a.pdf", "origin": "notes"}], []

    monkeypatch.setattr(orchestrator, "_build_context", fake_build_context)

    def fake_draft(specialty, question, context, citations):
        routed_q.setdefault("draft_q", []).append(question)
        return {"specialty": specialty, "label": specialty, "answer": "yanıt",
                "sources": [{"file": "Endodonti/a.pdf", "origin": "notes"}],
                "confidence": 0.8, "caveats": []}

    monkeypatch.setattr(orchestrator, "_draft_from_context", fake_draft)
    dialogue = "Kullanıcı: Kanal tedavisi nasıl yapılır, adım adım?"
    with Session(engine) as session:
        record = orchestrator.answer_question(
            StubSession(), owner_user_id=1,
            question="Ben bunu anlamadım, daha detaylı anlat",
            dialogue=dialogue)
    assert record["clarification"] is False
    assert record["followup_intent"] == "followup_detail"
    assert "Kanal tedavisi" in record["resolved_question"]
    assert "Kanal tedavisi" in routed_q["q"]
    assert all("Kanal tedavisi" in q for q in routed_q["draft_q"])
    assert record["final_answer"].strip()  # taslak birleşimi üretildi


# --- 6) Normal soru davranışı değişmemeli ------------------------------------

def test_standalone_question_unchanged(engine, monkeypatch):
    routed_q = {}

    def fake_route(question, *, max_targets=3, min_score=1.0):
        routed_q["q"] = question
        from app.specialists.routing import RouteDecision, RouteTarget
        return RouteDecision(
            primary="oral_surgery",
            targets=(RouteTarget(specialty="oral_surgery", label="Ağız Cerrahisi",
                                score=2.0, reasons=["çekim"]),),
            multi=False)

    monkeypatch.setattr(orchestrator, "route_question", fake_route)
    monkeypatch.setattr(orchestrator, "_build_context",
                        lambda s, q, ses: ("b", [{"file": "a.pdf", "origin": "notes"}], []))
    monkeypatch.setattr(orchestrator, "_draft_from_context",
                        lambda s, q, c, ci: {"specialty": s, "label": s, "answer": "x",
                                             "sources": [{"file": "a.pdf", "origin": "notes"}],
                                             "confidence": 0.8, "caveats": []})

    with Session(engine) as session:
        record = orchestrator.answer_question(
            StubSession(), owner_user_id=1,
            question="Diş çekimi sonrası kanama ne zaman durur?",
            dialogue="Kullanıcı: Önceki konu.\nAsistan: yanıt")
    assert record["clarification"] is False
    assert record["followup_intent"] == ""
    assert record["resolved_question"] == ""
    assert routed_q["q"] == "Diş çekimi sonrası kanama ne zaman durur?"


# --- 1b) Konu-uyumlu niyetler: safety / cost / continuation (2026-12-31) ----

@pytest.mark.parametrize("text,intent", [
    # referans zamiri ile
    ("Bunun yan etkisi olur mu bende?", "followup_safety"),
    ("Peki bunun zararı var mı?", "followup_safety"),
    ("Bunu yaptırırsam risk eder mi?", "followup_safety"),
    ("Sigorta bunu kapsar mı?", "followup_cost"),
    ("Bunun maliyeti ne kadar tutar?", "followup_cost"),
    ("Peki bunun için kaç para öderim?", "followup_cost"),
    # devam bağlacı + somut konu ipucu yok
    ("Peki ya sonrası, ne olacak o zaman?", "followup_continuation"),
    ("Bir de sonrasında neye dikkat etmeliyim?", "followup_continuation"),
    ("Peki o zaman doktora mı gitmem gerek?", "followup_continuation"),
    # çıplak işaret sıfatı (bu ağrı)
    ("Peki bu ağrı kaç gün sürer?", "followup_continuation"),
    # yeni detail varyantları
    ("Bunu biraz daha açar mısın?", "followup_detail"),
    ("Biraz daha aç benim için", "followup_detail"),
])
def test_detect_followup_topical_positive(text, intent):
    assert turkish_followup.detect_followup(text) == intent


@pytest.mark.parametrize("text", [
    # SOMUT konulu başlı başına sorular: takip DEĞİL
    "İmplantın yan etkileri nelerdir?",
    "Kanal tedavisi sonrası neye dikkat etmeliyim?",
    "Diş taşını temizletmek kaç para tutar?",
    "Beyazlatma fiyatları ne kadar?",
    "Diş çekimi ne kadar sürer?",
    "İğneden bayılır mıyım korkuyorum panik oluyorum",
    # "bu" kelime içi geçemez referans sayılmaz ("burnumda" ≠ "bu")
    "Burnumda ağrı var, ne zaman geçer?",
    # tek başına zayıf bağlaç: tetiklememeli
    "Peki sigorta nedir, nasıl çalışır?",
])
def test_detect_followup_topical_negative(text):
    assert turkish_followup.detect_followup(text) is None


def test_clarification_text_new_intents():
    for intent, frag in (
        ("followup_safety", "olası risklerini anlatmamı"),
        ("followup_cost", "maliyetini anlatmamı"),
        ("followup_continuation", "sonrasını anlatmamı"),
    ):
        assert frag in turkish_followup.clarification_text(intent)


def test_topical_intent_resolves_to_previous_topic():
    resolved = turkish_followup.resolve_followup(
        "Bunun yan etkisi olur mu bende?",
        "Kullanıcı: Yirmi yaş dişim gömülü kalırsa ne olur?\nAsistan: yanıtladı",
        "followup_safety",
    )
    assert "Yirmi yaş dişim" in resolved
    assert "RİSK" in resolved


# --- 1c) Geniş ifade yelpazesi: normalizasyon (2026-12-31) -------------------

@pytest.mark.parametrize("text,intent", [
    ("bn bunu anlamadm daha detay anlat", "followup_detail"),        # yazım hatası
    ("DISIM AGRIYOR ANLAMADM TEKRAR ANLAT", "followup_detail"),      # BAĞIRMA
    ("çooook uzun oldu ozet gec basim agrdi", "followup_summary"),   # koşturma+typo
    ("bunu ozetler misin cok uzun oldu", "followup_summary"),        # diakritiksiz
    ("peki bunun zararı var mı?", "followup_safety"),
    ("zarrari var mı bunda korktum şimdi", "followup_safety"),       # çift harf
    ("Doktora sorayım mı diyordum, risk taşıyor mu?", "followup_safety"),
    ("tmm da ondan başka yol yok mu", "followup_alternative"),
    ("Onun dışında seçenek yok mu bunun?", "followup_alternative"),
    ("Korkuyorum, riskli bir şey mi bu?", "followup_safety"),
    ("Sonrası için ilaç falan gerekir mi?", "followup_continuation"),
    ("TL;DR yapsak ne olur?", "followup_summary"),
    ("örneklermisin bi kaç tane gerçekten olmuş", "followup_example"),
    ("eee şey sonrasında neye dikkat etmeliyim yani", "followup_continuation"),  # sesli döküm
])
def test_detect_followup_noisy_writing(text, intent):
    assert turkish_followup.detect_followup(text) == intent


@pytest.mark.parametrize("text", [
    # çift harfli gerçek kelimeler ipucu eşleşmesini KIRMAMALI
    "Hocam Stage III Grade B periodontitis hastasında cerrahi sonrası SPT aralığı ne olmalı?",
    # "taşıyor" ≠ "taş" (diş taşı): ipucu çakışması YOK
    "İĞNE SONRASI KALBİM ÇARPİYOR VE ELİM TİTRİYOR ALLERJİ Mİ OLDUM!!!",
    "Hocam bruksizm hastasında splint sonrası kas hassasiyeti ne zaman beklenir?",
])
def test_detect_followup_no_false_positive_on_doubles(text):
    assert turkish_followup.detect_followup(text) is None


# --- 4b) Zincir takip: takip-only satır atlanır, İLK SOMUT konuya gidilir ---
def test_last_user_question_skips_pure_followup_lines():
    dialogue = (
        "Kullanıcı: Yirmi yaş dişim gömülü kalırsa ne olur?\n"
        "Asistan: Gömülü diş izlenebilir ya da çekilebilir.\n"
        "Kullanıcı: Ben bunu anlamadım, daha detaylı anlat\n"
        "Asistan: (detaylı anlatıldı)\n"
    )
    assert "Yirmi yaş" in turkish_followup.last_user_question(dialogue)


def test_chain_followup_resolves_to_original_topic():
    resolved = turkish_followup.resolve_followup(
        "Peki onun yerine ne var?",
        "Kullanıcı: Kanal tedavisi nasıl yapılır?\n"
        "Asistan: adım adım anlatıldı\n"
        "Kullanıcı: Ben bunu anlamadım, daha detaylı anlat\n"
        "Asistan: detaylı anlatıldı",
        "followup_alternative",
    )
    assert "Kanal tedavisi" in resolved
    assert "ALTERNATİF" in resolved
    # takip-only satır konu OLMAMALI
    assert "anlamadım" not in resolved


def test_all_followup_only_dialogue_returns_empty():
    dialogue = "Kullanıcı: Bunu özetler misin?\nAsistan: ..."
    assert turkish_followup.last_user_question(dialogue) == ""
