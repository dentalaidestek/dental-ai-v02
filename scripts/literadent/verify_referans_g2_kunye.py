#!/usr/bin/env python3
"""Gecis 2: supheli referans eslesmeleri icin hedefli dogrulama.

1) Eslesen PMID'lerin gercek kunyelerini teyit et
2) Yanlis/zayif eslesenler icin hedefli esearch sorgulari
Cikti: data/referans_links2.json (insan onu icin ham rapor)
"""
from __future__ import annotations

import json
import re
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
    au = (u.get("authors") or [{}])[0].get("name", "")
    return (f"PMID {u.get('uid')} | {str(u.get('pubdate',''))[:4]} | {u.get('source','')} | "
            f"{u.get('volume','')}({u.get('issue','')}):{u.get('pages','') or u.get('elocationid','')} | DOI {doi} | {au}\n"
            f"      {u.get('title','')}")


def search(label: str, term: str, n: int = 3) -> None:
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
    time.sleep(0.5)


def cr_search(label: str, query: str, extra: str = "", rows: int = 3) -> None:
    print(f"\n### {label} [CROSSREF]")
    print(f"    Q: {query} {extra}")
    data = _get(f"{CROSSREF}?query.bibliographic={urllib.parse.quote(query)}&rows={rows}{extra}")
    items = (data or {}).get("message", {}).get("items", [])
    for it in items:
        title = " ".join(it.get("title") or [])[:85]
        year = ""
        for key in ("published-print", "published-online", "issued"):
            parts = (it.get(key) or {}).get("date-parts") or []
            if parts and parts[0] and parts[0][0]:
                year = str(parts[0][0])
                break
        print(f"    DOI {it.get('DOI','')} | {year} | {str(it.get('publisher',''))[:25]} | {it.get('type','')[:10]} | {title}")
    time.sleep(0.4)


# ---------- 1) eslesen PMID kunye teyidi ----------
CONFIRM = {
    "BIO-08": ["28736601"], "BIO-10": ["16009415"], "BIO-12": ["21112620"],
    "ORT-07": ["17317235"], "ORT-10": ["12866214"], "PED-02": ["26897901"],
    "PED-05": ["15646583"], "PED-07": ["19491160"], "RES-01": ["27099358"],
    "RES-02": ["30261951"], "RAD-04": ["18805225"], "RAD-07": ["24697513"],
    "RAD-10": ["24660190"], "RAD-11": ["32775180"], "GER-01": ["17026504"],
    "GER-04": ["26357815"],
}
print("=" * 70)
print("BOLUM A — PMID KUNYE TEYIDI")
print("=" * 70)
allpm = sorted({p for v in CONFIRM.values() for p in v})
res = summarize(allpm)
for label, pmids in CONFIRM.items():
    print(f"\n### {label}")
    for p in pmids:
        u = res.get(p)
        print("   ", fmt(u) if u else f"    PMID {p} bulunamadi")

# ---------- 2) hedefli aramalar ----------
print("\n" + "=" * 70)
print("BOLUM B — HEDEFLI ARAMALAR")
print("=" * 70)

search("BIO-01 Van Meerbeek bioactive interfaces",
       'Van Meerbeek[Author] AND "bioactive bonding interfaces"[Title]')
search("BIO-02 Skallevold bioactive glass",
       'Skallevold[Author] AND "bioactive glass"[Title] AND dentistry')
search("BIO-03 Chesterman bulk-fill",
       'Chesterman[Author] AND bulk-fill[Title]')
search("BIO-05 Ferracane state of the art",
       'Ferracane[Author] AND "state of the art"[Title] AND resin composite')
search("BIO-07 Carvalho durability bonds",
       'Carvalho[Author] AND Durability[Title] AND bonds[Title] AND 2012[PDAT]')
search("BIO-09 Breschi dentin bonding MMPs",
       'Breschi[Author] AND MMPs[Title] AND dentin bonding')
search("BIO-10 Peumans 2014 adhesives",
       'Peumans[Author] AND contemporary adhesives[Title] AND 2014[PDAT]')
search("BIO-11 Opdam longevity systematic",
       'Opdam[Author] AND longevity[Title] AND posterior composite[Title] AND systematic')
search("BIO-13 Belli chairside CAD/CAM",
       'Belli[Author] AND chairside[Title] AND CAD')
search("BIO-14 Mazzoni dentin MMPs 2015",
       'Mazzoni[Author] AND dentin[Title] AND MMPs[Title] AND 2015[PDAT]')
search("BIO-15 Hardan immediate dentin sealing",
       'Hardan[Author] AND "immediate dentin sealing"[Title]')
search("ORT-01 Galan-Lopez Invisalign",
       'Galan-Lopez[Author] AND Invisalign[Title] AND systematic review[Title]')
search("ORT-04 Nimeri accelerated",
       'Nimeri[Author] AND accelerated orthodontics[Title]')
search("ORT-09 Fleming self-ligating claims",
       'Fleming[Author] AND self-ligating[Title] AND claims[Title]')
search("ORT-12 Wilcko AOO 1-stage",
       'Wilcko[Author] AND accelerated osteogenic[Title]')
search("ORT-14 Parihar pain perception",
       'Parihar[Author] AND pain[Title] AND orthodontic[Title]')
search("PED-01 Innes Hall systematic 2015",
       'Innes[Author] AND Hall[Title] AND technique[Title] AND systematic review[Title]')
search("PED-03 Bossu biomaterials pediatric",
       'Bossu[Author] AND biomaterials[Title] AND pediatric[Title]')
search("PED-04b Dhar pulp therapy update",
       'Dhar[Author] AND pulp therapy[Title] AND update[Title]')
search("PED-08 Wright sealants 2016",
       'Wright[Author] AND sealants[Title] AND systematic review[Title]')
search("RAD-01 Schwendicke AI chances",
       'Schwendicke[Author] AND artificial intelligence[Title] AND dentistry[Title] AND chances')
search("RAD-02 Jacobs CBCT Perio2000",
       'Jacobs[Author] AND cone beam[Title] AND Periodontology[Journal]')
search("RAD-03 Hung AI scoping review",
       'Hung[Author] AND artificial intelligence[Title] AND dentistry[Title] AND scoping')
search("RAD-05 Horner basic principles CBCT",
       'Horner[Author] AND basic principles[Title] AND cone beam[Title]')
search("RAD-06 DL caries detection sysrev",
       'deep learning[Title] AND caries detection[Title] AND systematic review[Title]')
search("RAD-09 Cantu bitewing CNN",
       'Cantu[Author] AND bitewing[Title] AND caries[Title]')
search("RAD-12 DL periodontitis bone loss",
       'deep learning[Title] AND periodontitis[Title] AND systematic review[Title]')
search("GER-03 Shay 2002 evolving",
       'Shay[Author] AND 2002[PDAT] AND geriatric[Title]')
cr_search("ORT-02 Chang mini-implants Semin Orthod",
          "Chang primary secondary mini-implants orthodontics Seminars in Orthodontics 2019")
cr_search("ORT-13 Tamer Turk J Orthod",
          "Tamer clear aligners Turkish Journal of Orthodontics 2019", "&filter=container-title:Turkish")
cr_search("PED-03b AAPD pulp therapy guideline 2019",
          "Guideline pulp therapy primary immature permanent teeth American Academy Pediatric Dentistry 2019")
cr_search("BIO-04 Olivi Lasers Restorative Dentistry Springer",
          "Olivi Lasers Restorative Dentistry Practical Guide Springer")
cr_search("ORT-05 Proffit Contemporary Orthodontics 6e",
          "Proffit Contemporary Orthodontics sixth edition Elsevier 2018")
cr_search("ORT-06 Bishara Textbook of Orthodontics 2001",
          "Bishara Textbook of Orthodontics Saunders 2001")
cr_search("ORT-11 Evidence-Based Orthodontics Wiley",
          "Huang Richmond Vig Evidence-Based Orthodontics Wiley")
cr_search("PED-04 Casamassimo Pediatric Dentistry 5e",
          "Casamassimo Fields McTigue Nowak Pediatric Dentistry Infancy Through Adolescence fifth edition Elsevier")
cr_search("PED-09 Berg Slayton Early Childhood Oral Health",
          "Berg Slayton Early Childhood Oral Health second edition Wiley")
cr_search("RAD-08 White Pharoah Oral Radiology 7e",
          "White Pharoah Oral Radiology Principles Interpretation seventh edition Elsevier 2014")
cr_search("GER-02 Taylor Clinical Maxillofacial Prosthetics",
          "Taylor Clinical Maxillofacial Prosthetics Quintessence 2000")
cr_search("GER-05 Beumer Fundamentals Maxillofacial Prosthetics",
          "Beumer Fundamentals of Maxillofacial Prosthetics Quintessence 2011")
print("\nBOLUM B BITTI")
