#!/usr/bin/env python3
"""Faz 9b: 49 tam-metinsiz atıf için Semantic Scholar openAccessPdf + CORE.

Faz 9'da Unpaywall/OpenAI tamamlandı (0 bulgu: closed/bronze). Bu faz
denenmemiş iki kanalı dener:
  1) Semantic Scholar Graph API — /graph/v1/paper/DOI:xxx?field=openAccessPdf
     (önceki fazlarda S2 'kamu API'si' denmiş ama openAccessPdf alanı
      bu atıflar için sistematik denenmemiş)
  2) CORE v3 outputs/search — kurumsal depolardaki yazar mansubları
     (anahtarsız demo kotası; DOI sorgusu)
Başarı ölçütü: >= 2000 karakter temiz metin (diğer fazlarla aynı).
"""
from __future__ import annotations

import json
import os
import re
import time
import urllib.parse
import urllib.request

OUT_DIR = "/home/z/my-project/data/tedavi_metin"
TXT_DIR = os.path.join(OUT_DIR, "epmc_txt")
TARAMA = os.path.join(OUT_DIR, "faz9b_tarama.json")
LOG = os.path.join(OUT_DIR, "faz9b.log")
UA = "dentalai-knowledge-ingest/1.0"
S2_FIELDS = "openAccessPdf,title,externalIds,isOpenAccess"

BASE = ("/home/z/my-project/repo_clone/specialists_knowledge/"
        "literadent_references/")
with open(BASE + "tedavi_metin_envanteri.json", encoding="utf-8") as fh:
    ENV = {a["id"]: a for a in json.load(fh)["atflar"]}
with open(BASE + "tedavi_referans_dogrulama.json", encoding="utf-8") as fh:
    REFS = {r["id"]: r for r in json.load(fh)["referanslar"]}
KALAN = [i for i, a in ENV.items() if a.get("ozet_kaynak") and not a.get("tam_metin")]


def http(url: str, timeout: int = 45):
    try:
        req = urllib.request.Request(url, headers={"User-Agent": UA,
                                                   "Accept": "application/json"})
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.read()
    except Exception:
        return None


def s2_pdf(doi: str, pmid: str = "") -> str:
    """Semantic Scholar: DOI → openAccessPdf.url"""
    for ident in (f"DOI:{doi}" if doi else "", f"PMID:{pmid}" if pmid else ""):
        if not ident:
            continue
        raw = http(f"https://api.semanticscholar.org/graph/v1/paper/{urllib.parse.quote(ident, safe=':')}?fields={S2_FIELDS}")
        if not raw:
            time.sleep(2)
            continue
        try:
            d = json.loads(raw)
        except Exception:
            continue
        oa = d.get("openAccessPdf") or {}
        if oa.get("url"):
            return oa["url"]
    return ""


def core_pdf(doi: str) -> str:
    """CORE v3: DOI araması → downloadUrl (demo kotayı saygılı kullan)."""
    q = urllib.parse.quote(f'doi:"{doi}"')
    raw = http(f"https://api.core.ac.uk/v3/search/outputs?q={q}&limit=3")
    if not raw:
        return ""
    try:
        d = json.loads(raw)
        for it in (d.get("results") or [])[:3]:
            dl = (it.get("downloadUrl") or "")
            if dl:
                return dl
    except Exception:
        pass
    return ""


def fetch_pdf_text(url: str) -> str:
    try:
        req = urllib.request.Request(url, headers={"User-Agent": UA})
        with urllib.request.urlopen(req, timeout=90) as r:
            raw = r.read()
    except Exception:
        return ""
    if not raw or len(raw) < 4000 or not raw[:5].startswith(b"%PDF"):
        return ""
    os.makedirs(os.path.join(OUT_DIR, "pdf"), exist_ok=True)
    tmp = os.path.join(OUT_DIR, "pdf", "_f9b_tmp.pdf")
    with open(tmp, "wb") as fh:
        fh.write(raw)
    import subprocess
    try:
        r = subprocess.run(["pdftotext", "-q", tmp, "-"], capture_output=True,
                            text=True, timeout=60)
        return re.sub(r"\s+", " ", r.stdout).strip()
    except Exception:
        return ""


def main():
    kayit = {}
    if os.path.exists(TARAMA):
        with open(TARAMA, encoding="utf-8") as fh:
            kayit = json.load(fh)
    for i in KALAN:
        if i in kayit and kayit[i].get("durum") == "TAM_METIN":
            continue
        ref = REFS[i]
        doi = (ref.get("doi") or "").strip()
        pmid = str(ref.get("pmid") or "").strip()
        log = {"id": i, "denenen": [], "durum": "BULUNAMADI"}
        for kanal, fn in (("s2", s2_pdf), ("core", core_pdf)):
            pdf = ""
            if doi:
                try:
                    pdf = fn(doi) if kanal == "s2" else fn(doi)
                except Exception:
                    pdf = ""
            if not pdf and pmid and kanal == "s2":
                try:
                    pdf = s2_pdf("", pmid)
                except Exception:
                    pdf = ""
            log["denenen"].append(f"{kanal}:{'url' if pdf else '-'}")
            if pdf:
                txt = fetch_pdf_text(pdf)
                log["denenen"].append(f"{kanal}_pdf:{len(txt)}")
                if len(txt) >= 2000:
                    with open(os.path.join(TXT_DIR, f"{i}_{kanal}.txt"), "w",
                              encoding="utf-8") as fh:
                        fh.write(txt)
                    log.update(durum="TAM_METIN", kanal=kanal, uzunluk=len(txt), url=pdf)
                    break
            time.sleep(1.2)
        kayit[i] = log
        with open(TARAMA, "w", encoding="utf-8") as fh:
            json.dump(kayit, fh, ensure_ascii=False, indent=1)
        _log(f"{i} {log['durum']} :: {str(log['denenen'])[:100]}")
    ok = [i for i, v in kayit.items() if v.get("durum") == "TAM_METIN"]
    _log(f"FAZ9B SONUÇ: {len(ok)}/{len(KALAN)} tam metin")


def _log(msg: str):
    with open(LOG, "a", encoding="utf-8") as fh:
        fh.write(msg + "\n")
    print(msg, flush=True)


if __name__ == "__main__":
    main()
