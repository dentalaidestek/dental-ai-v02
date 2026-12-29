#!/usr/bin/env python3
"""Faz 6: Kalan OA atıflar için eldeki tüm veriden PMCID avı + efetch.

- scan (OpenAlex) pdf_url/landing_url + EPMC kayıtlarından PMC\d+ çıkar
- DOI ile esearch db=pmc (tırnaklı)
- Bulunan her PMCID -> efetch db=pmc -> tam metin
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
    for a, b in (("&amp;", "&"), ("&lt;", "<"), ("&gt;", ">"), ("&#x2019;", "'")):
        xml = xml.replace(a, b)
    xml = re.sub(r"[ \t]+", " ", xml)
    xml = re.sub(r"\n\s*\n+", "\n\n", xml)
    return xml.strip()


def esearch_pmc(doi: str, pmid: str) -> str | None:
    for term in (f'"{doi}"[DOI]', doi, pmid):
        if not term:
            continue
        url = ("https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esearch.fcgi?db=pmc&term="
               + urllib.parse.quote(str(term)) + "&retmode=json")
        d = http(url)
        if not d:
            continue
        try:
            ids = json.loads(d).get("esearchresult", {}).get("idlist", [])
            if ids:
                return ids[0]
        except Exception:
            pass
        time.sleep(0.4)
    return None


def main():
    scan = json.load(open(SCAN))
    epmc = {r["id"]: r for r in json.load(open(os.path.join(OUT_DIR, "epmc_tarama.json")))}

    def has_full(rid: str) -> bool:
        return os.path.exists(os.path.join(PDF_DIR, f"{rid}.txt")) or \
               os.path.exists(os.path.join(TXT_DIR, f"{rid}.txt"))

    n_new = 0
    for r in scan:
        rid = r["id"]
        if has_full(rid) or not r.get("is_oa"):
            continue
        # 1) URL'lerden PMCID çıkar
        pmcid = None
        for url_field in ("pdf_url", "landing_url", "oa_url"):
            u = r.get(url_field) or ""
            m = re.search(r"PMC(\d+)", u)
            if m:
                pmcid = m.group(1)
                break
        if not pmcid:
            e = epmc.get(rid, {})
            pmcid = (e.get("pmcid") or "").replace("PMC", "") or None
        # 2) DOI ile esearch
        if not pmcid and r.get("doi"):
            pmcid = esearch_pmc(r["doi"], str(r.get("pmid") or ""))
        if not pmcid:
            print(f"{rid}: PMCID yok — pas", file=sys.stderr)
            continue
        xml = http(f"https://eutils.ncbi.nlm.nih.gov/entrez/eutils/efetch.fcgi?db=pmc&id={pmcid}")
        if xml and "<body" in xml:
            txt = xml_to_text(xml)
            if len(txt) > 500:
                with open(os.path.join(TXT_DIR, f"{rid}.txt"), "w") as f:
                    f.write(txt)
                n_new += 1
                print(f"{rid}: PMC{pmcid} OK ({len(txt)} karakter)", file=sys.stderr)
                continue
        print(f"{rid}: PMC{pmcid} efetch başarısız", file=sys.stderr)
        time.sleep(0.4)
    print(f"\nYeni tam metin: {n_new}")


if __name__ == "__main__":
    main()
