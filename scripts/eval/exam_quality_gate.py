#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Çıkarım kalite kapısı — kusurlu kayıtları damgalar, temiz havuzlar üretir.

Kusur sınıfları (örneklem denetiminde kanıtlandı):
  watermark_kalinti : seçenek/kök metninde ÖSYM filigranı kalıntısı (cerrahi sonrası kalan)
  cop_kok           : sayfa-altı/bölüm-başlığı parçalanmış kök
  sayfa_artifact    : seçenek sonunda yalancı sayfa numarası
  bos_secenek/kisa_kok : bozulmuş kayıt

Metin cerrahisi: filigran parçaları, başlık artıkları ve sayfa numaraları kayıttan
AYIKLANIR (silinmez — kayıt damgalanır); cerrahi sonrası hâlâ kusurlu kayıtlar sınav
havuzundan DIŞLANIR.
"""
from __future__ import annotations

import json
import re
from collections import Counter
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
DATA = Path("/home/z/my-project/work/exam_data")

# --------------------------------------------------------------- metin cerrahisi
_SURGERY_PATTERNS = [
    re.compile(r"[\s]*ru YM m[’']?y ve e ya ait ku tir[\. ]?"),
    re.compile(r"[\s]*çb f ha[\s]*"),
    re.compile(r"[\s]*ir k l[\s]*"),
    re.compile(r"[\s]*ki ar şi ı Ö[,.]?[\s]*"),
    re.compile(r"[\s]*ur SY[\s]*"),
    re.compile(r"[\s]*(?:ru So lu ru şta|lar ra Ö fın SY|da M n [’']ni ku n|lla ya nı zıl|la ı i m zn|\. olm ak)"),
    re.compile(r"[\s]*[İA-ZÇĞÖŞÜ]{2,7}\s*TESTİ[\s]*"),
    re.compile(r"[\s]*n kısmına işaretleyiniz[\.\s]*"),
    re.compile(r"[\s]*sayfa(?:yı|sı|ya) (?:çeviriniz|geçiniz|alttaki)[\.\s]*"),
    re.compile(r"\s+\d{1,3}$"),
]


def _surgery(text: str) -> str:
    t = text
    for pat in _SURGERY_PATTERNS:
        t = pat.sub(" ", t)
    return re.sub(r"\s{2,}", " ", t).strip()


# Özgün parçalar: tek başına yeterli kanıt (normal metinde geçmez)
WM_SPECIFIC = [
    "ku tir", "ru So", "çb f ha", "ir k l", "ki ar şi", "ru YM m", "YM m ’y",
    "fın SY", "m zn", "zıl la", "olm az", "şı ı Ö",
]
# Jenerik parçalar: yalnız >=2 AYRI parça birlikte geçerse kanıt sayılır
WM_GENERIC = ["ra Ö", "SY M", "’ni ku", "lla ya", "ya ait ku", "lu ru ş", "da M n"]
JUNK_STEM_RE = re.compile(r"^[\d\s\.]{3,}(KLİNİK|TEMEL|TBT|KBT)|^KLİNİK BİLİML|^TEMEL BİLİML")


def flag_record(q: dict) -> str | None:
    # önce cerrahi: filigran/artifact parçalarını metinden ayıkla
    q["stem"] = _surgery(q["stem"])
    for L in "ABCDE":
        q["options"][L] = _surgery(q["options"].get(L, ""))
    blob = q["stem"] + " " + " ".join(q["options"].values())
    if any(f in blob for f in WM_SPECIFIC):
        return "watermark_kalinti"
    generic_hits = sum(1 for f in WM_GENERIC if f in blob)
    if generic_hits >= 2:
        return "watermark_kalinti"
    if JUNK_STEM_RE.search(q["stem"]) or re.match(r"^[\d\s\.]{4,}", q["stem"]):
        return "cop_kok"
    for L, v in q["options"].items():
        if len(v.strip()) < 2:
            return "bos_secenek"
    if len(q["stem"]) < 20:
        return "kisa_kok"
    return None


def main() -> None:
    report: dict[str, dict] = {}
    for exam in ("dus", "tyt"):
        qs = [json.loads(l) for l in (DATA / f"{exam}_questions.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
        flags: dict[str, str] = {}
        clean = []
        for q in qs:
            f = flag_record(q)
            if f:
                flags[q["question_id"]] = f
            else:
                clean.append(q)
        (DATA / f"{exam}_quality_flags.json").write_text(
            json.dumps(flags, ensure_ascii=False, indent=1), encoding="utf-8")
        (REPO / f"evaluation/{exam}/questions.jsonl").write_text(
            "\n".join(json.dumps(q, ensure_ascii=False) for q in clean), encoding="utf-8")
        report[exam] = {"toplam": len(qs), "kusurlu": len(flags), "temiz": len(clean),
                        "siniflar": dict(Counter(flags.values()))}
        print(f"{exam.upper()}: {len(qs)} kayit -> {len(clean)} temiz, {len(flags)} kusurlu "
              f"({report[exam]['siniflar']})")
    (DATA / "quality_gate_report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
