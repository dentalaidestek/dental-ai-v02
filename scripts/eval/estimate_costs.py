#!/usr/bin/env python3
"""Ölçülmüş maliyet modeli (madde ⑧) — token/call/latency envanteri.

VERİ KAYNAĞI: eval/benchmark/live_results/calls.log (2026-12-26, 333 çağrı).
Bu log case_id taşımadığı için vaka başına ölçüm, live_results.json'daki n=17
vaka üzerinden ortalamadır; tek tek vakaya atfedilmiş kesin maliyet değildir.

Dürüstlük kuralları:
- Sağlayıcı fiyatı verilmezse USD maliyeti null kalır; 0 USD yazılmaz.
- 5 çağrı/soru yalnızca nominal tasarım yoludur (3 uzman + 2 backbone).
  Bu, hard cap veya ölçülmüş çağrı sayısı değildir.
- Gerçek bütçe muhafızı 24 çağrı/run ve en çok 8 soru/run'dır. Tam batch'te
  teorik ortalama tavan 3 çağrı/soru; tek soruluk run'da 24'e kadar çıkabilir.
- Ölçülmüş 333 çağrı / 17 vaka = 19,6 çağrı/vaka; nominal 5 çağrı varsayımını
  aşıyor. Log'da case_id olmadığı için bunun retry/çoklu çağrı dağılımı ayrıca
  enstrümante edilmelidir.
- Offline routing/retrieval/embedding/grading/contradiction katmanları testte
  sağlayıcı çağırmaz; bu katmanların provider token maliyeti 0'dır.

Çıktı: eval/benchmark/live_results/cost_model.json + stdout özeti.
"""
from __future__ import annotations

import argparse
import json
import os
import statistics
import sys

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
CALLS_LOG = os.path.join(REPO, "eval", "benchmark", "live_results", "calls.log")
OUT = os.path.join(REPO, "eval", "benchmark", "live_results", "cost_model.json")

ENVELOPE = {
    "max_targets_per_question": 3,
    "backbone_calls": 2,
    "nominal_calls_per_question": 5,
    "max_calls_per_run": 24,
    "max_questions_per_run": 8,
    "max_calls_per_question_if_single_question_run": 24,
    "max_calls_per_question_if_full_eight_question_batch": 3,
    "live_run_recorded": "2026-12-26 (calls.log; 17-case sample)",
}


def load_calls(path: str) -> list[dict]:
    rows = []
    with open(path, encoding="utf-8") as handle:
        for line in handle:
            line = line.strip()
            if not line:
                continue
            try:
                rows.append(json.loads(line))
            except ValueError:
                continue
    return rows


def summarize_calls(rows: list[dict]) -> dict:
    ok = [r for r in rows if r.get("ok")]
    failed = [r for r in rows if not r.get("ok")]
    prompt = [r["prompt_tok"] for r in ok if "prompt_tok" in r]
    completion = [r["compl_tok"] for r in ok if "compl_tok" in r]
    secs = [r["sec"] for r in ok if "sec" in r]
    p90 = sorted(secs)[int(len(secs) * 0.9)] if secs else 0
    summary = {
        "calls_total": len(rows),
        "calls_ok": len(ok),
        "calls_failed": len(failed),
        "failure_rate": round(len(failed) / len(rows), 4) if rows else 0,
        "failure_kinds": sorted({str(r.get("error") or "unknown") for r in failed}),
        "prompt_tokens": {
            "sum": sum(prompt), "mean": round(statistics.mean(prompt), 1) if prompt else 0,
            "max": max(prompt) if prompt else 0,
        },
        "completion_tokens": {
            "sum": sum(completion), "mean": round(statistics.mean(completion), 1) if completion else 0,
            "max": max(completion) if completion else 0,
        },
        "latency_sec": {
            "mean": round(statistics.mean(secs), 2) if secs else 0,
            "p90": round(p90, 2),
            "max": round(max(secs), 2) if secs else 0,
        },
    }
    summary["tokens_total"] = summary["prompt_tokens"]["sum"] + summary["completion_tokens"]["sum"]
    return summary


def _usd(input_tokens: float, output_tokens: float,
         price_in: float | None, price_out: float | None) -> float | None:
    if price_in is None or price_out is None:
        return None
    return round(input_tokens * price_in / 1_000_000
                 + output_tokens * price_out / 1_000_000, 6)


def cost_table(measured: dict, case_count: int | None,
               price_in: float | None = None,
               price_out: float | None = None) -> dict:
    """Nominal, run-budget, and observed-sample projections.

    price_in/price_out are USD per 1M tokens. If either is missing, all USD
    fields remain null instead of falsely implying zero cost.
    """
    mean_in = measured["prompt_tokens"]["mean"]
    mean_out = measured["completion_tokens"]["mean"]

    def per_question(calls: int) -> dict:
        in_tok, out_tok = mean_in * calls, mean_out * calls
        return {
            "calls": calls,
            "input_tokens": round(in_tok, 1),
            "output_tokens": round(out_tok, 1),
            "cost_usd": _usd(in_tok, out_tok, price_in, price_out),
        }

    nominal = per_question(ENVELOPE["nominal_calls_per_question"])
    batch_cap = per_question(ENVELOPE["max_calls_per_question_if_full_eight_question_batch"])
    single_cap = per_question(ENVELOPE["max_calls_per_question_if_single_question_run"])
    per_1000 = {
        "nominal_5_calls": {
            "input_tokens": round(nominal["input_tokens"] * 1000),
            "output_tokens": round(nominal["output_tokens"] * 1000),
            "cost_usd": _usd(nominal["input_tokens"] * 1000,
                             nominal["output_tokens"] * 1000, price_in, price_out),
        },
        "full_8_question_batch_budget": {
            "input_tokens": round(batch_cap["input_tokens"] * 1000),
            "output_tokens": round(batch_cap["output_tokens"] * 1000),
            "cost_usd": _usd(batch_cap["input_tokens"] * 1000,
                             batch_cap["output_tokens"] * 1000, price_in, price_out),
        },
        "single_question_run_hard_cap": {
            "input_tokens": round(single_cap["input_tokens"] * 1000),
            "output_tokens": round(single_cap["output_tokens"] * 1000),
            "cost_usd": _usd(single_cap["input_tokens"] * 1000,
                             single_cap["output_tokens"] * 1000, price_in, price_out),
        },
    }

    observed = None
    if case_count and case_count > 0:
        observed = {
            "cases": case_count,
            "calls_per_case": round(measured["calls_total"] / case_count, 2),
            "input_tokens_per_case": round(measured["prompt_tokens"]["sum"] / case_count, 1),
            "output_tokens_per_case": round(measured["completion_tokens"]["sum"] / case_count, 1),
            "note": "calls.log case_id taşımıyor; vaka başına ortalama toplam örneklemden türetilmiştir",
        }

    return {
        "price_mode": "provided" if price_in is not None and price_out is not None else "not_provided",
        "price_in_per_1m_usd": price_in,
        "price_out_per_1m_usd": price_out,
        "measured_per_call": {
            "input_tokens": mean_in, "output_tokens": mean_out,
            "cost_usd": _usd(mean_in, mean_out, price_in, price_out),
        },
        "nominal_per_question": nominal,
        "budget_per_question_if_full_batch": batch_cap,
        "hard_cap_per_question_if_single_run": single_cap,
        "observed_sample_average_per_case": observed,
        "projected_per_1000_questions": per_1000,
        "measured_live_run_cost_usd": _usd(
            measured["prompt_tokens"]["sum"], measured["completion_tokens"]["sum"],
            price_in, price_out),
        "note": ("USD fiyatı verilmedi; maliyet null. 5 çağrı nominal tasarımdır, "
                 "24 çağrı run tavanıdır; 333/17 gözlemi 5 çağrıyı aşıyor."),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--price-in", type=float, default=None, help="USD / 1M girdi token")
    parser.add_argument("--price-out", type=float, default=None, help="USD / 1M çıktı token")
    parser.add_argument("--cases", type=int, default=None, help="calls.log ile aynı koşuya ait vaka sayısı; run linkage doğrulanmış olmalı")
    parser.add_argument("--out", default=OUT)
    args = parser.parse_args()
    if (args.price_in is None) != (args.price_out is None):
        parser.error("--price-in ve --price-out birlikte verilmelidir")
    if args.price_in is not None and (args.price_in < 0 or args.price_out < 0):
        parser.error("fiyatlar negatif olamaz")

    rows = load_calls(CALLS_LOG)
    if not rows:
        print("calls.log boş/eksik:", CALLS_LOG, file=sys.stderr)
        return 1
    # calls.log currently has no run_id/case_id. Never infer its case count
    # from a separate live_results.json (the tracked n=24 run is not linked).
    case_count = args.cases

    measured = summarize_calls(rows)
    model = {
        "envelope": ENVELOPE,
        "measured_cases": case_count,
        "calls_log_case_linkage_verified": case_count is not None,
        "measured_calls": measured,
        "cost": cost_table(measured, case_count, args.price_in, args.price_out),
        "offline_layers": {
            "routing_provider_calls": 0, "retrieval_provider_calls": 0,
            "embedding_provider_calls": 0, "grading_provider_calls": 0,
            "contradiction_provider_calls": 0,
            "proof": "tests/test_specialists_hybrid.py::test_retrieval_and_routing_make_no_provider_calls",
        },
        "budget_guards": {
            "SPECIALIST_AGENTS_ENABLED": "0 (varsayılan KAPALI)",
            "SPECIALIST_MAX_PROVIDER_CALLS_PER_RUN": 24,
            "SPECIALIST_MAX_QUESTIONS_PER_RUN": 8,
            "SPECIALIST_ASK_DAILY_LIMIT": "render.yaml sabiti",
        },
    }
    with open(args.out, "w", encoding="utf-8") as handle:
        json.dump(model, handle, ensure_ascii=False, indent=1)
    print(json.dumps(model, ensure_ascii=False, indent=1)[:3200])
    print("yaz:", os.path.abspath(args.out))
    return 0


if __name__ == "__main__":
    sys.exit(main())
