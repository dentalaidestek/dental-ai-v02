#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""ask_motor.py — GENEL MOTORA DOĞRUDAN SORU (sahip etkileşimi).

Kullanım:
  python3 scripts/ask_motor.py "Apikal periodontit nedir, tedavisi nasıl olur?"
  python3 scripts/ask_motor.py --repl     # art arda soru (motor bir kez yüklenir)

Motor: dental_rag/semantic_kb/motor.py (tek boru hattı: desen → konsept →
örgü → uzmanlık → şikayet zinciri → varlık kartları → dürüst boşluk).
Depo: STAGED (76.175 birim / 11.415 konsept) — v9 doğrulamasının
çalıştığı yapılandırma.
"""
import argparse
import sys
import time
from pathlib import Path

BASE = Path("/home/z/my-project")
sys.path.insert(0, str(BASE / "work" / "wt-brain"))
sys.path.insert(0, str(BASE / "scripts"))

from dental_rag.semantic_kb.motor import GeneralMotor  # noqa: E402
from general_motor_test import STAGED  # noqa: E402


def print_answer(ans: dict) -> None:
    print("─" * 66)
    print("SORU   : %s" % ans["query"])
    print("DESEN  : %s" % (ans.get("pattern_label") or ans.get("pattern", "-")))
    spec = ans.get("specialties_tr") or ans.get("specialties") or ["-"]
    print("ALAN   : %s" % ", ".join(spec))
    if ans.get("resolved_concepts"):
        print("KONSEPT: %s" % ", ".join(c["name"] for c in ans["resolved_concepts"]))
    print("─" * 66)
    if ans.get("honest_empty") or not ans.get("sections"):
        print("DÜRÜST BOŞLUK: bu konuda depoda güvenilir bilgi bulunamadı")
        print("(uydurma yapılmaz — motor boş bırakır).")
        print("─" * 66)
        return
    for sec in ans.get("sections", []):
        print("[%s] %s" % (sec.get("role", "?"), sec.get("why", "")))
        for u in sec.get("units", []):
            print("  • %s" % (u.get("statement") or "").strip())
            src = u.get("source_file") or "-"
            pg = u.get("source_page")
            print("    kaynak: %s%s" % (src, (" s.%s" % pg) if pg else ""))
    for card in ans.get("entity_cards", []) or []:
        print("[VARLIK KARTI · %s] %s" % (card.get("type", ""), card.get("name", "")))
        for k in ("atc", "pmid", "category"):
            if card.get(k):
                print("    %s: %s" % (k.upper(), card[k]))
    print("─" * 66)
    print("kullanılan birim sayısı: %s | desen kodu: %s"
          % (ans.get("n_units"), ans.get("pattern")))


def main() -> None:
    ap = argparse.ArgumentParser(description="Genel motora soru sor")
    ap.add_argument("question", nargs="*", help="soru")
    ap.add_argument("--repl", action="store_true", help="etkileşimli mod")
    args = ap.parse_args()
    t0 = time.time()
    motor = GeneralMotor(STAGED)
    print("[motor hazır: %d birim, %d konsept — %.0f sn]"
          % (len(motor.kb.units), len(motor.concepts), time.time() - t0),
          file=sys.stderr)
    q = " ".join(args.question).strip()
    if q:
        print_answer(motor.answer(q))
        return
    if not args.repl:
        print(__doc__)
        return
    print("Etkileşimli mod — soru yaz, bitirmek için: çık")
    while True:
        try:
            q = input("SORU> ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            break
        if not q:
            continue
        if q.lower() in ("çık", "cik", "quit", "exit"):
            break
        print_answer(motor.answer(q))


if __name__ == "__main__":
    main()
