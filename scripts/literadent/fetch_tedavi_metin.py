#!/usr/bin/env python3
"""LiteraDent Tedavi Yöntemleri 109 atıfı için erişim taraması.

Her atıf için OpenAlex (DOI önce, başlık yedek) sorgusu:
- is_oa / oa_status / best_oa_location (pdf_url, landing_page_url)
- lisans (CC BY, CC BY-NC, ...)
- özet (abstract_inverted_index -> metin)

Çıktılar:
- /home/z/my-project/data/tedavi_metin/cache/<id>.json  (ham API yanıtı; repoya girmez)
- /home/z/my-project/data/tedavi_metin/erisim_taramasi.json (özet envanter)

NOT: Bu script yalnızca kamu API'leri sorgular (OpenAlex). Ödeme duvarı aşılmaz.
"""
from __future__ import annotations

import json
import os
import re
import sys
import time
import urllib.request
import urllib.parse

REF_PATH = "/home/z/my-project/repo_clone/specialists_knowledge/literadent_references/tedavi_referans_dogrulama.json"
OUT_DIR = "/home/z/my-project/data/tedavi_metin"
CACHE = os.path.join(OUT_DIR, "cache")

MAILTO = "dentalai-research@example.org"
UA = "dentalai-knowledge-ingest/1.0 (openalex scan)"


def http_json(url: str, retries: int = 3, timeout: int = 30):
    for attempt in range(retries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return json.loads(r.read().decode("utf-8"))
        except Exception as e:
            if attempt == retries - 1:
                return {"_error": str(e)}
            time.sleep(2 * (attempt + 1))
    return {"_error": "unreachable"}


def clean_title(t: str) -> str:
    t = re.sub(r"\s+", " ", (t or "")).strip()
    return t.rstrip(".")


def openalex_by_doi(doi: str):
    url = f"https://api.openalex.org/works/https://doi.org/{urllib.parse.quote(doi)}?mailto={MAILTO}"
    return http_json(url)


def openalex_by_title(title: str, year=None):
    q = urllib.parse.quote(clean_title(title))
    url = f"https://api.openalex.org/works?filter=title.search:{q}&per-page=5&mailto={MAILTO}"
    if year:
        url += f"&filter=publication_year:{year},title.search:{q}"
    data = http_json(url)
    if data.get("_error") or not data.get("results"):
        return None
    want = clean_title(title).lower()
    for w in data["results"]:
        if clean_title(w.get("title") or "").lower() == want:
            return w
    return data["results"][0]  # en yakın eşleşme (eşleşme skoru sonra kontrol edilir)


def abstract_from_inverted(inv: dict | None) -> str:
    if not inv:
        return ""
    pos = {}
    for word, idxs in inv.items():
        for i in idxs:
            pos[i] = word
    return " ".join(pos[i] for i in sorted(pos))


def best_oa(w: dict) -> dict:
    locs = []
    if isinstance(w.get("best_oa_location"), dict):
        locs.append(w["best_oa_location"])
    for loc in (w.get("locations") or []):
        if isinstance(loc, dict) and loc.get("is_oa"):
            locs.append(loc)
    pdf = landing = None
    license_ = None
    repo = False
    for loc in locs:
        if loc.get("pdf_url") and not pdf:
            pdf = loc["pdf_url"]
        if loc.get("landing_page_url") and not landing:
            landing = loc["landing_page_url"]
        if loc.get("license"):
            license_ = loc["license"]
        if (loc.get("source") or {}).get("type") == "repository":
            repo = True
    return {"pdf_url": pdf, "landing_url": landing, "license": license_, "repo_copy": repo}


def main():
    os.makedirs(CACHE, exist_ok=True)
    refs = json.load(open(REF_PATH))["referanslar"]
    results = []
    for ref in refs:
        rid = ref.get("id") or f"ref{ref.get('sira')}"
        cache_file = os.path.join(CACHE, f"{rid}.json")
        if os.path.exists(cache_file):
            w = json.load(open(cache_file))
        else:
            w = None
            if ref.get("doi"):
                w = openalex_by_doi(ref["doi"])
            if not w or w.get("_error"):
                w = openalex_by_title(ref.get("baslik", ""), ref.get("yil"))
                if w is None:
                    w = {"_error": "title-no-match"}
            with open(cache_file, "w", encoding="utf-8") as f:
                json.dump(w, f, ensure_ascii=False)
            time.sleep(0.15)

        rec = {
            "id": rid,
            "sira": ref.get("sira"),
            "modul": ref.get("modul"),
            "specialty": ref.get("specialty"),
            "baslik": ref.get("baslik"),
            "yil": ref.get("yil"),
            "doi": ref.get("doi"),
            "pmid": ref.get("pmid"),
            "durum": ref.get("durum"),
            "openalex_id": w.get("id"),
            "openalex_title": w.get("title"),
            "eslesme": "yok" if w.get("_error") else ("doi" if ref.get("doi") and not w.get("_error") else "baslik"),
        }
        if w.get("_error"):
            rec.update({"hata": w["_error"], "is_oa": None, "oa_status": None, "ozet_var": False})
        else:
            oa = w.get("open_access") or {}
            boa = best_oa(w)
            abstract = abstract_from_inverted(w.get("abstract_inverted_index"))
            rec.update({
                "is_oa": oa.get("is_oa"),
                "oa_status": oa.get("oa_status"),
                "oa_url": oa.get("oa_url"),
                "lisans": boa["license"],
                "pdf_url": boa["pdf_url"],
                "landing_url": boa["landing_url"],
                "repo_kopya": boa["repo_copy"],
                "openalex_type": w.get("type"),
                "ozet_var": bool(abstract),
                "ozet_uzunluk": len(abstract),
                "ozet": abstract[:6000],
            })
        results.append(rec)
        print(f"{rid}: OA={rec.get('is_oa')} durum={rec.get('oa_status')} ozet={rec.get('ozet_var')}", file=sys.stderr)

    with open(os.path.join(OUT_DIR, "erisim_taramasi.json"), "w", encoding="utf-8") as f:
        json.dump(results, f, ensure_ascii=False, indent=1)

    # Özet sayaçlar
    n = len(results)
    eslesen = [r for r in results if not r.get("hata")]
    oa = [r for r in eslesen if r.get("is_oa")]
    ozet = [r for r in eslesen if r.get("ozet_var")]
    pdf = [r for r in eslesen if r.get("pdf_url")]
    print(f"\nTOPLAM {n} | OpenAlex eşleşen {len(eslesen)} | OA {len(oa)} | PDF'li OA {len(pdf)} | özetli {len(ozet)}")
    by_status = {}
    for r in eslesen:
        by_status[r.get("oa_status")] = by_status.get(r.get("oa_status"), 0) + 1
    print("OA durum dağılımı:", by_status)


if __name__ == "__main__":
    main()
