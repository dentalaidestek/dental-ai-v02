#!/usr/bin/env python3
"""Faz 10: Envantere hiç giremeyen 31 atıf için KÜNYE KEŞFİ + özet/tam metin.

Bu atıflar önceki fazlarda DOI/PMID'siz olduğu için hiç sorgulanamadı
(23 dergi + 8 kitap). Strateji:
  1) Crossref bibliographic query (başlık + yıl + dergi) -> DOI keşfi
  2) Bulunan DOI -> OpenAlex -> özet (invertıd abstract) + PMID
  3) Bulunan DOI -> Unpaywall (faz 9 zinciri) -> tam metin
  4) Kitaplar: ISBN DOI'li bölüm başlıkları hariç tam metin beklentisi
     DÜRÜST YOK — yalnızca künye doğrulaması

Kayıt: faz10_tarama.json — her atıf için keşfedilen DOI/PMID + özet +
tam metin durumu. Bulunan özet/tam metinler ingest'e hazır formatta.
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
TARAMA = os.path.join(OUT_DIR, "faz10_tarama.json")
LOG = os.path.join(OUT_DIR, "faz10.log")
UA = "dentalai-knowledge-ingest/1.0 (mailto:research@example.org)"
EMAIL = "research@example.org"

BASE = ("/home/z/my-project/repo_clone/specialists_knowledge/"
        "literadent_references/")
with open(BASE + "tedavi_metin_envanteri.json", encoding="utf-8") as fh:
    ENV = {a["id"]: a for a in json.load(fh)["atflar"]}
with open(BASE + "tedavi_referans_dogrulama.json", encoding="utf-8") as fh:
    REFS = {r["id"]: r for r in json.load(fh)["referanslar"]}

HEDEF = [i for i in REFS if i not in ENV]


def http(url: str, timeout: int = 45, accept: str = "application/json"):
    try:
        req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": accept})
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.read()
    except Exception:
        return None


def _norm_title(t: str) -> str:
    t = re.sub(r"\(.*?\)", " ", t)
    t = re.sub(r"[^\w\s]", " ", t.lower())
    return re.sub(r"\s+", " ", t).strip()


def crossref_doi(ref: dict) -> tuple[str, float] | None:
    """Crossref bibliographic query: başlık(+yıl) -> en iyi DOI aday skorla."""
    baslik = (ref.get("baslik") or "").strip()
    if len(baslik) < 12:
        return None
    q = urllib.parse.quote(baslik[:250])
    rows = []
    for once in (True, False):
        url = (f"https://api.crossref.org/works?query.bibliographic={q}"
               + (f"&filter=from-pub-date:{ref.get('yil')}-01-01,until-pub-date:{ref.get('yil')}-12-31"
                  if once and ref.get("yil") else "")
               + "&rows=5&select=DOI,title,container-title,issued")
        raw = http(url)
        if not raw:
            continue
        try:
            items = json.loads(raw).get("message", {}).get("items", [])
        except Exception:
            continue
        for it in items:
            t = (it.get("title") or [""])[0] or ""
            sk = _benzerlik(baslik, t)
            rows.append((sk, it.get("DOI", "")))
        if rows and max(s for s, _ in rows) >= 0.85:
            break
        time.sleep(0.6)
    if not rows:
        return None
    rows.sort(reverse=True)
    return rows[0][1], rows[0][0]


def _benzerlik(a: str, b: str) -> float:
    """Başlık çifti için jaccard-benzeri kaba skor (kelime kümesi)."""
    wa = {w for w in _norm_title(a).split() if len(w) > 2}
    wb = {w for w in _norm_title(b).split() if len(w) > 2}
    if not wa or not wb:
        return 0.0
    return len(wa & wb) / len(wa | wb)


def openalex_by_doi(doi: str) -> dict | None:
    raw = http(f"https://api.openalex.org/works/doi:{doi}")
    if not raw:
        return None
    try:
        w = json.loads(raw)
    except Exception:
        return None
    pmid = ""
    ids = w.get("ids") or {}
    if ids.get("pmid"):
        pmid = ids["pmid"].rsplit("/", 1)[-1]
    abstract = ""
    inv = w.get("abstract_inverted_index")
    if inv:
        pos_word = {}
        for word, poss in inv.items():
            for p in poss:
                pos_word[p] = word
        abstract = " ".join(pos_word[i] for i in sorted(pos_word))[:3000]
    loc = w.get("best_oa_location") or {}
    return {"pmid": pmid, "ozet": abstract, "baslik": w.get("display_name") or "",
            "pdf_url": loc.get("pdf_url"), "landing": loc.get("pdf_url") or loc.get("landing_page_url")}


def fetch_pdf_text(url: str) -> str:
    if not url:
        return ""
    raw = http(url, timeout=90, accept="application/pdf,*/*")
    if not raw or len(raw) < 4000 or not raw[:5].startswith(b"%PDF"):
        return ""
    os.makedirs(os.path.join(OUT_DIR, "pdf"), exist_ok=True)
    tmp = os.path.join(OUT_DIR, "pdf", "_faz10_tmp.pdf")
    with open(tmp, "wb") as fh:
        fh.write(raw)
    import subprocess
    try:
        r = subprocess.run(["pdftotext", "-q", tmp, "-"], capture_output=True,
                            text=True, timeout=60)
        return re.sub(r"\s+", " ", r.stdout).strip()
    except Exception:
        return ""


def unpaywall_best(doi: str) -> dict | None:
    raw = http(f"https://api.unpaywall.org/v2/{urllib.parse.quote(doi, safe='')}?email={EMAIL}")
    if not raw:
        return None
    try:
        d = json.loads(raw)
    except Exception:
        return None
    loc = d.get("best_oa_location") or {}
    return {"pdf_url": loc.get("url_for_pdf") or "", "landing": loc.get("url") or "",
            "oa_status": d.get("oa_status"), "is_oa": d.get("is_oa")}


def main():
    kayit = {}
    if os.path.exists(TARAMA):
        with open(TARAMA, encoding="utf-8") as fh:
            kayit = json.load(fh)
    for i in HEDEF:
        if i in kayit:
            continue
        ref = REFS[i]
        log = {"id": i, "tur": ref.get("tur"), "denenen": [], "durum": "BULUNAMADI"}
        if ref.get("tur") == "kitap":
            log["durum"] = "KITAP_TAM_METIN_BEKLEMEZ"
            log["not"] = "kitap — DOI varsa bölüm künyesi; tam metin OA'da değil"
            kayit[i] = log
            _save(kayit)
            _log(f"{i} KITAP atlandı")
            continue
        # 1) DOI keşfi
        cr = crossref_doi(ref)
        doi = ""
        if cr:
            doi, skor = cr
            log["crossref_skor"] = round(skor, 3)
            log["doi_kesfedilen"] = doi
            log["denenen"].append(f"crossref:{skor:.2f}")
        elif ref.get("doi"):
            doi = ref["doi"]
        # 2) OpenAlex özet
        if doi:
            w = openalex_by_doi(doi)
            if w:
                log["denenen"].append(f"openalex:{len(w['ozet'])}")
                if w.get("ozet") and len(w["ozet"]) > 200:
                    log["ozet"] = w["ozet"][:1800]
                    log["ozet_kaynak"] = "OpenAlex(faz10)"
                    log["pmid_kesfedilen"] = w.get("pmid", "")
                    log["durum"] = "OZET"
                # 3) tam metin: OpenAlex pdf → Unpaywall pdf → landing
                txt = temiz(fetch_pdf_text(w.get("pdf_url")))
                log["denenen"].append(f"oax_pdf:{len(txt)}")
                if len(txt) < 2000:
                    up = unpaywall_best(doi)
                    if up:
                        log["denenen"].append(f"up:{up['oa_status']}")
                        txt = temiz(fetch_pdf_text(up.get("pdf_url")))
                        log["denenen"].append(f"up_pdf:{len(txt)}")
                if len(txt) >= 2000:
                    with open(os.path.join(TXT_DIR, f"{i}_faz10.txt"), "w",
                              encoding="utf-8") as fh:
                        fh.write(txt)
                    log.update(durum="TAM_METIN", uzunluk=len(txt), kaynak="faz10_oa_pdf")
        kayit[i] = log
        _save(kayit)
        _log(f"{i} {log['durum']} :: {str(log.get('denenen'))[:110]}")
        time.sleep(1.0)
    ok = [i for i, v in kayit.items() if v.get("durum") == "TAM_METIN"]
    oz = [i for i, v in kayit.items() if v.get("durum") == "OZET"]
    _log(f"FAZ10 SONUÇ: tam_metin={len(ok)} özet={len(oz)} / {len(HEDEF)}")


def temiz(t: str) -> str:
    return re.sub(r"\s+", " ", t).strip()


def _save(kayit):
    with open(TARAMA, "w", encoding="utf-8") as fh:
        json.dump(kayit, fh, ensure_ascii=False, indent=1)


def _log(msg: str):
    with open(LOG, "a", encoding="utf-8") as fh:
        fh.write(msg + "\n")
    print(msg, flush=True)


if __name__ == "__main__":
    main()
