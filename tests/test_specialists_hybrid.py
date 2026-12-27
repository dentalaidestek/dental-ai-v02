"""Hibrit retrieval (madde ③) ve bilgi seviyelendirmesi (madde ⑦) testleri.

Tamamı deterministik; sağlayıcı çağrısı YOKTUR (rezervasyon monkeypatch'i ile
kanıtlanır). Fixture paket tmp_path içinde kurulur; gerçek paket yüklenmez.
"""
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.specialists import embedding, grading, knowledge_pack


@pytest.fixture()
def fixture_pack(tmp_path, monkeypatch):
    """Küçük paket: ders notu + resmi kılavuz + LiteraDENT referans birimleri."""
    pack = tmp_path / "pack_hybrid"
    spec_dir = pack / "specialties" / "endodontics"
    spec_dir.mkdir(parents=True)
    rows = [
        {"specialty": "endodontics", "topic": "kanal tedavisi seans sayısı", "subtopic": "",
         "unit_kind": "treatment",
         "statement": "Kanal tedavisi ortalama iki seans sürer.",
         "details": "Vital pulpalarda tek seans yeterli olabilir.",
         "source_file": "Endodonti/kanal_tedavisi.pdf", "source_section": "seans", "source_page": 3},
        {"specialty": "endodontics", "topic": "kafein", "subtopic": "",
         "unit_kind": "definition",
         "statement": "Kafein günlük yaşamda tüketilen bir uyarıcı maddedir.",
         "details": "",
         "source_file": "Genel/yaşam.pdf", "source_section": "", "source_page": 1},
        {"specialty": "endodontics", "topic": "resmi kılavuz", "subtopic": "",
         "unit_kind": "official_statement",
         "statement": "Resmi kılavuz antibiyotik başlamadan önce kontrolü önerir.",
         "details": "",
         "source_file": "CDC: guideline", "source_section": "", "source_page": None},
        {"specialty": "endodontics", "topic": "literatür", "subtopic": "PMID1",
         "unit_kind": "reference",
         "statement": "Sistematik derleme iki seansın tek seansa üstünlüğünü göstermedi.",
         "details": "Yazarlar: X | Yayın tipi: sistematik derleme | Dayandırdığı kayıtlar:",
         "source_file": "literadent.com/hastalik-kaynaklar", "source_section": "PMID1", "source_page": None},
    ]
    with open(spec_dir / "units.jsonl", "w", encoding="utf-8") as handle:
        for row in rows:
            handle.write(json.dumps(row, ensure_ascii=False) + "\n")
    monkeypatch.setenv("SPECIALIST_PACK_ROOT", str(pack))
    monkeypatch.delenv("SPECIALIST_SEMANTIC_WEIGHT", raising=False)
    knowledge_pack._CACHE.reset()
    embedding.reset_cache()
    grading._SOURCE_TIER_CACHE.clear()
    yield pack
    knowledge_pack._CACHE.reset()
    embedding.reset_cache()
    grading._SOURCE_TIER_CACHE.clear()


def test_embedding_deterministic_and_typo_similarity():
    v1 = embedding.embed("kanal tedavisi kaç seans sürer")
    v2 = embedding.embed("kanal tedavisi kaç seans sürer")
    assert v1 == v2, "embedding aynı metne farklı vektör verdi"
    assert v1 != embedding.embed("tamamen alakasız bir metin")
    # Yazım hatalı sorgu doğru metne, alakasız metinden daha benzer olmalı.
    good = embedding._cosine_sparse(embedding.embed("kanal tedvi kac sans surer hocam"),
                                    embedding.embed("Kanal tedavisi ortalama iki seans sürer."))
    bad = embedding._cosine_sparse(embedding.embed("kanal tedvi kac sans surer hocam"),
                                   embedding.embed("Kafein günlük yaşamda tüketilen bir maddedir."))
    assert good > bad > 0


def test_hybrid_rescues_typo_question(fixture_pack):
    items = knowledge_pack.retrieve("endodontics", "kanal tedvi kac sans surer la?",
                                    top_k=4, include_shared=False)
    assert items, "hibrit retrieval hiçbir sonuç döndürmedi"
    assert any("kanal tedavisi" in (item.statement or "").casefold() for item in items[:3])


def test_semantic_weight_zero_is_deterministic_lexical(fixture_pack, monkeypatch):
    monkeypatch.setenv("SPECIALIST_SEMANTIC_WEIGHT", "0")
    first = knowledge_pack.retrieve("endodontics", "kanal tedvi kac sans surer",
                                    top_k=4, include_shared=False)
    second = knowledge_pack.retrieve("endodontics", "kanal tedvi kac sans surer",
                                     top_k=4, include_shared=False)
    assert first == second, "kaçış kapağı (w=0) deterministik değil"


def test_retrieval_and_routing_make_no_provider_calls(fixture_pack, monkeypatch):
    """Offline katmanlar hiçbir sağlayıcı rezervasyonu yapmaz (maliyet=0 kanıtı)."""
    def _forbidden(*_args, **_kwargs):
        raise AssertionError("offline katmanda sağlayıcı rezervasyon çağrıldı")
    from app.specialists import routing
    monkeypatch.setattr("app.provider_budget.reservation", _forbidden)
    knowledge_pack.retrieve("endodontics", "kanal tedavisi", top_k=6, include_shared=False)
    knowledge_pack.detect_unit_contradictions(
        knowledge_pack.notes_units("endodontics"))
    routing.route_question("kanal tedavisi seans sayısı")


def test_literadent_disease_name_routes_to_surgical_disease(tmp_path, monkeypatch):
    """Disease-name -> PMID -> specialty index is deterministic and provider-free."""
    from app.specialists import routing

    pack = tmp_path / "disease_pack"
    disease_dir = pack / "literadent_references"
    refs_dir = pack / "specialties" / "surgical_disease"
    disease_dir.mkdir(parents=True)
    refs_dir.mkdir(parents=True)
    disease_rows = [
        {"kayit": "Ameloblastoma", "kapsama": "🟡 açık: tanı ölçütleri",
         "kaynaklar": [{"pmid": 123456}]},
        {"kayit": "Odontoma", "kapsama": "✅",
         "kaynaklar": [{"pmid": 654321}]},
    ]
    (disease_dir / "hastalik_dizini.jsonl").write_text(
        "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in disease_rows),
        encoding="utf-8",
    )
    reference_rows = [
        {"subtopic": "PMID123456", "statement": "Ameloblastoma"},
        {"subtopic": "PMID654321", "statement": "Odontoma"},
    ]
    (refs_dir / "units_references.jsonl").write_text(
        "".join(json.dumps(row) + "\n" for row in reference_rows), encoding="utf-8"
    )
    monkeypatch.setenv("SPECIALIST_PACK_ROOT", str(pack))
    knowledge_pack._CACHE.reset()
    routing.reset_disease_name_cache()
    try:
        partial_scores = routing._disease_name_scores("Ameloblastoma tedavisinde yaklaşım")
        assert "surgical_disease" not in partial_scores
        verified_scores = routing._disease_name_scores("Odontoma tedavisinde yaklaşım")
        assert "surgical_disease" in verified_scores
        decision = routing.route_question("Odontoma tedavisinde yaklaşım")
        assert "surgical_disease" in {target.specialty for target in decision.targets}
    finally:
        routing.reset_disease_name_cache()
        knowledge_pack._CACHE.reset()


def test_expert_review_form_has_all_cases_and_no_autofilled_gold_labels():
    root = Path(__file__).resolve().parents[1]
    cases = [json.loads(line) for line in
             (root / "eval/benchmark/cases_multi.jsonl").read_text(encoding="utf-8").splitlines()
             if line.strip()]
    form = [json.loads(line) for line in
            (root / "eval/benchmark/cases_expert_review_form.jsonl").read_text(encoding="utf-8").splitlines()
            if line.strip()]
    assert len(cases) == len(form) == 100
    assert [row["id"] for row in form] == [row["id"] for row in cases]
    for row in form:
        assert row["expert_review"]["expected_answer"] == ""
        assert row["expert_review"]["expected_primary_specialty"] == ""
        assert row["system_output"]["final_answer"] == ""
        assert row["system_output"]["routed_specialties"] == []
        assert row["verdict"] == "" and row["verdict_rationale"] == ""


def test_evidence_tiers_hydrated(fixture_pack):
    items = knowledge_pack.notes_units("endodontics")
    def tier_of(fragment):
        for item in items:
            if fragment in item.statement:
                return item.evidence_tier
        raise AssertionError(f"fixture birimi bulunamadı: {fragment}")
    assert tier_of("Kanal tedavisi ortalama") == "course_notes"
    assert tier_of("Resmi kılavuz") == "official"
    assert tier_of("Sistematik derleme") == "systematic"


def test_grading_rules_and_caps():
    assert grading.tier_rank("official") < grading.tier_rank("systematic") \
        < grading.tier_rank("level_1") < grading.tier_rank("reference") \
        < grading.tier_rank("course_notes")
    assert grading.confidence_cap("official") == 0.95
    assert grading.confidence_cap("course_notes") == 0.65
    assert grading.tier_for_unit(unit_kind="official_statement") == "official"
    assert grading.tier_for_unit(
        source_file="literadent.com/x",
        details="Yayın tipi: meta-analiz · sistematik derleme | X") == "systematic"
    assert grading.tier_for_unit(
        source_file="literadent.com/x", details="Yayın tipi: meta-analiz") == "level_1"
    assert grading.tier_for_unit(
        source_file="literadent.com/x", details="Yayın tipi: olgu sunumu") == "reference"
    assert grading.tier_for_unit(origin="shared") == "reference"
    assert grading.tier_for_unit() == "course_notes"
    assert any("official" in rule for rule in grading.grading_rules())
    assert any("güven tavanı" in rule for rule in grading.grading_rules())


def test_source_tier_precedence_official_beats_notes(fixture_pack):
    tier, rank = grading.resolve_tier_precedence(
        ["Endodonti/kanal_tedavisi.pdf", "CDC: guideline"])
    assert tier == "official" and rank == 1
    tier2, rank2 = grading.resolve_tier_precedence(["Endodonti/kanal_tedavisi.pdf"])
    assert tier2 == "course_notes" and rank2 == 5


def test_detect_unit_contradictions_polarity_and_numeric():
    def item(statement, topic, details=""):
        return knowledge_pack.KnowledgeItem(
            specialty="endodontics", topic=topic, subtopic="", unit_kind="treatment",
            statement=statement, details=details, source_file="x.pdf",
            source_section="", source_page=1, origin="notes")

    conflict = knowledge_pack.detect_unit_contradictions([
        item("İbuprofen diş hekimliğinde ağrı için uygulanır ve etkilidir.", "ağrı kontrolü"),
        item("İbuprofen astım hastalarında kontrendike dir ve önerilmez.", "ağrı kontrolü"),
    ])
    assert conflict and conflict[0]["kind"].startswith("polarity")
    assert conflict[0]["level"] == "knowledge"

    numeric = knowledge_pack.detect_unit_contradictions([
        item("Su floridasyonu çürükleri %25 azaltır.", "floridasyon etkililiği"),
        item("Su floridasyonu çürükleri %50 azaltır.", "floridasyon etkililiği"),
    ])
    assert numeric and numeric[0]["kind"] == "numeric"

    calm = knowledge_pack.detect_unit_contradictions([
        item("Kanal tedavisi iki seans sürer.", "seans sayısı"),
        item("Kafein uyarıcı bir maddedir.", "kafein"),
    ])
    assert calm == []


def test_bundle_merges_knowledge_contradictions_with_level(fixture_pack):
    from app.specialists.clinical_evidence import to_clinical_evidence_bundle
    items = knowledge_pack.notes_units("endodontics")
    conflicts = knowledge_pack.detect_unit_contradictions(items) or [{
        "level": "knowledge", "kind": "numeric",
        "between": [{"file": "a.pdf", "section": "", "page": 1, "origin": "notes"},
                     {"file": "b.pdf", "section": "", "page": 2, "origin": "notes"}],
        "left": "%25 azaltır", "right": "%50 azaltır",
        "shared_terms": ["floridasyon", "çürük", "azaltır"],
        "note": "aynı konuda farklı sayısal değer iddiaları"}]
    record = {
        "question": "Su floridasyonu çürükleri yüzde kaç azaltır?",
        "routed": [{"specialty": "endodontics", "score": 2.0, "reasons": ["anahtar"]}],
        "drafts": [{"specialty": "endodontics", "label": "Endodonti", "answer": "Bilgi paketine göre ...",
                    "key_points": ["Su floridasyonu çürükleri %25 azaltır"],
                    "sources": [{"file": "CDC: guideline", "section": "", "page": None,
                                 "origin": "notes"}],
                    "confidence": 0.7, "caveats": [], "model": "stub:model"}],
        "contradictions": [{"specialties": ["endodontics", "periodontology"],
                            "left": "A", "right": "B", "resolution": "not"}],
        "knowledge_contradictions": conflicts,
        "final_answer": "...",
        "specialties": ["endodontics"], "errors": [],
        "backbone": {"mode": "deterministic", "model": ""},
    }
    bundle = to_clinical_evidence_bundle(record)
    merged = bundle["inter_specialist_contradictions"]
    levels = {entry.get("level") for entry in merged}
    assert "draft" in levels and "knowledge" in levels
    knowledge_entries = [e for e in merged if e.get("level") == "knowledge"]
    assert knowledge_entries and knowledge_entries[0].get("resolution") == ""
    # Resmi kılavuz dosyası (CDC) kaynaklandığı için ⑦ tavanı resmi seviyeye göre serbest.
    assert bundle["evidence_grading"]["best_tier"] in {"official", "course_notes"}
    assert bundle["evidence_grading"]["confidence_cap"] == (
        0.95 if bundle["evidence_grading"]["best_tier"] == "official" else 0.65)


# ---------------------------------------------------------------------------
# Routing v2 (2026-12-28): hastalık-adı sinyali + 'tanim' yapı sözcüğü
# (surgical_disease kök-neden düzeltmesi — koordinasyon talebi)
# ---------------------------------------------------------------------------

@pytest.fixture()
def real_pack(monkeypatch):
    """Gerçek paket kökü (hastalik_dizini.jsonl + referans birimleriyle)."""
    from pathlib import Path
    root = Path(__file__).resolve().parents[1] / "specialists_knowledge"
    if not root.is_dir():  # pragma: no cover - paketsiz ortamda atlama
        pytest.skip("gerçek paket yok")
    monkeypatch.setenv("SPECIALIST_PACK_ROOT", str(root))
    monkeypatch.delenv("SPECIALIST_SEMANTIC_WEIGHT", raising=False)
    from app.specialists import routing
    routing.reset_disease_name_cache()
    routing.reset_topic_term_cache()
    knowledge_pack._CACHE.reset()
    embedding.reset_cache()
    yield root
    routing.reset_disease_name_cache()
    routing.reset_topic_term_cache()
    knowledge_pack._CACHE.reset()
    embedding.reset_cache()


def test_disease_name_signal_routes_real_disease_names(real_pack):
    """Hastalık dizininde GERÇEK kayıtlı adlar sinyal taşır (uydurma yok):
    'Abfraksiyon (Servikal Non-Kariyöz Lezyon)' → surgical_disease (tek uzmanlık,
    dizin kaydı; PMID 38460485)."""
    from app.specialists.routing import route_question
    decision = route_question("abfraksiyon lezyonu nedir nasil tedavi edilir")
    assert decision.primary == "surgical_disease"
    reasons = decision.targets[0].reasons
    assert any("hastalık adı" in r for r in reasons)


def test_coronary_syndrome_question_stays_surgical_disease(real_pack):
    """Sınav setinden gerçek soru (S...): 'Akut Koroner Sendrom' sorgusu
    surgical_disease'a yönelir (hastalık dizininde bu ad yoktur; sinyal konu-
    teriminden gelir — davranış gerçeği test edilir, neden etiketi iddia edilmez)."""
    from app.specialists.routing import route_question
    decision = route_question(
        "Şu bilgi doğru mu, açıklayın: “Akut Koroner Sendrom, miyokardiyal "
        "iskemi sebebiyle oluşan tüm klinik sendromları kapsar”")
    assert decision.primary == "surgical_disease"


def test_disease_name_signal_anug_stays_periodontology(real_pack):
    from app.specialists.routing import route_question
    decision = route_question("Bak şimdi ANUG nedir yani")
    assert decision.primary == "periodontology"
    reasons = decision.targets[0].reasons
    assert any("hastalık adı" in r for r in reasons)


def test_structural_word_tanim_no_longer_hijacks(real_pack):
    """'Tanım konusunu açıklayın' gibi bağlamsız sorular yanlış uzmanlığa
    sinyal taşıamaz; sahipsiz sorular general_dentistry fallback'ine döner."""
    from app.specialists.routing import route_question
    decision = route_question("Tanım konusunu açıklayın.")
    assert decision.primary == "general_dentistry"
    assert decision.targets[0].reasons == ["net uzmanlık sinyali yok"]


def test_disease_index_absent_falls_back_silently(fixture_pack, monkeypatch):
    """literadent_references yoksa hastalık-adı sinyali sessizce atlanır."""
    from app.specialists import routing
    routing.reset_disease_name_cache()
    index, pmid_map = routing._load_disease_name_index()
    assert index == {} and pmid_map == {}
    routing.reset_disease_name_cache()


def test_disease_name_cache_invalidates_on_root_change(tmp_path, monkeypatch):
    """Kök değişince (SPECIALIST_PACK_ROOT) hastalık indeksi yeniden kurulur."""
    from app.specialists import routing
    pack = tmp_path / "pack_d"
    (pack / "specialties" / "endodontics").mkdir(parents=True)
    (pack / "literadent_references").mkdir()
    with open(pack / "specialties" / "endodontics" / "units_references.jsonl", "w",
              encoding="utf-8") as handle:
        handle.write(json.dumps({"specialty": "endodontics", "topic": "t", "subtopic": "PMID123",
                                 "unit_kind": "reference", "statement": "s",
                                 "source_file": "literadent.com/x"}, ensure_ascii=False) + "\n")
    with open(pack / "literadent_references" / "hastalik_dizini.jsonl", "w",
              encoding="utf-8") as handle:
        handle.write(json.dumps({"kayit": "Hemofili A — Klasik Hemofili",
                                 "kaynaklar": [{"pmid": 123}]}, ensure_ascii=False) + "\n")
    monkeypatch.setenv("SPECIALIST_PACK_ROOT", str(pack))
    routing.reset_disease_name_cache()
    scores = routing._disease_name_scores("hasta hemofili a tanisiyla geldi")
    assert scores and "endodontics" in scores
    # kök değişimi → indeks yeniden kurulur, eski sinyal sızmaz
    empty = tmp_path / "pack_none"
    empty.mkdir()
    monkeypatch.setenv("SPECIALIST_PACK_ROOT", str(empty))
    routing.reset_disease_name_cache()
    scores2 = routing._disease_name_scores("hasta hemofili a tanisiyla geldi")
    assert scores2 == {}
    routing.reset_disease_name_cache()


def test_disease_name_parts_rules():
    from app.specialists.routing import _disease_name_parts
    parts = _disease_name_parts("ANUG — Akut Nekrotizan Ülseratif Gingivitis")
    assert "anug" in parts and "akut nekrotizan ulseratif gingivitis" in parts
    # parantez içi kısaltma ayrı parça: AOT (3 harf, tamamı büyük) kabul edilir
    parts_aot = _disease_name_parts("Adenomatoid Odontojenik Tümör (AOT)")
    assert "aot" in parts_aot and "adenomatoid odontojenik tumor" in parts_aot
    # kısa tekil parçalar atlanır
    assert "yok" not in _disease_name_parts("Kısa — yok")
    assert _disease_name_parts("") == set()
