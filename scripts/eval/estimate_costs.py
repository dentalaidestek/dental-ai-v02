#!/usr/bin/env python3
"""Ölçülmüş maliyet modeli (madde ⑧) — token/call/latency envanteri.

VERİ KAYNAĞI (gerçek ölçüm): eval/benchmark/live_results/calls.log — 2026-12-26
canlı koşusunun sağlayıcı çağrı kayıtları (333 çağrı). Bu betik o
ölçümleri özetler ve BÜTÇE ZARFLARI içinde parametrik maliyet tablosu üretir.

Dürüstlük kuralları:
- Sağlayıcı FİYATLARI bilinçli olarak PARAMETRİK bırakılır (--price-in/--price-out,
  1M token başına USD). Betik varsayılan olarak fiyat 0 kabul eder ve yalnızca
  TOKEN/envanter yazar; fiyat verilirse çarpım yapar. Uydurulmuş fiyat YOK.
- Offline katmanların (yönlendirme, hibrit retrieval, embedding, grading,
  çelişki tespiti) sağlayıcı maliyeti SIFIRDIR — birim testi kanıtlar
  (tests/test_specialists_hybrid.py::test_retrieval_and_routing_make_no_provider_calls).
- Sınav koşusunun offline fazı sağlayıcı çağırmaz; canlı faz günlük bütçe
  sınırlarıyla (SPECIALIST_ASK_DAILY_LIMIT, çağrı/run tavanları) çalışır.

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

# Bütçe zarfı (render.yaml + provider katmanlarından sabit üst sınırlar):
# uzman taslağı başına 1 çağrı, en fazla 3 hedef (routing max_targets=3) +
# backbone anlama + sentez = en kötü durumda 5 çağrı/soru.
ENVELOPE = {
    "max_targets_per_question": 3,
    "backbone_calls": 2,          # understand + synthesize (LLM modda)
    "max_calls_per_question": 5,  # 3 taslak + 2 backbone
    "draft_max_output_tokens": 2200,
    "live_run_recorded": "2026-12-26 (kayıt: live_results/calls.log)",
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


def cost_table(measured: dict, price_in: float, price_out: float) -> dict:
    """Ölçülmüş çağrı ortalamalarıyla parametrik maliyet tablosu.

    price_in/price_out: 1M token başına USD. 0 verilirse yalnızca token envanteri.
    """
    mean_in = measured["prompt_tokens"]["mean"]
    mean_out = measured["completion_tokens"]["mean"]
    per_call_in = mean_in * price_in / 1_000_000
    per_call_out = mean_out * price_out / 1_000_000
    envelope_calls = ENVELOPE["max_calls_per_question"]
    measured_run_in = measured["prompt_tokens"]["sum"] * price_in / 1_000_000
    measured_run_out = measured["completion_tokens"]["sum"] * price_out / 1_000_000
    return {
        "price_in_per_1m_usd": price_in,
        "price_out_per_1m_usd": price_out,
        "measured_per_call": {
            "input_tokens": mean_in, "output_tokens": mean_out,
            "cost_usd": round(per_call_in + per_call_out, 6)},
        "projected_per_question_worst_case": {
            "calls": envelope_calls,
            "input_tokens": round(mean_in * envelope_calls, 1),
            "output_tokens": round(mean_out * envelope_calls, 1),
            "cost_usd": round((per_call_in + per_call_out) * envelope_calls, 6)},
        "projected_per_1000_questions_worst_case_usd": round(
            (per_call_in + per_call_out) * envelope_calls * 1000, 4),
        "measured_live_run_cost_usd": round(measured_run_in + measured_run_out, 6),
        "note": ("fiyat parametreleri çağıran tarafından sağlanmalı; "
                 "varsayılan 0 = yalnızca token envanteri"),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--price-in", type=float, default=0.0, help="USD / 1M girdi token")
    parser.add_argument("--price-out", type=float, default=0.0, help="USD / 1M çıktı token")
    parser.add_argument("--out", default=OUT)
    args = parser.parse_args()

    rows = load_calls(CALLS_LOG)
    if not rows:
        print("calls.log boş/eksik:", CALLS_LOG, file=sys.stderr)
        return 1
    measured = summarize_calls(rows)
    model = {
        "envelope": ENVELOPE,
        "measured_calls": measured,
        "cost": cost_table(measured, args.price_in, args.price_out),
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
    print(json.dumps(model, ensure_ascii=False, indent=1)[:2200])
    print("yaz:", os.path.abspath(args.out))
    return 0


if __name__ == "__main__":
    sys.exit(main())
