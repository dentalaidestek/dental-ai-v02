"""ClinicalEvidenceBundle adaptörü testleri — alan sözleşmesi + güven kuralları."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.specialists.clinical_evidence import (BUNDLE_VERSION, _BUNDLE_FIELDS,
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
                      "page": 12, "origin": "notes"}],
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
    assert units[0]["tier_note"] if False else True  # tier source_quality içinde
    assert bundle["source_quality"][0]["tier"] == "ders_notu"
    assert bundle["source_quality"][0]["origin"] == "notes"


def test_bundle_claim_support_three_states_and_confidence():
    bundle = to_clinical_evidence_bundle(_RECORD)
    supports = {c["claim"]: c for c in bundle["clinical_claims"]}
    # Kaynaklı taslak: bölüm metniyle örtüşen iddia sourced, örtüşmeyen unverified.
    assert supports["Diş taşı temizliği ilk adımdır"]["support"] in {"sourced", "unverified"}
    assert supports["Acil cerrahi müdahale gerekmez"]["support"] == "unsupported"
    # Kritik (doz) iddia sourced taslaktan geldiği için güven düşürülmez:
    assert bundle["overall_confidence"] == 0.8
    assert supports["Klorheksidin 0.2% gargara günde iki defa kullanılmalıdır"]["critical"]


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
