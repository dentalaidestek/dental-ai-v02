#!/usr/bin/env python3
"""Gecis 5: son dogrulama turu (kalan inatci kunyeler + Fleming PMID)."""
from __future__ import annotations

import json
import time
import urllib.parse
import urllib.request

ESEARCH = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esearch.fcgi"
ESUMMARY = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esummary.fcgi"
CROSSREF = "https://api.crossref.org/works"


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


def pm_search(label: str, term: str, n: int = 4) -> None:
    print(f"\n### {label}")
    print(f"    Q: {term}")
    data = _get(f"{ESEARCH}?db=pubmed&retmode=json&retmax={n}&term={urllib.parse.quote(term)}")
    ids = (data or {}).get("esearchresult", {}).get("idlist", [])
    print(f"    {len(ids)} sonuc: {ids}")
    if ids:
        s = _get(f"{ESUMMARY}?db=pubmed&retmode=json&id={','.join(str(i) for i in ids)}")
        res = (s or {}).get("result", {})
        for p in ids:
            u = res.get(str(p))
            if not u:
                continue
            doi = next((a["value"] for a in u.get("articleids", []) if a.get("idtype") == "doi"), "")
            print(f"    PMID {u.get('uid')} | {str(u.get('pubdate',''))[:4]} | {u.get('source','')} | "
                  f"{u.get('volume','')}({u.get('issue','')}):{u.get('pages','') or u.get('elocationid','')} | DOI {doi}")
            print(f"      {u.get('title','')}")
    time.sleep(0.4)


def crq(label: str, query: str, rows: int = 4, filt: str = "") -> None:
    print(f"\n### {label} [CROSSREF]")
    print(f"    Q: {query} {filt}")
    data = _get(f"{CROSSREF}?query.bibliographic={urllib.parse.quote(query)}&rows={rows}{filt}")
    items = (data or {}).get("message", {}).get("items", [])
    for it in items:
        title = " ".join(it.get("title") or [])[:88]
        cont = (it.get("container-title") or [""])
        year = ""
        for key in ("published-print", "published-online", "issued"):
            parts = (it.get(key) or {}).get("date-parts") or []
            if parts and parts[0] and parts[0][0]:
                year = str(parts[0][0])
                break
        au = ", ".join(f"{a.get('family','')} {a.get('given','')[:1]}" for a in (it.get("author") or [])[:4])
        print(f"    DOI {it.get('DOI','')} | {year} | {cont[0][:30]} | {title}")
        if au:
            print(f"       AU: {au}")
    time.sleep(0.4)


pm_search("ORT-09 Fleming self-ligating sysrev", 'Fleming PS[Author] AND self-ligating[Title] AND systematic')

crq("RAD-02 Perio 2000 77(1) 2018", "Periodontology 2000 2018 77 1 cone beam computed tomography review")
crq("RAD-12 Merszad yazar var mi", "Merszad deep learning periodontitis")
crq("PED-03 Bossu pediatric biomaterials", "Bossu Saccucci Salucci biomaterials pediatric dentistry review")
crq("PED-01 Hall technique BMC Innes", "Innes Hall Technique carious primary molars BMC Oral Health systematic")
crq("BIO-09 Breschi 2018 MMPs review", "Breschi Maravic Cunha Comba Cadenaro 2018 dentin bonding review")
crq("RAD-05 Horner EJDE cone beam", "Horner Islam Flygare Tsiklakis Whaites cone beam education")
crq("PED-04b Dhar evidence-based pulp", "Dhar evidence-based update pediatric pulp therapy clinical report")
crq("GER-03 Shay evolving face", "Shay evolving face geriatric dentistry JADA")
crq("GER-05 Beumer maxillofacial prosthetics", "Beumer Faulkner Shah Moy fundamentals maxillofacial prosthetics Quintessence")
crq("GER-01 Walls Steele JPHD", "Walls Steele dentistry oral health older people Journal Public Health Dentistry")
crq("ORT-02 Chang Roberts 2019 mini", "Chang Roberts 2019 mini-implants beethoven semortho primary secondary")

print("\nGECIS 5 BITTI")
