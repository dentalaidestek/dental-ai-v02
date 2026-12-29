#!/usr/bin/env python3
"""Faz 4: Unpaywall + Semantic Scholar ile alternatif OA kopyaları ve özetler.

- OA olup tam metni olmayan atıflar -> Unpaywall best_oa_location + S2 openAccessPdf
- Özetsiz atıflar -> S2 abstract

Çıktılar:
- /home/z/my-project/data/tedavi_metin/faz4_tarama.json
- /home/z/my-project/data/tedavi_metin/pdf/<id>.pdf|.txt (yeni inenler)
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import time
import urllib.parse
import urllib.request

OUT_DIR = "/home/z/my-project/data/tedavi_metin"
PDF_DIR = os.path.join(OUT_DIR, "pdf")
SCAN = os.path.join(OUT_DIR, "erisim_taramasi.json")
UA = "dentalai-knowledge-ingest/1.0 (unpaywall/s2)"


def http(url: str, binary: bool = False, timeout: int = 45):
    for attempt in range(2):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=timeout) as r:
                data = r.read()
            return data if binary else data.decode("utf-8", "replace")
        except Exception:
            if attempt:
                return None if binary else ""
            time.sleep(3)


def unpaywall(doi: str):
    d = http(f"https://api.unpaywall.org/v2/{urllib.parse.quote(doi)}?email=dentalai-research@example.org")
    if not d:
        return None
    try:
        j = json.loads(d)
        best = j.get("best_oa_location") or {}
        locs = j.get("oa_locations") or []
        return {
            "url_for_pdf": best.get("url_for_pdf"),
            "url": best.get("url"),
            "license": best.get("license"),
            "host_type": best.get("host_type"),
            "alternatif_pdf": [l.get("url_for_pdf") for l in locs if l.get("url_for_pdf")],
        }
    except Exception:
        return None


def s2_paper(ident: str, by_doi: bool):
    base = f"https://api.semanticscholar.org/graph/v1/paper/{'DOI:' if by_doi else ''}{urllib.parse.quote(ident)}"
    fields = "isOpenAccess,openAccessPdf,abstract,externalIds,title,license"
    d = http(f"{base}?fields={fields}")
    if not d:
        return None
    try:
        return json.loads(d)
    except Exception:
        return None


def save_pdf_text(rid: str, pdf_bytes: bytes) -> bool:
    if not pdf_bytes or not pdf_bytes.startswith(b"%PDF"):
        return False
    pdf_file = os.path.join(PDF_DIR, f"{rid}.pdf")
    with open(pdf_file, "wb") as f:
        f.write(pdf_bytes)
    txt_file = os.path.join(PDF_DIR, f"{rid}.txt")
    subprocess.run(["pdftotext", "-q", pdf_file, txt_file], timeout=60)
    return os.path.exists(txt_file) and os.path.getsize(txt_file) > 500


def main():
    scan = json.load(open(SCAN))
    epmc = {r["id"]: r for r in json.load(open(os.path.join(OUT_DIR, "epmc_tarama.json")))}
    pubmed = json.load(open(os.path.join(OUT_DIR, "ozet_pubmed.json")))

    def has_full(rid: str) -> bool:
        return os.path.exists(os.path.join(PDF_DIR, f"{rid}.txt")) or \
               os.path.exists(os.path.join(OUT_DIR, "epmc_txt", f"{rid}.txt"))

    def has_abstract(r: dict) -> bool:
        if r.get("ozet_var"):
            return True
        e = epmc.get(r["id"], {})
        if e.get("ozet_var"):
            return True
        if r.get("pmid") and pubmed.get(str(r["pmid"])):
            return True
        return False

    out = []
    n_new_full = 0
    n_new_abs = 0
    for r in scan:
        rid = r["id"]
        rec = {"id": rid}
        need_full = (not has_full(rid)) and (r.get("is_oa") or epmc.get(rid, {}).get("is_open_access"))
        need_abs = not has_abstract(r)
        if not need_full and not need_abs:
            continue

        up = unpaywall(r["doi"]) if (need_full and r.get("doi")) else None
        s2 = None
        if r.get("doi"):
            s2 = s2_paper(r["doi"], by_doi=True)
            time.sleep(1.1)  # S2 hız sınırına saygı
        elif need_abs or need_full:
            s2 = s2_paper(r.get("baslik", ""), by_doi=False)
            time.sleep(1.1)

        # tam metin dene
        if need_full:
            urls = []
            if up:
                if up.get("url_for_pdf"):
                    urls.append(up["url_for_pdf"])
                urls.extend(u for u in (up.get("alternatif_pdf") or []) if u)
            if s2 and s2.get("openAccessPdf"):
                urls.append(s2["openAccessPdf"].get("url"))
            got = False
            for u in urls:
                if not u:
                    continue
                data = http(u, binary=True)
                if data and save_pdf_text(rid, data):
                    got = True
                    rec["tam_metin"] = u
                    n_new_full += 1
                    break
                time.sleep(0.5)
            rec["tam_metin_alindi"] = got

        # özet dene
        if need_abs and s2:
            abs_text = (s2.get("abstract") or "").strip()
            if abs_text:
                rec["ozet"] = abs_text[:6000]
                rec["ozet_kaynak"] = "semantic_scholar"
                n_new_abs += 1
        rec["s2_is_open_access"] = (s2 or {}).get("isOpenAccess")
        out.append(rec)
        print(f"{rid}: tammetin={rec.get('tam_metin_alindi', '-')} ozet={'var' if rec.get('ozet') else '-'}", file=sys.stderr)

    json.dump(out, open(os.path.join(OUT_DIR, "faz4_tarama.json"), "w"), ensure_ascii=False, indent=1)
    print(f"\nYeni tam metin: {n_new_full} | Yeni özet: {n_new_abs}")


if __name__ == "__main__":
    main()
