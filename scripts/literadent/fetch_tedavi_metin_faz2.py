#!/usr/bin/env python3
"""Faz 2: PubMed özet doldurma + açık erişimli tam metin indirme.

1) PMID'i olan ama özeti olmayan atıflar -> PubMed efetch (özet, kamu API)
2) OA PDF'i olan atıflar -> PDF indir -> pdftotext ile metin çıkar

Çıktılar:
- /home/z/my-project/data/tedavi_metin/pdf/<id>.pdf
- /home/z/my-project/data/tedavi_metin/pdf/<id>.txt
- /home/z/my-project/data/tedavi_metin/ozet_pubmed.json
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import time
import urllib.request

OUT_DIR = "/home/z/my-project/data/tedavi_metin"
PDF_DIR = os.path.join(OUT_DIR, "pdf")
SCAN = os.path.join(OUT_DIR, "erisim_taramasi.json")
UA = "dentalai-knowledge-ingest/1.0 (pubmed/fulltext fetch)"


def http(url: str, binary: bool = False, timeout: int = 60, retries: int = 2):
    for attempt in range(retries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=timeout) as r:
                data = r.read()
            return data if binary else data.decode("utf-8", "replace")
        except Exception as e:
            if attempt == retries - 1:
                return None if binary else ""
            time.sleep(3)


def pubmed_abstracts(pmids: list[str]) -> dict:
    """PMID listesi -> {pmid: abstract} (efetch XML)."""
    out = {}
    for chunk_start in range(0, len(pmids), 100):
        chunk = pmids[chunk_start:chunk_start + 100]
        url = ("https://eutils.ncbi.nlm.nih.gov/entrez/eutils/efetch.fcgi"
               "?db=pubmed&retmode=xml&id=" + ",".join(chunk))
        xml = http(url)
        if not xml:
            continue
        for m in re.finditer(r"<PubmedArticle>.*?</PubmedArticle>", xml, re.S):
            art = m.group(0)
            pm = re.search(r"<PMID[^>]*>(\d+)</PMID>", art)
            if not pm:
                continue
            abstracts = re.findall(r"<AbstractText[^>]*>(.*?)</AbstractText>", art, re.S)
            text = " ".join(re.sub(r"<[^>]+>", " ", a) for a in abstracts)
            text = re.sub(r"\s+", " ", text).strip()
            if text:
                out[pm.group(1)] = text
        time.sleep(0.4)
    return out


def main():
    os.makedirs(PDF_DIR, exist_ok=True)
    scan = json.load(open(SCAN))

    # 1) PubMed özetleri (tüm PMID'liler için; eksikleri doldurur)
    pmid_refs = [r for r in scan if r.get("pmid")]
    print(f"PMID'li atıf: {len(pmid_refs)}", file=sys.stderr)
    abstr = pubmed_abstracts([str(r["pmid"]) for r in pmid_refs])
    print(f"PubMed özet gelen: {len(abstr)}", file=sys.stderr)
    json.dump(abstr, open(os.path.join(OUT_DIR, "ozet_pubmed.json"), "w"), ensure_ascii=False, indent=1)

    # 2) OA PDF indirme
    stats = {"pdf_indi": 0, "pdf_hata": 0, "metin_cikti": 0}
    for r in scan:
        pdf_url = r.get("pdf_url")
        if not pdf_url:
            continue
        rid = r["id"]
        pdf_file = os.path.join(PDF_DIR, f"{rid}.pdf")
        txt_file = os.path.join(PDF_DIR, f"{rid}.txt")
        if os.path.exists(txt_file) and os.path.getsize(txt_file) > 500:
            stats["pdf_indi"] += 1
            stats["metin_cikti"] += 1
            continue
        data = http(pdf_url, binary=True)
        if not data or not data.startswith(b"%PDF"):
            stats["pdf_hata"] += 1
            print(f"PDF HATA {rid}: {pdf_url[:80]}", file=sys.stderr)
            continue
        with open(pdf_file, "wb") as f:
            f.write(data)
        stats["pdf_indi"] += 1
        subprocess.run(["pdftotext", "-q", pdf_file, txt_file], timeout=60)
        if os.path.exists(txt_file) and os.path.getsize(txt_file) > 500:
            stats["metin_cikti"] += 1
        time.sleep(0.3)
    print(f"PDF istatistik: {stats}", file=sys.stderr)


if __name__ == "__main__":
    main()
