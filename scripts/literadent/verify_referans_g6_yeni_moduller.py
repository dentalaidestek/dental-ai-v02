#!/usr/bin/env python3
"""Gecis 6: yeni modul referanslarinin toplu dogrulamasi.

Kapsam (kullanicinin 27-28 Aralik ekran goruntuleri — onceki 59 atifin DISINDAKI moduller):
  - Periodontoloji ve Agiz Hastaliklari (PER-01..15)
  - Endodonti, Rejenerasyon ve Mikro-cerrahi (END-01..15)
  - Agiz, Dis ve Cene Cerrahisi & Implantoloji (CERR-01..14 + CERR-00 kismi)
  - Restoratif (RES-11..15; 1-10 ekranda gorunmedi)

Yontem: PubMed E-utilities (esearch/esummary) + Crossref API; skorlu eslesme raporu.
Bu gecis YALNIZCA aday listeler; son durum karari (DOGRULANDI/KISMEN/DOGRULANAMADI)
kurator tarafindan aday raporu okunarak verilir — onceki 5 gecisle ayni disiplin.
"""
from __future__ import annotations

import argparse
import difflib
import json
from pathlib import Path
import re
import time
import urllib.parse
import urllib.request

ESEARCH = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esearch.fcgi"
ESUMMARY = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esummary.fcgi"
CROSSREF = "https://api.crossref.org/works"

STOP = {"a", "an", "the", "of", "in", "for", "and", "to", "on", "with", "is", "are", "or",
        "derleme", "review", "systematic", "metaanalysis", "meta", "part"}


def _get(url: str, tries: int = 3):
    for attempt in range(tries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "dentalai-referans-dogrulama/1.0"})
            with urllib.request.urlopen(req, timeout=25) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except Exception as exc:  # noqa: BLE001
            if attempt == tries - 1:
                print(f"  HATA {exc}")
                return None
            time.sleep(2)


def toks(s: str) -> set[str]:
    return {t for t in re.findall(r"[a-z0-9]+", (s or "").lower()) if t not in STOP and len(t) > 1}


def title_sim(a: str, b: str) -> float:
    ta, tb = toks(a), toks(b)
    if not ta or not tb:
        return 0.0
    inter = ta & tb
    return len(inter) / min(len(ta), len(tb))


def year_of(s: str):
    m = re.search(r"(19|20)\d{2}", str(s or ""))
    return int(m.group(0)) if m else None


def crossref_best(ref: dict):
    q = f'{ref["baslik"]} {ref["yayin"]} {ref["yil"]}'
    data = _get(f"{CROSSREF}?query.bibliographic={urllib.parse.quote(q)}&rows=5")
    items = (data or {}).get("message", {}).get("items", [])
    out = []
    for it in items:
        title = " ".join(it.get("title") or [""])
        cont = (it.get("container-title") or [""])[0] if (it.get("container-title") or [""]) else ""
        year = ""
        for key in ("published-print", "published-online", "issued", "created"):
            parts = (it.get(key) or {}).get("date-parts") or []
            if parts and parts[0] and parts[0][0]:
                year = str(parts[0][0])
                break
        fams = [a.get("family", "") for a in (it.get("author") or [])]
        out.append({
            "doi": it.get("DOI", ""),
            "title": title,
            "journal": cont,
            "year": year,
            "authors": ", ".join(fams[:6]),
            "vol": it.get("volume", ""),
            "issue": it.get("issue", ""),
            "pages": it.get("page", "") or it.get("article-number", ""),
            "t_sim": round(title_sim(ref["baslik"], title), 2),
            "y_delta": abs((year_of(year) or 0) - (ref["yil"] or 0)),
            "first_au": fams[0] if fams else "",
        })
    out.sort(key=lambda x: (-x["t_sim"], x["y_delta"]))
    return out[:2]


def pubmed_best(ref: dict):
    # basligin ayirt edici 4-6 kelimesi + ilk yazar
    words = [w for w in re.findall(r"[A-Za-z]{4,}", ref["baslik"]) if w.lower() not in STOP][:6]
    fam = ref["yazarlar"].split(",")[0].split(" ")[0].strip()
    term = f"{fam}[Author] AND " + " ".join(f'"{w}"[Title]' for w in words[:4])
    data = _get(f"{ESEARCH}?db=pubmed&retmode=json&retmax=5&term={urllib.parse.quote(term)}")
    ids = (data or {}).get("esearchresult", {}).get("idlist", [])
    if not ids:
        term2 = f"{fam}[Author] AND " + " ".join(words[:3])
        data = _get(f"{ESEARCH}?db=pubmed&retmode=json&retmax=5&term={urllib.parse.quote(term2)}")
        ids = (data or {}).get("esearchresult", {}).get("idlist", [])
    if not ids:
        return []
    s = _get(f"{ESUMMARY}?db=pubmed&retmode=json&id={','.join(str(i) for i in ids)}")
    res = (s or {}).get("result", {})
    out = []
    for p in ids:
        u = res.get(str(p))
        if not u:
            continue
        doi = next((a["value"] for a in u.get("articleids", []) if a.get("idtype") == "doi"), "")
        title = re.sub(r"\.$", "", u.get("title", "") or "")
        out.append({
            "pmid": u.get("uid"),
            "title": title,
            "journal": u.get("source", ""),
            "year": str(u.get("pubdate", ""))[:4],
            "authors": ", ".join((a.get("name") or "") for a in (u.get("authors") or [])[:6]),
            "vol": u.get("volume", ""),
            "issue": u.get("issue", ""),
            "pages": u.get("pages", "") or u.get("elocationid", ""),
            "doi": doi,
            "t_sim": round(title_sim(ref["baslik"], title), 2),
            "y_delta": abs((year_of(str(u.get("pubdate", ""))) or 0) - (ref["yil"] or 0)),
        })
    out.sort(key=lambda x: (-x["t_sim"], x["y_delta"]))
    return out[:2]


def main() -> None:
    parser = argparse.ArgumentParser(description="Yeni LiteraDent modül atıflarını PubMed/Crossref ile aday olarak doğrula.")
    parser.add_argument("--input", type=Path, required=True, help="yeni_modul_refs.json dosyası")
    parser.add_argument("--output", type=Path, default=Path(__file__).resolve().parents[2] / "evaluation" / "literadent" / "yeni_modul_adaylar.json")
    args = parser.parse_args()
    refs = json.loads(args.input.read_text(encoding="utf-8"))
    report = []
    for ref in refs:
        print(f"\n=== {ref['id']} | {ref['yazarlar'][:34]} ({ref['yil']})")
        cr = crossref_best(ref)
        pm = pubmed_best(ref)
        for c in cr:
            print(f"  CR: t={c['t_sim']} dy={c['y_delta']} {c['doi'][:38]} | {c['journal'][:30]} {c['year']} | {c['title'][:70]}")
        for p in pm:
            print(f"  PM: t={p['t_sim']} dy={p['y_delta']} PMID {p['pmid']} | {p['journal'][:30]} {p['year']} {p['vol']}({p['issue']}):{p['pages']} | {p['title'][:70]}")
        report.append({"ref": {k: ref[k] for k in ("id", "modul", "yazarlar", "yil", "baslik", "yayin", "cilt_sayfa")},
                       "crossref": cr, "pubmed": pm})
        time.sleep(0.4)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"\nRAPOR: {args.output}")


if __name__ == "__main__":
    main()
