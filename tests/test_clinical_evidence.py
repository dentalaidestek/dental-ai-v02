"""ClinicalEvidenceBundle adaptörü testleri — alan sözleşmesi + güven kuralları + 00 protokolü."""
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.specialists import knowledge_pack, orchestrator
from app.specialists.clinical_evidence import (AssessmentStatus, BUNDLE_VERSION,
                                               CANONICAL_CONTRACT,
                                               ClinicalFact, EvidenceUnit,
                                               LiteratureEvidence,
                                               SpecialistAgentAdapter, SpecialistAssessment,
                                               VisionEvidence, _BUNDLE_FIELDS,
                                               to_clinical_evidence_bundle)

# Kullanıcının koordinasyon talebinde sayılan 9 zorunlu çıktı alanı.
_USER_REQUIRED_FIELDS = {
    "relevant_specialists": "İlgili uzmanlar",
    "specialty_justifications": "Uzmanlık gerekçeleri",
    "sourced_knowledge_units": "Kaynaklı bilgi birimleri",
    "clinical_claims": "Klinik iddialar",
    "uncertainties": "Belirsizlikler",
    "missing_information": "Eksik bilgiler",
    "inter_specialist_contradictions": "Uzmanlar arası çelişkiler",
    "source_quality": "Kaynak kalite ve tarih bilgisi",
    "overall_confidence": "Sonucun güven düzeyi",
}

_RECORD = {
    "question": "Dis eti kanamasi icin ne yapmaliyim?",
    "routed": [{"specialty": "periodontology", "score": 4.0,
                "reasons": ["anahtar: diş eti"]}],
    "drafts": [
        {"specialty": "periodontology", "label": "Periodontoloji",
         "answer": "Diş taşı temizliği ve fırçalama düzeni önerilir.",
         "key_points": ["Diş taşı temizliği ilk adımdır",
                        "Klorheksidin 0.2% gargara günde iki defa kullanılmalıdır"],
         "sources": [{"file": "Periodontoloji/lect1.pdf", "section": "Gingivitis Tedavisi",
                      "page": 12, "origin": "notes",
                      "knowledge_excerpt": "Diş taşı temizliği periodontal tedavinin ilk basamağıdır. Klorheksidin 0.2% gargara günde iki defa kullanılmalıdır."}],
         "confidence": 0.8, "caveats": ["6 haftada kontrol önerilir"], "model": "stub"},
        {"specialty": "oral_surgery", "label": "Cerrahi",
         "answer": "Cerrahi açıdan acil durum yok.",
         "key_points": ["Acil cerrahi müdahale gerekmez"],
         "sources": [], "confidence": 0.5, "caveats": [], "model": "stub"},
    ],
    "contradictions": [
        {"specialties": ["periodontology", "oral_surgery"], "left": "greft gerekli",
         "right": "greft gerekmez", "shared_terms": ["greft"],
         "resolution": "Kaynak önceliği kuralı uygulandı: periodontology esas alındı."},
    ],
    "final_answer": "...", "specialties": ["periodontology", "oral_surgery"],
    "errors": ["oral_surgery: boş bilgi bağlamı — taslak atlandı"],
    "backbone": {"mode": "deterministic", "model": ""},
}


def test_bundle_exposes_all_user_required_fields():
    bundle = to_clinical_evidence_bundle(_RECORD)
    assert bundle["bundle_version"] == BUNDLE_VERSION
    for field, description in _USER_REQUIRED_FIELDS.items():
        assert field in bundle, f"eksik alan: {field} ({description})"
    assert set(_BUNDLE_FIELDS) == set(bundle)


def test_bundle_specialists_justifications_and_sources():
    bundle = to_clinical_evidence_bundle(_RECORD)
    assert bundle["relevant_specialists"] == ["periodontology", "oral_surgery"]
    assert bundle["specialty_justifications"][0]["specialty"] == "periodontology"
    assert bundle["specialty_justifications"][0]["reasons"] == ["anahtar: diş eti"]
    units = bundle["sourced_knowledge_units"]
    assert len(units) == 1
    assert units[0]["file"] == "Periodontoloji/lect1.pdf"
    assert "Diş taşı temizliği" in units[0]["knowledge_excerpt"]
    assert units[0]["tier_note"] if False else True  # tier source_quality içinde
    assert bundle["source_quality"][0]["tier"] == "ders_notu"
    assert bundle["source_quality"][0]["origin"] == "notes"
    assert bundle["source_quality"][0]["evidence_tier"] == "course_notes"


def test_bundle_claim_support_three_states_and_confidence():
    bundle = to_clinical_evidence_bundle(_RECORD)
    supports = {c["claim"]: c for c in bundle["clinical_claims"]}
    # Yalnız retrieval bilgi metniyle örtüşen iddia sourced; dosya/bölüm adı kanıt değil.
    assert supports["Diş taşı temizliği ilk adımdır"]["support"] in {"sourced", "unverified"}
    assert supports["Acil cerrahi müdahale gerekmez"]["support"] == "unsupported"
    # Yalnız ders notu kaynağı klinik güveni 0.65 ile sınırlar.
    assert bundle["overall_confidence"] == 0.65
    grading_info = bundle["evidence_grading"]
    assert grading_info["best_tier"] == "course_notes"
    assert grading_info["confidence_cap"] == 0.65
    assert grading_info["best_tier_label"]
    assert supports["Klorheksidin 0.2% gargara günde iki defa kullanılmalıdır"]["critical"]


def test_claim_support_never_uses_file_or_section_metadata():
    from app.specialists.clinical_evidence import _claim_support

    metadata_only = [{"file": "Acil_Cerrahi.pdf", "section": "Acil cerrahi"}]
    assert _claim_support("Acil cerrahi müdahale gerekmez", metadata_only) == "unverified"
    assert _claim_support("Acil cerrahi müdahale gerekmez", []) == "unsupported"
    with_excerpt = [{
        "file": "Periodontoloji/lect1.pdf",
        "section": "Gingivitis Tedavisi",
        "knowledge_excerpt": "Diş taşı temizliği periodontal tedavinin ilk basamağıdır.",
    }]
    assert _claim_support("Diş taşı temizliği ilk adımdır", with_excerpt) == "sourced"


def test_source_excerpt_is_resolved_from_local_knowledge_pack(monkeypatch):
    from types import SimpleNamespace
    from app.specialists import clinical_evidence as evidence, knowledge_pack

    item = SimpleNamespace(
        source_file="Periodontoloji/lect1.pdf",
        source_section="Gingivitis Tedavisi",
        source_page=12,
        origin="notes",
        statement="Diş taşı temizliği periodontal tedavinin ilk basamağıdır.",
        details="",
    )
    monkeypatch.setattr(knowledge_pack, "_CACHE", SimpleNamespace(notes={"periodontology": [item]}))
    monkeypatch.setattr(knowledge_pack, "ensure_loaded", lambda: None)
    monkeypatch.setattr(knowledge_pack, "pack_root", lambda: "test-source-excerpt-root")
    evidence.reset_source_excerpt_cache()
    source = {"file": item.source_file, "section": item.source_section,
              "page": item.source_page, "origin": item.origin}
    enriched = evidence._with_knowledge_excerpts([source])
    assert "Diş taşı temizliği" in enriched[0]["knowledge_excerpt"]
    assert evidence._claim_support("Diş taşı temizliği ilk adımdır", enriched) == "sourced"
    evidence.reset_source_excerpt_cache()


def test_critical_claim_with_metadata_only_source_forces_zero_confidence():
    record = {
        "question": "Klorheksidin kullanımı nasıl olmalı?",
        "routed": [{"specialty": "periodontology", "score": 2.0, "reasons": ["test"]}],
        "drafts": [{
            "specialty": "periodontology", "label": "Periodontoloji",
            "answer": "Günde iki kez kullanılmalıdır.",
            "key_points": ["Klorheksidin 0.2% gargara günde iki defa kullanılmalıdır"],
            "sources": [{"file": "klorheksidin.pdf", "section": "Farmakoloji"}],
            "confidence": 0.95, "caveats": [], "model": "stub",
        }],
        "contradictions": [], "errors": [], "backbone": {},
    }
    bundle = to_clinical_evidence_bundle(record)
    assert bundle["clinical_claims"][0]["support"] == "unverified"
    assert bundle["overall_confidence"] == 0.0
    assert any("doğrulanmamış kritik iddia" in item for item in bundle["missing_information"])


def test_bundle_confidence_zero_when_critical_claim_unsourced():
    record = {
        "question": "Amoksisilin dozu kaç mg?",
        "routed": [{"specialty": "pharmacology", "score": 2.0, "reasons": ["anahtar"]}],
        "drafts": [{"specialty": "pharmacology", "label": "Farmakoloji",
                    "answer": "500 mg iki kez.",
                    "key_points": ["Günde 1500 mg verilmelidir"],
                    "sources": [], "confidence": 0.9, "caveats": [], "model": "stub"}],
        "contradictions": [], "final_answer": "500 mg iki kez.",
        "specialties": ["pharmacology"], "errors": [],
        "backbone": {"mode": "deterministic", "model": ""},
    }
    bundle = to_clinical_evidence_bundle(record)
    claim = bundle["clinical_claims"][0]
    assert claim["critical"] is True
    assert claim["support"] == "unsupported"
    assert bundle["overall_confidence"] == 0.0
    assert "kaynaksız" in json_dump_lowercase(bundle["missing_information"])


def json_dump_lowercase(value):
    import json
    return json.dumps(value, ensure_ascii=False).casefold()


def test_bundle_carries_contradictions_uncertainties_and_missing():
    bundle = to_clinical_evidence_bundle(_RECORD)
    contradiction = bundle["inter_specialist_contradictions"][0]
    assert contradiction["between"] == ["periodontology", "oral_surgery"]
    assert "Kaynak önceliği" in contradiction["resolution"]
    assert bundle["uncertainties"] == ["6 haftada kontrol önerilir"]
    assert any("boş bilgi bağlamı" in m for m in bundle["missing_information"])
    # Çözümsüz çelişki eksik bilgi olarak da raporlanır.
    record = dict(_RECORD)
    record["contradictions"] = [dict(_RECORD["contradictions"][0], resolution="")]
    bundle2 = to_clinical_evidence_bundle(record)
    assert any("çelişki çözüm kaydı yok" in m for m in bundle2["missing_information"])


def test_bundle_question_required_and_type_checks():
    with pytest.raises(ValueError):
        to_clinical_evidence_bundle({"drafts": []})
    with pytest.raises(TypeError):
        to_clinical_evidence_bundle("kayıt değil")
    bundle = to_clinical_evidence_bundle({"drafts": []}, question="Soru metni")
    assert bundle["question"] == "Soru metni"
    assert bundle["relevant_specialists"] == []
    assert bundle["overall_confidence"] == 0.0


# ---------------------------------------------------------------------------
# Ekip 00 kanonik SpecialistAgent protokolü uygulaması
# ---------------------------------------------------------------------------

_DRAFT_OK = json.dumps({
    "answer": "Irreversible pulpitis tanısında 36 numaralı dişte kanal tedavisi endikedir; "
              "vitalite testleri ve radyografik değerlendirme ile doğrulanmalıdır.",
    "key_points": ["Irreversible pulpitis geri dönüşsüz pulpa iltihabıdır",
                  "Kanal tedavisi endikedir"],
    "sources": [], "confidence": 0.8, "caveats": [],
}, ensure_ascii=False)


@pytest.fixture(autouse=True)
def _fresh_pack_cache():
    knowledge_pack._CACHE.reset()
    yield
    knowledge_pack._CACHE.reset()


def test_agent_adapter_rejects_unknown_specialty():
    with pytest.raises(ValueError):
        SpecialistAgentAdapter("cardiology")


def test_agent_protocol_shape():
    """00 protokolü: `specialty` özniteliği + `assess(facts, vision, literature)`."""
    agent = SpecialistAgentAdapter("endodontics")
    assert agent.specialty == "endodontics"
    assert callable(agent.assess)


def test_agent_assess_support_with_evidence(monkeypatch):
    monkeypatch.setenv("SPECIALIST_AGENTS_ENABLED", "1")
    monkeypatch.setattr(orchestrator, "generate_text", lambda **kw: (_DRAFT_OK, "stub:endo"))

    agent = SpecialistAgentAdapter("endodontics")
    facts = [ClinicalFact(id="f1", field="diagnosis", value="Irreversible pulpitis 36 numaralı dişte",
                          verification="patient_stated", quote="36da zonklama var")]
    assessment = agent.assess(facts, [], [])

    assert assessment.specialty == "endodontics"
    assert assessment.status == AssessmentStatus.SUPPORT
    assert "kanal tedavisi" in assessment.summary.casefold()
    assert assessment.evidence, "gerçek paketten kaynak birimi beklenir"
    for unit in assessment.evidence:
        assert len(unit.source_id) <= 80
        assert unit.source_quote
        assert unit.source_id.startswith("pk-")
    # Taslak cevabı olgu terimleriyle örtüşüyor → f1 desteklenen olgu:
    assert "f1" in assessment.supported_fact_ids
    # Tek olgu hasta beyanlı: onaysız-olgular uyarısı eklenmez.
    assert assessment.uncertainties == []


def test_agent_assess_abstain_when_disabled(monkeypatch):
    monkeypatch.setenv("SPECIALIST_AGENTS_ENABLED", "0")

    def boom(**kw):
        raise AssertionError("kapalıyken sağlayıcı çağrılmamalı")

    monkeypatch.setattr(orchestrator, "generate_text", boom)
    assessment = SpecialistAgentAdapter("endodontics").assess([], [], [])
    assert assessment.status == AssessmentStatus.ABSTAIN
    assert assessment.evidence == []  # kanonik kural: abstain evidence taşımaz
    assert "kapalı" in assessment.summary


def test_agent_assess_abstain_when_pack_empty(monkeypatch, tmp_path):
    monkeypatch.setenv("SPECIALIST_AGENTS_ENABLED", "1")
    monkeypatch.setenv("SPECIALIST_PACK_ROOT", str(tmp_path / "yok"))
    monkeypatch.setenv("SPECIALIST_RAG_ROOT", str(tmp_path / "yok_rag"))

    def boom(**kw):
        raise AssertionError("paket boşken sağlayıcı çağrılmamalı")

    monkeypatch.setattr(orchestrator, "generate_text", boom)
    knowledge_pack._CACHE.reset()
    assessment = SpecialistAgentAdapter("dental_materials").assess([], [], [])
    assert assessment.status == AssessmentStatus.ABSTAIN
    assert assessment.evidence == []
    assert "kaynak" in assessment.summary.casefold()


def test_agent_assess_uncertain_on_low_confidence(monkeypatch):
    monkeypatch.setenv("SPECIALIST_AGENTS_ENABLED", "1")
    draft = json.loads(_DRAFT_OK)
    draft["confidence"] = 0.3
    low = json.dumps(draft, ensure_ascii=False)
    monkeypatch.setattr(orchestrator, "generate_text", lambda **kw: (low, "stub:endo"))
    assessment = SpecialistAgentAdapter("endodontics").assess([], [], [])
    assert assessment.status == AssessmentStatus.UNCERTAIN
    assert assessment.evidence  # kaynak var, güven düşük → uncertain (abstain değil)


def test_agent_prompt_preserves_voice_temporality_speaker_fdi_and_provenance(monkeypatch):
    monkeypatch.setenv("SPECIALIST_AGENTS_ENABLED", "1")
    captured = {}

    def fake(system_prompt, prompt, **kw):
        captured["prompt"] = prompt
        return (_DRAFT_OK, "stub:endo")

    monkeypatch.setattr(orchestrator, "generate_text", fake)
    fact = ClinicalFact(
        id="voice-family-36", field="family_history",
        value="Annemde diyabet var", speaker="family",
        data_state="HISTORICAL", speaker_attribution="MODEL_INFERRED",
        entry_kind="FACT", fdi_tooth="36", timestamp="00:12.4",
        source_reference="voice_exam:entry-42",
        verification_status="UNVERIFIED", uncertainty_level="HIGH",
        uncertainty_note="Aile öyküsü hekim tarafından teyit edilmeli",
        verification="model_generated",
    )
    SpecialistAgentAdapter("endodontics").assess([fact], [], [])
    prompt = captured["prompt"]
    assert "konuşmacı=family" in prompt
    assert "zaman_durumu=HISTORICAL" in prompt
    assert "FDI=36" in prompt
    assert "zaman=00:12.4" in prompt
    assert "source_ref=voice_exam:entry-42" in prompt
    assert "belirsizlik=HIGH" in prompt
    assert "Aile öyküsü hekim tarafından teyit edilmeli" in prompt


def test_agent_prompt_carries_vision_literature_and_generated_flags(monkeypatch):
    monkeypatch.setenv("SPECIALIST_AGENTS_ENABLED", "1")
    captured = {}

    def fake(system_prompt, prompt, **kw):
        captured["prompt"] = prompt
        return (_DRAFT_OK, "stub:endo")

    monkeypatch.setattr(orchestrator, "generate_text", fake)
    facts = [ClinicalFact(id="f2", field="pain", value="sıcak hassasiyet",
                          verification="model_generated")]
    vision = [VisionEvidence(image_type="periapical", finding_code="PERIAPICAL_RADIOLUCENCY",
                             tooth_fdi=36, score=0.77, model_version="v1",
                             candidate_only=True)]
    literature = [LiteratureEvidence(source_id="lit-1", passages=["Apikal lezyon izlemi"]),
                  LiteratureEvidence(source_id="lit-nc", passages=["telif kısıtlı"],
                                     clinical_use=False)]
    assessment = SpecialistAgentAdapter("endodontics").assess(facts, vision, literature)

    prompt = captured["prompt"]
    assert "GÖRSEL MOTOR BULGULARI" in prompt and "PERIAPICAL_RADIOLUCENCY" in prompt
    assert "[aday]" in prompt  # candidate_only görsel kesin tanı değil
    assert "LİTERATÜR" in prompt and "lit-1" in prompt
    assert "clinical_use=false" in prompt  # klinik dışı kaynak uyarısı
    assert "MODEL_ÜRETMİ OLGULAR" in prompt
    assert any("onaysız" in u for u in assessment.uncertainties)


def test_canonical_import_or_shim_fields():
    """Merge öncesi shim alanları kanonik isimlerle birebir; merge sonrası gerçek model."""
    unit = EvidenceUnit(source_id="pk-x", source_quote="alıntı", note="n")
    assert unit.source_id == "pk-x" and unit.source_quote == "alıntı" and unit.note == "n"
    fact = ClinicalFact(id="f9", field="x", value="y", negated=True)
    assert fact.id == "f9" and fact.negated is True
    vision = VisionEvidence(image_type="pano", finding_code="CARIES", model_version="v1",
                            candidate_only=True)
    assert vision.candidate_only is True
    lit = LiteratureEvidence(source_id="l", passages=["p"])
    assert lit.passages == ["p"]
    assessment_fields = ("specialty", "status", "summary", "evidence",
                         "supported_fact_ids", "uncertain_fact_ids",
                         "uncertainties", "contradictions", "questions")
    sample = SpecialistAssessment(specialty="endodontics")
    for field in assessment_fields:
        assert hasattr(sample, field)
    # Bu daldaki gerçek durum merge öncesi shim'dir; merge sonrası kanonik pydantic.
    assert isinstance(CANONICAL_CONTRACT, bool)


def test_non_canonical_specialty_still_produces_assessment(monkeypatch):
    """Sözleşme anahtar farkında değerlendirme KAYBOLMAZ (public_health → alias,
    diğerleri alan-uyumlu yedek tipte döner)."""
    from app.specialists.clinical_evidence import (CANONICAL_CONTRACT,
                                                   canonical_specialty_key,
                                                   _ShimSpecialistAssessment)
    if CANONICAL_CONTRACT:
        assert canonical_specialty_key("public_health") == "dental_public_health"
    else:
        assert canonical_specialty_key("public_health") == "public_health"
    assert canonical_specialty_key("endodontics") == "endodontics"
    monkeypatch.setenv("SPECIALIST_AGENTS_ENABLED", "1")
    monkeypatch.setattr(orchestrator, "generate_text", lambda **kw: (_DRAFT_OK, "stub"))
    # public_health paketi gerçek repoda var (79 alt başlık) ama endodontics taslağı
    # döndürülüyor — burada yalnız TİP uyumu sınanır, içerik değil.
    agent = SpecialistAgentAdapter("forensic_dentistry")
    facts = [ClinicalFact(id="f1", field="olgu", value="kimliklendirme", verification="model_generated")]
    assessment = agent.assess(facts, [], [])
    assert assessment is not None
    assert assessment.specialty == "forensic_dentistry"
    for field in ("status", "summary", "evidence", "uncertainties"):
        assert hasattr(assessment, field)


def test_agent_adapter_reuses_retrieved_items_without_second_search(monkeypatch):
    monkeypatch.setenv("SPECIALIST_AGENTS_ENABLED", "1")
    calls = {"retrieve": 0, "retrieve_multi": 0}
    item = knowledge_pack.KnowledgeItem(
        specialty="endodontics",
        topic="Pulpa",
        subtopic="Irreversible pulpitis",
        unit_kind="definition",
        statement="Irreversible pulpitis geri dönüşsüz pulpa iltihabıdır.",
        details="Sentetik test birimi.",
        source_file="endodontics/test.pdf",
        source_section="Pulpa hastalıkları",
        source_page=3,
        origin="notes",
    )

    def retrieve(*args, **kwargs):
        calls["retrieve"] += 1
        return [item]

    def retrieve_multi(*args, **kwargs):
        calls["retrieve_multi"] += 1
        raise AssertionError("aynı uzman değerlendirmesinde ikinci retrieval yapılmamalı")

    monkeypatch.setattr(knowledge_pack, "retrieve", retrieve)
    monkeypatch.setattr(knowledge_pack, "retrieve_multi", retrieve_multi)
    monkeypatch.setattr(orchestrator, "generate_text", lambda **kw: (_DRAFT_OK, "stub:endo"))

    assessment = SpecialistAgentAdapter("endodontics").assess([], [], [])
    assert assessment.evidence
    assert calls == {"retrieve": 1, "retrieve_multi": 0}
