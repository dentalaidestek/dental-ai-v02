#!/usr/bin/env python3
"""Gecis 6b: belirsiz kalan kunyeler icin hedefli takip sorgulari."""
from __future__ import annotations

import json
import time
import urllib.parse
import urllib.request

ESEARCH = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esearch.fcgi"
ESUMMARY = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esummary.fcgi"
CROSSREF = "https://api.crossref.org/works/"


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


def show(label: str, term: str, n: int = 3) -> list:
    print(f"\n### {label}")
    print(f"    Q: {term}")
    data = _get(f"{ESEARCH}?db=pubmed&retmode=json&retmax={n}&term={urllib.parse.quote(term)}")
    ids = (data or {}).get("esearchresult", {}).get("idlist", [])
    return ids


def summ(ids: list) -> None:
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
        print(f"    PMID {u.get('uid')} | {str(u.get('pubdate',''))[:4]} | {u.get('source','')[:34]} | "
              f"{u.get('volume','')}({u.get('issue','')}):{u.get('pages','') or u.get('elocationid','')} | DOI {doi}")
        print(f"      {u.get('title','')[:95]}")
        print(f"      AU: {', '.join((a.get('name') or '') for a in (u.get('authors') or [])[:8])}")
    time.sleep(0.4)


def cr_doi(label: str, doi: str) -> None:
    print(f"\n### {label} [CROSSREF DOI]")
    data = _get(CROSSREF + urllib.parse.quote(doi))
    m = (data or {}).get("message", {})
    if m:
        year = ""
        for key in ("published-print", "published-online", "issued"):
            parts = (m.get(key) or {}).get("date-parts") or []
            if parts and parts[0] and parts[0][0]:
                year = str(parts[0][0])
                break
        au = ", ".join(f"{a.get('family','')}" for a in (m.get("author") or [])[:8])
        print(f"    {m.get('DOI')} | {year} | {(m.get('container-title') or [''])[0][:38]} | "
              f"{m.get('volume','')}({m.get('issue','')}):{m.get('page','') or m.get('article-number','')}")
        print(f"    {' '.join(m.get('title') or [])[:95]}")
        print(f"    AU: {au}")
    time.sleep(0.4)


# --- PER belirsizleri ---
summ(show("PER-01 Sculean biologics", "Sculean A[Author] AND biologics[Title]"))
summ(show("PER-01b Sculean Nikolidakis 2015", "Sculean A[Author] AND Nikolidakis D[Author]"))
summ(show("PER-03 Cobb lazerler", "Cobb CM[Author] AND lasers[Title]"))
summ(show("PER-06 Lang Bartold 2018", "Lang NP[Author] AND Bartold PM[Author] AND 2018[dp]"))
summ(show("PER-10 Chapple Van Dyke uzlasi", "Chapple ILC[Author] AND Van Dyke TE[Author] AND consensus[Title]"))
summ(show("PER-09 Graziani nonsurgical 2017", "Graziani F[Author] AND nonsurgical[Title] AND 2017[dp]"))
summ(show("PER-13 Salvi Zitzmann", "Salvi GE[Author] AND Zitzmann NU[Author]"))
summ(show("PER-14 Renvert Polyzois", "Renvert S[Author] AND Polyzois I[Author]"))
summ(show("PER-15 Schwarz Derks Monje peri-implantitis 2018", "Schwarz F[Author] AND Derks J[Author] AND peri-implantitis[Title] AND 2018[dp]"))

# --- END belirsizleri ---
summ(show("END-01 Camilleri calcium hydroxide 2020", "Camilleri J[Author] AND calcium hydroxide[Title] AND 2020[dp]"))
summ(show("END-02 Murray platelet 2018", "Murray PE[Author] AND platelet[Title] AND 2018[dp]"))
summ(show("END-03 Plotino irrigation 2019", "Plotino G[Author] AND irrigation[Title] AND 2019[dp]"))
summ(show("END-04 Setzer Kratchman 2022", "Setzer FC[Author] AND Kratchman SI[Author]"))
summ(show("END-06 Haapasalo Shen Wang Gao irrigation", "Haapasalo M[Author] AND Shen Y[Author] AND irrigation[Title]"))
summ(show("END-06b Haapasalo Shen Wang Gao 2014", "Haapasalo M[Author] AND Shen Y[Author] AND Wang Z[Author] AND 2014[dp]"))
summ(show("END-09 Galler ESE 2016", "Galler KM[Author] AND position statement[Title] AND 2016[dp]"))
summ(show("END-10 Boutsioukis Arias", "Boutsioukis C[Author] AND Arias A[Author] AND irrigation[Title]"))

# --- CERR belirsizleri ---
summ(show("CERR-06 Albrektsson Wennerberg 2019", "Albrektsson T[Author] AND Wennerberg A[Author] AND 2019[dp] AND osseointegrated[Title]"))
summ(show("CERR-08 Testori immediate loading 2019", "Testori T[Author] AND immediate loading[Title] AND 2019[dp]"))
summ(show("CERR-09 Urban vertical ridge 2019", "Urban IA[Author] AND vertical ridge[Title] AND 2019[dp]"))
summ(show("CERR-11 Lang Pun implant survival", "Lang NP[Author] AND Pun L[Author]"))
summ(show("CERR-13 Ghanaati A-PRF 2014", "Ghanaati S[Author] AND platelet-rich fibrin[Title] AND 2014[dp]"))
summ(show("CERR-00 Chappuis Rahman 2018", "Chappuis V[Author] AND Rahman L[Author]"))
summ(show("CERR-01 Tahmaseb yazar dogrula", "Tahmaseb A[Author] AND computer[Title] AND 2018[dp]"))
summ(show("RES-13 Zarone zirconia 2019", "Zarone F[Author] AND zirconia[Title] AND 2019[dp]"))

cr_doi("CERR-02 Esposito CD003878.pub5 detay", "10.1002/14651858.cd003878.pub5")
cr_doi("CERR-03 Starch-Jensen JOMR detay", "10.5037/jomr.2017.8303")
cr_doi("CERR-12 Del Fabbro PRD.1288 detay", "10.11607/prd.1288")
cr_doi("CERR-07 Misch kitap detay", "10.1016/c2009-0-42440-1")
cr_doi("RES-11 Ahlers IJCD? olasilik yok — kendine ozel", "10.3290/j.ijcd.a34675")  # test: bilinen bir veneer prep DOI degil, hatayi gormek icin deniyoruz

print("\nGECIS 6B BITTI")
