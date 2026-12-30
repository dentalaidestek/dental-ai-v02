#!/usr/bin/env python3
"""[AI-MOTOR 00] Unified Clinical Engine — bağımsız shadow test harness (CLI).

Aynı anonim/sentetik vaka için eski klinik analiz, mevcut Claude final review,
görsel motor çıktısı, uzman ajanları ve yeni orkestratörü YAN YANA koşar:
sonuçlar kullanıcıya sunulmadan önce karşılaştırılır.

GÜVENLİK:
- Hasta dosyası, diş şeması, tedavi planı ve production API'lerine YAZMA YOKTUR.
- DB'ye, kuyruğa, `uploads/` dizinine dokunmaz; yalnız `--out` yoluna rapor yazar.
- `app.main` (FastAPI uygulaması) IMPORT EDİLMEZ; provider_bütçesi/queue devre dışı.
- Varsayılan mod OFFLINE'dir: sağlayıcı çağrısı yapılmaz, fixture kaynaklı deterministik
  stub'lar kullanılır. `--live` yalnız açık istemle ve GEMINI_API_KEY varsa çalışır.
- Feature flag (DENTAL_UNIFIED_ENGINE_ENABLED) bu harness'ta değişmez; production
  akışı etkilenmez.

Kullanım:
  python scripts/unified_engine_shadow.py --case tests/fixtures/unified_engine_case.json
  python scripts/unified_engine_shadow.py --case <case.json> --legacy <legacy.json> --out artifacts/unified_engine/rapor.json
  python scripts/unified_engine_shadow.py --case <case.json> --live   # ağa çıkar; anahtar gerekir
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from app.clinical_evidence_bundle import (  # noqa: E402
    AssessmentStatus,
    ClinicalEvidenceBundle,
    EncounterContext,
    PatientContext,
    bundle_json_schema,
    parse_bundle,
)
from app.unified_engine_adapters import (  # noqa: E402
    from_claude_review,
    from_legacy_analysis,
    from_voice_exam,
    from_vision_payload,
    literature_from_references,
    specialties_from_route,
)
from app.unified_clinical_engine import (  # noqa: E402
    UnifiedClinicalEngine,
    run_shadow,
    unified_engine_enabled,
)

DEFAULT_OUT_DIR = REPO_ROOT / "artifacts" / "unified_engine"


def _load_json(path: str | None) -> dict | None:
    if not path:
        return None
    with open(path, "r", encoding="utf-8") as handle:
        return json.load(handle)


def build_bundle_from_case(case: dict) -> ClinicalEvidenceBundle:
    """Vaka fixture'ını adaptörlerle bundle'a çevirir (yalnız okuma, yazma yok)."""
    facts, patient = from_voice_exam(
        case.get("voice_context"),
        approved_fields=case.get("approved_fields"),
    )
    vision = from_vision_payload(case.get("vision_payload"))
    literature = literature_from_references(case.get("references"))
    return parse_bundle({
        "encounter": {
            "case_ref": case.get("case_ref", "case-anonim"),
            "data_version": int(case.get("data_version", 1)),
            "specialty_context": specialties_from_route(case.get("route")),
        },
        "facts": [fact.model_dump(mode="json") for fact in facts],
        "patient": patient.model_dump(mode="json"),
        "vision": [item.model_dump(mode="json") for item in vision],
        "literature": [item.model_dump(mode="json") for item in literature],
    })


def _offline_specialist(literature_passages: list[tuple[str, str]]):
    """Deterministik OFFLINE uzman stub'ı: kanıtı fixture pasajından birebir alır.

    Bu bir KLİNİK PERFORMANS İDDİASI DEĞİLDİR; sadece zincirin uçtan uca çalıştığını
    ve ankorlama kurallarının uygulandığını gösterir.
    """

    def ask(prompt: str, schema: dict) -> dict:
        if not literature_passages:
            return {
                "status": "abstain",
                "summary": "OFFLINE stub: kaynak yok; motor uzak duruyor (abstain).",
                "evidence": [], "questions": [], "uncertainties": [], "contradictions": [],
            }
        source_id, passage = literature_passages[0]
        return {
            "status": "support",
            "summary": (
                "OFFLINE stub sentezi: doğrulanmış olgularla pasaj arasında kavramsal "
                "örtüşme varsa hekim incelemesine sunulur."
            ),
            "evidence": [{"source_id": source_id, "source_quote": passage, "note": "offline stub"}],
            "supported_fact_ids": [],
            "questions": ["OFFLINE stub: hekim netleştirme sorusu (üretim değil)."],
            "uncertainties": ["OFFLINE stub: doğrulanmamış yönler listelendi."],
            "contradictions": [],
        }

    return ask


def _live_ask(prompt: str, schema: dict) -> dict:
    """Canlı uzman ajanı: mevcut klinik LLM sağlayıcısını (Gemini) kullanır.

    Not: ask_ai zaten redact_direct_identifiers + provider_budget.reservation +
    xray_trace kullanır; ikinci bir bütçe katmanı kurulmaz. Hata halinde abstain döner.
    """
    from app.ai_provider import ask_ai

    text = ask_ai(prompt, response_schema=schema)
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        stripped = text.strip()
        if stripped.startswith("{") and stripped.endswith("}"):
            return json.loads(stripped)
        return {"status": "abstain", "summary": "Canlı yanıtı şema çözümlenemedi; abstain."}


def _live_retrieve(query: str) -> dict:
    from app.voice_exam_research import retrieve

    return retrieve(query)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="DentalAI unified engine shadow harness")
    parser.add_argument("--case", required=True, help="Anonim/sentetik vaka JSON'u")
    parser.add_argument("--legacy", help="Eski klinik analiz sonucu JSON'u (opsiyonel)")
    parser.add_argument("--claude", help="Claude final review çıktısı JSON'u (opsiyonel)")
    parser.add_argument("--out", help="Rapor yazma yolu (varsayılan artifacts/unified_engine/)")
    parser.add_argument("--live", action="store_true", help="Gerçek sağlayıcılarla koş (ağ + anahtar gerekir)")
    args = parser.parse_args(argv)

    case = _load_json(args.case) or {}
    legacy_result = _load_json(args.legacy) or case.get("legacy_result")
    claude_review = _load_json(args.claude) or case.get("claude_review")
    live = bool(args.live)

    bundle = build_bundle_from_case(case)
    mode = "offline"
    if live:
        if not os.getenv("GEMINI_API_KEY"):
            print("HATA: --live için GEMINI_API_KEY gerekir; offline modda koşun.", file=sys.stderr)
            return 2
        mode = "live"

    if live:
        engine = UnifiedClinicalEngine(retrieve_fn=_live_retrieve, ask_fn=_live_ask)
    else:
        passages = [
            (item.source_id, passage)
            for item in bundle.literature
            if item.usable_for_clinical_use
            for passage in item.passages
        ]
        engine = UnifiedClinicalEngine(ask_fn=_offline_specialist(passages))

    report = run_shadow(
        bundle,
        legacy_result=legacy_result,
        claude_review=claude_review,
        route=case.get("route"),
        engine=engine,
    )

    report_bundle: ClinicalEvidenceBundle = report.pop("bundle")
    out_path = Path(args.out) if args.out else (DEFAULT_OUT_DIR / f"{bundle.encounter.case_ref}.shadow-report.json")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as handle:
        json.dump({
            "mode": mode,
            "feature_flag_enabled": unified_engine_enabled(),
            "schema_version": bundle_json_schema()["schema_version"],
            "comparison": report,
            "bundle": report_bundle.model_dump(mode="json", exclude_none=True),
        }, handle, ensure_ascii=False, indent=2)

    unified = report["unified"]
    trace = report["unified_resource_trace"]
    print(f"[shadow] mod={mode} vaka={report['case_ref']} data_version={report['data_version']}")
    print(f"[shadow] eski akış: status={report['legacy']['status']} aday={report['legacy']['candidate_count']} kaynak={report['legacy']['source_count']}")
    print(f"[shadow] claude   : status={report['claude']['status']} aday={report['claude']['candidate_count']} kaynak={report['claude']['source_count']}")
    print(f"[shadow] birleşik : status={unified['status']} aday={unified['candidate_count']} kaynak={unified['source_count']}")
    print(f"[shadow] iz: sağlayıcı çağrısı={len(trace['calls'])} retrieval_ms={trace.get('retrieval_ms')} toplam_ms={trace.get('total_latency_ms')}")
    print(f"[shadow] hekim onayı zorunlu: {unified['physician_review_required']}")
    print(f"[shadow] rapor: {out_path}")
    print("[shadow] YAZMA YOK: DB, hasta dosyası, diş şeması ve tedavi planı değişmedi.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
