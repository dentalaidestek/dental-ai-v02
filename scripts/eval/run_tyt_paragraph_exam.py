#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""TYT Türkçe kör sınav koşucusu — gerçek ÖSYM paragraf/okuma soruları.

Modlar:
  llm_plain     : yalnız LLM (tek atış)
  stepwise_llm  : adımlı Türkçe okuma protokolü (paragraf analizi -> seçenek eleme -> karar)

Not (görev madde 6 — dürüst kapsam): TYT Türkçe soruları radyografik Vision motorunun,
bitişik bulgu motorunun ve görünüm kütüphanesinin görevi DEĞİLDİR; bu motorlar bu sınava
dahil edilmez. Semantik diş-hekimliği bilgi tabanı da genel Türkçe okumada bağlam olarak
kullanılmaz (alan uyumsuzluğu).

Kullanım:
  python3 scripts/eval/run_tyt_paragraph_exam.py --modes llm_plain,stepwise_llm \
      --limit 30 --seed 2026 --tag faz1
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import time as _time

from exam_common import (SYSTEM_BASE, SYSTEM_STEPWISE, append_jsonl, extract_answer,  # noqa: E402
                         load_jsonl, normalize_question, render_question,
                         sample_questions, sha256_file, zai_chat)

DEFAULT_QUESTIONS = REPO_ROOT / "evaluation/tyt/tyt_questions.jsonl"
WORK_DATA = Path("/home/z/my-project/work/exam_data")
LOCAL_KEYS = WORK_DATA / "answer_keys" / "tyt_keys_LOCAL.jsonl"
DEFAULT_OUT = WORK_DATA / "reports"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--questions", default=str(DEFAULT_QUESTIONS))
    ap.add_argument("--keys", default=str(LOCAL_KEYS))
    ap.add_argument("--modes", default="llm_plain,stepwise_llm")
    ap.add_argument("--limit", type=int, default=None)
    ap.add_argument("--seed", type=int, default=2026)
    ap.add_argument("--years", default=None)
    ap.add_argument("--include-non-paragraf", action="store_true",
                    help="dil bilgisi/yazım tipi soruları da dahil et (pool politikası DIŞI)")
    ap.add_argument("--tag", default="run")
    ap.add_argument("--pace", type=float, default=4.0)
    ap.add_argument("--out-dir", default=str(DEFAULT_OUT))
    args = ap.parse_args()

    questions = [normalize_question(q, "TYT") for q in load_jsonl(args.questions)]
    type_by_qid = {q.get("qid") or q.get("question_id"): q for q in load_jsonl(args.questions)}
    if not args.include_non_paragraf:
        # POOL POLİTİKASI (sahibi talimatı): aktif havuz YALNIZ paragraf sorularıdır
        n_all = len(questions)
        questions = [q for q in questions if q.get("is_paragraph")]
        print(f"paragraf-only pool: {n_all} -> {len(questions)}")
    years = [int(y) for y in args.years.split(",")] if args.years else None
    pool = sample_questions(questions, args.limit, args.seed, years, None)
    modes = [m.strip() for m in args.modes.split(",") if m.strip()]
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    ans_path = out_dir / f"tyt_{args.tag}.answers.jsonl"

    print(f"TYT kör sınav | havuz={len(questions)} secilen={len(pool)} modlar={modes}")

    done: set[tuple[str, str]] = set()
    if ans_path.exists():
        for rec in load_jsonl(ans_path):
            if rec.get("model_answer"):  # yalniz BASARILI cevaplar checkpoint sayilir;
                done.add((rec["question_id"], rec["mode"]))  # hatalilar (429 vb.) resume'da tekrar denenir

    # ================= FAZ 1: CEVAPLAMA =================
    for mode in modes:
        for q in pool:
            if (q["question_id"], mode) in done:
                continue
            qblock = render_question(q, exam="TYT")
            if mode == "llm_plain":
                prompt = qblock + "\n\nYalnızca doğru seçeneğin harfini yaz."
                system = SYSTEM_BASE
            elif mode == "stepwise_llm":
                prompt = qblock + "\n\nAdımlı protokolü uygula; sonunda 'Cevap: X' yaz."
                system = SYSTEM_STEPWISE
            else:
                raise SystemExit(f"bilinmeyen mod: {mode}")
            content, latency, attempts = zai_chat(prompt, system)
            ans = extract_answer(content)
            append_jsonl(ans_path, {
                "question_id": q["question_id"], "mode": mode,
                "model_answer": ans, "latency_s": round(latency, 1),
                "attempts": attempts, "prompt_chars": len(prompt),
                "raw_len": len(content), "raw_head": content[:80],
                "error": "" if ans else "yanit_alinamadi_vo_harf_cikarilamadi",
                "year": q["year"],
            })
            done.add((q["question_id"], mode))
            _time.sleep(args.pace)
            print(f"  [{mode}] {q['question_id']} -> {ans or 'BOS'} ({latency:.0f}s, deneme {attempts})")

    # ================= FAZ 2: PUANLAMA =================
    keys = {k.get("question_id") or k.get("qid"): k["answer"] for k in load_jsonl(args.keys)}
    answers = load_jsonl(ans_path)
    agg: dict[str, Counter] = defaultdict(Counter)
    by_year: dict[tuple[str, int], Counter] = defaultdict(Counter)
    errors: list[dict] = []
    for rec in answers:
        truth = keys.get(rec["question_id"])
        if truth is None:
            continue
        rec["true_answer"] = truth
        correct = rec["model_answer"] == truth
        rec["correct"] = correct
        m = rec["mode"]
        agg[m]["n"] += 1
        agg[m]["correct"] += int(correct)
        agg[m]["blank"] += int(not rec["model_answer"])
        agg[m]["latency_sum"] += rec["latency_s"]
        by_year[(m, rec["year"])]["n"] += 1
        by_year[(m, rec["year"])]["correct"] += int(correct)
        if not correct:
            errors.append({k: rec[k] for k in
                           ("question_id", "mode", "model_answer", "true_answer", "year")})

    cls = {qid: {"type_auto": (q.get("type") or "?").lower()}
           for qid, q in type_by_qid.items()}
    by_type: dict[tuple[str, str], Counter] = defaultdict(Counter)
    for rec in answers:
        t = cls.get(rec["question_id"], {}).get("type_auto", "?")
        correct = rec.get("correct")
        if correct is None:
            continue
        by_type[(rec["mode"], t)]["n"] += 1
        by_type[(rec["mode"], t)]["correct"] += int(correct)

    summary = {
        "exam": "TYT", "tag": args.tag, "havuz": len(questions), "secilen": len(pool),
        "modes": modes,
        "questions_file_sha256": sha256_file(args.questions),
        "keys_file_sha256": sha256_file(args.keys),
        "anahtar_acilma_zamani": "yalnızca cevaplama fazindan sonra (kör sözleşme)",
        "motor_kapsam_notu": ("TYT metin sorularında Vision/bitişik/görünüm motorları ve diş "
                              "semantik KB kullanılmaz (alan uyumsuz); yalnız LLM ve okuma "
                              "protokolü ölçülür."),
        "mode_ozetleri": {
            m: {"n": c["n"], "dogru": c["correct"],
                "basari_yuzde": round(100 * c["correct"] / c["n"], 1) if c["n"] else None,
                "bos": c["blank"],
                "ort_gecikme_sn": round(c["latency_sum"] / c["n"], 1) if c["n"] else None}
            for m, c in agg.items()
        },
        "yil_bazli": {f"{m}|{y}": {"n": c["n"], "dogru": c["correct"]}
                      for (m, y), c in sorted(by_year.items())},
        "tip_bazli": {f"{m}|{t}": {"n": c["n"], "dogru": c["correct"]}
                      for (m, t), c in sorted(by_type.items())},
        "hatalar": errors,
    }
    scored_path = out_dir / f"tyt_{args.tag}.scored.json"
    scored_path.write_text(json.dumps(summary, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(summary["mode_ozetleri"], ensure_ascii=False, indent=1))
    print(f"puanlama yazıldı: {scored_path}")


if __name__ == "__main__":
    main()
