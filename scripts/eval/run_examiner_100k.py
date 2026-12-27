#!/usr/bin/env python3
"""Sınayıcı seti koşucusu — 104k sorudan ölçüm.

Fazlar:
  offline — sağlayıcısız ERİŞİM denetimi: örneklem sorular için deterministik
            yönlendirme + bilgi paketi erişimi; altın birim top-12'de mi?
            Binlerce soruda koşar, ücretsizdir. "Sistem cevabı BULUYOR mu?"
  live     — gerçek answer_question hattı (GLM köprüsü): uzmanlık başına
            örnekleme; uçtan uca yanıt + altın kaynak taslaklarda mı + jüri.
  learn    — canlı fazın YANLIŞları için öğrenme döngüsü doğrulaması:
            SpecialistGap kaydı → öğretim → yeniden sınav.

Held-out: cevap anahtarı repodan OKUNMAZ (--key repo dışı yol).
"""
from __future__ import annotations

import argparse
import glob
import hashlib
import json
import os
import random
import sys
import time
from collections import Counter, defaultdict

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
PACK = os.path.join(REPO, "specialists_knowledge", "specialties")
QUESTIONS = os.path.join(REPO, "eval", "benchmark", "examiner", "questions_100k.jsonl")

os.environ.setdefault("SPECIALIST_PACK_ROOT", os.path.join(REPO, "specialists_knowledge"))
sys.path.insert(0, REPO)


def unit_hash_raw(source_file, source_section, source_page, statement, details) -> str:
    raw = "|".join([source_file or "", source_section or "", str(source_page),
                    statement or "", details or ""])
    return hashlib.sha1(raw.encode("utf-8")).hexdigest()[:16]


def load_questions(path: str) -> list[dict]:
    with open(path, encoding="utf-8") as fh:
        return [json.loads(l) for l in fh if l.strip()]


def load_key(path: str) -> dict[str, dict]:
    with open(path, encoding="utf-8") as fh:
        return {d["id"]: d for d in (json.loads(l) for l in fh if l.strip())}


# ----------------------------- OFFLINE FAZI ----------------------------------

def phase_offline(questions: list[dict], key: dict[str, dict], sample: int,
                  seed: int, out: str, metrics_only: bool = False,
                  results_out: str = "") -> None:
    from app.specialists import knowledge_pack
    from app.specialists.routing import route_question

    kp = knowledge_pack
    kp.PACK_ROOT = PACK
    kp._CACHE.reset()

    rng = random.Random(seed)
    # her uzmanlıktan oranlı, stiller dengeli örnekle
    by_spec = defaultdict(list)
    for q in questions:
        by_spec[q["specialty"]].append(q)
    picks = []
    total = len(questions)
    for spec, rows in by_spec.items():
        n = max(3, round(sample * len(rows) / total))
        picks.extend(rng.sample(rows, min(n, len(rows))))
    print(f"offline örneklem: {len(picks)} soru (hedef {sample})")

    # retrieval altın-hash dizini: hash → (altın uzmanlıkta top-k'da mı)
    results = []
    t0 = time.time()
    for i, q in enumerate(picks, 1):
        k = key.get(q["id"])
        if not k:
            continue
        golden_spec = k["specialty"]
        golden_hash = k["unit_hash"]
        decision = route_question(q["question"])
        routed = [t.specialty for t in decision.targets]
        # 1) altın uzmanlıkta, sorunun kendisiyle top-12 (üst sınır ölçümü)
        items = kp.retrieve(golden_spec, q["question"], top_k=12, include_shared=False)
        rank = None
        for r, it in enumerate(items, 1):
            h = unit_hash_raw(it.source_file, it.source_section, it.source_page,
                             it.statement, it.details)
            if h == golden_hash:
                rank = r
                break
        # 2) yönlendirmenin ilk uzmanlığında erişim (gerçekçi yol)
        routed_rank = None
        if routed and routed[0] != golden_spec:
            items2 = kp.retrieve(routed[0], q["question"], top_k=12, include_shared=False)
            for r, it in enumerate(items2, 1):
                if unit_hash_raw(it.source_file, it.source_section, it.source_page,
                                 it.statement, it.details) == golden_hash:
                    routed_rank = r
                    break
        results.append({
            "id": q["id"], "style": q.get("style"), "form": q.get("form"),
            "specialty": golden_spec, "routed_top3": routed[:3],
            "golden_spec_in_routed": golden_spec in routed,
            "retrieval_rank_golden_spec": rank,
            "retrieval_rank_routed_primary": routed_rank,
        })
        if i % 500 == 0:
            print(f"  {i}/{len(picks)} ({time.time()-t0:.0f}s)")

    n = len(results)
    hit12 = sum(1 for r in results if r["retrieval_rank_golden_spec"])
    route_ok = sum(1 for r in results if r["golden_spec_in_routed"])
    style_hit = defaultdict(lambda: [0, 0])
    for r in results:
        style_hit[r["style"]][0] += bool(r["retrieval_rank_golden_spec"])
        style_hit[r["style"]][1] += 1
    metrics = {
        "n": n,
        "golden_in_top12_golden_spec": round(hit12 / n, 4),
        "golden_specialty_in_routed_top3": round(route_ok / n, 4),
        "by_style": {s: round(v[0] / v[1], 4) for s, v in sorted(style_hit.items())},
        "by_specialty": {},
    }
    for spec in by_spec:
        rows = [r for r in results if r["specialty"] == spec]
        if rows:
            metrics["by_specialty"][spec] = {
                "n": len(rows),
                "hit12": round(sum(1 for r in rows if r["retrieval_rank_golden_spec"]) / len(rows), 4),
                "routed": round(sum(1 for r in rows if r["golden_spec_in_routed"]) / len(rows), 4),
            }
    with open(out, "w", encoding="utf-8") as fh:
        if metrics_only or results_out:
            # Büyük tam-set koşularında satır bazlı dosya repoya girmez;
            # yalnızca --results-out ile istenirse ayrı yola yazılır.
            json.dump({"metrics": metrics}, fh, ensure_ascii=False)
            if results_out:
                with open(results_out, "w", encoding="utf-8") as rfh:
                    json.dump({"metrics": metrics, "results": results}, rfh,
                              ensure_ascii=False)
        else:
            json.dump({"metrics": metrics, "results": results}, fh, ensure_ascii=False)
    print(json.dumps(metrics, ensure_ascii=False, indent=1)[:2500])
    print(f"yaz: {out}" + (f" | satır sonuçları: {results_out}" if results_out else ""))


# ------------------------------- ORTAK ---------------------------------------

def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--phase", choices=["offline", "live", "learn"], required=True)
    ap.add_argument("--questions", default=QUESTIONS)
    ap.add_argument("--key", required=True, help="repo DIŞI cevap anahtarı")
    ap.add_argument("--sample", type=int, default=4000)
    ap.add_argument("--live-n", type=int, default=24)
    ap.add_argument("--seed", type=int, default=2027)
    ap.add_argument("--out", default="")
    ap.add_argument("--metrics-only", action="store_true",
                    help="satır bazlı sonuçları yazma (tam 104k koşusu için; repo boyut koruması)")
    ap.add_argument("--results-out", default="",
                    help="satır bazlı sonuçları ayrı dosyaya yaz (repo DIŞI yol önerilir)")
    args = ap.parse_args()

    questions = load_questions(args.questions)
    key = load_key(args.key)
    out = args.out or os.path.join(REPO, "eval", "benchmark", "examiner",
                                   f"{args.phase}_results.json")

    if args.phase == "offline":
        phase_offline(questions, key, args.sample, args.seed, out,
                      metrics_only=args.metrics_only, results_out=args.results_out)
    elif args.phase == "live":
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        from run_examiner_live import run_live  # scripts/eval içinde
        run_live(questions, key, args.live_n, args.seed, out)
    elif args.phase == "learn":
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        from run_examiner_learn import run_learn
        run_learn(questions, key, out)


if __name__ == "__main__":
    main()
