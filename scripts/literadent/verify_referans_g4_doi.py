#!/usr/bin/env python3
"""Gecis 4: son kalan supheli kunyelerin kapanmasi."""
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


def pm_summary(label: str, pmids: list[str]) -> None:
    print(f"\n### {label}")
    data = _get(f"{ESUMMARY}?db=pubmed&retmode=json&id={','.join(pmids)}")
    res = (data or {}).get("result", {})
    for p in pmids:
        u = res.get(p)
        if not u:
            print(f"    PMID {p} yok")
            continue
        doi = next((a["value"] for a in u.get("articleids", []) if a.get("idtype") == "doi"), "")
        authors = ", ".join(a.get("name", "") for a in u.get("authors", [])[:8])
        print(f"    PMID {u.get('uid')} | {str(u.get('pubdate',''))[:4]} | {u.get('source','')} | "
              f"{u.get('volume','')}({u.get('issue','')}):{u.get('pages','') or u.get('elocationid','')} | DOI {doi}")
        print(f"      {u.get('title','')}")
        print(f"      AU: {authors}")
    time.sleep(0.4)


def pm_search(label: str, term: str, n: int = 5) -> None:
    print(f"\n### {label}")
    print(f"    Q: {term}")
    data = _get(f"{ESEARCH}?db=pubmed&retmode=json&retmax={n}&term={urllib.parse.quote(term)}")
    ids = (data or {}).get("esearchresult", {}).get("idlist", [])
    print(f"    {len(ids)} sonuc: {ids}")
    if ids:
        pm_summary(label, [str(i) for i in ids])
    else:
        time.sleep(0.3)


def cr_doi(label: str, doi: str) -> None:
    print(f"\n### {label} [DOI]")
    data = _get(f"{CROSSREF}/{doi}")
    m = (data or {}).get("message", {})
    if not m:
        print(f"    {doi} -> BULUNAMADI")
        return
    title = " ".join(m.get("title") or [])
    cont = m.get("container-title") or [""]
    year = ""
    for key in ("published-print", "published-online", "issued"):
        parts = (m.get(key) or {}).get("date-parts") or []
        if parts and parts[0] and parts[0][0]:
            year = str(parts[0][0])
            break
    au = ", ".join(f"{a.get('family','')} {a.get('given','')[:1]}" for a in (m.get("author") or [])[:8])
    print(f"    {doi} -> {year} | {cont[0][:40]} | {m.get('volume','')}/{m.get('issue','')}:{m.get('page','')} | {title[:70]}")
    print(f"    AU: {au}")
    time.sleep(0.4)


def crq(label: str, query: str, filt: str = "", rows: int = 4) -> None:
    print(f"\n### {label} [CROSSREF Q]")
    print(f"    Q: {query} {filt}")
    data = _get(f"{CROSSREF}?query.bibliographic={urllib.parse.quote(query)}&rows={rows}{filt}")
    items = (data or {}).get("message", {}).get("items", [])
    for it in items:
        title = " ".join(it.get("title") or [])[:82]
        cont = (it.get("container-title") or [""])
        year = ""
        for key in ("published-print", "published-online", "issued"):
            parts = (it.get(key) or {}).get("date-parts") or []
            if parts and parts[0] and parts[0][0]:
                year = str(parts[0][0])
                break
        au = ", ".join(f"{a.get('family','')} {a.get('given','')[:1]}" for a in (it.get("author") or [])[:4])
        print(f"    DOI {it.get('DOI','')} | {year} | {cont[0][:32]} | {title}")
        print(f"       AU: {au}")
    time.sleep(0.4)


# tam yazar listesi gerektirenler
pm_summary("RES-01 27099358 tam yazarlar", ["27099358"])
pm_summary("RAD-01 32315260 tam yazarlar", ["32315260"])

# kalan aramalar
pm_search("BIO-01 bioactive bonding interfaces", 'bioactive bonding interfaces[Title]')
pm_search("ORT-04 accelerated orthodontics 2013", 'accelerated orthodontics[Title] AND 2013[PDAT]')
pm_search("ORT-09 self-ligating deliver claims", 'self-ligating[Title] AND deliver[Title]')
pm_search("PED-01 Hall 2015 systematic", 'Hall technique[Title] AND 2015[PDAT]')
pm_search("PED-03b evidence-based update pulp", 'Evidence-based update on pediatric pulp therapy[Title]')
pm_search("RAD-03 Hung AI 2020", 'Hung K[Author] AND artificial intelligence[Title] AND 2020[PDAT]')
pm_search("RAD-06 Schwendicke caries detection", 'Schwendicke F[Author] AND caries detection[Title]')
pm_search("RAD-12 DL periodontitis 2021 SR", 'periodontitis[Title] AND deep learning[Title] AND 2021[PDAT]')
pm_search("GER-01 Walls JPHD 2004", 'Walls AW[Author] AND oral health[Title] AND 2004[PDAT]')
pm_search("ORT-03 Suri SARPE", 'Suri L[Author] AND rapid palatal expansion[Title]')

cr_doi("PED-06 JCTR Gao SDF", "10.1177/2380084416661474")
cr_doi("ORT-12 JOMS Wilcko tam kunye", "10.1016/j.joms.2009.04.095")
cr_doi("ORT-13 Turk J Orthod Tamer tam kunye", "10.5152/turkjorthod.2019.18083")
cr_doi("BIO-04 Olivi Springer kitap", "10.1007/978-3-662-47317-7")
cr_doi("ORT-11 Wiley EBO kitap", "10.1002/9781118688489")
cr_doi("PED-09 Wiley ECOH kitap", "10.1002/9781119101741")
cr_doi("RAD-08 Elsevier Oral Radiology 7e", "10.1016/b978-0-323-09633-1.00041-9")

crq("BIO-09 J Adhes Dent execution protocols", "dentin bonding MMPs execution protocols Journal of Adhesive Dentistry Breschi")
crq("ORT-01 jced Invisalign", "Invisalign clinical efficacy aligners systematic review", "&filter=container-title:Journal%20of%20Clinical%20and%20Experimental%20Dentistry")
crq("ORT-02 Semin Orthod primary secondary mini", "primary secondary mini-implants orthodontics Seminars", "&filter=container-title:Seminars%20in%20Orthodontics")
crq("ORT-14 pain perception appliance systems", "pain perception orthodontic treatment appliance systems comparative")
crq("PED-03 Materials pediatric biomaterials", "biomaterials pediatric dentistry review clinical applications", "&filter=container-title:Materials")
crq("RAD-02 diagnostic potential CBCT", "diagnostic potential cone beam computed tomography dentistry Periodontology 2000")
crq("BIO-01 Van Meerbeek bioactive bonding", "From bonding agents to bioactive bonding interfaces Van Meerbeek Dental Materials")

print("\nGECIS 4 BITTI")
