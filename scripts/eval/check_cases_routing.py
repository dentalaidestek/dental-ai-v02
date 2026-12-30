#!/usr/bin/env python3
"""Çok-uzmanlık vakalarının deterministik yönlendirme denetimi (madde ⑥).

eval/benchmark/cases_multi.jsonl'deki 100 vaka için (anahtar YOKTUR — bu
hedefli bir doğruluk ölçümü değil, YAPISAL denetimdir):
- her vaka en az bir uzmanlığa yönlendiriliyor mu (sahipsiz vaka yok)?
- çok-uzmanlık vaka oranı (route_multi=true) ve ortalama hedef sayısı;
- yalnızca general_dentistry'e düşen vaka sayısı (bağıl boşluk göstergesi);
- uzmanlık dağılımı (raporlama).

Sağlayıcı çağrısı YOK; route_question deterministiktir. Çıktı:
--out yoluna JSON (varsayılan repo dışı önerilir) + özet stdout.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from collections import Counter

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, REPO)
os.environ.setdefault("SPECIALIST_PACK_ROOT", os.path.join(REPO, "specialists_knowledge"))

from app.specialists.routing import route_question  # noqa: E402

CASES = os.path.join(REPO, "eval", "benchmark", "cases_multi.jsonl")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", default=os.path.join(REPO, "eval", "benchmark",
                                                      "cases_routing_check.json"))
    args = parser.parse_args()
    with open(CASES, encoding="utf-8") as handle:
        cases = [json.loads(line) for line in handle if line.strip()]
    rows = []
    primary_dist: Counter = Counter()
    multi = 0
    orphan = 0
    general_only = 0
    target_sum = 0
    for case in cases:
        decision = route_question(case["question"])
        targets = [t.specialty for t in decision.targets]
        primary_dist[decision.primary] += 1
        target_sum += len(targets)
        is_multi = decision.multi
        multi += 1 if is_multi else 0
        only_general = targets == ["general_dentistry"]
        general_only += 1 if only_general else 0
        orphan += 1 if not targets else 0
        rows.append({"id": case["id"], "title": case.get("title", ""),
                     "primary": decision.primary, "targets": targets,
                     "multi": is_multi, "only_general": only_general})
    metrics = {
        "n": len(cases),
        "multi_rate": round(multi / len(cases), 4) if cases else 0.0,
        "avg_targets": round(target_sum / len(cases), 3) if cases else 0.0,
        "orphan_questions": orphan,
        "general_dentistry_only": general_only,
        "primary_distribution": dict(primary_dist.most_common()),
    }
    with open(args.out, "w", encoding="utf-8") as handle:
        json.dump({"metrics": metrics, "cases": rows}, handle, ensure_ascii=False, indent=1)
    print(json.dumps(metrics, ensure_ascii=False, indent=1))
    print("yaz:", os.path.abspath(args.out))
    return 0


if __name__ == "__main__":
    sys.exit(main())
