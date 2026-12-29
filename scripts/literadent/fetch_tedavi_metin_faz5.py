#!/usr/bin/env python3
"""Faz 5: NCBI eutils (db=pmc) ile PMC tam metinleri.

- EPMC taramasında PMCID'i olan ya da DOI'den esearch ile PMCID bulunan atıflar
- Tam metni hâlâ olmayanlar -> efetch db=pmc -> XML -> metin

Çıktılar:
- /home/z/my-project/data/tedavi_metin/epmc_txt/<id>.txt (yeni inenler)
- /home/z/my-project/data/tedavi_metin/faz5_tarama.json
"""
from __future__ import annotations

import json
import os
import re
import sys
import time
import urllib.parse
import urllib.request

OUT_DIR = "/home/z/my-project/data/tedavi_metin"
TXT_DIR = os.path.join(OUT_DIR, "epmc_txt")
PDF_DIR = os.path.join(OUT_DIR, "pdf")
SCAN = os.path.join(OUT_DIR, "erisim_taramasi.json")
UA = "dentalai-knowledge-ingest/1.0 (pmc-efetch)"


def http(url: str, timeout: int = 60):
    for attempt in range(2):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.read().decode("utf-8", "replace")
        except Exception:
            if attempt:
                return ""
            time.sleep(3)


def xml_to_text(xml: str) -> str:
    xml = re.sub(r"<(script|style)[^>]*>.*?</\1>", " ", xml, flags=re.S)
    xml = re.sub(r"</(p|title|abstract|sec|h[1-6]|list-item|caption|table-wrap)>", "\n", xml)
    xml = re.sub(r"<[^>]+>", " ", xml)
    for a, b in (("&amp;", "&"), ("&lt;", "<"), ("&gt;", ">"), ("&#x2019;", "'"), ("&#x201C;", '"'), ("&#x201D;", '"')):
        xml = xml.replace(a, b)
    xml = re.sub(r"[ \t]+", " ", xml)
    xml = re.sub(r"\n\s*\n+", "\n\n", xml)
    return xml.strip()


def pmcid_by_doi(doi: str):
    url = ("https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esearch.fcgi?db=pmc&term="
           + urllib.parse.quote(f'{doi}[DOI]') + "&retmode=json")
    d = http(url)
    if not d:
        return None
    try:
        j = json.loads(d)
        ids = j.get("esearchresult", {}).get("idlist", [])
        return ids[0] if ids else None
    except Exception:
        return None


def fetch_pmc(pmcid: str) -> str:
    return http(f"https://eutils.ncbi.nlm.nih.gov/entrez/eutils/efetch.fcgi?db=pmc&id={pmcid}")


def main():
    scan = json.load(open(SCAN))
    epmc = {r["id"]: r for r in json.load(open(os.path.join(OUT_DIR, "epmc_tarama.json")))}

    def has_full(rid: str) -> bool:
        return os.path.exists(os.path.join(PDF_DIR, f"{rid}.txt")) or \
               os.path.exists(os.path.join(TXT_DIR, f"{rid}.txt"))

    out = []
    n_new = 0
    for r in scan:
        rid = r["id"]
        if has_full(rid):
            continue
        e = epmc.get(rid, {})
        pmcid = (e.get("pmcid") or "").replace("PMC", "")
        if not pmcid:
            # OA görünümlü ama EPMC'de pmcid yok -> DOI'den dene
            if r.get("is_oa") and r.get("doi"):
                pmcid = pmcid_by_doi(r["doi"])
                time.sleep(0.4)
        if not pmcid:
            continue
        xml = fetch_pmc(pmcid)
        if xml and "<body" in xml:
            txt = xml_to_text(xml)
            if len(txt) > 500:
                with open(os.path.join(TXT_DIR, f"{rid}.txt"), "w") as f:
                    f.write(txt)
                with open(os.path.join(TXT_DIR, f"{rid}.xml"), "w") as f:
                    f.write(xml)
                out.append({"id": rid, "pmcid": f"PMC{pmcid}", "tam_metin_alindi": True, "uzunluk": len(txt)})
                n_new += 1
                print(f"{rid}: PMC{pmcid} OK ({len(txt)} karakter)", file=sys.stderr)
            else:
                out.append({"id": rid, "pmcid": f"PMC{pmcid}", "tam_metin_alindi": False, "sebep": "bos-metin"})
        else:
            out.append({"id": rid, "pmcid": f"PMC{pmcid}", "tam_metin_alindi": False, "sebep": "efetch-bos"})
        time.sleep(0.4)
    json.dump(out, open(os.path.join(OUT_DIR, "faz5_tarama.json"), "w"), ensure_ascii=False, indent=1)
    print(f"\nYeni PMC tam metni: {n_new}")


if __name__ == "__main__":
    main()
