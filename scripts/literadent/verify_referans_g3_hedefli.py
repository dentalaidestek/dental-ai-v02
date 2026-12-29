#!/usr/bin/env python3
"""Gecis 3: kalan supheli/çozulemeyen referanslar icin hedefli sorgular."""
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


def summarize(pmids: list[str]) -> dict:
    if not pmids:
        return {}
    data = _get(f"{ESUMMARY}?db=pubmed&retmode=json&id={','.join(pmids)}")
    return (data or {}).get("result", {})


def fmt(u: dict) -> str:
    doi = next((a["value"] for a in u.get("articleids", []) if a.get("idtype") == "doi"), "")
    authors = ", ".join(a.get("name", "") for a in (u.get("authors") or [])[:4])
    return (f"PMID {u.get('uid')} | {str(u.get('pubdate',''))[:4]} | {u.get('source','')} | "
            f"{u.get('volume','')}({u.get('issue','')}):{u.get('pages','') or u.get('elocationid','')} | DOI {doi}\n"
            f"      {u.get('title','')}\n      AU: {authors}")


def search(label: str, term: str, n: int = 4) -> None:
    print(f"\n### {label}")
    print(f"    Q: {term}")
    data = _get(f"{ESEARCH}?db=pubmed&retmode=json&retmax={n}&term={urllib.parse.quote(term)}")
    ids = (data or {}).get("esearchresult", {}).get("idlist", [])
    print(f"    {len(ids)} sonuc: {ids}")
    res = summarize([str(i) for i in ids])
    for pmid in ids:
        u = res.get(str(pmid))
        if u:
            print("   ", fmt(u))
    time.sleep(0.4)


def cr(label: str, doi: str) -> None:
    print(f"\n### {label} [DOI LOOKUP]")
    data = _get(f"{CROSSREF}/{doi}")
    m = (data or {}).get("message", {})
    title = " ".join(m.get("title") or [])[:90]
    cont = m.get("container-title") or [""]
    year = ""
    for key in ("published-print", "published-online", "issued"):
        parts = (m.get(key) or {}).get("date-parts") or []
        if parts and parts[0] and parts[0][0]:
            year = str(parts[0][0])
            break
    print(f"    {doi} -> {year} | {cont[0][:40]} | {str(m.get('publisher',''))[:25]} | {title}")
    au = [f"{a.get('family','')} {a.get('given','')[:1]}" for a in (m.get("author") or [])[:4]]
    print(f"    AU: {', '.join(au)} | type={m.get('type','')}")
    time.sleep(0.4)


def crq(label: str, query: str, filt: str = "", rows: int = 3) -> None:
    print(f"\n### {label} [CROSSREF Q]")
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
        au = [f"{a.get('family','')} {a.get('given','')[:1]}" for a in (it.get("author") or [])[:3]]
        print(f"    DOI {it.get('DOI','')} | {year} | {cont[0][:34]} | {title}")
        if au:
            print(f"       AU: {', '.join(au)}")
    time.sleep(0.4)


# --- PubMed hedefli ---
search("BIO-01 Van Meerbeek bonding agents 2020",
       'Van Meerbeek[Author] AND 2020[PDAT] AND bonding[Title]')
search("BIO-06 Demarco not only a matter of materials",
       'Demarco[Author] AND matter of materials[Title]')
search("RES-01 Innes managing carious lesions",
       'Innes[Author] AND Managing carious lesions[Title]')
search("PED-04b Dhar pulp 2017",
       'Dhar V[Author] AND pulp[Title] AND 2017[PDAT]')
search("PED-06 Gao SDF clinical trials",
       'Gao SS[Author] AND silver diamine fluoride[Title] AND arresting')
search("RAD-09 Cantu bitewing CNN JDR 2020",
       'Cantu[Author] AND deep learning[Title] AND caries[Title] AND 2020[PDAT]')
search("GER-01 Walls 2004 older",
       'Walls AW[Author] AND 2004[PDAT]')
search("GER-03 Shay 2002",
       'Shay K[Author] AND 2002[PDAT]')
search("GER-04 Ettinger 2015",
       'Ettinger RL[Author] AND 2015[PDAT]')

# --- Crossref DOI bakimi ---
cr("BIO-02 IJMS 22(8):4116", "10.3390/ijms22084116")
cr("BIO-15 IJERPH 18(6):3226", "10.3390/ijerph18063226")
cr("PED-03 Materials 13(5):1170", "10.3390/ma13051170")
cr("ORT-12 JOMS 2009.04.095", "10.1016/j.joms.2009.04.095")
cr("RAD-06 J Dent 103564 (2021)", "10.1016/j.jdent.2021.103564")

# --- Crossref sorgulari ---
crq("ORT-01 Invisalign J Clin Exp Dent",
    "Clinical efficacy Invisalign aligners systematic review Journal of Clinical and Experimental Dentistry 2019")
crq("ORT-02 Chang primary secondary mini-implants",
    "Chang Liu Roberts primary secondary mini-implants orthodontics")
crq("ORT-04 Nimeri accelerated orthodontics",
    "Nimeri Kau accelerated orthodontics systematic review Angle Orthodontist")
crq("ORT-09 Fleming self-ligating claims",
    "Fleming DiBiase Lee self-ligating brackets deliver claims")
crq("ORT-13 Tamer clear aligners Turk J Orthod",
    "Tamer Ozas Marsan clear aligners scientific evidence Turkish Journal of Orthodontics")
crq("ORT-14 Parihar pain perception appliances",
    "Parihar pain perception orthodontic treatment appliance systems Journal of International Oral Health")
crq("PED-01 Hall technique systematic review",
    "Innes Hall technique managing carious primary molars systematic review")
crq("BIO-09 Dentin bonding MMPs execution protocols",
    "Breschi dentin bonding MMPs review execution protocols")
crq("RAD-02 Jacobs Perio 2000 CBCT",
    "Jacobs Salmon Codari Bornstein cone beam computed tomography Periodontology")
crq("RAD-03 Hung AI dentistry scoping",
    "Hung Montalvao Tanaka Kawai Bornstein artificial intelligence dentistry scoping")
crq("RAD-05 EJDE CBCT 18(S1)",
    "Horner Islam Flygare Tsiklakis Whaites basic principles cone beam European Journal of Dental Education")
crq("RAD-12 DMFR 20210045",
    "dentomaxillofacial radiology deep learning periodontitis bone loss systematic review 2021")
crq("PED-03b AAPD pulp therapy 2019",
    "pulp therapy primary immature permanent teeth American Academy Pediatric Dentistry 2019")

print("\nGECIS 3 BITTI")
