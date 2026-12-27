#!/usr/bin/env python3
"""LiteraDent Tedavi Yöntemleri modülü referanslarını bilgi paketine işle.

Kaynak: specialists_knowledge/literadent_references/tedavi_referans_dogrulama.json
(109 atıf; yalnız DOGRULANDI durumundaki 72 kayıt aktif units*.jsonl dosyalarına alınır; kısmi/doğrulanamayan 37 kayıt audit-only)

Çıktılar (idempotent, additive):
1) specialists_knowledge/specialties/<spec>/units_tedavi_referansi.jsonl  (uzmanlık başına)
2) literadent_references/modul_referanslari.json  (link zenginleştirmesi + yeni modüller)
3) literadent_references/meta.json  (yeni katman sayıları)
"""
from __future__ import annotations

import json
import os
from collections import defaultdict

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
BASE = os.path.join(REPO, "specialists_knowledge")
REF_PATH = os.path.join(BASE, "literadent_references", "tedavi_referans_dogrulama.json")
MODUL_PATH = os.path.join(BASE, "literadent_references", "modul_referanslari.json")
META_PATH = os.path.join(BASE, "literadent_references", "meta.json")

SCREENSHOTS = {
    "Biyomalzeyeler": [
        "Screenshot_2026-12-27-01-11-12-731_com.literadent.app.jpg",
        "Screenshot_2026-12-27-01-11-16-126_com.literadent.app.jpg",
        "Screenshot_2026-12-27-01-11-20-303_com.literadent.app.jpg",
    ],
    "Ortodonti ve Çene Ortopedisi": [
        "Screenshot_2026-12-27-01-12-11-635_com.literadent.app.jpg",
        "Screenshot_2026-12-27-01-12-15-316_com.literadent.app.jpg",
        "Screenshot_2026-12-27-01-12-19-204_com.literadent.app.jpg",
    ],
    "Pedodonti": [
        "Screenshot_2026-12-27-01-12-19-204_com.literadent.app.jpg",
        "Screenshot_2026-12-27-01-12-23-145_com.literadent.app.jpg",
        "Screenshot_2026-12-27-01-12-26-251_com.literadent.app.jpg",
        "Screenshot_2026-12-27-01-12-30-350_com.literadent.app.jpg",
    ],
    "Teşhis, Radyoloji, CBCT ve Yapay Zekâ Uygulamaları": [
        "Screenshot_2026-12-27-01-12-30-350_com.literadent.app.jpg",
        "Screenshot_2026-12-27-01-12-33-247_com.literadent.app.jpg",
        "Screenshot_2026-12-27-01-12-36-322_com.literadent.app.jpg",
        "Screenshot_2026-12-27-01-12-39-672_com.literadent.app.jpg",
    ],
    "Özel Hasta Grubu, Gerodonti ve Çene-Yüz Protezleri": [
        "Screenshot_2026-12-27-01-12-39-672_com.literadent.app.jpg",
        "Screenshot_2026-12-27-01-12-43-046_com.literadent.app.jpg",
    ],
    "Periodontoloji ve Ağız Hastalıkları": [
        "Screenshot_2026-12-27-01-11-55-753_com.literadent.app.jpg",
        "Screenshot_2026-12-27-01-11-59-232_com.literadent.app.jpg",
        "Screenshot_2026-12-27-01-12-04-511_com.literadent.app.jpg",
        "Screenshot_2026-12-27-01-12-08-181_com.literadent.app.jpg",
    ],
    "Endodonti, Rejenerasyon ve Mikro-cerrahi": [
        "Screenshot_2026-12-27-01-11-32-913_com.literadent.app.jpg",
        "Screenshot_2026-12-27-01-11-36-688_com.literadent.app.jpg",
        "Screenshot_2026-12-27-01-11-40-706_com.literadent.app.jpg",
        "Screenshot_2026-12-27-01-11-44-331_com.literadent.app.jpg",
    ],
    "Ağız, Diş ve Çene Cerrahisi & İmplantoloji": [
        "Screenshot_2026-12-27-01-11-44-331_com.literadent.app.jpg",
        "Screenshot_2026-12-27-01-11-48-044_com.literadent.app.jpg",
        "Screenshot_2026-12-27-01-11-52-029_com.literadent.app.jpg",
        "Screenshot_2026-12-27-01-11-55-753_com.literadent.app.jpg",
    ],
    "Restoratif Diş Tedavisi": [
        "Screenshot_2026-12-27-01-11-32-913_com.literadent.app.jpg",
    ],
}


def links_of(ref: dict) -> list[str]:
    links = []
    if ref.get("doi"):
        links.append(f"https://doi.org/{ref['doi']}")
    if ref.get("pmid"):
        links.append(f"https://pubmed.ncbi.nlm.nih.gov/{ref['pmid']}/")
    if ref.get("link"):
        links.append(ref["link"])
    if ref.get("yakin_kaynak") and "DOI " in ref["yakin_kaynak"]:
        pass  # yakın kaynak bağı details alanında metinle yer alır
    return links


def build_unit(ref: dict) -> dict:
    durum_metin = {
        "DOGRULANDI": "kanonik künye PubMed/Crossref ile doğrulandı",
        "KISMEN_DOGRULANDI": "kısmen doğrulandı (bkz. uyumsuzluk notu)",
        "DOGRULANAMADI": "künye olduğu gibi doğrulanamadı (bkz. uyumsuzluk + yakın kaynak)",
    }[ref["durum"]]
    citation = (
        f'{ref["yazarlar"]} ({ref["yil"]}). {ref["baslik"]}. '
        f'{ref["yayin"]}' + (f' {ref["cilt_sayfa"]}' if ref.get("cilt_sayfa") else '') + "."
    )
    statement = (
        f'LiteraDent Tedavi Yöntemleri modülü — {ref["modul"]} kaynak {ref.get("sira")}. '
        f'Konu: {ref["konu"]}. Kaynak künyesi: {citation} '
    )
    if ref.get("doi"):
        statement += f'DOI: {ref["doi"]}. '
    if ref.get("pmid"):
        statement += f'PMID: {ref["pmid"]}. '
    statement += f'Dogrulama durumu: {durum_metin}.'
    details_parts = [f'LiteraDent alıntısı: {ref["literadent_alintisi"]}']
    if ref.get("uyusmazlik"):
        details_parts.append(f'Uyumsuzluk notu: {ref["uyusmazlik"]}')
    if ref.get("yakin_kaynak"):
        details_parts.append(f'Doğrulanmış yakın kaynak: {ref["yakin_kaynak"]}')
    baglantilar = links_of(ref)
    if baglantilar:
        details_parts.append("Bağlantılar: " + " | ".join(baglantilar))
    return {
        "specialty": ref["specialty"],
        "topic": f"LiteraDent Tedavi Yöntemleri modülü kaynakçası — {ref['modul']}",
        "subtopic": f'{ref["id"]} · {ref["yazarlar"].split(",")[0]} {ref["yil"]} · {ref["konu"]}',
        "unit_kind": "reference",
        "statement": statement,
        "details": " | ".join(details_parts),
        "source_file": "literadent.app — Tedavi Yöntemleri modülü referans listesi (kullanıcı ekran görüntüleri)",
        "source_section": f'Referanslar > {ref["modul"]} > kaynak {ref.get("sira")} ({ref["durum"]})',
        "source_page": None,
    }


def main() -> None:
    data = json.load(open(REF_PATH, encoding="utf-8"))
    refs = data["referanslar"]
    active_count = sum(1 for ref in refs if ref.get("durum") == "DOGRULANDI")
    print(f"Audit kaynak sayısı: {len(refs)} | Aktif, doğrulanmış referans: {active_count}")

    # 1) uzmanlık bazlı units_tedavi_referansi.jsonl
    by_spec = defaultdict(list)
    active_refs = [ref for ref in refs if ref.get("durum") == "DOGRULANDI"]
    for ref in active_refs:
        by_spec[ref["specialty"]].append(build_unit(ref))
    toplam = 0
    for spec, units in sorted(by_spec.items()):
        path = os.path.join(BASE, "specialties", spec, "units_tedavi_referansi.jsonl")
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as fh:
            for u in units:
                fh.write(json.dumps(u, ensure_ascii=False) + "\n")
        toplam += len(units)
        print(f"  {spec}: {len(units)} birim -> {os.path.relpath(path, REPO)}")
    print(f"TOPLAM birim: {toplam}")

    # 2) modul_referanslari.json — zenginleştirilmiş yeniden yazım (Lito/pointer kayıtları korunur)
    eski = json.load(open(MODUL_PATH, encoding="utf-8"))
    korunacak = [
        m for m in eski
        if m.get("modul") in ("Lito sohbet yanıtı (Behçet hastalığı)",
                              "İlaç modülü (kaynak sayfası işaretçisi)",
                              "Hastalık modülü (kaynak sayfası işaretçisi)")
    ]
    moduller = {}
    for ref in refs:
        moduller.setdefault(ref["modul"], []).append(ref)
    yeni = []
    for modul_adi, mod_refs in moduller.items():
        yeni.append({
            "modul": modul_adi,
            "ekran_goruntuleri": SCREENSHOTS.get(modul_adi, []),
            "referanslar": [
                {
                    "sira": r.get("sira"),
                    "id": r["id"],
                    "yazarlar": r["yazarlar"],
                    "yil": r["yil"],
                    "konu": r["konu"],
                    "baslik_kanonik": r["baslik"],
                    "dergi_yayinevi": r["yayin"],
                    "cilt_sayfa": r.get("cilt_sayfa") or "",
                    "doi": r.get("doi") or "",
                    "pmid": r.get("pmid") or "",
                    "baglanti": links_of(r)[0] if links_of(r) else "",
                    "durum": r["durum"],
                    "literadent_alintisi": r["literadent_alintisi"],
                    "uyusmazlik": r.get("uyusmazlik") or "",
                    "yakin_kaynak": r.get("yakin_kaynak") or "",
                }
                for r in sorted(mod_refs, key=lambda x: str(x.get("sira")))
            ],
        })
    yeni.extend(korunacak)
    with open(MODUL_PATH, "w", encoding="utf-8") as fh:
        json.dump(yeni, fh, ensure_ascii=False, indent=1)
    print(f"modul_referanslari.json: {len(yeni)} modül kaydı (korunan: {len(korunacak)})")

    # 3) meta.json — yeni katman sayıları (additive)
    meta = json.load(open(META_PATH, encoding="utf-8"))
    durum_sayim = defaultdict(int)
    for r in refs:
        durum_sayim[r["durum"]] += 1
    dagilim = {s: len(us) for s, us in sorted(by_spec.items())}
    meta["sayilar"]["tedavi_referans_birimleri"] = toplam
    # modul_referanslari.json'daki atif sayisi (eski 27 sayisi v2'de 59, v3'te 109 oldu)
    meta["sayilar"]["modul_referanslari"] = len(refs)
    meta["sayilar"]["tedavi_modulu_referanslari"] = len(refs)
    meta["tedavi_referans_katmani"] = {
        "tanim": "LiteraDent Tedavi Yöntemleri modülü — bölüm referanslarının dergi/kitap linki katmanı (units_tedavi_referansi.jsonl)",
        "arac": "scripts/literadent/ingest_tedavi_referanslari.py",
        "dogrulama": "PubMed E-utilities + Crossref API + hedefli web araması (scripts/literadent/verify_referans_*.py)",
        "tarih": "2026-12-28",
        "kaynak_sayisi": len(refs),
        "durum_dagilimi": dict(durum_sayim),
        "birim_dagilimi": dagilim,
        "not": ("Kullanıcının ekran görüntülerindeki tüm atıflar işlendi: 2026-12-27/28'de 13 ekran "
                "(Biyomalzeyeler/Ortodonti/Pedodonti/Radyoloji-AI/Gerodonti; 59 atıf), 2026-12-28'de 11 ekran daha "
                "(Periodontoloji 15 atıf, Endodonti-Rejenerasyon-Mikro-cerrahi 15 atıf, Ağız-Diş-Çene Cerrahisi & "
                "İmplantoloji 15 atıf, Restoratif 5 atıf + İlaç modülü web kaynak işaretçisi ekranı). Restoratif "
                "modülünün 1-10 numaralı kaynakları ekran görüntülerinde bulunmuyor; eşleşmeyen künyeler kanonik "
                "künye/uyumsuzluk/yakın kaynak alanlarıyla belgelendi."),
    }
    with open(META_PATH, "w", encoding="utf-8") as fh:
        json.dump(meta, fh, ensure_ascii=False, indent=1)
    print("meta.json güncellendi:", meta["tedavi_referans_katmani"]["durum_dagilimi"])

    # 4) özet denetim
    print("\nDurum dağılımı:")
    for d, n in sorted(durum_sayim.items()):
        print(f"  {d}: {n}")
    print("Uzmanlık dağılımı:")
    for s, n in dagilim.items():
        print(f"  {s}: {n}")


if __name__ == "__main__":
    main()
