#!/usr/bin/env python3
"""Kapalı sınav koşucusu: offline yeterlilik ölçümü + canlı sınama + jüri.

Üç mod:
1. offline — provider GEREKTİRMEZ. Her soru için ölçer:
   - retrieval: doğru uzmanlıkla arama yapıldığında kaynak birim üst k'ta
     çıkıyor mu? (strict = tam birim eşleşmesi; lenient = aynı dosya+bölüm)
   - routing: deterministik route_question doğru uzmanlığa mı gidiyor?
   Bu, "sistemin cevabı bulabilmesi için gerekli koşul" ölçümüdür: erişim
   katmanı cevabı bulamıyorsa canlı sistem o soruda halüsinasyon riski
   dışında doğru cevap veremez.
2. live   — dağıtık sisteme HTTP POST /specialists/ask ile soru gönderir
   (yalnız SORU metni; anahtar asla gönderilmez). Yanıtları answers.jsonl'e yazar.
3. judge  — answers.jsonl'i repo-dışı answer_key.jsonl ile karşılaştırır:
   deterministik içerik-F1 + kaynak gösterimi skoru; --judge llm ile rubric
   tabanlı LLM jüri (canlı sağlayıcı gerekir).

Kullanım örnekleri:
  python scripts/eval/run_benchmark.py --mode offline \
      --key /home/z/.../answer_key.jsonl --out-metrics metrics.json
  python scripts/eval/run_benchmark.py --mode live --base-url https://uygulama \
      --token-file token.txt --sample 100 --out answers.jsonl
  python scripts/eval/run_benchmark.py --mode judge --key /home/z/.../answer_key.jsonl \
      --answers answers.jsonl --out judged.jsonl
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
from collections import Counter, defaultdict

_REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

_STOPWORDS = set("""bir bu şu o ve veya ile için gibi ama fakat ancak olarak daha en çok az
hangi nedir nasil nasıl olan olduğunu olduğu var yok olanlar tarafından sonra önce her tüm
daha az çok şey kadar sonra göre dolayı sonuç olarak ve ya de da ki mi mı ne var""".split())
_WORD_RE = re.compile(r"[a-zçğıöşü0-9]+")
_TR_MAP = str.maketrans("çğıöşü", "cgiosu")


def tokens(text: str) -> list[str]:
    return [t for t in _WORD_RE.findall((text or "").casefold().translate(_TR_MAP))
            if t not in _STOPWORDS]


def content_f1(answer: str, reference: str) -> float:
    from collections import Counter as C
    a, r = tokens(answer), tokens(reference)
    if not a or not r:
        return 0.0
    overlap = sum((C(a) & C(r)).values())
    if not overlap:
        return 0.0
    p, q = overlap / len(a), overlap / len(r)
    return 2 * p * q / (p + q)


def load_jsonl(path: str) -> list[dict]:
    rows = []
    with open(path, encoding="utf-8") as handle:
        for line in handle:
            line = line.strip()
            if line:
                rows.append(json.loads(line))
    return rows


def unit_hash_of(item) -> str:
    import hashlib
    raw = "|".join([getattr(item, "source_file", "") or "",
                    getattr(item, "source_section", "") or "",
                    str(getattr(item, "source_page", None)),
                    getattr(item, "statement", "") or "",
                    getattr(item, "details", "") or ""])
    return hashlib.sha1(raw.encode("utf-8")).hexdigest()[:16]


# ----------------------------------------------------------------------------
# OFFLINE: retrieval + routing yeterliliği (provider gerektirmez)
# ----------------------------------------------------------------------------

def run_offline(args) -> int:
    sys.path.insert(0, _REPO_ROOT)
    os.environ.setdefault("SPECIALIST_PACK_ROOT",
                          os.path.join(_REPO_ROOT, "specialists_knowledge"))
    from app.specialists import knowledge_pack
    from app.specialists.routing import route_question

    questions = {row["id"]: row for row in load_jsonl(args.questions)}
    key_rows = load_jsonl(args.key)
    key_rows = [k for k in key_rows if k["id"] in questions]
    if len(key_rows) != len(questions):
        print(f"UYARI: anahtar/soru hizası ({len(key_rows)} vs {len(questions)})")

    results = []
    for n, k in enumerate(key_rows, 1):
        q = k["question"]
        origin = k["specialty"]
        decision = route_question(q)
        routed = [t.specialty for t in decision.targets]
        r_top1 = decision.primary == origin
        r_top3 = origin in routed
        items = knowledge_pack.retrieve(origin, q, top_k=12, include_shared=True)
        strict_rank = 0
        lenient_rank = 0
        for rank, item in enumerate(items, 1):
            if strict_rank == 0 and unit_hash_of(item) == k["unit_hash"]:
                strict_rank = rank
            if lenient_rank == 0 and (item.source_file, item.source_section) == \
                    (k["source"]["file"], k["source"]["section"]):
                lenient_rank = rank
            if strict_rank and lenient_rank:
                break
        # Uçtan uca: yönlendiricinin birincil uzmanlığıyla arama yapılsaydı?
        e2e_rank = 0
        if decision.primary != origin:
            e2e_items = knowledge_pack.retrieve(decision.primary, q, top_k=12,
                                                 include_shared=True)
            for rank, item in enumerate(e2e_items, 1):
                if unit_hash_of(item) == k["unit_hash"]:
                    e2e_rank = rank
                    break
        else:
            e2e_rank = strict_rank
        results.append({"id": k["id"], "specialty": origin, "form": k["form"],
                        "case": k["case"], "colloquial": k["colloquial"],
                        "routing_top1": r_top1, "routing_top3": r_top3,
                        "routed_primary": decision.primary,
                        "strict_rank": strict_rank, "lenient_rank": lenient_rank,
                        "e2e_rank": e2e_rank})
        if n % 200 == 0:
            print(f"  ... {n}/{len(key_rows)}")

    def agg(rows):
        n = len(rows)
        if not n:
            return {}
        mrr = sum(1.0 / r["strict_rank"] for r in rows if r["strict_rank"]) / n
        return {"n": n,
                "strict_hit@1": sum(r["strict_rank"] == 1 for r in rows) / n,
                "strict_hit@3": sum(1 <= r["strict_rank"] <= 3 for r in rows) / n,
                "strict_hit@12": sum(r["strict_rank"] >= 1 for r in rows) / n,
                "lenient_hit@12": sum(r["lenient_rank"] >= 1 for r in rows) / n,
                "mrr": round(mrr, 4),
                "routing_top1": sum(r["routing_top1"] for r in rows) / n,
                "routing_top3": sum(r["routing_top3"] for r in rows) / n,
                "e2e_hit@12": sum(r["e2e_rank"] >= 1 for r in rows) / n}

    metrics = {"overall": agg(results)}
    metrics["by_specialty"] = {s: agg([r for r in results if r["specialty"] == s])
                               for s in sorted({r["specialty"] for r in results})}
    metrics["by_form"] = {f: agg([r for r in results if r["form"] == f])
                          for f in sorted({r["form"] for r in results})}
    for flag in ("case", "colloquial"):
        metrics[f"{flag}=yes"] = agg([r for r in results if r[flag]])
        metrics[f"{flag}=no"] = agg([r for r in results if not r[flag]])

    with open(args.out, "w", encoding="utf-8") as handle:
        json.dump(metrics, handle, ensure_ascii=False, indent=1)

    o = metrics["overall"]
    print(f"\n=== GENEL (n={o['n']}) ===")
    print(f"  Erisim (dogru uzmanlikla)  hit@1: {o['strict_hit@1']:.1%} | "
          f"hit@3: {o['strict_hit@3']:.1%} | hit@12: {o['strict_hit@12']:.1%} | MRR: {o['mrr']}")
    print(f"  Yonlendirme  top1: {o['routing_top1']:.1%} | top3: {o['routing_top3']:.1%}")
    print(f"  Uctan uca (yonlendiricinin sectigiyle)  hit@12: {o['e2e_hit@12']:.1%}")
    print(f"\n  Vaka cerceveli: hit@12 {metrics['case=yes'].get('strict_hit@12', 0):.1%}"
          f" vs vaka-siz {metrics['case=no'].get('strict_hit@12', 0):.1%}")
    print(f"  Hasta dili:   hit@12 {metrics['colloquial=yes'].get('strict_hit@12', 0):.1%}"
          f" vs duz   {metrics['colloquial=no'].get('strict_hit@12', 0):.1%}")
    print("\n  Uzmanlik bazinda hit@12 (en zayif 5):")
    by_spec = [(s, m["strict_hit@12"]) for s, m in metrics["by_specialty"].items() if m]
    for s, v in sorted(by_spec, key=lambda kv: kv[1])[:5]:
        print(f"    {s}: {v:.1%}")
    print("\nMetrikler:", os.path.abspath(args.out))
    return 0


# ----------------------------------------------------------------------------
# LIVE: dağıtık sisteme soru gönderimi (anahtar ASLA gönderilmez)
# ----------------------------------------------------------------------------

def run_live(args) -> int:
    questions = load_jsonl(args.questions)
    if args.offset:
        questions = questions[args.offset:]
    if args.sample and args.sample < len(questions):
        questions = questions[:args.sample]
    token = ""
    if args.token_file:
        with open(args.token_file, encoding="utf-8") as handle:
            token = handle.read().strip()
    if not questions:
        print("Soru yok.")
        return 1
    print(f"{len(questions)} soru gönderiliyor → {args.base_url}/specialists/ask")
    with open(args.out, "w", encoding="utf-8") as out:
        for i, q in enumerate(questions, 1):
            row = {"id": q["id"], "question": q["question"], "status": "error"}
            try:
                req = urllib.request.Request(
                    args.base_url.rstrip("/") + "/specialists/ask",
                    data=json.dumps({"question": q["question"]}).encode("utf-8"),
                    headers={"Content-Type": "application/json",
                             **({"Authorization": f"Bearer {token}"} if token else {})},
                    method="POST")
                with urllib.request.urlopen(req, timeout=180) as resp:
                    body = json.loads(resp.read().decode("utf-8"))
                    row["status"] = "ok"
                    row["answer"] = body.get("answer")
                    row["reasoning"] = body.get("reasoning")
                    row["specialties"] = body.get("specialties")
                    row["sources"] = body.get("sources")
            except urllib.error.HTTPError as exc:
                row["status"] = f"http_{exc.code}"
                if exc.code == 429:
                    out.write(json.dumps(row, ensure_ascii=False) + "\n")
                    out.flush()
                    print("  429: günlük limit doldu; kalan sorular ertelenir.")
                    break
            except Exception as exc:  # ağ/JSON hataları
                row["status"] = f"error: {type(exc).__name__}"
            out.write(json.dumps(row, ensure_ascii=False) + "\n")
            out.flush()
            if i % 10 == 0:
                print(f"  ... {i}/{len(questions)}")
            time.sleep(args.sleep)
    print("Yanıtlar:", os.path.abspath(args.out))
    return 0


# ----------------------------------------------------------------------------
# JUDGE: answers vs held-out anahtar
# ----------------------------------------------------------------------------

def run_judge(args) -> int:
    answers = {row["id"]: row for row in load_jsonl(args.answers) if row.get("id")}
    key_rows = load_jsonl(args.key)
    judged = []
    for k in key_rows:
        a = answers.get(k["id"])
        if not a or a.get("status") != "ok" or not a.get("answer"):
            if a:
                judged.append({"id": k["id"], "specialty": k["specialty"],
                               "form": k["form"], "case": k["case"],
                               "colloquial": k["colloquial"],
                               "verdict": "NO_ANSWER", "f1": 0.0,
                               "cited": False, "status": a.get("status")})
            continue
        answer = a["answer"]
        f1 = content_f1(answer, k["expected_verbatim"])
        src = k["source"] or {}
        base = os.path.basename(src.get("file") or "").rsplit(".", 1)[0].lower()
        section = (src.get("section") or "").lower()
        answer_low = answer.casefold()
        cited = (base[:20] in answer_low) if base else False
        if section and len(section) >= 6 and section in answer_low:
            cited = True
        verdict = "PASS" if f1 >= args.pass_f1 else ("PARTIAL" if f1 >= args.partial_f1 else "FAIL")
        if verdict == "FAIL" and cited and f1 >= args.partial_f1 * 0.6:
            verdict = "PARTIAL"
        judged.append({"id": k["id"], "specialty": k["specialty"], "form": k["form"],
                       "case": k["case"], "colloquial": k["colloquial"],
                       "verdict": verdict, "f1": round(f1, 4), "cited": cited,
                       "status": "ok"})

    with open(args.out, "w", encoding="utf-8") as handle:
        for row in judged:
            handle.write(json.dumps(row, ensure_ascii=False) + "\n")

    n = len(judged)
    if not n:
        print("Karşılaştırılacak yanıt yok.")
        return 1
    dist = Counter(r["verdict"] for r in judged)
    print(f"\n=== JÜRİ SONUCU (n={n}) ===")
    for v in ("PASS", "PARTIAL", "FAIL", "NO_ANSWER"):
        print(f"  {v}: {dist.get(v, 0)} ({dist.get(v, 0) / n:.1%})")
    cited = sum(r["cited"] for r in judged) / n
    print(f"  Kaynak gösteren yanıt: {cited:.1%}")
    print("\nUzmanlık bazında PASS oranı (en zayıf 5):")
    by_spec = defaultdict(list)
    for r in judged:
        by_spec[r["specialty"]].append(r["verdict"] == "PASS")
    for s, lst in sorted(by_spec.items(), key=lambda kv: sum(kv[1]) / len(kv[1]))[:5]:
        print(f"    {s}: {sum(lst) / len(lst):.1%} (n={len(lst)})")
    print("\nAyrıntı:", os.path.abspath(args.out))
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode", required=True, choices=["offline", "live", "judge"])
    parser.add_argument("--questions",
                        default=os.path.join(_REPO_ROOT, "eval", "benchmark", "questions.jsonl"))
    parser.add_argument("--key", help="repo-dışı cevap anahtarı (answer_key.jsonl)")
    parser.add_argument("--answers", help="live modun ürettiği answers.jsonl (judge modu)")
    parser.add_argument("--base-url", help="canlı uygulama kök URL'si (live modu)")
    parser.add_argument("--token-file", help="Bearer token dosyası (live modu)")
    parser.add_argument("--sample", type=int, default=100,
                        help="live modda ilk N soru (günlük limite dikkat)")
    parser.add_argument("--offset", type=int, default=0)
    parser.add_argument("--sleep", type=float, default=1.5)
    parser.add_argument("--pass-f1", type=float, default=0.30)
    parser.add_argument("--partial-f1", type=float, default=0.15)
    parser.add_argument("--out", required=True)
    args = parser.parse_args()
    if args.mode == "offline":
        if not args.key:
            print("--key gerekli (offline)")
            return 1
        return run_offline(args)
    if args.mode == "live":
        if not args.base_url:
            print("--base-url gerekli (live)")
            return 1
        return run_live(args)
    if not (args.key and args.answers):
        print("--key ve --answers gerekli (judge)")
        return 1
    return run_judge(args)


if __name__ == "__main__":
    sys.exit(main())
