#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""TYT aktif havuzunu üretir: ham çıkarımdan YALNIZ paragraf soruları.

Politika (sahibi talimatı, 2026-12-31): kör sınav havuzu = paragraf/okuma soruları.
Bu betik soru ÜRETMEZ; is_paragraph=true kayıtlarını seçer (deterministik filtre).

Kullanım:
  python3 scripts/eval/filter_tyt_paragraph_only.py \
      --src evaluation/tyt/tyt_questions.jsonl \
      --out /home/z/my-project/work/exam_data/tyt_records_LOCAL.jsonl
"""
import argparse
import json
from pathlib import Path

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", default="evaluation/tyt/tyt_questions.jsonl")
    ap.add_argument("--out", default="/home/z/my-project/work/exam_data/tyt_records_LOCAL.jsonl")
    args = ap.parse_args()
    recs = [json.loads(l) for l in Path(args.src).read_text(encoding="utf-8").splitlines() if l.strip()]
    pool = [r for r in recs if r.get("is_paragraph")]
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    with open(out, "w", encoding="utf-8") as f:
        for r in pool:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    print(f"{len(recs)} ham cikarim -> {len(pool)} paragraf-only kayit -> {out}")

if __name__ == "__main__":
    main()
