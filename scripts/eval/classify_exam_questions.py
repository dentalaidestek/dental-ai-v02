#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Soru sınıflandırıcı (deterministik) — DUS uzmanlık önerisi + TYT tip önerisi.

Çıktılar ÖSYM resmî etiketi DEĞİLDİR (resmî etiket yayımlanmaz); motor önerisidir:
  - DUS: dental_rag.semantic_kb.detect_specialties (top-1/top-3)
  - TYT: buluşsal soru-tipi kuralları (paragraf/ana düşünce/çıkarım/...)

Kullanım:
  python3 scripts/eval/classify_exam_questions.py --exam dus --questions <jsonl> --out <json>
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT))


def classify_tyt(q: dict) -> str:
    body = q.get("passage") or ""
    if len(q["stem"]) > len(body):
        body = q["stem"]
    text = (body + " " + q["stem"]).lower()
    opts = " ".join(q["options"].values()).lower()
    if re.search(r"\(I+V?\)", opts) or "anlamlı bir bütün" in text:
        return "cumle_siralama"
    if re.search(r"akışını bozan|anlatım bozukluğu|çıkarılırsa", text):
        return "anlatim_butunlugu"
    if re.search(r"ana düşünce|ana duygu|tema|özünü", text):
        return "ana_dusunce"
    if re.search(r"yardımcı düşünce|anlatım teknikleriyle", text):
        return "yardimci_dusunce"
    if re.search(r"çıkarım yapılamaz|çıkarılamaz|varılabilecek|ulaşılabilecek", text):
        return "cikarim"
    if re.search(r"yazar(?:ın).{0,20}(amac|tutum|eğilim)|eleştiri|hiciv", text):
        return "yazarin_amac_tutumu"
    if re.search(r"sözcüğü|bu cümlede.{0,30}anlamı|deyim|mecaz", text) and len(body) < 300:
        return "sozcuk_cumle_baglami"
    if len(body) >= 280:
        return "uzun_metin_anlama_cikarim"
    return "genel_turkce_soru"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--exam", choices=["dus", "tyt"], required=True)
    ap.add_argument("--questions", required=True)
    ap.add_argument("--out", required=True)
    args = ap.parse_args()
    qs = [json.loads(l) for l in Path(args.questions).read_text(encoding="utf-8").splitlines() if l.strip()]
    out: dict[str, dict] = {}
    if args.exam == "dus":
        from dental_rag.semantic_kb import detect_specialties
        for q in qs:
            top = detect_specialties(q["stem"] + " " + " ".join(q["options"].values()))[:3]
            out[q["question_id"]] = {"specialty_auto_top1": top[0] if top else "belirsiz",
                                     "specialty_auto_top3": top, "resmi_mi": False}
    else:
        for q in qs:
            out[q["question_id"]] = {"type_auto": classify_tyt(q), "resmi_mi": False}
    Path(args.out).write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"{len(out)} kayit -> {args.out}")


if __name__ == "__main__":
    main()
