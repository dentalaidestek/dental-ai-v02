#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""ask_motor.py — MOTORA DOĞRUDAN SORU (tek giriş, motor akıllı, 2027-01-01).

Kullanım:
  python3 scripts/ask_motor.py "Apikal periodontit nedir, tedavisi nasıl olur?"
  python3 scripts/ask_motor.py --repl     # art arda soru (motor bir kez yüklenir)

TEK MOTOR YOLU (sahip emri: motor akıllı olmalı — soru tipini motora
SÖYLEMEZ; kendisi anlar):
  0. ANLAMA        dental_rag.understanding — girdinin tipini ve klinik
                   içeriğini MOTORUN KENDİSİ çözer:
                   SESLI_VAKA / VAKA_ANLATIMI / BILGI_SORUSU
  1a. vaka ise     dental_rag.case_flow — vaka yapısında yanıt:
                   anamnez → eksik alanlar → tanı adayları (depo kanıtıyla)
                   → tedavi/karar → risk → netleştirme
  1b. bilgi ise    uzmanlık yönlendirme (routing, belirti sinyaliyle) +
                   Tek Bilgi Deposu erişimi
  2. ÖĞRENME       her yanıt qa_learning defterine yazılır; yanlış/zaif
                   kararlama depodan kanıtlı düzeltme öğrenir

Motor: app/specialists (TEK BİLGİ DEPOSU knowledge_unified üzerinden retrieval;
      114.563 benzersiz bilgi birimi) + dental_rag anlama/vaka katmanları.
Ağ ÇAĞRISI YOKTUR; tamamen repo içi deterministiktir.
"""
import argparse
import json
import sys
import time
from pathlib import Path

BASE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BASE))


def print_info_answer(pack, question: str, und) -> None:
    """Bilgi sorusu yolu — belirti sinyali yönlendirmeye katılır."""
    from app.specialists.routing import route_question
    decision = route_question(question,
                              symptom_signals=und.uzmanlik_sinyali or None)
    specialty = decision.primary if decision and decision.primary else 'general'
    print("─" * 66)
    print("SORU   : %s" % question)
    print("ANLAMA : %s" % decision.primary)
    print("─" * 66)
    items = pack.retrieve_multi(specialty, [question], top_k=6)
    if not items:
        print("DÜRÜST BOŞLUK: bu konuda depoda güvenilir bilgi bulunamadı")
        print("(uydurma yapılmaz — motor boş bırakır).")
        print("─" * 66)
        return
    for item in items:
        print("  • %s" % (item.statement or '').strip()[:220])
        src = item.source_file or item.specialty or '-'
        pg = item.source_page
        print("    kaynak: %s%s" % (src, (" s.%s" % pg) if pg else ""))
    print("─" * 66)
    print("bulunan birim: %s | alan: %s" % (len(items), specialty))


def ask(pack, question: str, yazdir: bool = True) -> dict:
    """TEK motor çağrısı: önce anlama, sonra tipe göre yanıt. Etiket YOK."""
    from dental_rag.understanding import understand, is_case
    und = understand(question)
    result = {'tip': und.tip, 'soru': question}
    if is_case(und):
        from dental_rag.case_flow import answer_case
        case = answer_case(question, und)
        result.update({
            'vaka': True, 'uzmanlik': (und.uzmanlik_sinyali and
                                        max(und.uzmanlik_sinyali.items(),
                                            key=lambda kv: kv[1])[0]) or None,
            'birim_sayisi': case.birim_sayisi,
            'yanit': case.to_json(),
        })
        if yazdir:
            from dental_rag.case_flow import render_case
            print(render_case(case))
    else:
        from app.specialists.routing import route_question
        decision = route_question(question,
                                   symptom_signals=und.uzmanlik_sinyali or None)
        specialty = decision.primary if decision and decision.primary else 'general'
        items = pack.retrieve_multi(specialty, [question], top_k=6)
        result.update({
            'vaka': False, 'uzmanlik': specialty,
            'birim_sayisi': len(items),
            'birimler': [{'ifade': (i.statement or '')[:240],
                          'kaynak': i.source_file, 'sayfa': i.source_page}
                         for i in items],
        })
        if yazdir:
            print_info_answer(pack, question, und)
    return result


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
        ask(pack, q)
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
        ask(pack, q)


if __name__ == "__main__":
    main()
