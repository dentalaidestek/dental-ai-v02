#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""ask_motor_battery.py — batarya sorularını TEK MOTORA sorar (akış kaydıyla).

Akış birebir scripts/ask_motor.py sahibi arayüzüdür:
  1) app.specialists.routing.route_question(soru)          → uzmanlık kararı
  2) knowledge_pack.retrieve_multi(primary, [soru], top_k=6) → Tek Bilgi Deposu
     (knowledge_unified, 114.563 tekil cümle) retrieval
  3) kaynak gösterimi + dürüst boşluk + çelişki adayları

Ek kayıt (davranış gözetimi): RouteDecision üzerindeki İKİNCİL hedefler için
yalnızca birim sayısı toplanır; birincil akış asla değiştirilmez.

Kullanım:
  python3 scripts/ask_motor_battery.py --battery evaluation/motor_qa/battery_tur2.json \
      --out evaluation/motor_qa/runs/tur2-<zaman>.json
"""
from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

BASE = Path(__file__).resolve().parents[1]
import sys
sys.path.insert(0, str(BASE))


def _birim_kaydi(item) -> dict:
    return {
        "statement": (item.statement or "").strip()[:600],
        "details": (item.details or "").strip()[:400],
        "specialty": item.specialty,
        "unit_kind": item.unit_kind,
        "origin": item.origin,
        "source_file": item.source_file,
        "source_section": item.source_section,
        "source_page": item.source_page,
        "score": round(float(item.score or 0.0), 4),
        "evidence_tier": item.evidence_tier or "",
        "bibliografik_sadece": item.is_bibliographic_only,
    }


def main() -> None:
    ap = argparse.ArgumentParser(description="Batarya sorularını motora sor")
    ap.add_argument("--battery", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--top-k", type=int, default=6)
    args = ap.parse_args()

    battery = json.loads(Path(args.battery).read_text(encoding="utf-8"))

    t0 = time.time()
    from app.specialists import knowledge_pack
    from app.specialists.routing import route_question
    knowledge_pack.ensure_loaded()
    load_ms = (time.time() - t0) * 1000.0
    n_units = sum(len(knowledge_pack.notes_units(key)) for key in
                  ('endodontics', 'periodontology', 'orthodontics', 'prosthodontics',
                   'oral_surgery', 'pedodontics', 'restorative', 'oral_pathology',
                   'pharmacology', 'dental_anesthesiology', 'oral_diagnosis_radiology',
                   'surgical_disease'))
    print("motor hazır: örnek birim %d — %.1f sn" % (n_units, load_ms / 1000),
          file=sys.stderr)

    results = []
    for q in battery["questions"]:
        soru = q["soru"]
        rec: dict = {"qid": q["qid"], "kategori": q["kategori"],
                     "kaynak": q["kaynak"], "soru": soru}

        # 1) YÖNLENDİRME
        t = time.time()
        decision = route_question(soru)
        route_ms = (time.time() - t) * 1000.0
        primary = decision.primary if decision and decision.primary else "general"
        targets = [{"specialty": t_.specialty, "label": t_.label,
                    "score": round(float(t_.score), 3),
                    "reasons": list(t_.reasons or [])}
                   for t_ in (decision.targets if decision else ())]
        rec["route"] = {"primary": primary, "multi": bool(decision.multi),
                        "targets": targets, "ms": round(route_ms, 1)}

        # 2) RETRIEVAL (birincil uzmanlık; ask_motor ile aynı)
        t = time.time()
        items = knowledge_pack.retrieve_multi(primary, [soru], top_k=args.top_k)
        retrieve_ms = (time.time() - t) * 1000.0
        rec["retrieval"] = {
            "specialty": primary, "top_k": args.top_k,
            "n_units": len(items),
            "units": [_birim_kaydi(i) for i in items],
            "contradictions": knowledge_pack.detect_unit_contradictions(items),
            "ms": round(retrieve_ms, 1),
        }
        rec["honest_gap"] = len(items) == 0

        # 3) İKİNCİL HEDEF DENETİMİ (yalnızca sayım; akışa etki yok)
        sec = {}
        for t_ in (decision.targets if decision else ())[1:]:
            try:
                sec[t_.specialty] = len(knowledge_pack.retrieve_multi(
                    t_.specialty, [soru], top_k=args.top_k))
            except Exception as exc:  # noqa: BLE001 — denetim hataları kayda geçer
                sec[t_.specialty] = "hata: %s" % exc
        rec["secondary_audit"] = sec
        rec["total_ms"] = round(route_ms + retrieve_ms, 1)
        results.append(rec)
        print("%-7s %-12s alan=%-24s birim=%d %s" % (
            q["qid"], q["kategori"], primary, len(items),
            "(DÜRÜST BOŞLUK)" if not items else ""), file=sys.stderr)

    run = {
        "run_id": Path(args.out).stem,
        "created_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "battery_id": battery["battery_id"],
        "battery_path": args.battery,
        "motor_interface": ("scripts/ask_motor.py akışı: route_question -> "
                            "knowledge_pack.retrieve_multi(primary, [soru], top_k=%d)"
                            % args.top_k),
        "motor": {"pack_units_3+1_ornek": n_units, "load_ms": round(load_ms, 1),
                  "saglayici_cagrisi": 0},
        "results": results,
    }
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(run, ensure_ascii=False, indent=1), encoding="utf-8")
    print("\nrun yazıldı: %s" % out, file=sys.stderr)
    top = sum(1 for r in results if r["honest_gap"])
    print("toplam %d soru | dürüst boşluk %d | ortalama %.0f ms" % (
        len(results), top,
        sum(r["total_ms"] for r in results) / max(len(results), 1)), file=sys.stderr)


if __name__ == "__main__":
    main()
