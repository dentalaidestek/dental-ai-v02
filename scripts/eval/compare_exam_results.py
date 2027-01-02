#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Motor modlarının sınav sonuçlarını karşılaştırır (paired analiz + hata sınıflama).

Kullanım:
  python3 scripts/eval/compare_exam_results.py --scored dus_faz1.scored.json,dus_faz2.scored.json \
      [--baseline llm_plain] [--candidate kb_llm] [--out evaluation/reports/karsilastirma.md]
"""
from __future__ import annotations

import argparse
import json
from collections import Counter, defaultdict
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]


def load_scored(p: str) -> dict:
    return json.loads(Path(p).read_text(encoding="utf-8"))


def paired_analysis(all_answers: list[dict], baseline: str, candidate: str) -> dict:
    """Aynı sorular iki modda cevaplanmışsa paired flip analizi."""
    by_q: dict[str, dict[str, dict]] = defaultdict(dict)
    for rec in all_answers:
        if rec.get("correct") is not None:
            by_q[rec["question_id"]][rec["mode"]] = rec
    both = [(qid, m[baseline], m[candidate]) for qid, m in by_q.items()
            if baseline in m and candidate in m]
    b = sum(1 for _, mb, mc in both if not mb["correct"] and mc["correct"])
    c = sum(1 for _, mb, mc in both if mb["correct"] and not mc["correct"])
    agree = sum(1 for _, mb, mc in both if mb["model_answer"] == mc["model_answer"])
    return {"n_paired": len(both), "baseline_yanlis_aday_dogru": b,
            "baseline_dogru_aday_yanlis": c, "net_kazanc": b - c,
            "harf_uyum_yuzde": round(100 * agree / len(both), 1) if both else None,
            "ornek_kazanc": [qid for qid, mb, mc in both if not mb["correct"] and mc["correct"]][:20],
            "ornek_gerileme": [qid for qid, mb, mc in both if mb["correct"] and not mc["correct"]][:20]}


def error_classify(rec: dict, q_lookup: dict) -> str:
    """Hata türü sınıflaması (buluşsal; kanıt: model cevabı + resmi anahtar)."""
    if not rec.get("model_answer"):
        return "yanitsiz_boş"
    ma, ta = rec["model_answer"], rec.get("true_answer")
    if rec["mode"] in ("kb_llm", "thinking_llm"):
        return "baglamli_mod_hatasi"
    return "bilgi_veya_akil_yurutme_hatasi"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--scored", required=True, help="virgülle ayrılmış scored.json yolları")
    ap.add_argument("--baseline", default="llm_plain")
    ap.add_argument("--candidate", default=None)
    ap.add_argument("--answers", default=None, help="answers.jsonl yolları (paired için)")
    ap.add_argument("--out", default=None)
    args = ap.parse_args()

    scored_files = [load_scored(p) for p in args.scored.split(",")]
    lines: list[str] = ["# DUS/TYT kör sınav — motor karşılaştırması", ""]

    for s in scored_files:
        lines.append(f"## {s['exam']} — {s['tag']} (havuz {s['havuz']}, seçilen {s['secilen']})")
        lines.append("")
        lines.append("| mod | n | doğru | başarı % | boş | ort. gecikme (sn) |")
        lines.append("|---|---|---|---|---|---|")
        for m, oz in s["mode_ozetleri"].items():
            lines.append(f"| {m} | {oz['n']} | {oz['dogru']} | {oz['basari_yuzde']} | "
                         f"{oz['bos']} | {oz['ort_gecikme_sn']} |")
        lines.append("")

    # paired analiz
    if args.answers:
        all_answers = []
        for p in args.answers.split(","):
            all_answers += [json.loads(l) for l in Path(p).read_text(encoding="utf-8")
                            .splitlines() if l.strip() and "_meta" not in l[:30]]
        if args.candidate:
            pa = paired_analysis(all_answers, args.baseline, args.candidate)
            lines.append(f"## Paired analiz: {args.baseline} → {args.candidate}")
            lines.append("")
            lines.append(f"- paired n = **{pa['n_paired']}**")
            lines.append(f"- {args.baseline} yanlış & {args.candidate} doğru: **{pa['baseline_yanlis_aday_dogru']}**")
            lines.append(f"- {args.baseline} doğru & {args.candidate} yanlış: **{pa['baseline_dogru_aday_yanlis']}**")
            lines.append(f"- net kazanç: **{pa['net_kazanc']}**")
            lines.append(f"- harf uyumu: **{pa['harf_uyum_yuzde']}%**")
            lines.append("")

        # tekrarlanan hata oranı: aynı soru ≥2 modda yanlış
        wrong_counts: dict[str, int] = defaultdict(int)
        for rec in all_answers:
            if rec.get("correct") is False:
                wrong_counts[rec["question_id"]] += 1
        repeated = sum(1 for v in wrong_counts.values() if v >= 2)
        lines.append("## Tekrarlanan hata oranı")
        lines.append("")
        lines.append(f"- en az 1 modda yanlış: {len(wrong_counts)} soru")
        lines.append(f"- ≥2 modda yanlış (kalıcı hata): **{repeated}** soru "
                     f"({round(100 * repeated / len(wrong_counts), 1) if wrong_counts else 0}%)")
        lines.append("")

    report = "\n".join(lines)
    if args.out:
        Path(args.out).write_text(report, encoding="utf-8")
        print(f"yazıldı: {args.out}")
    print(report)


if __name__ == "__main__":
    main()
