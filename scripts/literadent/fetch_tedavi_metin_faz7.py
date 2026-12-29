#!/usr/bin/env python3
"""Faz 7: PMC HTML sayfalarından tam metin çıkarma (tarayıcı UA'sı ile).

efetch'te XML kısıtlı olanlar dahil, PMCID'i olan tüm tam metinsiz atıflar:
https://pmc.ncbi.nlm.nih.gov/articles/PMC<id>/ -> <section class="body main-article-body"> + özet bölümü -> metin.

Çıktı: /home/z/my-project/data/tedavi_metin/epmc_txt/<id>.txt + faz7_tarama.json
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
UA = "Mozilla/5.0 (X11; Linux x86_64; rv:120.0) Gecko/20100101 Firefox/120.0"


def http(url: str, timeout: int = 60):
    for attempt in range(2):
        try:
            req = urllib.request.Request(url, headers={
                "User-Agent": UA,
                "Accept": "text/html,application/xhtml+xml",
                "Accept-Language": "en",
            })
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.read().decode("utf-8", "replace")
        except Exception:
            if attempt:
                return ""
            time.sleep(3)


def html_to_text(html: str) -> str:
    # ana gövde + özet
    parts = []
    m = re.search(r'<section class="body main-article-body">.*?(?=<section class="pmc-resources)', html, re.S)
    if not m:
        m = re.search(r'<section class="body main-article-body">.*$', html, re.S)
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
    for a, b in (("&amp;", "&"), ("&lt;", "<"), ("&gt;", ">"), ("&#x2019;", "'"), ("&#x201C;", '"'), ("&#x201D;", '"'), ("&nbsp;", " ")):
        body = body.replace(a, b)
    body = re.sub(r"[ \t]+", " ", body)
    body = re.sub(r"\n\s*\n+", "\n\n", body)
    return body.strip()


def main():
    scan = json.load(open(SCAN))
    epmc = {r["id"]: r for r in json.load(open(os.path.join(OUT_DIR, "epmc_tarama.json")))}
    faz5 = {r.get("id"): r.get("pmcid") for r in json.load(open(os.path.join(OUT_DIR, "faz5_tarama.json")))}

    def has_full(rid: str) -> bool:
        return os.path.exists(os.path.join(PDF_DIR, f"{rid}.txt")) or \
               os.path.exists(os.path.join(TXT_DIR, f"{rid}.txt"))

    out = []
    n_new = 0
    for r in scan:
        rid = r["id"]
        if has_full(rid) or not r.get("is_oa"):
            continue
        pmcid = None
        for u in (r.get("pdf_url") or "", r.get("landing_url") or "", r.get("oa_url") or ""):
            m = re.search(r"PMC(\d+)", u)
            if m:
                pmcid = m.group(1)
                break
        if not pmcid:
            e = epmc.get(rid, {})
            pmcid = (e.get("pmcid") or "").replace("PMC", "") or None
        if not pmcid:
            pmcid = (faz5.get(rid) or "").replace("PMC", "") or None
        if not pmcid and r.get("doi"):
            # esearch ile son deneme
            url = ("https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esearch.fcgi?db=pmc&term="
                   + urllib.parse.quote(f'"{r["doi"]}"[DOI]') + "&retmode=json")
            d = http(url)
            try:
                ids = json.loads(d).get("esearchresult", {}).get("idlist", [])
                pmcid = ids[0] if ids else None
            except Exception:
                pmcid = None
            time.sleep(0.4)
        if not pmcid:
            print(f"{rid}: PMCID yok", file=sys.stderr)
            out.append({"id": rid, "alindi": False, "sebep": "pmcid-yok"})
            continue

        html = http(f"https://pmc.ncbi.nlm.nih.gov/articles/PMC{pmcid}/")
        if not html or "main-article-body" not in html:
            print(f"{rid}: PMC{pmcid} HTML yok/koruma", file=sys.stderr)
            out.append({"id": rid, "pmcid": f"PMC{pmcid}", "alindi": False, "sebep": "html-yok"})
            time.sleep(0.5)
            continue
        txt = html_to_text(html)
        if len(txt) > 500:
            with open(os.path.join(TXT_DIR, f"{rid}.txt"), "w") as f:
                f.write(txt)
            n_new += 1
            out.append({"id": rid, "pmcid": f"PMC{pmcid}", "alindi": True, "uzunluk": len(txt)})
            print(f"{rid}: PMC{pmcid} HTML OK ({len(txt)} karakter)", file=sys.stderr)
        else:
            out.append({"id": rid, "pmcid": f"PMC{pmcid}", "alindi": False, "sebep": "govde-yok"})
            print(f"{rid}: PMC{pmcid} gövde çıkarılamadı", file=sys.stderr)
        time.sleep(0.6)
    json.dump(out, open(os.path.join(OUT_DIR, "faz7_tarama.json"), "w"), ensure_ascii=False, indent=1)
    print(f"\nYeni tam metin (HTML): {n_new}")


if __name__ == "__main__":
    main()
