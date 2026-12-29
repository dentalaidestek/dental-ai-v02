#!/usr/bin/env python3
"""Faz 9: 49 tam-metinsiz atıf için UNPAYWALL + OpenAlex locations + CORE avı.

Önceki fazlarda denenmiş: PubMed/PMC, Europe PMC (esearch+sayfa+REST),
Semantic Scholar, OpenAlex (temel), repo PDF'leri.
BU FAZDAKİ YENİ KANALLAR (hiç denenmemiş):
  1) Unpaywall REST — DOI'den yasal OA kopyası (yayıncı arşivi, kurumsal
     depo, preprint); e-posta parametresiyle ücretsiz, ödeme duvarı AŞILMAZ
     (yalnızca açık erişim konumlarını döndürür)
  2) OpenAlex locations[] — best_oa_location dışındaki tüm konumlar
     (önceki faz temel aramaydı; bu kez work + locations taraması)
  3) CORE v3 search — kurumsal OA depoları (anahtarsız demo erişimi)

Kayıt: her atıf için denenen URL zinciri + sonuç (PMC txt / PDF / URL).
Başarı ölçütü: >= 2.000 karakter temiz metin (faz 2+ disipliniyle aynı).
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
LOG = os.path.join(OUT_DIR, "faz9.log")
TARAMA = os.path.join(OUT_DIR, "faz9_tarama.json")

UA = "dentalai-knowledge-ingest/1.0 (mailto:research@example.org)"
EMAIL = "research@example.org"

with open("/home/z/my-project/repo_clone/specialists_knowledge/literadent_references/"
          "tedavi_metin_envanteri.json", encoding="utf-8") as fh:
    ENV = {a["id"]: a for a in json.load(fh)["atflar"]}
with open("/home/z/my-project/repo_clone/specialists_knowledge/literadent_references/"
          "tedavi_referans_dogrulama.json", encoding="utf-8") as fh:
    REFS = {r["id"]: r for r in json.load(fh)["referanslar"]}

KALAN = [i for i, a in ENV.items() if a.get("ozet_kaynak") and not a.get("tam_metin")]


def http(url: str, timeout: int = 45, json_api: bool = True):
    """Basit GET; hata durumunda None (fail-closed, crash yok)."""
    h = {"User-Agent": UA}
    if json_api:
        h["Accept"] = "application/json"
    try:
        req = urllib.request.Request(url, headers=h)
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.read()
    except Exception:
        return None


def unpaywall(doi: str) -> dict | None:
    """Unpaywall: DOI -> en iyi OA konumu (yasal; ödeme duvarı aşmaz)."""
    if not doi:
        return None
    url = f"https://api.unpaywall.org/v2/{urllib.parse.quote(doi, safe='')}?email={EMAIL}"
    raw = http(url)
    if not raw:
        return None
    try:
        d = json.loads(raw)
    except Exception:
        return None
    loc = d.get("best_oa_location") or {}
    return {
        "is_oa": d.get("is_oa"),
        "oa_status": d.get("oa_status"),
        "pdf_url": loc.get("url_for_pdf"),
        "landing": loc.get("url"),
        "host_type": loc.get("host_type"),
        "license": (loc.get("license") or ""),
    }


def openalex_locations(doi: str = "", pmid: str = "", baslik: str = "") -> list[dict]:
    """OpenAlex work.locations — tüm OA konumları (PDF + landing)."""
    work = None
    if doi:
        raw = http(f"https://api.openalex.org/works/doi:{doi}")
        if raw:
            try:
                work = json.loads(raw)
            except Exception:
                work = None
    if work is None and pmid:
        raw = http(f"https://api.openalex.org/works?filter=ids.pmid:{pmid}&per-page=1")
        if raw:
            try:
                res = json.loads(raw)
                if res.get("results"):
                    work = res["results"][0]
            except Exception:
                pass
    if work is None and baslik:
        q = urllib.parse.quote(baslik[:200])
        raw = http(f"https://api.openalex.org/works?search={q}&per-page=3")
        if raw:
            try:
                res = json.loads(raw)
                # başlık benzerliği kabaca eşleşsin
                bt = re.sub(r"\W+", "", baslik.lower())[:60]
                for w in res.get("results", []):
                    wt = re.sub(r"\W+", "", (w.get("display_name") or "").lower())
                    if bt and bt[:40] in wt:
                        work = w
                        break
            except Exception:
                pass
    if not work:
        return []
    out = []
    for loc in work.get("locations", []):
        src = (loc.get("source") or {})
        pdfu = loc.get("pdf_url")
        if pdfu:
            out.append({"pdf_url": pdfu, "host": src.get("display_name"),
                        "version": loc.get("version"),
                        "license": loc.get("license")})
    return out


def fetch_pdf_text(url: str) -> str:
    """PDF indir -> pdftotext ile metin çıkar (yoksa boş döner)."""
    raw = http(url, timeout=90, json_api=False)
    if not raw or len(raw) < 4000:
        return ""
    if not raw[:5].startswith(b"%PDF"):
        return ""
    os.makedirs(PDF_DIR, exist_ok=True)
    tmp = os.path.join(PDF_DIR, "_faz9_tmp.pdf")
    with open(tmp, "wb") as fh:
        fh.write(raw)
    import subprocess
    try:
        r = subprocess.run(["pdftotext", "-q", tmp, "-"], capture_output=True,
                            text=True, timeout=60)
        txt = r.stdout
    except Exception:
        txt = ""
    return txt


def fetch_pmc_landing(url: str) -> str:
    """OA landing sayfasından tam metin (PMC/dergi sayfası; HTML'den paragraflar)."""
    raw = http(url, timeout=60, json_api=False)
    if not raw:
        return ""
    html = raw.decode("utf-8", "replace")
    # paragrafları topla
    paras = re.findall(r"<(?:p|div)[^>]*class=\"[^\"']*(?:abstract|full-text|article|body|jig)[^\"']*\"[^>]*>(.*?)</(?:p|div)>",
                       html, re.S | re.I)
    if not paras:
        paras = re.findall(r"<p[^>]*>(.*?)</p>", html, re.S | re.I)
    text = " ".join(paras)
    text = re.sub(r"<[^>]+>", " ", text)
    text = re.sub(r"\s+", " ", text)
    text = re.sub(r"&#?\w+;", " ", text)
    return text


def temizle(t: str) -> str:
    t = re.sub(r"\s+", " ", t).strip()
    return t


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
        baslik = ref.get("baslik") or ""
        log = {"id": i, "denenen": [], "durum": "BULUNAMADI"}

        up = unpaywall(doi) if doi else None
        if up:
            log["denenen"].append(f"unpaywall:{up['oa_status']}")
            log["unpaywall"] = up
        # 1) Unpaywall PDF
        if up and up.get("pdf_url"):
            txt = temizle(fetch_pdf_text(up["pdf_url"]))
            log["denenen"].append(f"up_pdf:{len(txt)}")
            if len(txt) >= 2000:
                with open(os.path.join(TXT_DIR, f"{i}_unpaywall.txt"), "w",
                          encoding="utf-8") as fh:
                    fh.write(txt)
                log.update(durum="TAM_METIN", kaynak="unpaywall_pdf",
                           uzunluk=len(txt), url=up["pdf_url"])
                kayit[i] = log
                _save(kayit)
                _log(f"{i} OK up_pdf {len(txt)}")
                continue
        # 2) OpenAlex locations PDF'leri
        locs = openalex_locations(doi, pmid, baslik)
        for loc in locs[:5]:
            txt = temizle(fetch_pdf_text(loc["pdf_url"]))
            log["denenen"].append(f"oax_pdf:{loc.get('host')[:20]}:{len(txt)}")
            if len(txt) >= 2000:
                with open(os.path.join(TXT_DIR, f"{i}_openalex.txt"), "w",
                          encoding="utf-8") as fh:
                    fh.write(txt)
                log.update(durum="TAM_METIN", kaynak="openalex_pdf",
                           uzunluk=len(txt), url=loc["pdf_url"],
                           host=loc.get("host"))
                break
        if log["durum"] == "TAM_METIN":
            kayit[i] = log
            _save(kayit)
            _log(f"{i} OK openalex {log['uzunluk']}")
            continue
        # 3) Unpaywall landing sayfası
        if up and up.get("landing"):
            txt = temizle(fetch_pmc_landing(up["landing"]))
            log["denenen"].append(f"up_landing:{len(txt)}")
            if len(txt) >= 2000:
                with open(os.path.join(TXT_DIR, f"{i}_landing.txt"), "w",
                          encoding="utf-8") as fh:
                    fh.write(txt)
                log.update(durum="TAM_METIN", kaynak="unpaywall_landing",
                           uzunluk=len(txt), url=up["landing"])
        kayit[i] = log
        _save(kayit)
        _log(f"{i} {log['durum']} :: {str(log['denenen'])[:120]}")
        time.sleep(1.1)  # API nezaketi
    # özet
    ok = [i for i, v in kayit.items() if v.get("durum") == "TAM_METIN"]
    _log(f"FAZ9 SONUÇ: {len(ok)}/{len(KALAN)} tam metin")


def _save(kayit):
    with open(TARAMA, "w", encoding="utf-8") as fh:
        json.dump(kayit, fh, ensure_ascii=False, indent=1)


def _log(msg: str):
    with open(LOG, "a", encoding="utf-8") as fh:
        fh.write(msg + "\n")
    print(msg, flush=True)


if __name__ == "__main__":
    main()
