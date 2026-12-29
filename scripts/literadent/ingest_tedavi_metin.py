#!/usr/bin/env python3
"""LiteraDent Tedavi Yöntemleri — makale İÇERİK katmanı (tam metin + özet).

Kaynaklar (tümü kamu API'si / açık erişim; ödeme duvarı aşılmadı):
- OpenAlex (DOI üstveri, OA durumu, lisans, özet)
- PubMed efetch (özetler)
- Europe PMC (özetler + PMCID)
- PMC efetch / PMC HTML (açık erişimli tam metinler)
- Semantic Scholar (kalan özetler)

Çıktılar (idempotent, additive):
1) specialists_knowledge/specialties/<spec>/units_tedavi_metin.jsonl
   - unit_kind=article_abstract  (özet birimi)
   - unit_kind=article_fulltext  (tam metin parça birimleri)
2) specialists_knowledge/literadent_references/tedavi_metin_envanteri.json
   (provenans: kaynak, lisans, uzunluk, chunk sayısı)
3) literadent_references/meta.json sayı güncellemesi

Disiplin:
- units_tedavi_referansi.jsonl (72 bibliyografik birim) DOKUNULMAZ.
- KISMEN_DOGRULANDI atıfların içeriği de alınır; source_section sonunda
  durum açıkça yazılır, details'ta uyumsuzluk notu taşınır.
"""
from __future__ import annotations

import json
import os
import re
from collections import defaultdict

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
BASE = os.path.join(REPO, "specialists_knowledge")
DATA = "/home/z/my-project/data/tedavi_metin"
REF_PATH = os.path.join(BASE, "literadent_references", "tedavi_referans_dogrulama.json")
META_PATH = os.path.join(BASE, "literadent_references", "meta.json")
ENV_PATH = os.path.join(BASE, "literadent_references", "tedavi_metin_envanteri.json")

CHUNK_Hedef = 1600   # karakter
CHUNK_MIN = 300
ABSTRACT_MAX = 5000

LISANS_MAP = {
    "cc-by": "CC BY 4.0 (atıf şartıyla ticari kullanıma açık)",
    "cc-by-nc": "CC BY-NC (ticari olmayan)",
    "cc-by-nc-nd": "CC BY-NC-ND (ticari olmayan, türetme yok)",
    "cc-by-nc-sa": "CC BY-NC-SA (ticari olmayan, aynı lisans)",
    "cc-by-sa": "CC BY-SA (atıf + aynı lisans)",
    "cc0": "CC0 (kamu malı)",
}


def lisans_metni(oa_status: str | None, license_raw: str | None) -> str:
    if license_raw:
        anahtar = license_raw.lower().strip("/")
        if anahtar in LISANS_MAP:
            return LISANS_MAP[anahtar]
        return f"{license_raw}"
    if oa_status == "bronze":
        return "free-to-read (yayıncı açık erişim; ayrı lisans belirtilmemiş)"
    if oa_status in ("gold", "diamond", "hybrid", "green"):
        return f"açık erişim ({oa_status}); ayrı lisans belirtilmemiş"
    return "açık erişim kopyası"


def yayin_tipi_siniflandir(baslik: str, tur: str) -> str:
    b = (baslik or "").lower()
    if tur == "kitap":
        return "kitap bölümü/kitap alıntısı"
    if any(k in b for k in ("consensus", "position statement", "guideline", "recommendation", "clinical practice")):
        return "kılavuz · uzlaşı raporu"
    if "systematic review" in b or "scoping review" in b:
        return "sistematik derleme"
    if "meta-analysis" in b:
        return "meta-analiz"
    if "narrative review" in b or b.endswith("a review") or "review of the literature" in b or "review" in b:
        return "derleme"
    return "araştırma/dergi makalesi"


def temizle_tam_metin(text: str) -> str:
    """Kaynakça ve arka-madde bölümlerini at; paragraf yapısını koru."""
    lines = text.split("\n")
    # 'References' başlık satırını bul (bağımsız satır; ilk %90'lık dilimde)
    cut = None
    for i, ln in enumerate(lines):
        s = ln.strip().rstrip(".:").casefold()
        if s in ("references", "reference", "references:", "bibliography", "literature cited") and i > len(lines) * 0.2:
            cut = i
            break
    if cut is not None:
        lines = lines[:cut]
    text = "\n".join(lines)
    # arka-madde bölüm başlıklarını kes
    for pattern in (r"\n\s*Acknowledge?ments?\b", r"\n\s*Declaration of (?:competing )?interest",
                    r"\n\s*Conflict[s]? of interest", r"\n\s*Funding\b", r"\n\s*Author contributions",
                    r"\n\s*Data availability", r"\n\s*Supplementary (?:material|information)",
                    r"\n\s*Ethical approval", r"\n\s*CRediT authorship"):
        m = re.search(pattern, text, re.I)
        if m and m.start() > len(text) * 0.3:
            text = text[:m.start()]
    # yayıncı şablon gürültüsü
    text = re.sub(r"\n\s*(This article is protected by copyright|Downloaded from .{0,80}|https?://\S{20,}\s*$)", "", text, flags=re.I)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def parcalara_ayir(text: str) -> list[str]:
    """Paragrafları ~CHUNK_Hedef karakterlik birimlerde birleştir."""
    paragraflar = [p.strip() for p in text.split("\n\n") if len(p.strip()) >= 60]
    chunks = []
    buf = ""
    for p in paragraflar:
        aday = (buf + "\n\n" + p).strip() if buf else p
        if len(aday) > CHUNK_Hedef and buf:
            chunks.append(buf)
            buf = p
        else:
            buf = aday
        if len(buf) > 3 * CHUNK_Hedef:  # aşırı uzun paragrafı sert böl
            while len(buf) > CHUNK_Hedef * 2:
                chunks.append(buf[:CHUNK_Hedef * 2])
                buf = buf[CHUNK_Hedef * 2:]
    if buf:
        chunks.append(buf)
    return [c for c in chunks if len(c) >= CHUNK_MIN]


def unicode_ayirici_temizle(text: str) -> str:
    """U+2028/U+2029 gibi JSONL satırlarını tüketici tarafında bölebilecek
    ayırıcıları güvenli boşluklara çevir."""
    return (text.replace("\u2028", " ").replace("\u2029", " ")
                .replace("\u0085", " ").replace("\x0b", " ").replace("\x0c", " "))


def main() -> None:
    refs = json.load(open(REF_PATH, encoding="utf-8"))["referanslar"]
    by_id = {r["id"]: r for r in refs}
    scan = {r["id"]: r for r in json.load(open(os.path.join(DATA, "erisim_taramasi.json")))}
    epmc = {r["id"]: r for r in json.load(open(os.path.join(DATA, "epmc_tarama.json")))}
    pubmed = json.load(open(os.path.join(DATA, "ozet_pubmed.json")))
    faz4 = {r["id"]: r for r in json.load(open(os.path.join(DATA, "faz4_tarama.json")))}

    def fulltext_path(rid: str) -> str | None:
        for ad in ("epmc_txt", "pdf"):
            p = os.path.join(DATA, ad, f"{rid}.txt")
            if os.path.exists(p) and os.path.getsize(p) > 500:
                return p
        return None

    def abstract_of(rid: str) -> tuple[str, str]:
        r = scan.get(rid, {})
        if r.get("ozet_var") and r.get("ozet"):
            return r["ozet"].strip(), "OpenAlex"
        pmid = str(by_id[rid].get("pmid") or "")
        if pmid and pubmed.get(pmid):
            return pubmed[pmid].strip()[:ABSTRACT_MAX], "PubMed"
        e = epmc.get(rid, {})
        if e.get("ozet_var") and e.get("ozet"):
            return e["ozet"].strip()[:ABSTRACT_MAX], "Europe PMC"
        f = faz4.get(rid, {})
        if f.get("ozet"):
            return f["ozet"].strip()[:ABSTRACT_MAX], "Semantic Scholar"
        return "", ""

    units_by_spec: dict[str, list[dict]] = defaultdict(list)
    envanter = []
    sayilar = defaultdict(int)

    for rid, ref in sorted(by_id.items()):
        specialty = ref["specialty"]
        durum = ref["durum"]
        modul = ref["modul"]
        konu = ref["konu"]
        ozet, ozet_kaynak = abstract_of(rid)
        ozet = unicode_ayirici_temizle(ozet) if ozet else ""
        ft_path = fulltext_path(rid)
        if not ozet and not ft_path:
            continue
        ilk_yazar = (ref.get("yazarlar") or "?").split(",")[0]
        atif = (f'{ref.get("yazarlar")} ({ref.get("yil")}). {ref.get("baslik")}. '
                f'{ref.get("yayin")}' + (f' {ref.get("cilt_sayfa")}' if ref.get("cilt_sayfa") else "") + ".")
        oa = scan.get(rid, {})
        lisans = lisans_metni(oa.get("oa_status"), oa.get("lisans"))
        yayin_tipi = yayin_tipi_siniflandir(ref.get("baslik", ""), ref.get("tur", ""))
        detay_ortak = (f"Yayın tipi: {yayin_tipi} | LiteraDent alıntısı: {ref.get('literadent_alintisi')}"
                       f" | İçerik lisansı: {lisans}")
        if ref.get("doi"):
            detay_ortak += f" | DOI: {ref['doi']}"
        if ref.get("pmid"):
            detay_ortak += f" | PMID: {ref['pmid']}"
        if ref.get("uyusmazlik"):
            detay_ortak += f" | Uyumsuzluk notu: {ref['uyusmazlik']}"
        durum_not = {"DOGRULANDI": "künye PubMed/Crossref ile doğrulandı",
                     "KISMEN_DOGRULANDI": "künye kısmen doğrulandı (bkz. uyumsuzluk)",
                     "DOGRULANAMADI": "künye doğrulanamadı"}[durum]

        rec_env = {"id": rid, "modul": modul, "specialty": specialty, "baslik": ref.get("baslik"),
                   "durum": durum, "lisans": lisans, "ozet_kaynak": ozet_kaynak or None,
                   "ozet_uzunluk": len(ozet), "tam_metin": bool(ft_path)}

        # 1) özet birimi
        if ozet:
            units_by_spec[specialty].append({
                "specialty": specialty,
                "topic": f"LiteraDent Tedavi Yöntemleri modülü — {modul} kaynak makale içerikleri",
                "subtopic": f"{rid} · {ilk_yazar} {ref.get('yil')} · {konu} · makale özeti",
                "unit_kind": "article_abstract",
                "statement": f"{ref.get('baslik')}. Özet: {ozet}",
                "details": f"{detay_ortak} | Özet kaynağı: {ozet_kaynak} | {durum_not}",
                "source_file": "literadent.app — Tedavi Yöntemleri modülü + açık erişim makale içeriği (kamu API)",
                "source_section": f"Kaynak makale > {modul} > {rid} ({durum})",
                "source_page": None,
            })
            sayilar["ozet_birimi"] += 1

        # 2) tam metin parçaları
        if ft_path:
            ham = open(ft_path, encoding="utf-8", errors="replace").read()
            temiz = unicode_ayirici_temizle(temizle_tam_metin(ham))
            parcalar = parcalara_ayir(temiz)
            rec_env["tam_metin_uzunluk"] = len(temiz)
            rec_env["parca_sayisi"] = len(parcalar)
            kaynak_adi = ("PMC/europepmc açık erişim kopyası" if ft_path.find("epmc_txt") >= 0
                          else "yayıncı açık erişim PDF'i")
            for i, parca in enumerate(parcalar, start=1):
                units_by_spec[specialty].append({
                    "specialty": specialty,
                    "topic": f"LiteraDent Tedavi Yöntemleri modülü — {modul} kaynak makale içerikleri",
                    "subtopic": f"{rid} · {ilk_yazar} {ref.get('yil')} · {konu} · tam metin bölüm {i}/{len(parcalar)}",
                    "unit_kind": "article_fulltext",
                    "statement": parca,
                    "details": (f"{detay_ortak} | Kaynak: {kaynak_adi} — {os.path.basename(ft_path)} "
                                f"| Bölüm {i}/{len(parcalar)} | {durum_not}"),
                    "source_file": "literadent.app — Tedavi Yöntemleri modülü + açık erişim makale içeriği (kamu API)",
                    "source_section": f"Kaynak makale tam metni > {modul} > {rid} ({durum})",
                    "source_page": i,
                })
            sayilar["tam_metin_birimi"] += len(parcalar)
            sayilar["tam_metinli_atif"] += 1
        envanter.append(rec_env)

    # yazım
    toplam = 0
    for spec, units in sorted(units_by_spec.items()):
        yol = os.path.join(BASE, "specialties", spec, "units_tedavi_metin.jsonl")
        with open(yol, "w", encoding="utf-8") as f:
            for u in units:
                f.write(json.dumps(u, ensure_ascii=False) + "\n")
        toplam += len(units)
        print(f"{spec}: {len(units)} birim")

    env_dokuman = {
        "kaynak": ("LiteraDent Tedavi Yöntemleri 109 atıflık denetim envanterinin açık erişim "
                   "içerik katmanı; OpenAlex/PubMed/Europe PMC/PMC/Semantic Scholar kamu API'leri; "
                   "ödeme duvarı aşılmadı"),
        "olusturma": "2026-12-29",
        "script": "scripts/literadent/ingest_tedavi_metin.py",
        "sayilar": dict(sayilar),
        "toplam_birim": toplam,
        "atflar": envanter,
    }
    json.dump(env_dokuman, open(ENV_PATH, "w", encoding="utf-8"), ensure_ascii=False, indent=1)

    # meta.json güncelle (additive)
    meta = json.load(open(META_PATH, encoding="utf-8"))
    meta.setdefault("sayilar", {})["tedavi_metin_birimleri"] = toplam
    meta["sayilar"]["tedavi_metin_ozet_birimi"] = sayilar["ozet_birimi"]
    meta["sayilar"]["tedavi_metin_tammetin_birimi"] = sayilar["tam_metin_birimi"]
    meta["sayilar"]["tedavi_metin_tammetinli_atif"] = sayilar["tam_metinli_atif"]
    json.dump(meta, open(META_PATH, "w", encoding="utf-8"), ensure_ascii=False, indent=1)

    print(f"\nTOPLAM: {toplam} birim | özet atfı: {sayilar['ozet_birimi']} | tam metinli atıf: {sayilar['tam_metinli_atif']} "
          f"({sayilar['tam_metin_birimi']} parça)")


if __name__ == "__main__":
    main()
