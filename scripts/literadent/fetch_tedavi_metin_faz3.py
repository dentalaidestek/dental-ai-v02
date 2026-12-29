#!/usr/bin/env python3
"""Faz 3: Europe PMC tam metin + özet taraması.

Her atıf: DOI (önce) -> PMID -> başlık ile Europe PMC REST sorgusu.
- inEPMC=Y veya hasPDF=Y olanların tam metni:
  /rest/{source}/{id}/fullTextXML  veya  /rest/{pmcid}/fullTextXML
- Özetler (abstractText) OpenAlex/PubMed'in kaçırdıklarını doldurur.

Çıktılar:
- /home/z/my-project/data/tedavi_metin/epmc_tarama.json
- /home/z/my-project/data/tedavi_metin/epmc_txt/<id>.xml|.txt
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
SCAN = os.path.join(OUT_DIR, "erisim_taramasi.json")
UA = "dentalai-knowledge-ingest/1.0 (europepmc)"


def http(url: str, timeout: int = 45, retries: bool = True):
    for attempt in (1, 2):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.read().decode("utf-8", "replace")
        except Exception as e:
            if not retries or attempt == 2:
                return ""
            time.sleep(3)


def epmc_search(ref: dict):
    q = None
    if ref.get("doi"):
        q = f'DOI:"{ref["doi"]}"'
    elif ref.get("pmid"):
        q = f'EXT_ID:{ref["pmid"]} AND SRC:MED'
    if q:
        url = ("https://www.ebi.ac.uk/europepmc/webservices/rest/search?query="
               + urllib.parse.quote(q) + "&resultType=core&format=json&pageSize=1")
        d = http(url)
        if d:
            try:
                res = json.loads(d)["resultList"]["result"]
                if res:
                    return res[0]
            except Exception:
                pass
    # başlık araması
    t = re.sub(r"[^\w\s]", " ", (ref.get("baslik") or "")).strip()
    if len(t.split()) < 3:
        return None
    url = ("https://www.ebi.ac.uk/europepmc/webservices/rest/search?query="
           + urllib.parse.quote(f'TITLE:"{t}"') + "&resultType=core&format=json&pageSize=5")
    d = http(url)
    if not d:
        return None
    try:
        res = json.loads(d)["resultList"]["result"]
    except Exception:
        return None
    want = (ref.get("baslik") or "").lower().strip()
    for r in res:
        if (r.get("title") or "").lower().strip() == want:
            return r
    return None


def xml_to_text(xml: str) -> str:
    xml = re.sub(r"<(script|style)[^>]*>.*?</\1>", " ", xml, flags=re.S)
    # paragraf sonu koru
    xml = re.sub(r"</(p|title|abstract|sec|h[1-6]|list-item|caption)>", "\n", xml)
    xml = re.sub(r"<[^>]+>", " ", xml)
    xml = xml.replace("&amp;", "&").replace("&lt;", "<").replace("&gt;", ">").replace("&#x2019;", "'")
    xml = re.sub(r"[ \t]+", " ", xml)
    xml = re.sub(r"\n\s*\n+", "\n\n", xml)
    return xml.strip()


def fetch_fulltext(rec: dict, rid: str) -> str:
    pmcid = rec.get("pmcid")
    if pmcid:
        xml = http(f"https://www.ebi.ac.uk/europepmc/webservices/rest/{pmcid}/fullTextXML")
        if xml and "<body" in xml:
            with open(os.path.join(TXT_DIR, f"{rid}.xml"), "w") as f:
                f.write(xml)
            return xml
    # yedek: pmcid yoksa kaynak/EXT_ID ile dene
    src, ext = rec.get("source"), rec.get("id")
    if src and ext:
        xml = http(f"https://www.ebi.ac.uk/europepmc/webservices/rest/{src}/{ext}/fullTextXML")
        if xml and "<body" in xml:
            with open(os.path.join(TXT_DIR, f"{rid}.xml"), "w") as f:
                f.write(xml)
            return xml
    return ""


def main():
    os.makedirs(TXT_DIR, exist_ok=True)
    scan = json.load(open(SCAN))
    out = []
    n_full = 0
    for ref in scan:
        rid = ref["id"]
        cache_file = os.path.join(TXT_DIR, f"_search_{rid}.json")
        if os.path.exists(cache_file):
            rec = json.load(open(cache_file))
        else:
            rec = epmc_search(ref)
            with open(cache_file, "w") as f:
                json.dump(rec or {}, f)
        if not rec:
            out.append({"id": rid, "epmc_eslesti": False})
            print(f"{rid}: EPMC eşleşmedi", file=sys.stderr)
            continue
        abs_text = rec.get("abstractText") or ""
        abs_text = re.sub(r"<[^>]+>", " ", abs_text)
        abs_text = re.sub(r"\s+", " ", abs_text).strip()
        info = {
            "id": rid,
            "epmc_eslesti": True,
            "epmc_id": rec.get("id"),
            "source": rec.get("source"),
            "pmcid": rec.get("pmcid"),
            "is_open_access": rec.get("isOpenAccess") == "Y",
            "in_epmc": rec.get("inEPMC") == "Y",
            "has_pdf": rec.get("hasPDF") == "Y",
            "epmc_title": rec.get("title"),
            "ozet_var": bool(abs_text),
            "ozet_uzunluk": len(abs_text),
            "ozet": abs_text[:6000],
        }
        # zaten PDF ile tam metni olanı veya zaten çekilmiş XML'i tekrar çekme
        pdf_txt = os.path.join(OUT_DIR, "pdf", f"{rid}.txt")
        onceki_txt = os.path.join(TXT_DIR, f"{rid}.txt")
        if os.path.exists(onceki_txt):
            info["tam_metin_var"] = True
            info["tam_metin_kaynak"] = "epmc_xml"
            info["tam_metin_uzunluk"] = os.path.getsize(onceki_txt)
            n_full += 1
        elif os.path.exists(pdf_txt):
            info["tam_metin_var"] = True
            info["tam_metin_kaynak"] = "pdf"
            info["tam_metin_uzunluk"] = os.path.getsize(pdf_txt)
            n_full += 1
        elif info["in_epmc"]:
            xml = fetch_fulltext(rec, rid)
            if xml:
                txt = xml_to_text(xml)
                with open(os.path.join(TXT_DIR, f"{rid}.txt"), "w") as f:
                    f.write(txt)
                info["tam_metin_var"] = True
                info["tam_metin_kaynak"] = "epmc_xml"
                info["tam_metin_uzunluk"] = len(txt)
                n_full += 1
            else:
                info["tam_metin_var"] = False
        else:
            info["tam_metin_var"] = False
        out.append(info)
        print(f"{rid}: OA={info['is_open_access']} inEPMC={info['in_epmc']} tammetin={info.get('tam_metin_var', False)}", file=sys.stderr)
        time.sleep(0.25)
    json.dump(out, open(os.path.join(OUT_DIR, "epmc_tarama.json"), "w"), ensure_ascii=False, indent=1)
    print(f"\nTam metin (EPMC XML): {n_full}")


if __name__ == "__main__":
    main()
