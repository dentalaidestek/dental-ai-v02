#!/usr/bin/env python3
"""Run the 500-case public clinical evaluation set against the specialist motor.

Default mode is a zero-provider-call dry run. Add --execute to invoke the real
specialist orchestrator. Cases are public, de-identified case summaries; only
patient presentation fields are sent to the motor. PMID/DOI/journal/source
metadata and the original article title are never included in the prompt.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
CASES_PATH = ROOT / "evaluation" / "real_clinical_cases" / "cases_500.jsonl"


def _case_to_motor_question(case: dict[str, Any]) -> str:
    """Build a deterministic clinical prompt without source or gold metadata."""
    patient = case.get("patient") or {}
    clinical = case.get("input") or {}
    lines = [
        str(case.get("question") or "").strip(),
        "",
        "YAPILANDIRILMIŞ KLİNİK SUNUM (yalnızca olgu girdisi):",
    ]
    age = patient.get("age_years")
    sex = patient.get("sex")
    if age is not None:
        lines.append(f"Yaş: {age}")
    if sex:
        lines.append(f"Cinsiyet: {sex}")
    labels = (
        ("Başvuru şikayeti", "chief_complaint"),
        ("Mevcut öykü", "history_present_ill"),
        ("Endikasyon / başvuru nedeni", "indications"),
        ("Tıbbi öykü", "medical_history"),
        ("Kullanılan ilaçlar", "medications"),
        ("Alerjiler", "allergies"),
        ("Klinik bulgular", "clinical_findings"),
        ("Görüntüleme bulguları", "imaging_findings"),
    )
    for label, key in labels:
        value = clinical.get(key)
        if isinstance(value, list):
            rendered = "; ".join(str(item).strip() for item in value if str(item).strip())
        else:
            rendered = str(value or "").strip()
        if rendered:
            lines.append(f"{label}: {rendered}")
    return "\n".join(line for line in lines if line is not None).strip()


def load_cases(limit: int) -> list[dict[str, Any]]:
    if not CASES_PATH.is_file():
        raise FileNotFoundError(f"Case set not found: {CASES_PATH}")
    cases = [json.loads(line) for line in CASES_PATH.read_text(encoding="utf-8").splitlines()
             if line.strip()]
    if limit < 1:
        raise ValueError("--max-cases must be at least 1")
    if limit > len(cases):
        raise ValueError(f"--max-cases {limit} exceeds available {len(cases)} cases")
    return cases[:limit]


class _NoPersistenceSession:
    """Minimal read-only session: no test results are written into app databases."""
    def exec(self, _statement):
        class _EmptyResult:
            @staticmethod
            def all():
                return []

            @staticmethod
            def first():
                return None
        return _EmptyResult()

    @staticmethod
    def add(_record):
        return None

    @staticmethod
    def commit():
        return None

    @staticmethod
    def rollback():
        return None


def run_cases(cases: list[dict[str, Any]], *, execute: bool, max_targets: int) -> list[dict]:
    results = []
    if execute:
        if os.getenv("SPECIALIST_AGENTS_ENABLED", "0").strip().lower() not in {"1", "true", "yes", "on"}:
            raise RuntimeError("Set SPECIALIST_AGENTS_ENABLED=1 before --execute.")
        from app.specialists.orchestrator import answer_question
        from app.specialists.clinical_evidence import to_clinical_evidence_bundle

        session = _NoPersistenceSession()
    else:
        answer_question = None
        session = None

    for index, case in enumerate(cases, 1):
        prompt = _case_to_motor_question(case)
        started = time.perf_counter()
        row = {
            "case_id": case["id"],
            "prompt_chars": len(prompt),
            "mode": "motor" if execute else "dry_run",
        }
        if execute:
            try:
                record = answer_question(session, 0, prompt, max_targets=max_targets)
                row.update({
                    "status": "ok",
                    "answer": record.get("final_answer", ""),
                    "specialties": record.get("specialties", []),
                    "errors": record.get("errors", []),
                    "backbone": record.get("backbone", {}),
                    "debate": (record.get("debate") or {}).get("mode", "off"),
                    "challenger": bool(record.get("challenger")),
                    "clinical_evidence_bundle": to_clinical_evidence_bundle(
                        record, question=prompt
                    ),
                    "sources_by_specialist": {
                        draft.get("specialty", "unknown"): draft.get("sources", [])
                        for draft in (record.get("drafts") or [])
                    },
                })
            except Exception as exc:
                row.update({"status": "error", "error": type(exc).__name__})
        else:
            row["status"] = "prepared"
        row["elapsed_ms"] = round((time.perf_counter() - started) * 1000, 1)
        results.append(row)
        print(f"[{index}/{len(cases)}] {case['id']} {row['status']} {row['elapsed_ms']} ms",
              flush=True)
    return results


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--max-cases", type=int, default=10,
                        help="Maximum cases; default 10 to cap unintended provider spend.")
    parser.add_argument("--max-targets", type=int, default=3)
    parser.add_argument("--execute", action="store_true",
                        help="Call configured specialist providers; otherwise do a no-call dry run.")
    parser.add_argument("--confirm-large-run", action="store_true",
                        help="Required with --execute when more than 50 cases are selected.")
    parser.add_argument("--output", type=Path, default=Path("real_clinical_eval_results.jsonl"))
    args = parser.parse_args()
    if not 1 <= args.max_targets <= 3:
        parser.error("--max-targets must be between 1 and 3")
    if args.execute and args.max_cases > 50 and not args.confirm_large_run:
        parser.error("For more than 50 live provider calls, also pass --confirm-large-run.")
    try:
        cases = load_cases(args.max_cases)
        results = run_cases(cases, execute=args.execute, max_targets=args.max_targets)
    except Exception as exc:
        print(f"ERROR: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 2
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("w", encoding="utf-8") as handle:
        for row in results:
            handle.write(json.dumps(row, ensure_ascii=False) + "\n")
    print(json.dumps({
        "total": len(results),
        "ok": sum(r["status"] in {"ok", "prepared"} for r in results),
        "failed": sum(r["status"] == "error" for r in results),
        "mode": "motor" if args.execute else "dry_run",
        "results": str(args.output),
    }, ensure_ascii=False))
    return 1 if any(r["status"] == "error" for r in results) else 0


if __name__ == "__main__":
    raise SystemExit(main())
