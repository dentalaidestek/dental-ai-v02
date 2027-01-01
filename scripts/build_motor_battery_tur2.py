#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""build_motor_battery_tur2.py — Motor Turu 2 bataryası (sesli diyalog + bilgi + vaka).

Sahip kuralı (Issue #290, 2027-01-01): tek bir motor var; her çalışma o motora
sorulur, cevabı incelenir. Bu kurucu, tur 2 bataryasını ÜÇ kategoriden üretir:

  A) sesli_dialog  — ai_motor/fixtures/shadow_cases.json içindeki sesli muayene
                    gölge senaryolarının klinik çekirdeğinden türetilmiş 12 soru
                    (her soru senaryonun anamnez/kullanıcı öyküsüne sadıktır)
  B) bilgi         — 3 düz bilgi sorusu + 8 DUS soru gövdesi (uzmanlık dağılımı
                    temsili; sınav tüketicisi examiner.py gibi SADECE gövde)
                    + 1 TYT paragraf sorusu (davranış kaydı için)
  B) vaka          — evaluation/real_clinical_cases/cases_500.jsonl içinden
                    12 farklı kümeden gerçek vaka anlatımı (birebir metin)

Çıktı: evaluation/motor_qa/battery_tur2.json (belirleyici; qid'ler sabittir).
"""
from __future__ import annotations

import json
import re
from pathlib import Path

BASE = Path(__file__).resolve().parents[1]
OUT = BASE / "evaluation/motor_qa/battery_tur2.json"

# --------------------------------------------------------------------------
# A) SESLİ DİYALOG — shadow_cases.json senaryolarından türetilmiş sorular
# --------------------------------------------------------------------------
SESLI = [
    ("T2-S01", "shadow-001-full-anamnesis",
     "Soğukla artan ve iki gündür süren diş sızısının olası nedenleri nelerdir?"),
    ("T2-S02", "shadow-002-mronj-risk",
     "Alendronat kullanan hastada diş çekimi öncesi hangi riskler değerlendirilmelidir?"),
    ("T2-S03", "shadow-003-anticoagulant-risk",
     "Warfarin kullanan hastada diş çekimi öncesi nelere dikkat edilmelidir?"),
    ("T2-S04", "shadow-004-allergy-contradiction",
     "Penisilin alerjisi olan hastada hangi antibiyotiklerden kaçınılmalıdır?"),
    ("T2-S05", "shadow-005-pregnancy-imaging",
     "Gebelikte dental radyografi çekilebilir mi?"),
    ("T2-S06", "shadow-006-diabetes-implant",
     "İnsülin kullanan diyabet hastasında implant yerleştirilirken nelere dikkat edilmelidir?"),
    ("T2-S07", "shadow-007-restoration-material",
     "Kırılan bir dolgunun tedavi seçenekleri nelerdir?"),
    ("T2-S13", "shadow-013-missing-info",
     "Çiğneme sırasında üç haftadır süren ağrının olası nedenleri nelerdir?"),
    ("T2-S14", "shadow-014-systemic-multi",
     "Amlodipin gibi kalsiyum kanal blokerleri diş etinde büyümeye yol açar mı?"),
    ("T2-S18", "shadow-018-retreat-pain",
     "İki yıl önce kanal tedavisi yapılan dişte tekrarlayan ağrının olası nedenleri nelerdir?"),
    ("T2-S19", "shadow-019-dry-socket",
     "Diş çekimi sonrası alveolar osteit nasıl oluşur ve nasıl tedavi edilir?"),
    ("T2-S20", "shadow-020-denture-fit",
     "Uyumsuz protez kullanan hastada hangi sorunlar görülebilir?"),
]

# --------------------------------------------------------------------------
# B) BİLGİ — düz sorular + DUS gövdeleri + TYT
# --------------------------------------------------------------------------
DUZ = [
    ("T2-B01", "düz bilgi", "Apikal periodontit nedir, tedavisi nasıl olur?"),
    ("T2-B02", "düz bilgi", "Lokal anestezide lidokainin maksimum güvenli dozu nedir?"),
    ("T2-B03", "düz bilgi", "Dental implant uygulamasının kontrendikasyonları nelerdir?"),
]
DUS_QIDS = [
    "DUS-2014-sonbahar-KBT-063",  # endodontik flare-up (Endodonti)
    "DUS-2017-TBT-009",           # periodontal ligament kökeni (Periodontoloji)
    "DUS-2012-sonbahar-KBT-015",  # çevresel kroşeler (Protetik)
    "DUS-2015-KBT-027",           # maloklüzyon nedeni (Ortodonti)
    "DUS-2014-sonbahar-KBT-049",  # akut oklüzal travma (ADÇ Cerrahisi)
    "DUS-2015-TBT-024",           # normal flora içermez (Pedodonti)
    "DUS-2012-ilkbahar-TBT-024",  # imipenem mekanizması (Farmakoloji)
    "DUS-2017-KBT-010",           # amalgam plastik deformasyon (Restoratif)
]
TYT_QID = "TYT-2018-003"

# --------------------------------------------------------------------------
# C) VAKA — cases_500.jsonl, küme temsili (mesh_tag başına 1 vaka)
# --------------------------------------------------------------------------
VAKA_KUMELER = [
    "endodontics", "periodontology", "implant", "tmj", "oral_surgery",
    "cyst_cr", "anesthesia2", "trauma", "developmental", "materials",
    "pain2", "orthodontics",
]


def _temizle(text: str) -> str:
    """OCR tire-artı-satır sonu kırıklarını düzeltip boşlukları toparlar."""
    t = (text or "").replace("-\n", "").replace("\n", " ")
    t = re.sub(r"\s+", " ", t).strip()
    return t


def main() -> None:
    questions: list[dict] = []

    # A) sesli diyalog
    for qid, case_id, soru in SESLI:
        questions.append({
            "qid": qid, "kategori": "sesli_dialog",
            "kaynak": f"ai_motor/fixtures/shadow_cases.json#{case_id}",
            "soru": soru,
        })

    # B) bilgi
    for qid, kay, soru in DUZ:
        questions.append({"qid": qid, "kategori": "bilgi", "kaynak": kay, "soru": soru})

    dus = {json.loads(l)["qid"]: json.loads(l)
           for l in open(BASE / "evaluation/dus/dus_questions.jsonl", encoding="utf-8")}
    for qid in DUS_QIDS:
        r = dus[qid]
        questions.append({
            "qid": "T2-B%02d" % (len(questions) + 1), "kategori": "bilgi",
            "kaynak": f"evaluation/dus/dus_questions.jsonl#{qid} ({r['specialty']})",
            "soru": _temizle(r["text"]),
            "secenekler": r.get("options") or {},
        })
    tyt = {json.loads(l)["qid"]: json.loads(l)
           for l in open(BASE / "evaluation/tyt/tyt_questions.jsonl", encoding="utf-8")}
    r = tyt[TYT_QID]
    questions.append({
        "qid": "T2-B%02d" % (len(questions) + 1), "kategori": "bilgi",
        "kaynak": f"evaluation/tyt/tyt_questions.jsonl#{TYT_QID} (TYT paragraf)",
        "soru": _temizle(r["text"]),
        "secenekler": r.get("options") or {},
    })

    # C) vaka
    secilen = {}
    for line in open(BASE / "evaluation/real_clinical_cases/cases_500.jsonl",
                     encoding="utf-8"):
        c = json.loads(line)
        kume = c["source"].get("mesh_tag") or "?"
        if kume in VAKA_KUMELER and kume not in secilen:
            secilen[kume] = c
    for kume in VAKA_KUMELER:
        c = secilen[kume]
        questions.append({
            "qid": "T2-V%02d" % (len(questions) + 1), "kategori": "vaka",
            "kaynak": ("evaluation/real_clinical_cases/cases_500.jsonl#%s "
                       "(kume=%s, kaynak_pmid=%s)" % (c["id"], kume,
                                                      c["source"].get("pmid"))),
            "soru": _temizle(c["question"]),
        })

    battery = {
        "battery_id": "motor-tur2-sesli-bilgi-vaka-20270101",
        "purpose": ("Motor Turu 2 — tek motora üç kategoriden (sesli diyalog, "
                    "bilgi, vaka) soru; akış birebir scripts/ask_motor.py "
                    "(route_question -> knowledge_pack.retrieve_multi, top_k=6)."),
        "olusturma": "2027-01-01",
        "soru_sayisi": len(questions),
        "kategoriler": {"sesli_dialog": 12, "bilgi": 12, "vaka": 12},
        "questions": questions,
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(battery, ensure_ascii=False, indent=1), encoding="utf-8")
    print("batarya yazıldı: %s (%d soru)" % (OUT, len(questions)))
    for q in questions:
        print("  %-7s %-12s %s" % (q["qid"], q["kategori"], q["soru"][:70]))


if __name__ == "__main__":
    main()
