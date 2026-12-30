#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""TYT TÜRKÇE kör sınav koşucusu — GERÇEK ÖSYM paragraf soruları.

Türkçe paragraf anlama bir DİL KAVRAMA görevidir: LLM katmanı (glm-4-plus)
sınanır; radyografik Vision motoru BU görevde kullanılmaz (motor-task eşleşmesi
korunur). İki koridor:
  llm_direct : glm-4-plus tek atış
  tyt_chain  : Akademik AI tarzı çok-adımlı talimat (önce parçayı çözümle,
               sonra harfi ver) — üretim 'uzun yanıt' hattının temsili

ALTIN DİSİPLİN: anahtar (answer_keys/tyt_keys_LOCAL.jsonl) yalnız puanlamada.

Kullanım:
  python3 run_tyt_paragraph_exam.py --lane llm_direct [--paragraph-only] [--tag v1]
  python3 run_tyt_paragraph_exam.py --score --tag v1
"""
import argparse
import json
import re
import subprocess
import sys
import time
from pathlib import Path

BASE = Path("/home/z/my-project")
DATA = BASE / "work" / "exam_data"
PRED_DIR = DATA / "predictions"
PRED_DIR.mkdir(parents=True, exist_ok=True)

SYS_TYT = ("TYT Türkçe testi koşucususun. Paragrafı dikkatle oku, soruyu ve "
           "seçenekleri incele, YALNIZCA doğru seçeneğin harfini (A, B, C, D veya E) "
           "yaz. Açıklama yok, sadece tek harf.")
SYS_TYT_CHAIN = ("TYT Türkçe testi koşucususun. Önce parçanın ana düşüncesini "
                 "kendine belirle, ardından çeldiricileri ele. Yanıt olarak "
                 "YALNIZCA doğru seçeneğin harfini (A-E) yaz.")


def zai(prompt, system=None, retries=5):
    waits = [30, 60, 120, 180, 240]
    for attempt in range(retries):
        try:
            cmd = ["z-ai", "chat", "-p", prompt, "-o", "/tmp/_zai_tyt_out.json"]
            if system:
                cmd += ["-s", system]
            r = subprocess.run(cmd, capture_output=True, text=True, timeout=180)
            if r.returncode != 0:
                raise RuntimeError(f"rc={r.returncode}")
            d = json.loads(Path("/tmp/_zai_tyt_out.json").read_text(encoding="utf-8"))
            content = (d.get("choices") or [{}])[0].get("message", {}).get("content", "")
            if content.strip():
                return content.strip()
            raise RuntimeError("boş yanıt")
        except Exception as e:
            wait = waits[min(attempt, len(waits) - 1)]
            print(f"  [yeniden {attempt+1}/{retries}] {str(e)[:60]} — {wait}s", flush=True)
            time.sleep(wait)
    return ""


def build_prompt(rec):
    opts = "\n".join(f"{k}) {v}" for k, v in sorted(rec["options"].items()))
    return ("PARÇA VE SORU:\n" + rec["text"] + "\n\nSEÇENEKLER:\n" + opts +
            "\n\nYanıt: yalnız A/B/C/D/E harfi.")


def extract_letter(text):
    m = re.search(r"\b([A-E])\b", (text or "").strip().upper())
    return m.group(1) if m else None


def load_questions(paragraph_only=True):
    recs = []
    with open(DATA / "tyt_records_LOCAL.jsonl", encoding="utf-8") as f:
        for line in f:
            if not line.strip():
                continue
            r = json.loads(line)
            if paragraph_only and not r.get("is_paragraph"):
                continue
            recs.append({k: r[k] for k in ("qid", "year", "number", "text",
                                           "options", "type", "is_paragraph")})
    return recs


def run(lane, tag, limit=None, paragraph_only=True):
    assert lane in ("llm_direct", "tyt_chain")
    preds_path = PRED_DIR / f"tyt_{lane}_{tag}.jsonl"
    done = set()
    if preds_path.exists():
        for line in open(preds_path, encoding="utf-8"):
            if line.strip():
                done.add(json.loads(line)["qid"])
    recs = [r for r in load_questions(paragraph_only) if r["qid"] not in done]
    if limit:
        recs = recs[:limit]
    print(f"[{lane}] {len(recs)} soru koşulacak ({len(done)} zaten var)", flush=True)
    t0 = time.time()
    for i, rec in enumerate(recs):
        sysp = SYS_TYT if lane == "llm_direct" else SYS_TYT_CHAIN
        out = zai(build_prompt(rec), sysp)
        letter = extract_letter(out)
        if letter is None:
            # kota/hata: kayıt YAZMA — qid 'done' olmasın, sonraki turda tekrar dene
            print("  [atlandı]", rec["qid"], "— yanıt yok", flush=True)
            time.sleep(60)
            continue
        pred = {"qid": rec["qid"], "year": rec["year"], "number": rec["number"],
                "type": rec["type"], "lane": lane, "pred": letter,
                "raw": (out or "")[:80], "sec": round(time.time() - t0, 1)}
        with open(preds_path, "a", encoding="utf-8") as f:
            f.write(json.dumps(pred, ensure_ascii=False) + "\n")
        if (i + 1) % 10 == 0:
            print(f"  {i+1}/{len(recs)} (%.0f sn)" % (time.time() - t0), flush=True)
    print(f"[{lane}] bitti: {preds_path}", flush=True)


def score(tag, paragraph_only=True):
    KEYS = DATA / "answer_keys" / "tyt_keys_LOCAL.jsonl"
    keys = {}
    for line in open(KEYS, encoding="utf-8"):
        if line.strip():
            d = json.loads(line)
            keys[d["qid"]] = d["answer"]
    report = {}
    for lane in ("llm_direct", "tyt_chain"):
        p = PRED_DIR / f"tyt_{lane}_{tag}.jsonl"
        if not p.exists():
            continue
        preds = [json.loads(l) for l in open(p, encoding="utf-8") if l.strip()]
        n = ok = blank = 0
        by_type = by_year = {}
        for pred in preds:
            key = keys.get(pred["qid"])
            if not key:
                continue
            n += 1
            if pred["pred"] is None:
                blank += 1
            if pred["pred"] == key:
                ok += 1
            t = by_type.setdefault(pred["type"], [0, 0])
            t[0] += 1
            if pred["pred"] == key:
                t[1] += 1
            y = by_year.setdefault(pred["year"], [0, 0])
            y[0] += 1
            if pred["pred"] == key:
                y[1] += 1
        if n:
            report[lane] = {
                "n_scored": n, "correct": ok, "blank": blank,
                "accuracy_pct": round(100 * ok / n, 1),
                "by_type": {k: {"n": v[0], "acc_pct": round(100 * v[1] / v[0], 1)}
                            for k, v in sorted(by_type.items())},
                "by_year": {k: {"n": v[0], "acc_pct": round(100 * v[1] / v[0], 1)}
                            for k, v in sorted(by_year.items())},
            }
    out = DATA / "reports" / f"tyt_score_{tag}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps({k: {kk: v[kk] for kk in ("n_scored", "correct", "accuracy_pct")}
                      for k, v in report.items()}, ensure_ascii=False, indent=1))
    print("rapor:", out)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--lane", default="llm_direct")
    ap.add_argument("--tag", default="v1")
    ap.add_argument("--limit", type=int, default=None)
    ap.add_argument("--all", action="store_true", help="paragraf dışı sorular dahil")
    ap.add_argument("--score", action="store_true")
    a = ap.parse_args()
    if a.score:
        score(a.tag)
    else:
        run(a.lane, a.tag, a.limit, paragraph_only=not a.all)


if __name__ == "__main__":
    main()
