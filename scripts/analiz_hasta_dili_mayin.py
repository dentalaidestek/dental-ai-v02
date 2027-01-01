#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Hasta dili kalıp madenciliği — ölçüm öncesi (before) yönlendirme denetimi.

734/4445 soruluk gerçekçi setten STANDALONE günlük-dili sorularını motora sorar;
YANLIŞ yönlendirilenleri çıkarır. Kalıp eklemeden ÖNCE kanıt:
  python3 scripts/analiz_hasta_dili_mayin.py --v2            # v2 seti (4445)
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from pathlib import Path

BASE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BASE))

import os
os.environ.setdefault("SPECIALIST_PACK_ROOT", str(BASE / "specialists_knowledge"))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--set", default="/home/z/my-project/data/turkce_gercekci_soru_seti_v2.jsonl")
    ap.add_argument("--only-style", default="gunluk")
    ap.add_argument("--out", default="/home/z/my-project/data/hasta_dili_yonlendirme_before_v2.json")
    args = ap.parse_args()

    rows = [json.loads(line) for line in open(args.set, encoding="utf-8") if line.strip()]
    standalone = [r for r in rows
                  if r.get("record_type") == "standalone"
                  and (not args.only_style or r.get("style") == args.only_style)]
    print(f"set={len(rows)} standalone({args.only_style})={len(standalone)}")

    from app.specialists.routing import route_question
    from app.specialists import patient_language

    wrong, right, no_lang = [], [], []
    for r in standalone:
        q = r["question"]
        # Set etiketlerinde uzmanlık anahtarı OLMAYANlar dürüstçe eşlenir
        # ('general'->general_dentistry; 'cosmetic'->restorative: içeriğin evi).
        _MAP = {"general": "general_dentistry", "cosmetic": "restorative"}
        exp = _MAP.get(r.get("specialty") or "", r.get("specialty") or "")
        dec = route_question(q)
        got = dec.primary or "general"
        covered = bool(patient_language.matched_phrases(q))
        entry = {"id": r.get("id"), "q": q, "expected": exp, "got": got,
                 "lang_pattern": covered}
        (right if got == exp else wrong).append(entry)
        if not covered:
            no_lang.append(entry)

    acc = len(right) / max(1, len(standalone))
    print(f"top1 dogruluk: {len(right)}/{len(standalone)} = {acc:.3f}")
    # Kalıpsız ve yanlış olanlar = YENİ KALIP ADAYLARININ KAYNAĞI
    candidates = [e for e in wrong if not e["lang_pattern"]]
    print(f"yanlis={len(wrong)} | yanlis VE kalipsiz={len(candidates)}")
    conf = Counter((e["expected"], e["got"]) for e in candidates)
    print("\nEn sık kalıpsız yanlış yönlendirmeler (beklenen -> çıkan): adet")
    for (exp, got), n in conf.most_common(30):
        print(f"  {exp:26s} -> {got:26s} {n}")
    print("\nÖrnek sorular (kalıpsız yanlış, ilk 60):")
    for e in candidates[:60]:
        print(f"  [{e['id']}] ({e['expected']} -> {e['got']}) {e['q'][:90]}")

    Path(args.out).write_text(json.dumps(
        {"n": len(standalone), "dogru": len(right), "yanlis": len(wrong),
         "dogruluk": round(acc, 4), "kalipsiz_yanlis": len(candidates),
         "rows": wrong}, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"\nyazıldı: {args.out}")


if __name__ == "__main__":
    main()
