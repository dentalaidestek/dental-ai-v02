"""Gerçek klinik vaka test seti bütünlük sözleşmeleri.

Kural (eval/benchmark held-out disipliniyle birebir):
1. Vaka GİRDİLERİ repoda; cevap anahtarı (teşhis/tedavi gold'u) ASLA repoda değil.
2. Vaka kayıtlarında teşhis/tedavi alanı bulunamaz (sızıntı denetimi).
3. Gerekli alanlar dolu; 500 vaka; tekil id; PMID'ler tekil.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
CASES_DIR = REPO_ROOT / "evaluation" / "real_clinical_cases"
CASES = CASES_DIR / "cases_500.jsonl"

REQUIRED_INPUT_KEYS = {"chief_complaint", "history_present_ill", "clinical_findings",
                      "imaging_findings", "indications", "medical_history",
                      "medications", "allergies"}
FORBIDDEN_CASE_KEYS = {"gold", "diagnosis", "treatment", "answer", "answer_key", "teşhis", "tedavi"}
LEAK_KEYS = re.compile(r"(?i)(\"(gold|diagnosis|treatment|answer|teşhis|tedavi)\"\s*:)")


def _load():
    assert CASES.is_file(), f"missing {CASES}"
    lines = [l for l in CASES.read_text(encoding="utf-8").splitlines() if l.strip()]
    return [json.loads(l) for l in lines]


def test_exactly_500_unique_cases():
    cases = _load()
    assert len(cases) == 500, f"expected 500 cases, got {len(cases)}"
    ids = [c["id"] for c in cases]
    assert len(set(ids)) == 500, "case ids must be unique"


def test_required_fields_present():
    for c in _load():
        assert c.get("question") and len(c["question"]) >= 60, c["id"]
        assert c.get("title") == "Vaka " + c["id"], c["id"]  # Makale başlığı tanı sızdırabileceği için nötr etiket.
        patient = c.get("patient") or {}
        assert isinstance(patient.get("age_years"), int) and 1 <= patient["age_years"] <= 100, c["id"]
        assert patient.get("sex") in ("M", "F"), c["id"]
        inp = c.get("input") or {}
        assert REQUIRED_INPUT_KEYS <= set(inp.keys()), c["id"]
        assert (inp.get("chief_complaint") or "").strip(), c["id"]
        for k in ("clinical_findings", "imaging_findings"):
            assert isinstance(inp.get(k), list), c["id"]
        src = c.get("source") or {}
        assert src.get("pmid") and str(src["pmid"]).isdigit(), c["id"]
        assert src.get("url", "").startswith("https://pubmed.ncbi.nlm.nih.gov/"), c["id"]


def test_no_answer_material_in_case_records():
    for c in _load():
        blob = json.dumps(c, ensure_ascii=False)
        assert not (FORBIDDEN_CASE_KEYS & set(c.keys())), c["id"]
        assert not (FORBIDDEN_CASE_KEYS & set((c.get("input") or {}).keys())), c["id"]
        assert not LEAK_KEYS.search(blob), f"answer-like key leaked into case {c['id']}"


def test_gold_key_never_committed_to_repo():
    """Cevap anahtarı repoda YOK — eval/benchmark disipliniyle aynı."""
    forbidden_names = ["gold", "answer_key", "answers", "cases_500_gold", "gold_key", "anahtar"]
    for p in CASES_DIR.rglob("*"):
        if p.is_file():
            low = p.name.lower()
            assert not any(f in low for f in forbidden_names), f"gold-like file committed: {p}"


def test_pmids_are_unique_and_well_formed():
    cases = _load()
    pmids = [str(c["source"]["pmid"]) for c in cases]
    assert len(set(pmids)) == len(pmids), "PMIDs must be unique"
    for p in pmids:
        assert 7 <= len(p) <= 9, f"suspicious PMID: {p}"



def test_pubmed_manifest_does_not_overclaim_live_verification():
    manifest_path = CASES_DIR / "source_verification_status_20261228.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    assert manifest["status"] == "NOT_INDEPENDENTLY_VERIFIED"
    assert manifest["pubmed_live_verification"]["status"] == "NOT_REPRODUCED"
    assert manifest["pubmed_live_verification"]["pmid_existence"] is None
    assert manifest["structural_checks_performed_in_this_work"]["case_count"] == 500
    assert not (CASES_DIR / "source_verification_20261229.json").exists()


def test_target_diagnosis_terms_do_not_leak_into_case_presentation():
    """Known past diagnoses remain in medical history; target presentation stays observational."""
    patterns = [
        re.compile(term, re.I) for term in (
            r"ameloblastom|ameloblastoma",
            r"keratokist|keratocyst|odontojenik keratokist",
            r"radiküler kist|radicular cyst|periapical cyst",
            r"dentigeröz kist|dentigerous cyst|foliküler kist",
            r"granülom|granuloma",
            r"karsinom|carcinoma|skuamöz hücreli",
            r"sarkom|sarcoma",
            r"osteomiyelit|osteomyelitis",
            r"miksoma|myxoma",
            r"ankiloz|ankylosis",
            r"rezorpsiyon|resorption",
            r"mukormikoz|mucormycosis",
            r"amelogenezis imperfekta|amelogenesis imperfecta",
            r"dentinogenezis imperfekta|dentinogenesis imperfecta",
            r"periimplantitis|peri-implantitis",
            r"fibröz displazi|fibrous dysplasia",
            r"mukoepidermoid karsinom|mucoepidermoid carcinoma",
            r"santral dev hücreli granülom|central giant cell granuloma",
        )
    ]
    presentation_fields = (
        "question", "chief_complaint", "history_present_ill",
        "clinical_findings", "imaging_findings", "indications",
    )
    for case in _load():
        clinical = case.get("input") or {}
        chunks = [case.get("question") or ""]
        for key in presentation_fields[1:]:
            value = clinical.get(key)
            chunks.extend(value if isinstance(value, list) else [value or ""])
        presentation = " ".join(str(chunk) for chunk in chunks)
        for pattern in patterns:
            assert not pattern.search(presentation), (
                f"possible diagnosis leakage in {case['id']}: {pattern.pattern}"
            )

if __name__ == "__main__":
    for fn in (
        test_exactly_500_unique_cases,
        test_required_fields_present,
        test_no_answer_material_in_case_records,
        test_gold_key_never_committed_to_repo,
        test_pmids_are_unique_and_well_formed,
        test_pubmed_manifest_does_not_overclaim_live_verification,
        test_target_diagnosis_terms_do_not_leak_into_case_presentation,
    ):
        fn()
        print("PASS", fn.__name__)
    print("all real-clinical-cases integrity tests passed")
