#!/usr/bin/env python3
"""Faz 8: Son 15 OA atıf için hedefli tam metin avı.

Strateji sırası her atıf için:
1) PMID/DOI ile esearch db=pmc (birden çok terim formatı)
2) Europe PMC başlık araması -> pmcid
3) PMC HTML sayfası (tarayıcı UA + çerez + 3 deneme / 8 sn bekleme)
4) Başarısızsa repo PDF'i tarayıcı UA ile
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
HEDEF = ["BIO-06", "BIO-09", "ORT-12", "PED-06", "PED-08", "PED-10",
         "RAD-05", "PER-06", "PER-08", "PER-15", "END-04", "END-09",
         "CERR-01", "CERR-05", "RES-12"]
UA_BROWSER = "Mozilla/5.0 (X11; Linux x86_64; rv:120.0) Gecko/20100101 Firefox/120.0"


def http(url: str, timeout: int = 60, browser: bool = False):
    for attempt in range(2):
        try:
            h = {"User-Agent": UA_BROWSER} if browser else {"User-Agent": "dentalai-knowledge-ingest/1.0"}
            if browser:
                h["Accept"] = "text/html,application/xhtml+xml"
            req = urllib.request.Request(url, headers=h)
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.read()
        except Exception:
            if attempt:
                return None
            time.sleep(3)


def html_to_text(html: str) -> str:
    parts = []
    m = re.search(r'<section class="body main-article-body">.*?(?=<section class="pmc-resources)', html, re.S) \
        or re.search(r'<section class="body main-article-body">.*$', html, re.S)
    if m:
        parts.append(m.group(0))
    m2 = re.search(r'<section[^>]*id="[^"]*abstract[^"]*"[^>]*>.*?</section>', html, re.S)
    if m2:
        parts.insert(0, m2.group(0))
    if not parts:
        return ""
    body = "\n".join(parts)
    body = re.sub(r"<(script|style|figure|table-wrap|supplementary-material)[^>]*>.*?</\1>", " ", body, flags=re.S)
    body = re.sub(r"</(p|h[1-6]|li|div|title)>", "\n", body)
    body = re.sub(r"<[^>]+>", " ", body)
    for a, b in (("&amp;", "&"), ("&lt;", "<"), ("&gt;", ">"), ("&#x2019;", "'"), ("&#x201C;", '"'), ("&#x201D;", '"')):
        body = body.replace(a, b)
    body = re.sub(r"[ \t]+", " ", body)
    body = re.sub(r"\n\s*\n+", "\n\n", body)
    return body.strip()


def find_pmcid(r: dict):
    # 1) url'lerde gömülü
    for u in (r.get("pdf_url") or "", r.get("landing_url") or "", r.get("oa_url") or ""):
        m = re.search(r"PMC(\d+)", u)
        if m:
            return m.group(1)
    # 2) esearch
    terms = []
    if r.get("doi"):
        terms.append(f'"{r["doi"]}"[DOI]')
        terms.append(r["doi"])
    if r.get("pmid"):
        terms.append(str(r["pmid"]))
    for t in terms:
        d = http("https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esearch.fcgi?db=pmc&term="
                 + urllib.parse.quote(t) + "&retmode=json")
        if d:
            try:
                ids = json.loads(d).get("esearchresult", {}).get("idlist", [])
                if ids:
                    return ids[0]
            except Exception:
                pass
        time.sleep(0.5)
    # 3) Europe PMC başlık
    t = re.sub(r"[^\w\s]", " ", r.get("baslik") or "").strip()
    if len(t.split()) >= 3:
        d = http("https://www.ebi.ac.uk/europepmc/webservices/rest/search?query="
                 + urllib.parse.quote(f'TITLE:"{t}"') + "&resultType=core&format=json&pageSize=3")
        if d:
            try:
                res = json.loads(d)["resultList"]["result"]
                for rr in res:
                    if rr.get("pmcid"):
                        return rr["pmcid"].replace("PMC", "")
            except Exception:
                pass
    return None


def main():
    scan = json.load(open(os.path.join(OUT_DIR, "erisim_taramasi.json")))
    by_id = {r["id"]: r for r in scan}
    out = []
    n = 0
    for rid in HEDEF:
        r = by_id[rid]
        if os.path.exists(os.path.join(TXT_DIR, f"{rid}.txt")) or os.path.exists(os.path.join(PDF_DIR, f"{rid}.txt")):
            out.append({"id": rid, "zaten_var": True})
            continue
        pmcid = find_pmcid(r)
        if pmcid:
            for deneme in range(3):
                raw = http(f"https://pmc.ncbi.nlm.nih.gov/articles/PMC{pmcid}/", browser=True)
                if raw:
                    txt = html_to_text(raw.decode("utf-8", "replace"))
                    if len(txt) > 500:
                        with open(os.path.join(TXT_DIR, f"{rid}.txt"), "w") as f:
                            f.write(txt)
                        n += 1
                        out.append({"id": rid, "pmcid": f"PMC{pmcid}", "alindi": True, "uzunluk": len(txt)})
                        print(f"{rid}: PMC{pmcid} OK ({len(txt)})", flush=True)
                        break
                time.sleep(8)
        # repo pdf denemesi
        if not os.path.exists(os.path.join(TXT_DIR, f"{rid}.txt")):
            pdf_url = r.get("pdf_url")
            if pdf_url:
                raw = http(pdf_url, browser=True)
                if raw and raw.startswith(b"%PDF"):
                    import subprocess
                    pf = os.path.join(PDF_DIR, f"{rid}.pdf")
                    with open(pf, "wb") as f:
                        f.write(raw)
                    subprocess.run(["pdftotext", "-q", pf, os.path.join(PDF_DIR, f"{rid}.txt")], timeout=60)
                    if os.path.exists(os.path.join(PDF_DIR, f"{rid}.txt")) and os.path.getsize(os.path.join(PDF_DIR, f"{rid}.txt")) > 500:
                        n += 1
                        out.append({"id": rid, "kaynak": "repo-pdf", "alindi": True})
                        print(f"{rid}: repo PDF OK", flush=True)
        if not any(o.get("id") == rid and o.get("alindi") for o in out):
            out.append({"id": rid, "pmcid": f"PMC{pmcid}" if pmcid else None, "alindi": False})
            print(f"{rid}: BAŞARISIZ", flush=True)
        time.sleep(2)
    json.dump(out, open(os.path.join(OUT_DIR, "faz8_tarama.json"), "w"), ensure_ascii=False, indent=1)
    print(f"\nYeni: {n}")


if __name__ == "__main__":
    main()
