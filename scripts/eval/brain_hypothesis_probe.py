#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Beyin hipotez katmanı eksik testi — DETERMİNİSTİK (z-ai YOK).

Amaç: gold tanı adı, ClinicalThinkingEngine'in top-K hipotezlerinde geçiyor
mu? Vaka başına LLM çağrısı yapılmadan, yalnız deterministik katman ölçülür.
Bu araç GELİŞTİRME diyagnostiğidir; son kabul metriği değildir.

DİKKAT (held-out disiplini): --cases dosyası gold etiket taşır; repoya ASLA
girmez. Çıktı raporu da gold içerdiği için local dışında paylaşılmaz.

Kullanım:
  python3 scripts/eval/brain_hypothesis_probe.py --cases <cases_500.jsonl> \
      --out <rapor.json> [--dev 250]
  --dev: yalnız ilk N vakayı ölçer (geliştirme alt kümesi; kalanı holdout).
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from dental_rag.semantic_kb.store import norm_tr, tokens  # noqa: E402
from dental_rag.semantic_kb.thinking import ClinicalThinkingEngine  # noqa: E402

STOP = {"ve", "bir", "bu", "ile", "için", "dair", "olan", "görülen", "hastalığı",
        "hastalık", "tablosu", "sendromu", "belirtileri", "tanısı", "bağlı",
        "gelişen", "tedavi"}


def core_name(name: str) -> str:
    n = norm_tr(name).split("—")[0].strip()
    return re.sub(r"\s*\(.*\)$", "", n).strip()


def core_tokens(name: str) -> set:
    return {t for t in tokens(core_name(name)) if len(t) >= 4} - STOP


def match(gold: str, hyp_name: str) -> str:
    gt, ht = core_tokens(gold), core_tokens(hyp_name)
    if not gt or not ht:
        return "yok"
    if core_name(gold) == core_name(hyp_name):
        return "tam"
    inter = gt & ht
    if inter and len(inter) / min(len(gt), len(ht)) >= 0.5:
        return "tam"
    if inter and len(inter) >= 2:
        return "kısmi"
    if inter and len(inter) == 1 and (len(gt) == 1 or len(ht) == 1):
        return "tam"
    return "yok"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--cases", required=True, help="gold etiketli vaka dosyası (repoya girmez)")
    ap.add_argument("--out", required=True, help="çıktı raporu (gold içerir — local kalır)")
    ap.add_argument("--dev", type=int, default=0,
                    help="yalnız ilk N vaka (geliştirme alt kümesi)")
    args = ap.parse_args()

    sample = json.loads(Path(args.cases).read_text(encoding="utf-8"))
    if args.dev:
        sample = sample[: args.dev]
    eng = ClinicalThinkingEngine()
    hits = {"tam1": 0, "tam3": 0, "tam6": 0, "aile6": 0}
    fails = []
    for i, rec in enumerate(sample):
        c = rec["case"]
        gold_tr = rec["gold"].get("diagnosis_tr") or rec["gold"].get("diagnosis", "")
        u = eng.understand(text=c.get("question", ""), structured=c.get("input", {}))
        hyps = eng.hypothesize(u["findings"], u["specialties"], top_k=6)
        names = [h.name for h in hyps]
        res = [match(gold_tr, nm) for nm in names]
        tam_pos = next((k for k, r in enumerate(res) if r == "tam"), None)
        kismi = any(r == "kısmi" for r in res)
        if tam_pos is not None:
            hits["tam6"] += 1
            if tam_pos < 3:
                hits["tam3"] += 1
            if tam_pos == 0:
                hits["tam1"] += 1
        elif kismi:
            hits["aile6"] += 1
        if tam_pos is None and not kismi:
            fails.append({"id": rec["id"], "gold": gold_tr,
                          "gold_en": rec["gold"].get("diagnosis", ""),
                          "specialty": rec["gold"].get("specialty", ""),
                          "top6": names, "findings_n": u["n_findings"]})
        if (i + 1) % 50 == 0:
            print(f"  ...{i + 1}/{len(sample)}", flush=True)
    n = len(sample)
    out = {"n": n, "tam_top1": hits["tam1"], "tam_top3": hits["tam3"],
           "tam_top6": hits["tam6"], "aile_top6": hits["aile6"],
           "yok_top6": n - hits["tam6"] - hits["aile6"],
           "oran": {k: round(v / n, 4) for k, v in
                    [("tam_top1", hits["tam1"]), ("tam_top3", hits["tam3"]),
                     ("tam_top6", hits["tam6"]), ("aile_top6", hits["aile6"]),
                     ("yok_top6", n - hits["tam6"] - hits["aile6"])]},
           "basarisiz_vakalar": fails}
    Path(args.out).write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps({k: out[k] for k in out if k != "basarisiz_vakalar"},
                     ensure_ascii=False, indent=1))
    sp = Counter(f["specialty"] for f in fails)
    print("Başarısızlık uzmanlık dağılımı:", dict(sp.most_common()))


if __name__ == "__main__":
    main()
