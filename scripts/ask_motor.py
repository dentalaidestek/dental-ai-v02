#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""ask_motor.py — MOTORA DOĞRUDAN SORU (sahip etkileşimi, repodan çalışır).

Kullanım:
  python3 scripts/ask_motor.py "Apikal periodontit nedir, tedavisi nasıl olur?"
  python3 scripts/ask_motor.py --repl     # art arda soru (motor bir kez yüklenir)

Motor: app/specialists (TEK BİLGİ DEPOSU knowledge_unified üzerinden retrieval;
      114.563 benzersiz bilgi birimi: 17.424 ders notu bölümü -> 60.077 cümle
      + PubMed 36.375 + referanslar 8.253 + derin genişletme 7.142 + ...)
      + uzmanlık yönlendirme (app.specialists.routing).
Ağ ÇAĞRISI YOKTUR; tamamen repo içi deterministiktir. Önceki sürüm kayıp bir
sandbox klasörüne (work/wt-brain + STAGED) bağımlıydı; bu sürüm doğrudan
repodan çalışır (2027-01-01).
"""
import argparse
import sys
import time
from pathlib import Path

BASE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BASE))


def print_answer(motor, pack, question: str) -> None:
    from app.specialists import patient_language
    from app.specialists.routing import route_question
    decision = route_question(question)
    specialty = decision.primary if decision and decision.primary else 'general'
    probe_note = ""
    # Sinyalsiz soru sondası (beyin geliştirme turu 2027-01-02): hiçbir
    # uzmanlık sinyali yoksa (general_dentistry çıkmazı) sorunun içeriğiyle
    # en iyi eşleşen paketler retrieval kanıtıyla hedef olur.
    if specialty == "general_dentistry":
        probe = pack.probe_specialties(question)
        if probe:
            specialty = probe[0]["specialty"]
            probe_note = " (sonda: %s — kanıt skoru %.2f)" % (
                ", ".join("%s %.2f" % (p["specialty"], p["score"]) for p in probe),
                probe[0]["score"])
    print("─" * 66)
    print("SORU   : %s" % question)
    print("ALAN   : %s%s" % (specialty, probe_note))
    # Hasta dili genişletmesi: 'elektrik çarpması gibi' → 'trigeminal nevralji'
    # gibi klinik terim desteği (motor turu 3 bağlaması).
    expansions = [t for t in patient_language.expand_query(question) if t != question]
    if expansions:
        print("DİL GEN: %s" % ", ".join(expansions[:6]))
    print("─" * 66)
    queries = [question] + expansions
    items = pack.retrieve_multi(specialty, queries, top_k=6)
    if not items:
        print("DÜRÜST BOŞLUK: bu konuda depoda güvenilir bilgi bulunamadı")
        print("(uydurma yapılmaz — motor boş bırakır).")
        print("─" * 66)
        _print_active_questions(question)
        return
    for item in items:
        # MADDE 4: artık gerçek retrieval skoru + bileşen dökümü görünür.
        print("  • [%.3f] %s" % (item.score or 0.0, (item.statement or '').strip()[:220]))
        src = item.source_file or item.specialty or '-'
        pg = item.source_page
        print("    kaynak: %s%s" % (src, (" s.%s" % pg) if pg else ""))
        if item.score_debug:
            print("    skor: %s" % item.score_debug)
    print("─" * 66)
    print("bulunan birim: %s | alan: %s" % (len(items), specialty))
    _print_active_questions(question)


def _print_active_questions(question: str) -> None:
    """Aktif soru sorma (madde 6): eksik muayene eksenlerini göster."""
    from app.specialists.active_questioner import build_questions
    questions = build_questions(question)
    if not questions:
        return
    print("EKSİK MUAYENE BİLGİSİ (motorun sorduğu):")
    for q in questions:
        print("  ? %s" % q)


def main() -> None:
    ap = argparse.ArgumentParser(description="Motora soru sor (Tek Bilgi Deposu)")
    ap.add_argument("question", nargs="*", help="soru")
    ap.add_argument("--repl", action="store_true", help="etkileşimli mod")
    args = ap.parse_args()

    t0 = time.time()
    from app.specialists import knowledge_pack
    knowledge_pack.ensure_loaded()
    pack = knowledge_pack
    n = sum(len(pack.notes_units(key)) for key in
            ('endodontics', 'periodontology', 'orthodontics', 'prosthodontics',
             'oral_surgery', 'pedodontics', 'restorative', 'oral_pathology',
             'pharmacology', 'dental_anesthesiology', 'oral_diagnosis_radiology',
             'surgical_disease'))
    print("motor hazır: 3+1 uzmanlık örnek birimi %d — %.1f sn"
          % (n, time.time() - t0), file=sys.stderr)

    q = " ".join(args.question).strip()
    if q:
        print_answer(None, pack, q)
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
        print_answer(None, pack, q)


if __name__ == "__main__":
    main()
