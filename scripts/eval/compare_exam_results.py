#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Motor koridorlarının gerçek sınav sonuçlarını karşılaştırır.

DUS:  llm_direct (Akademik AI)  vs  kb_grounded (KB+kanıt ClinicalThinking hattı)
TYT:  llm_direct                vs  tyt_chain (çok-adımlı talimat hattı)

Karşılaştırma boyutları: genel doğruluk, uzmanlık/soru-türü bazlı, yıllara göre,
aynı soruda koridor ayrışmaları (hangi koridor hangi soruda kazandı/kaybetti).

Kullanım: python3 compare_exam_results.py --tag v1
"""
import argparse
import json
from pathlib import Path

DATA = Path("/home/z/my-project/work/exam_data")
KEYS_DUS = DATA / "answer_keys" / "dus_keys_LOCAL.jsonl"
KEYS_TYT = DATA / "answer_keys" / "tyt_keys_LOCAL.jsonl"
PRED = DATA / "predictions"
OUT = DATA / "reports"


def load_keys(p):
    d = {}
    if p.exists():
        for line in open(p, encoding="utf-8"):
            if line.strip():
                r = json.loads(line)
                d[r["qid"]] = r["answer"]
    return d


def load_preds(path):
    if not path.exists():
        return {}
    out = {}
    for line in open(path, encoding="utf-8"):
        if line.strip():
            r = json.loads(line)
            out[r["qid"]] = r
    return out


def compare(exam, lanes, keys, tag):
    res = {}
    for lane in lanes:
        preds = load_preds(PRED / f"{exam}_{lane}_{tag}.jsonl")
        n = ok = blank = 0
        per = {}
        for qid, p in preds.items():
            key = keys.get(qid)
            if not key or key == "IPTAL":
                continue
            n += 1
            correct = p["pred"] == key
            ok += correct
            blank += p["pred"] is None
            dim = p.get("specialty") or p.get("type") or "?"
            v = per.setdefault(dim, [0, 0])
            v[0] += 1
            v[1] += correct
        res[lane] = {"n": n, "correct": ok, "blank": blank,
                     "acc_pct": round(100 * ok / n, 1) if n else None,
                     "per_dim": {k: {"n": v[0],
                                     "acc_pct": round(100 * v[1] / v[0], 1)}
                                 for k, v in sorted(per.items())}}
    # koridor ayrışması: aynı soruda kim kazandı
    if len(lanes) == 2 and all(res.get(l, {}).get("n") for l in lanes):
        a, b = lanes
        pa, pb = load_preds(PRED / f"{exam}_{a}_{tag}.jsonl"), load_preds(PRED / f"{exam}_{b}_{tag}.jsonl")
        common = set(pa) & set(pb) & set(keys)
        both = only_a = only_b = neither = 0
        a_wins, b_wins = [], []
        for qid in common:
            key = keys[qid]
            if key == "IPTAL":
                continue
            ca, cb = pa[qid]["pred"] == key, pb[qid]["pred"] == key
            both += ca and cb
            only_a += ca and not cb
            only_b += cb and not ca
            neither += not ca and not cb
            if ca and not cb and len(a_wins) < 30:
                a_wins.append(qid)
            if cb and not ca and len(b_wins) < 30:
                b_wins.append(qid)
        res["divergence"] = {
            "common_scored": both + only_a + only_b + neither,
            "both_correct": both, "only_a_correct": only_a,
            "only_b_correct": only_b, "neither": neither,
            f"only_{a}_examples": a_wins[:15],
            f"only_{b}_examples": b_wins[:15],
        }
    return res


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tag", default="v1")
    a = ap.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    out = {}
    out["DUS"] = compare("dus", ["llm_direct", "kb_grounded"], load_keys(KEYS_DUS), a.tag)
    out["TYT"] = compare("tyt", ["llm_direct", "tyt_chain"], load_keys(KEYS_TYT), a.tag)
    p = OUT / f"compare_{a.tag}.json"
    p.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    for exam, lanes in out.items():
        print(f"=== {exam} (tag={a.tag})")
        for lane, r in lanes.items():
            if isinstance(r, dict) and "acc_pct" in r:
                print(f"  {lane:12s} n={r['n']:5d} doğruluk %{r['acc_pct']} (boş {r['blank']})")
        if "divergence" in lanes:
            d = lanes["divergence"]
            print(f"  ayrışma: ikisi de doğru {d['both_correct']}, "
                  f"yalnız llm {d['only_a_correct']}, yalnız diğer {d['only_b_correct']}, "
                  f"ikisi de yanlış {d['neither']}")
    print("rapor:", p)


if __name__ == "__main__":
    main()
