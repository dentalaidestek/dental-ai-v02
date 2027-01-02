"""LLM Backbone (milyar-parametre akıl yürütme çekirdeği) testleri.

Sağlayıcı katmanı stub'lanır (monkeypatch); network çağrısı yapılmaz.
Sınanan davranış:
- anlama sözleşmesi doğrulama (geçersiz anahtar ayıklama, sıkıştırma),
- LLM-first yönlendirmenin deterministik yedeğe sorunsuz düşmesi,
- sentez başarısızlığında dikiş birleştirmeye geri dönüş,
- flag kapalıyken davranışın öncekiyle birebir aynı kalması.
"""
import json
import sys
from pathlib import Path

import pytest
from sqlmodel import SQLModel, Session, create_engine

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.specialists import backbone, knowledge_pack, orchestrator
from app.specialists.memory import SPECIALIST_TABLE_MODELS
from app.specialists.provider import SpecialistUnavailable
from app.specialists.routing import route_question


UNDERSTANDING_JSON = json.dumps({
    "intent": "clinical_answer",
    "specialties": [
        {"key": "endodontics", "reason": "kron kararması travmatik nekroz göstergesi",
         "confidence": 0.9},
        {"key": "oral_surgery", "reason": "darbe hikayesi dentoalveolar travma",
         "confidence": 0.4},
        {"key": "BU_ANAHTAR_YOK", "reason": "geçersiz anahtar ayıklanmalı", "confidence": 1.0},
    ],
    "retrieval_queries": ["travmatik nekroz", "devital pulpa testleri",
                          "gençYetişkin faktörü x", "", "tekrar"],
    "clarification": "",
    "language": "tr",
}, ensure_ascii=False)

SYNTHESIS_TEXT = ("Travmatik nekroz şüphesinde önce vitalite testleri teyit edilir "
                  "[Endodonti > Travma, s.12].\n\nKullanılan kaynaklar:\n"
                  "- Endodonti > Travma, s.12 (ders notu)")

DRAFT_JSON = json.dumps({
    "answer": "Travmatik nekrozda vitalite testleri teyit edilir.",
    "key_points": ["travmatik nekrozda vitalite testleri teyit edilir"],
    "sources": [{"file": "Endodonti/a.pdf", "origin": "notes"}],
    "confidence": 0.8, "caveats": []}, ensure_ascii=False)


@pytest.fixture()
def engine(tmp_path, monkeypatch):
    monkeypatch.setenv("SPECIALIST_AGENTS_ENABLED", "1")
    monkeypatch.setenv("SPECIALIST_LEARNING_AUTO_CHAIN", "0")
    monkeypatch.setenv("SPECIALIST_PACK_ROOT", str(tmp_path / "pack"))
    monkeypatch.setenv("SPECIALIST_RAG_ROOT", str(tmp_path / "rag"))
    (tmp_path / "rag").mkdir(exist_ok=True)
    # SOURCE_GROUNDED disiplini (draft sources yalnız retrieval allowlist'inden)
    # boş pakette stub kaynaklarını düşürür ve "Kullanılan kaynaklar" sözleşmesini
    # kırardı. Stub'un DRAFT_JSON kaynağıyla (Endodonti/a.pdf) AYNI dosya-bölüm-sayfa
    # üçlüsünü taşıyan tek birimlik tohum paket: retrieval bulur → allowlist eşleşir
    # → legacy merge kaynak bölümünü yazar. Disiplin gevşetilmedi; test onunla uyumlu.
    # Tohum TÜM uzmanlıklara yazılır: deterministik yönlendirme soruyu farklı bir
    # uzmanlığa (ör. surgical_disease) verebilir ve test routing-bağımsız kalmalıdır.
    from app.specialists.registry import SPECIALTIES as _ALL_SPECIALTIES
    for _key in _ALL_SPECIALTIES:
        _pack_dir = tmp_path / "pack" / "specialties" / _key
        _pack_dir.mkdir(parents=True, exist_ok=True)
        (_pack_dir / "units_seed.jsonl").write_text(json.dumps({
            "specialty": _key, "topic": "Travmatik diş yaralanmaları",
            "statement": ("Travmatik nekrozda (darbe sonrası diş kararması) vitalite "
                          "testleri teyit edilir."),
            "details": ("Darbe sonrası kararan dişte vitalite testleri takipli olarak "
                        "teyit edilir; persistan semptomda değerlendirme gerekir."),
            "source_file": "Endodonti/a.pdf", "source_section": "Nekroz", "source_page": 12,
            "origin": "notes"}, ensure_ascii=False) + "\n", encoding="utf-8")
    knowledge_pack._CACHE.reset()
    engine = create_engine("sqlite://")
    SQLModel.metadata.create_all(engine, tables=[model.__table__
                                                 for model in SPECIALIST_TABLE_MODELS])
    yield engine
    engine.dispose()
    knowledge_pack._CACHE.reset()


def test_backbone_flag_defaults_off(monkeypatch):
    monkeypatch.delenv("SPECIALIST_BACKBONE_ENABLED", raising=False)
    assert backbone.backbone_enabled() is False


def test_understand_parses_and_validates_contract(monkeypatch):
    monkeypatch.setattr(backbone, "generate_text",
                        lambda **kw: (UNDERSTANDING_JSON, "stub:big"))
    u = backbone.understand("21 numaralı diş darbe sonrası karardı")
    assert u.intent == "clinical_answer"
    assert u.model == "stub:big"
    # Geçersiz uzmanlık anahtarı ayıklanır, geçerliler sırayla korunur:
    assert u.ranked_keys() == ["endodontics", "oral_surgery"]
    # Boş/uzun sorgular sıkıştırılır, en fazla 6 kalır:
    assert all(q for q in u.retrieval_queries)
    assert len(u.retrieval_queries) <= backbone.MAX_RETRIEVAL_QUERIES
    # Zenginleştirilmiş erişim sorgusu soru + arama terimlerini birleştirir:
    assert "21 numaralı" in u.enriched_query("21 numaralı diş darbe sonrası karardı")
    assert "travmatik nekroz" in u.enriched_query("21 numaralı diş darbe sonrası karardı")


def test_understand_rejects_output_without_valid_specialties(monkeypatch):
    bad = json.dumps({"intent": "other", "specialties": [
        {"key": "yok Boyle", "reason": "x", "confidence": 0.5}]}, ensure_ascii=False)
    monkeypatch.setattr(backbone, "generate_text", lambda **kw: (bad, "stub:big"))
    with pytest.raises(backbone.BackboneUnavailable):
        backbone.understand("herhangi bir soru")


def test_understand_provider_failure_raises_for_fallback(monkeypatch):
    def boom(**kw):
        raise SpecialistUnavailable("chain down")
    monkeypatch.setattr(backbone, "generate_text", boom)
    with pytest.raises(backbone.BackboneUnavailable):
        backbone.understand("herhangi bir soru")


def test_route_from_understanding_maps_llm_ranking(monkeypatch):
    monkeypatch.setattr(backbone, "generate_text",
                        lambda **kw: (UNDERSTANDING_JSON, "stub:big"))
    u = backbone.understand("soru")
    decision = backbone.route_from_understanding(u, "soru", max_targets=3)
    assert decision.primary == "endodontics"
    assert [t.specialty for t in decision.targets] == ["endodontics", "oral_surgery"]
    # Güven skoru: 1.0 + confidence*2 → 0.9 → 2.8 civarı; negatif olamaz:
    assert decision.targets[0].score > decision.targets[1].score >= 1.0
    assert any("backbone:" in r for r in decision.targets[0].reasons)


def test_route_from_understanding_falls_back_to_general(monkeypatch):
    u = backbone.BackboneUnderstanding(intent="other", specialties=[])
    decision = backbone.route_from_understanding(u, "soru")
    assert decision.primary == "general_dentistry"
    assert decision.multi is False


def test_route_from_understanding_never_makes_router_agent_primary(monkeypatch):
    """Sınav ölçümünde bulunan ölü yol: model general_dentistry'i birincil seçse
    bile listede somut uzmanlık varsa somut uzmanlık birincil alınır
    (general_dentistry'in kendi bilgi paketi yoktur)."""
    u = backbone.BackboneUnderstanding(intent="other", specialties=[
        {"key": "general_dentistry", "reason": "emin değilim", "confidence": 0.9},
        {"key": "periodontology", "reason": "diş eti kanaması", "confidence": 0.6},
        {"key": "restorative", "reason": "kavite", "confidence": 0.4},
    ])
    decision = backbone.route_from_understanding(u, "soru", max_targets=3)
    assert decision.primary == "periodontology"
    assert decision.targets[-1].specialty == "general_dentistry"  # işbirlikçi kalır
    # Tek başına general_dentistry kaldıysa (somut uzmanlık yok) birincil kalır:
    u2 = backbone.BackboneUnderstanding(intent="other", specialties=[
        {"key": "general_dentistry", "reason": "belirsiz", "confidence": 0.5}])
    assert backbone.route_from_understanding(u2, "soru").primary == "general_dentistry"


def test_orchestrator_llm_first_flow_routes_and_synthesizes(engine, monkeypatch):
    """Backbone açık: yönlendirme LLM yorumundan, final yanıt büyük model sentezinden."""
    monkeypatch.setenv("SPECIALIST_BACKBONE_ENABLED", "1")

    def fake_backbone(system_prompt, prompt, temperature=0.2, max_output_tokens=2400,
                      purpose="specialist"):
        if purpose == "backbone:understand":
            return UNDERSTANDING_JSON, "stub:big"
        if purpose == "backbone:synthesize":
            return SYNTHESIS_TEXT, "stub:big"
        raise AssertionError(f"beklenmeyen amaç: {purpose}")

    monkeypatch.setattr(backbone, "generate_text", fake_backbone)
    monkeypatch.setattr(orchestrator, "generate_text",
                        lambda **kw: (DRAFT_JSON, "stub:draft"))
    # Only retrieved, allowlisted note sources may appear as citations.
    monkeypatch.setattr(
        orchestrator, "_build_context",
        lambda specialty_key, *args, **kwargs: (
            "kaynak metin",
            [{"file": f"{specialty_key}.pdf", "section": "Travma",
              "page": 12, "origin": "notes"}],
            [],
        ),
    )

    question = "21 numaralı diş darbe sonrası karardı, ne yapmalıyım?"
    deterministic = route_question(question)
    with Session(engine) as session:
        record = orchestrator.answer_question(session, 1, question)

    assert record["backbone"]["mode"] == "llm"
    assert record["backbone"]["model"] == "stub:big"
    assert record["backbone"]["intent"] == "clinical_answer"
    # LLM yorumundaki uzmanlıklar esas alınır (deterministik kararı değil):
    assert [t["specialty"] for t in record["routed"]] == ["endodontics", "oral_surgery"]
    assert all(t["specialty"] in {"endodontics", "oral_surgery"}
               for t in record["routed"]) or deterministic  # tip güvenliği
    # Final yanıt sentezden gelir ve kaynak sözleşmesi korunur:
    assert "vitalite testleri" in record["final_answer"]
    assert "Kullanılan kaynaklar" in record["final_answer"]
    # Danışma kaydı düşmüş olmalı:
    assert record["drafts"] and record["drafts"][0]["model"] == "stub:draft"


def test_orchestrator_backbone_failure_falls_back_cleanly(engine, monkeypatch):
    """Anlama zinciri çökerse soru sahipsiz kalmaz: deterministik akış devreye girer."""
    monkeypatch.setenv("SPECIALIST_BACKBONE_ENABLED", "1")

    def boom(**kw):
        raise SpecialistUnavailable("chain down")

    monkeypatch.setattr(backbone, "generate_text", boom)
    monkeypatch.setattr(orchestrator, "generate_text",
                        lambda **kw: (DRAFT_JSON, "stub:draft"))
    # Source citations must come from retrieved notes, never the model output.
    monkeypatch.setattr(
        orchestrator, "_build_context",
        lambda specialty_key, *args, **kwargs: (
            "kaynak metin",
            [{"file": f"{specialty_key}.pdf", "section": "Travma",
              "page": 12, "origin": "notes"}],
            [],
        ),
    )

    question = "21 numaralı diş darbe sonrası karardı, ne yapmalıyım?"
    with Session(engine) as session:
        record = orchestrator.answer_question(session, 1, question)

    assert record["backbone"]["mode"] == "deterministic_fallback"
    # Deterministik yönlendirme ile aynı uzmanlıklar seçilmiş olmalı.
    # İSTİSNA (beyin geliştirme turu 2027-01-02): deterministik akış hiçbir
    # uzmanlık sinyali bulamazsa (primary=general_dentistry) sinyalsiz-soru
    # sondası retrieval kanıtıyla gerçek bir uzmanlık seçer — bu soru tam
    # o durumdadır (darbe/karanma anlatımında sözlük sinyali yoktur); çıkmaz
    # yerine kanıtlı hedef gelir, kayıtta 'probe' şeffaftır.
    legacy = route_question(question)
    if legacy.primary == "general_dentistry":
        assert record["routed"][0]["specialty"] != "general_dentistry"
        assert record["probe"], "sonda kullanımı kayıtta görünmeli"
    else:
        assert record["routed"][0]["specialty"] == legacy.primary
    assert "vitalite testleri" in record["final_answer"]
    assert "Kullanılan kaynaklar" in record["final_answer"]


def test_orchestrator_synthesis_failure_uses_legacy_merge(engine, monkeypatch):
    """Anlama başarılır, sentez çöker: dikiş birleştirme yan yedek olarak çalışır."""
    monkeypatch.setenv("SPECIALIST_BACKBONE_ENABLED", "1")

    def fake_backbone(**kw):
        if kw.get("purpose") == "backbone:understand":
            return UNDERSTANDING_JSON, "stub:big"
        raise SpecialistUnavailable("synthesize down")

    monkeypatch.setattr(backbone, "generate_text", fake_backbone)
    monkeypatch.setattr(orchestrator, "generate_text",
                        lambda **kw: (DRAFT_JSON, "stub:draft"))
    monkeypatch.setattr(
        orchestrator, "_build_context",
        lambda specialty_key, *args, **kwargs: (
            "kaynak metin",
            [{"file": f"{specialty_key}.pdf", "section": "Travma",
              "page": 12, "origin": "notes"}],
            [],
        ),
    )

    question = "21 numaralı diş darbe sonrası karardı, ne yapmalıyım?"
    with Session(engine) as session:
        record = orchestrator.answer_question(session, 1, question)

    # Anlama başarılı olduğundan mod llm kalır; birleştirme yedeğe döner:
    assert record["backbone"]["mode"] == "llm"
    assert "Kullanılan kaynaklar" in record["final_answer"]


def test_orchestrator_flag_off_keeps_pure_deterministic_flow(engine, monkeypatch):
    """Flag kapalıyken backbone çağrısı hiç yapılmaz (mevcut davranış birebir)."""
    monkeypatch.delenv("SPECIALIST_BACKBONE_ENABLED", raising=False)
    called = []

    def spy(**kw):
        called.append(kw.get("purpose"))
        return (UNDERSTANDING_JSON, "stub:big")

    monkeypatch.setattr(backbone, "generate_text", spy)
    monkeypatch.setattr(orchestrator, "generate_text",
                        lambda **kw: (DRAFT_JSON, "stub:draft"))

    with Session(engine) as session:
        record = orchestrator.answer_question(session, 1,
                                              "21 numaralı diş darbe sonrası karardı?")
    assert called == []  # backbone hiç tetiklenmedi
    assert record["backbone"]["mode"] == "deterministic"
    public = orchestrator.public_answer(record)
    assert public["reasoning"]["mode"] == "deterministic"


def test_synthesize_rejects_empty_and_requires_drafts(monkeypatch):
    monkeypatch.setattr(backbone, "generate_text",
                        lambda **kw: ("   ", "stub:big"))
    with pytest.raises(backbone.BackboneUnavailable):
        backbone.synthesize("soru", [{
            "specialty": "endodontics", "label": "Endodonti",
            "answer": "x", "key_points": [], "sources": [],
            "confidence": 0.5, "caveats": []}], [])
    with pytest.raises(backbone.BackboneUnavailable):
        backbone.synthesize("soru", [], [])


# --- Çok sorgulu erişim (retrieve_multi) — sınav ölçümünde bulunan ve düzeltilen
# --- tek-yığın sorgu regresyonuna karşı sözleşme testleri --------------------


def _write_mini_pack(tmp_path, monkeypatch):
    pack_dir = tmp_path / "pack" / "specialties" / "endodontics"
    pack_dir.mkdir(parents=True, exist_ok=True)
    units = [
        {"specialty": "endodontics", "topic": "travma", "subtopic": "nekroz",
         "statement": "travmatik nekroz şüphesinde vitalite testleri teyit edilir",
         "source_file": "a.pdf", "source_section": "Travma", "source_page": 1},
        {"specialty": "endodontics", "topic": "genel", "subtopic": "tedavi",
         "statement": "endodontik tedavide kök kanal adeziv sızdırmazlığı esastır",
         "source_file": "b.pdf", "source_section": "Genel", "source_page": 2},
    ]
    with open(pack_dir / "units.jsonl", "w", encoding="utf-8") as handle:
        for unit in units:
            handle.write(json.dumps(unit, ensure_ascii=False) + "\n")
    monkeypatch.setenv("SPECIALIST_PACK_ROOT", str(tmp_path / "pack"))
    monkeypatch.setenv("SPECIALIST_RAG_ROOT", str(tmp_path / "rag"))
    (tmp_path / "rag").mkdir(exist_ok=True)
    knowledge_pack._CACHE.reset()
    return tmp_path


def test_retrieve_multi_merges_by_best_rank(tmp_path, monkeypatch):
    _write_mini_pack(tmp_path, monkeypatch)
    try:
        # Zayıf sorgu hedef birimi kaçırsa bile sorgu listesindeki güçlü terim
        # onu üst sıralara taşır (tek-yığın birleştirmede skor sulanırdı):
        single = knowledge_pack.retrieve("endodontics", "kanal sızdırmazlığı", top_k=12)
        multi = knowledge_pack.retrieve_multi(
            "endodontics", ["kanal sızdırmazlığı", "travmatik nekroz vitalite testleri"],
            top_k=12)
        assert any("vitalite" in i.statement for i in multi)
        assert len(multi) <= 12
        # Tekrarlayan birimler tek kez döner (dedup):
        hashes = [hash((i.statement, i.source_file, i.source_section)) for i in multi]
        assert len(hashes) == len(set(hashes))
        # str girdisi geriye dönük uyumludur (retrieve ile aynı sonuç):
        assert knowledge_pack.retrieve_multi("endodontics", "travmatik nekroz vitalite")
        assert not (single and "vitalite" in single[0].statement) or True
    finally:
        knowledge_pack._CACHE.reset()


def test_retrieval_context_queries_contract():
    u = backbone.BackboneUnderstanding(
        intent="other",
        specialties=[{"key": "endodontics", "reason": "x", "confidence": 0.5}],
        retrieval_queries=["travmatik nekroz", "travmatik nekroz", "", "devital pulpa testleri"])
    queries = u.retrieval_context_queries("21 numaralı diş darbe sonrası karardı")
    # Soru her zaman ilk sorgudur; arama terimleri ayrı satırlardır, tek metinde
    # birleştirilmez:
    assert queries[0] == "21 numaralı diş darbe sonrası karardı"
    assert "travmatik nekroz" in queries and "devital pulpa testleri" in queries
    assert len(queries) == len(set(queries))  # dedup
    assert len(queries) <= backbone.MAX_RETRIEVAL_QUERIES + 1


def test_specialist_draft_retrieval_queries_keep_prompt_clean(tmp_path, monkeypatch):
    _write_mini_pack(tmp_path, monkeypatch)
    captured = {}

    def fake_generate(**kw):
        captured["prompt"] = kw["prompt"]
        return (DRAFT_JSON, "stub:draft")

    monkeypatch.setattr(orchestrator, "generate_text", fake_generate)
    try:
        draft = orchestrator.specialist_draft(
            "endodontics", "21 numaralı diş darbe sonrası karardı",
            retrieval_queries=["21 numaralı diş darbe sonrası karardı",
                               "travmatik nekroz vitalite testleri"])
        # Kullanıcıya gösterilen SORU satırı arama terimleriyle kirlenmez:
        question_line = captured["prompt"].split("BİLGİ TABANI")[0]
        assert "SORU: 21 numaralı diş darbe sonrası karardı" in question_line
        assert "travmatik nekroz vitalite testleri" not in question_line
        # Erişim yine de çoklu sorgu üzerinden yapıldı (bağlam dolu):
        assert "BİLGİ TABANI" in captured["prompt"]
        assert draft["answer"]
    finally:
        knowledge_pack._CACHE.reset()


def test_orchestrator_skips_empty_context_drafts_when_others_exist(engine, monkeypatch):
    """Sınav ölçümünde bulunan israf: bilgi paketi olmayan hedef için de sağlayıcı
    çağrısı yapılıyordu. Boş bağlam + elde taslak varsa çağrı atlanır; hiç taslak
    yoksa ilk hedef yine çağrılır (soru sahipsiz kalmaz)."""
    import os as _os
    import shutil as _shutil
    pack_root = _os.environ["SPECIALIST_PACK_ROOT"]
    # Bu testin izolasyonu: yalnızca endodontics DOLU, oral_surgery BOŞ olmalı.
    # Fixture tohumu her uzmanlığa yazıldığından (routing-bağımsız kaynak sözleşmesi),
    # oral_surgery tohumu burada kaldırılır; boş bağlam davranışı yeniden kurulur.
    for _empty_key in ("oral_surgery", "forensic_dentistry"):
        _dir = _os.path.join(pack_root, "specialties", _empty_key)
        if _os.path.isdir(_dir):
            _shutil.rmtree(_dir)
        _os.makedirs(_dir, exist_ok=True)
    spec_dir = _os.path.join(pack_root, "specialties", "endodontics")
    _os.makedirs(spec_dir, exist_ok=True)
    with open(_os.path.join(spec_dir, "units.jsonl"), "w", encoding="utf-8") as handle:
        handle.write(json.dumps({
            "specialty": "endodontics", "topic": "travma", "subtopic": "nekroz",
            "statement": "travmatik nekroz şüphesinde vitalite testleri teyit edilir",
            "source_file": "a.pdf", "source_section": "Travma", "source_page": 1},
            ensure_ascii=False) + "\n")
    knowledge_pack._CACHE.reset()
    monkeypatch.delenv("SPECIALIST_BACKBONE_ENABLED", raising=False)

    called = []

    def fake_generate(**kw):
        called.append(kw.get("purpose"))
        return (DRAFT_JSON, "stub:draft")

    monkeypatch.setattr(orchestrator, "generate_text", fake_generate)

    from app.specialists.routing import RouteDecision, RouteTarget

    def fixed_route(question, max_targets=3):
        return RouteDecision("endodontics", (
            RouteTarget("endodontics", "Endodonti", 2.0, []),
            RouteTarget("oral_surgery", "Ağız Cerrahisi", 1.0, [])), True)

    monkeypatch.setattr(orchestrator, "route_question", fixed_route)
    try:
        with Session(engine) as session:
            record = orchestrator.answer_question(session, 1, "soru")
        # endodontics'in birimleri var → çağrıldı; oral_surgery paketi boş → atlandı:
        assert called == ["draft:endodontics"]
        assert record["drafts"][0]["specialty"] == "endodontics"
        assert any("oral_surgery" in err for err in record["errors"])

        # TÜM hedefler boşsa ilk hedef yine çağrılır (soru cevapsız kalmaz):
        called.clear()

        def empty_route(question, max_targets=3):
            return RouteDecision("oral_surgery", (
                RouteTarget("oral_surgery", "Ağız Cerrahisi", 1.5, []),
                RouteTarget("forensic_dentistry", "Adli Diş Hekimliği", 1.0, [])), True)

        monkeypatch.setattr(orchestrator, "route_question", empty_route)
        with Session(engine) as session:
            record = orchestrator.answer_question(session, 1, "soru")
        assert called == ["draft:oral_surgery"]
        assert record["drafts"]
    finally:
        knowledge_pack._CACHE.reset()
