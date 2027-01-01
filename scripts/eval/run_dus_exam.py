#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""DUS kör sınav koşucusu — gerçek ÖSYM sorularıyla, gizli resmî anahtarla puanlama.

Akış (görev tanımı madde 5): Gerçek soru -> DentalAI -> A/B/C/D/E -> GİZLİ anahtarla
karşılaştırma -> hata kaydı -> analiz.

Modlar (motor kapsamı, görev madde 6):
  llm_plain      : yalnız LLM (birleşik motorun sentez bileşeni; z-ai/GLM köprüsü)
  kb_llm         : Semantik Bilgi Tabanı (deterministik BM25 + varlık kartları) + LLM
  thinking_llm   : ClinicalThinkingEngine deterministik izi + LLM

Kör sözleşme: anahtar dosyası cevaplama fazı TAMAMLANMADAN açılmaz.

Kullanım:
  python3 scripts/eval/run_dus_exam.py --modes llm_plain,kb_llm,thinking_llm \
      --limit 40 --seed 2026 --tag faz1 --questions ... --keys ...
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import time as _time

from exam_common import (SYSTEM_BASE, SYSTEM_THINKING, append_jsonl, extract_answer,  # noqa: E402
                         kb_context, load_jsonl, normalize_question, render_question,
                         sample_questions, sha256_file, thinking_trace, zai_chat)

DEFAULT_QUESTIONS = REPO_ROOT / "evaluation/dus/dus_questions.jsonl"
WORK_DATA = Path("/home/z/my-project/work/exam_data")
LOCAL_KEYS = WORK_DATA / "answer_keys" / "dus_keys_LOCAL.jsonl"
DEFAULT_OUT = WORK_DATA / "reports"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--questions", default=str(DEFAULT_QUESTIONS))
    ap.add_argument("--keys", default=str(LOCAL_KEYS))
    ap.add_argument("--modes", default="llm_plain,kb_llm,thinking_llm")
    ap.add_argument("--limit", type=int, default=None)
    ap.add_argument("--seed", type=int, default=2026)
    ap.add_argument("--years", default=None, help="virgulle ayrik yillar")
    ap.add_argument("--sections", default="TBT,KBT", help="TBT,KBT")
    ap.add_argument("--tag", default="run")
    ap.add_argument("--pace", type=float, default=4.0)
    ap.add_argument("--out-dir", default=str(DEFAULT_OUT))
    args = ap.parse_args()

    questions = [normalize_question(q, "DUS") for q in load_jsonl(args.questions)]
    years = [int(y) for y in args.years.split(",")] if args.years else None
    sections = args.sections.split(",") if args.sections else None
    pool = sample_questions(questions, args.limit, args.seed, years, sections)
    modes = [m.strip() for m in args.modes.split(",") if m.strip()]
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    ans_path = out_dir / f"dus_{args.tag}.answers.jsonl"

    print(f"DUS kör sınav | havuz={len(questions)} secilen={len(pool)} modlar={modes}")
    print(f"cevap kaydı: {ans_path}")

    # --- motor bağlamları (kalın yüklemeler)
    kb = None
    engine = None
    if "kb_llm" in modes or "thinking_llm" in modes:
        from dental_rag.semantic_kb import SemanticKB
        from dental_rag.semantic_kb.thinking import ClinicalThinkingEngine
        t0 = time.time()
        kb = SemanticKB(REPO_ROOT / "dental_rag/semantic_kb")
        engine = ClinicalThinkingEngine(kb)
        print(f"semantic_kb yüklendi ({time.time()-t0:.1f}s)")

    done: set[tuple[str, str]] = set()
    if ans_path.exists():
        for rec in load_jsonl(ans_path):
            if rec.get("model_answer"):  # yalniz BASARILI cevaplar checkpoint sayilir;
                done.add((rec["question_id"], rec["mode"]))  # hatalilar (429 vb.) resume'da tekrar denenir
        print(f"checkpoint: {len(done)} cevap atlanacak")

    # ================= FAZ 1: CEVAPLAMA (anahtar YOK) =================
    for mode in modes:
        for q in pool:
            if (q["question_id"], mode) in done:
                continue
            qblock = render_question(q, exam="DUS")
            if mode == "llm_plain":
                prompt = qblock + "\n\nYalnızca doğru seçeneğin harfini yaz."
                system = SYSTEM_BASE
            elif mode == "kb_llm":
                ctx = kb_context(q, kb)
                prompt = ("BİLGİ TABANI BAĞLAMI (deterministik erişim, kaynaklı):\n" + ctx
                          + "\n\n" + qblock
                          + "\n\nBağlamdaki bilgileri kullan; bağlam yetersizse kendi bilgiyle "
                            "yanıtla. Yalnızca doğru seçeneğin harfini yaz.")
                system = SYSTEM_BASE
            elif mode == "thinking_llm":
                trace = thinking_trace(q, engine)
                prompt = ("DETERMİNİSTİK DÜŞÜNCE İZİ (ClinicalThinkingEngine):\n" + trace
                          + "\n\n" + qblock
                          + "\n\nİzdeki hipotez ve kanıtları değerlendirip en doğru seçeneği işaretle. "
                            "SONUNDA 'Cevap: X' yaz.")
                system = SYSTEM_THINKING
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
                "year": q["year"], "section": q["section"],
            })
            done.add((q["question_id"], mode))
            _time.sleep(args.pace)
            print(f"  [{mode}] {q['question_id']} -> {ans or 'BOS'} ({latency:.0f}s, deneme {attempts})")

    # ================= FAZ 2: PUANLAMA (anahtar SADECE burada) =================
    keys = {k.get("question_id") or k.get("qid"): k["answer"] for k in load_jsonl(args.keys)}
    answers = load_jsonl(ans_path)
    per_q: dict[str, dict] = {}
    agg: dict[str, Counter] = defaultdict(Counter)
    by_year: dict[tuple[str, int], Counter] = defaultdict(Counter)
    by_section: dict[tuple[str, str], Counter] = defaultdict(Counter)
    errors: list[dict] = []
    for rec in answers:
        qid, mode = rec["question_id"], rec["mode"]
        truth = keys.get(qid)
        if truth is None:
            rec["scored"] = False
            continue
        rec["scored"] = True
        rec["true_answer"] = truth
        correct = rec["model_answer"] == truth
        rec["correct"] = correct
        agg[mode]["n"] += 1
        agg[mode]["correct"] += int(correct)
        agg[mode]["blank"] += int(not rec["model_answer"])
        agg[mode]["latency_sum"] += rec["latency_s"]
        by_year[(mode, rec["year"])]["n"] += 1
        by_year[(mode, rec["year"])]["correct"] += int(correct)
        by_section[(mode, rec["section"])]["n"] += 1
        by_section[(mode, rec["section"])]["correct"] += int(correct)
        if not correct:
            errors.append({k: rec[k] for k in
                           ("question_id", "mode", "model_answer", "true_answer", "section", "year")})
        per_q.setdefault(qid, {})[mode] = rec

    summary = {
        "exam": "DUS", "tag": args.tag, "havuz": len(questions), "secilen": len(pool),
        "modes": modes,
        "questions_file_sha256": sha256_file(args.questions),
        "keys_file_sha256": sha256_file(args.keys),
        "anahtar_acilma_zamani": "yalnızca cevaplama fazindan sonra (kör sözleşme)",
        "mode_ozetleri": {
            m: {"n": c["n"], "dogru": c["correct"],
                "basari_yuzde": round(100 * c["correct"] / c["n"], 1) if c["n"] else None,
                "bos": c["blank"],
                "ort_gecikme_sn": round(c["latency_sum"] / c["n"], 1) if c["n"] else None}
            for m, c in agg.items()
        },
        "yil_bazli": {f"{m}|{y}": {"n": c["n"], "dogru": c["correct"]}
                      for (m, y), c in sorted(by_year.items())},
        "bolum_bazli": {f"{m}|{s}": {"n": c["n"], "dogru": c["correct"]}
                        for (m, s), c in sorted(by_section.items())},
        "hatalar": errors,
    }
    scored_path = out_dir / f"dus_{args.tag}.scored.json"
    scored_path.write_text(json.dumps(summary, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(summary["mode_ozetleri"], ensure_ascii=False, indent=1))
    print(f"puanlama yazıldı: {scored_path}")


if __name__ == "__main__":
    main()
