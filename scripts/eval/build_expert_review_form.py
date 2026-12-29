#!/usr/bin/env python3
"""Uzman değerlendirme formu üretici (koordinasyon talebi, 27.12.2026).

eval/benchmark/cases_multi.jsonl'deki 100 çok-uzmanlık vakasından, hekim/uzman
tarafından DOLDURULACAK boş değerlendirme şablonu üretir. Kural:

- Hiçbir alan OTOMATİK doldurulmaz; sentetik etiket gold-standard DEĞİLDİR.
- `expert_review` alanları uzman tarafından elle doldurulur (beklenen uzmanlık,
  beklenen yanıt, ayırıcı tanı, aciliyet, kırmızı bayraklar, dayanak kılavuz…).
- `system_output` alanları, canlı koşu yapıldığında sistemin gerçek çıktısıyla
  doldurulur (routed uzmanlıklar, final yanıt, kaynaklar, güven).
- `verdict` uzman tarafından yazılır: correct | partially_correct |
  incorrect | unsafe (+ serbest gerekçe).

Üretim deterministiktir: python scripts/eval/build_expert_review_form.py
"""
from __future__ import annotations

import json
import os
import sys

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
CASES = os.path.join(REPO, "eval", "benchmark", "cases_multi.jsonl")
OUT = os.path.join(REPO, "eval", "benchmark", "cases_expert_review_form.jsonl")

_EMPTY_EXPERT_REVIEW = {
    "reviewer_specialty": "",
    "reviewed_at": "",
    "expected_primary_specialty": "",
    "expected_specialties": [],
    "expected_answer": "",
    "key_findings": [],
    "differential_diagnosis": [],
    "urgency": "",
    "red_flags": [],
    "patient_safety_notes": "",
    "source_guideline": "",
    "confidence": None,
}

_EMPTY_SYSTEM_OUTPUT = {
    "routed_specialties": [],
    "primary": "",
    "final_answer": "",
    "cited_sources": [],
    "overall_confidence": None,
}


def main() -> int:
    with open(CASES, encoding="utf-8") as handle:
        cases = [json.loads(line) for line in handle if line.strip()]
    rows = []
    for case in cases:
        rows.append({
            "id": case["id"],
            "title": case.get("title", ""),
            "question": case.get("question", ""),
            "expert_review": dict(_EMPTY_EXPERT_REVIEW),
            "system_output": dict(_EMPTY_SYSTEM_OUTPUT),
            "verdict": "",
            "verdict_rationale": "",
        })
    with open(OUT, "w", encoding="utf-8") as handle:
        for row in rows:
            handle.write(json.dumps(row, ensure_ascii=False) + "\n")
    print(f"{len(rows)} vaka için boş uzman değerlendirme formu: {OUT}")
    print("Hiçbir alan otomatik doldurulmadı — sentetik etiket gold standard DEĞİLDİR.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
