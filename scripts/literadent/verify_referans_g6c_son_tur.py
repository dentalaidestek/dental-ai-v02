#!/usr/bin/env python3
"""Gecis 6c: kalan inatci kunyeler — son tur."""
from __future__ import annotations

import json
import time
import urllib.parse
import urllib.request

ESEARCH = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esearch.fcgi"
ESUMMARY = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esummary.fcgi"
CROSSREF = "https://api.crossref.org/works"


def _get(url: str, tries: int = 2):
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


def pm(label: str, term: str, n: int = 3) -> None:
    print(f"\n### {label}")
    data = _get(f"{ESEARCH}?db=pubmed&retmode=json&retmax={n}&term={urllib.parse.quote(term)}")
    ids = (data or {}).get("esearchresult", {}).get("idlist", [])
    if not ids:
        print("    (sonuc yok)")
        return
    s = _get(f"{ESUMMARY}?db=pubmed&retmode=json&id={','.join(str(i) for i in ids)}")
    res = (s or {}).get("result", {})
    for p in ids:
        u = res.get(str(p))
        if not u:
            continue
        doi = next((a["value"] for a in u.get("articleids", []) if a.get("idtype") == "doi"), "")
        print(f"    PMID {u.get('uid')} | {str(u.get('pubdate',''))[:4]} | {u.get('source','')[:32]} | "
              f"{u.get('volume','')}({u.get('issue','')}):{u.get('pages','') or u.get('elocationid','')} | DOI {doi}")
        print(f"      {u.get('title','')[:90]}")
    time.sleep(0.35)


def cr(label: str, query: str, rows: int = 3) -> None:
    print(f"\n### {label} [CROSSREF]")
    data = _get(f"{CROSSREF}?query.bibliographic={urllib.parse.quote(query)}&rows={rows}")
    items = (data or {}).get("message", {}).get("items", [])
    if not items:
        print("    (sonuc yok)")
    for it in items:
        title = " ".join(it.get("title") or [])[:90]
        cont = (it.get("container-title") or [""])
        year = ""
        for key in ("published-print", "published-online", "issued"):
            parts = (it.get(key) or {}).get("date-parts") or []
            if parts and parts[0] and parts[0][0]:
                year = str(parts[0][0])
                break
        print(f"    {it.get('DOI','')} | {year} | {(cont[0] or '')[:32]} | "
              f"{it.get('volume','')}({it.get('issue','')}):{it.get('page','') or it.get('article-number','')}")
        print(f"      {title}")
    time.sleep(0.35)


pm("END-01 Camilleri 2020 endodontics", "Camilleri J[Author] AND endodontics[Title] AND 2020[dp]")
cr("END-01 CR: Camilleri calcium silicate replace calcium hydroxide", "Camilleri will calcium silicate cements replace calcium hydroxide endodontics")
pm("END-03 Plotino new technologies", "Plotino G[Author] AND new technologies[Title]")
pm("END-04 Setzer DCNA", "Setzer FC[Author] AND Dent Clin North Am[Journal]")
pm("END-06 Haapasalo BDJ 2014", "Haapasalo M[Author] AND Br Dent J[Journal] AND 2014[dp]")
cr("END-06 CR: Haapasalo Shen Wang Gao irrigation 2014", "Haapasalo Shen Wang Gao irrigation in endodontics British Dental Journal 2014")
pm("END-13 Parirokh Part III", "Parirokh M[Author] AND clinical applications[Title] AND 2010[dp]")
pm("CERR-06 Albrektsson 2019 implants", "Albrektsson T[Author] AND 2019[dp] AND implants[Title]")
cr("CERR-06 CR: Albrektsson Chrcanovic osseointegrated 40-year", "Albrektsson Chrcanovic Wennerberg osseointegrated oral implants 40 year response")
pm("CERR-08 Testori IJPRD 2019", "Testori T[Author] AND Int J Periodontics Restorative Dent[Journal] AND 2019[dp]")
cr("CERR-08 CR: Testori immediate loading implant dentistry", "Testori Weinstein immediate loading in implant dentistry surgical protocols clinical outcomes")
pm("CERR-09 Urban IJPRD", "Urban IA[Author] AND Int J Periodontics Restorative Dent[Journal]")
cr("CERR-09 CR: Urban vertical ridge collagen membrane autogenous", "Urban Monje Lozada Wang vertical ridge augmentation collagen membrane particulate autogenous bone")
pm("CERR-11 consensus implant survival 2012", "Consensus statements[Title] AND implant survival AND 2012[dp]")
pm("CERR-12 Del Fabbro grafted sinus PMID", "Del Fabbro M[Author] AND grafted maxillary sinus[Title]")
pm("CERR-00 Chappuis surgical", "Chappuis V[Author] AND surgical[Title]")
pm("PER-13 Salvi JCP 2014", "Salvi GE[Author] AND J Clin Periodontol[Journal] AND 2014[dp]")
pm("PER-14 Renvert 2018 peri-implantitis", "Renvert S[Author] AND 2018[dp] AND peri-implantitis[Title]")
pm("RES-13 Zarone Dent Mater", "Zarone F[Author] AND Dent Mater[Journal]")
cr("RES-11 CR: Ahlers veneer", "Ahlers Edelhoff Jakstat micro-invasive preparation porcelain veneers computerized dentistry")
cr("RES-15 CR: Ozcan Bernasconi zirconia adhesion DOI", "Ozcan Bernasconi adhesion to zirconia used for dental restorations systematic review meta-analysis")
cr("END-07 CR: Dioguardi JHE irrigants", "Dioguardi endodontic irrigants techniques increase efficacy Journal of Healthcare Engineering")
cr("END-10 CR: Boutsioukis Arias irrigation 2019", "Boutsioukis Arias present status future directions endodontic irrigation 2019")
cr("END-02 CR: Murray PRP PRF regenerative endodontics JOE", "Murray platelet-rich plasma platelet-rich fibrin regenerative endodontics Journal of Endodontics 2018")

print("\nGECIS 6C BITTI")
