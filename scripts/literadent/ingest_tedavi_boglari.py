#!/usr/bin/env python3
"""LiteraDent BÖLÜM B — hastalık↔ilaç TEDAVİ BAĞLARI katmanını erişim katmanına işler.

Kapsam (tedavi başlığı — önceki dağıtımda yalnızca makine katmanına yazılmıştı):
- K1/K2/K3 kanıt katmanları: hangi hastalıkta hangi ilacın yazılması neye dayanıyor
- Eleme kapıları: hekimin profilaksisi ≠ hastanın ilacı, ilacın neden olduğu
  hastalık kalıpları, organ karışması gibi tedavi-bağı güvenlik kuralları
- Dış otoriteler: MeSH, MED-RT (may_treat), RxCUI, openFDA endikasyon denetimi
- Tedavi bağı sayıları ve yöntemi (507 sistemik hastalık / 1.740 bağ)

İlke: MEVCUT BİRİMLERE DOKUNULMAZ; yalnızca EKLER (additive ingestion).
Çıktı: specialties/<spec>/units_tedavi.jsonl — knowledge_pack units*.jsonl
glob'u otomatik yükler.
"""
from __future__ import annotations

import json
import os
import re

PACK = os.environ.get("LITERADENT_PACK", "specialists_knowledge")
REFDIR = "literadent_references"
SRC = "literadent.com/hastalik-kaynaklar"


def unit(spec: str, topic: str, subtopic: str, statement: str, details: str,
         source_section: str) -> dict:
    return {"specialty": spec, "topic": topic, "subtopic": (subtopic or "")[:180],
            "unit_kind": "reference", "statement": (statement or "").strip()[:500],
            "details": (details or "").strip()[:1600],
            "source_file": SRC, "source_section": (source_section or "")[:300],
            "source_page": None}


def main() -> None:
    src_path = os.path.join(PACK, REFDIR, "hastalik_ilac_baglari.json")
    with open(src_path, encoding="utf-8") as fh:
        bb = json.load(fh)

    units: list[dict] = []
    topic = "LiteraDent tedavi bağları — hastalık↔ilaç"

    # 1) K1/K2/K3 katman tablosu → tek birim (farmakoloji; tedavi yazma dayanağı)
    for t in bb.get("tablololar", []):
        bolum = t.get("bolum", "")
        rows = t.get("satirlar", [])
        if "Üç katman" in bolum:
            layers = " | ".join(f"{r[0]}: {r[1]} ({r[2]} bağ)" for r in rows[1:] if len(r) >= 3)
            units.append(unit(
                "pharmacology", topic, "K1-K2-K3 kanıt katmanları",
                f"Hastalık↔ilaç tedavi bağlarının kanıt katmanları — {layers}",
                "Bir hastalıkta ilaç yazmanın dayanağı üç katmandır: K1 = ilaç kaydının kendi "
                "endikasyon cümlesi (644 bağ); K2 = hastalık kaydının metninin ilacı 'hastanın "
                "kullandığı ilaç' olarak anması (52 bağ); K3 = dış otorite doğrulaması "
                "MeSH → MED-RT (may_treat) → RxCUI → openFDA endikasyon metni (732 bağ).",
                "📘 BÖLÜM B — Hastalık ↔ İlaç Bağları Kaynakçası > 🧭 Üç katman, üç ayrı dayanak"))
            break

    # 2) K1/K2 dayanak düzeyi tablosu → farmakoloji
    for t in bb.get("tablololar", []):
        bolum = t.get("bolum", "")
        rows = t.get("satirlar", [])
        if "K1 ve K2" in bolum and rows and rows[0] and "Dayanak düzeyi" in str(rows[0]):
            det = " | ".join(f"{r[0]}: {r[1]} bağ" for r in rows[1:] if len(r) >= 2)
            units.append(unit(
                "pharmacology", topic, "K1/K2 dayanak derinliği",
                "Hastalık↔ilaç bağlarında dayanak derinliği seviyeleri ve bağ sayıları",
                det + ". K1/K2 bağlarında dayanak konu düzeyi, cümle düzeyi (özet/MeSH başlığı), "
                "cümle düzeyi (tam metin), kanonik iddia kütüphanesi veya tek tek okuma "
                "denetiminde doğrulanmış yayın olabilir.",
                "📘 BÖLÜM B > 1️⃣ K1 ve K2 — uygulamanın kendi metinleri"))
            break

    # 3) Eleme kapıları → farmakoloji (tedavi-bağı güvenlik kuralları)
    kapilar = []
    for t in bb.get("tablololar", []):
        if "Eleme kapıları" in t.get("bolum", ""):
            kapilar = t.get("satirlar", [])
            break
    if kapilar:
        kap_metin = " | ".join(f"{r[0]} → {r[1]}" for r in kapilar[1:] if len(r) >= 2)
        units.append(unit(
            "pharmacology", topic, "Tedavi bağı eleme kapıları",
            "Hastalık↔ilaç tedavi bağlarında yanlış bağ kurmayı engelleyen eleme kapıları",
            kap_metin + ". Bu kapılar: hekimin profilaksis yazması ile hastanın kendi "
            "ilaçlarının ayrımı; ilacın hastalığa NEDEN olduğu kalıpların elenmesi "
            "(ör. kloramfenikol → aplastik anemi bağ değil); tip 1/tip 2 karışması önleme; "
            "yanlış organ eşleşmesi (oküler hipertansiyon göz damlası ≠ sistemik "
            "hipertansiyon); gen semgesi eşleşmelerinin elenmesi.",
            "📘 BÖLÜM B > 🚧 Eleme kapıları"))

    # 4) Dış otorite tabloları (MeSH, MED-RT, RxCUI, openFDA) → farmakoloji
    otorite_baslik = {"MeSH": "MeSH denetimli tanımlayıcı", "MED-RT": "MED-RT may_treat",
                      "RxNav": "RxNorm/RxCUI etkin madde kimliği", "openFDA": "openFDA endikasyon denetimi"}
    for t in bb.get("tablololar", []):
        bolum = t.get("bolum", "")
        if "K3" not in bolum or "Eleme" in bolum:
            continue
        rows = t.get("satirlar", [])
        det_parts = []
        for r in rows:
            if len(r) >= 2 and r[0] and r[1]:
                det_parts.append(f"{r[0]}: {r[1]}")
        if not det_parts:
            continue
        metin = " ".join(det_parts)
        sub = next((v for k, v in otorite_baslik.items() if k.lower() in bolum.lower()), "Dış otorite")
        units.append(unit(
            "pharmacology", topic, f"K3 dış otorite — {sub}",
            f"Tedavi bağı dış otoritesi: {sub} — {det_parts[0] if det_parts else ''}",
            " · ".join(det_parts)[:1600],
            bolum))

    # 5) Durum tablosu → farmakoloji
    for t in bb.get("tablololar", []):
        if "Durum" in t.get("bolum", ""):
            rows = t.get("satirlar", [])
            det = " | ".join(f"{r[0]}: {r[1]} → {r[2]}" for r in rows[1:] if len(r) >= 3)
            units.append(unit(
                "pharmacology", topic, "Tedavi bağı durum ölçüleri",
                "İlaç bağı olan sistemik hastalık sayısı ve toplam tedavi bağı sayısı",
                det + ". LiteraDent uygulamasında ilaç bağı olan sistemik hastalık kaydı 507, "
                "toplam hastalık↔ilaç tedavi bağı 1.740'tır (bağ başına kanıt katmanı K1/K2/K3).",
                "📘 BÖLÜM B > 📊 Durum"))
            break

    # 6) Açıklama paragrafları → içerik anahtarına göre uzmanlık
    for a in bb.get("aciklamalar", []):
        metin = (a.get("metin") or "").strip()
        if len(metin) < 80:
            continue
        baslik = a.get("baslik") or ""
        units.append(unit(
            "pharmacology", topic, (baslik or "Tedavi bağları açıklaması")[:150],
            (baslik or "Tedavi bağları") + ": " + metin[:300].rstrip(),
            metin[:1600], a.get("bolum", "")))

    # --- yaz (pharmacology/units_tedavi.jsonl; idempotent) ---
    path = os.path.join(PACK, "specialties", "pharmacology", "units_tedavi.jsonl")
    existing = []
    if os.path.exists(path):
        with open(path, encoding="utf-8") as fh:
            existing = [json.loads(x) for x in fh if x.strip()]
    seen = {(u.get("statement") or "")[:200] for u in existing}
    new_items = [u for u in units if (u["statement"] or "")[:200] not in seen]
    if not new_items:
        print("pharmacology/units_tedavi.jsonl: yeni birim yok (idempotent)")
        return
    merged = existing + new_items
    with open(path, "w", encoding="utf-8") as fh:
        for u in merged:
            fh.write(json.dumps(u, ensure_ascii=False) + "\n")
    print(f"pharmacology/units_tedavi.jsonl: +{len(new_items)} birim (toplam {len(merged)})")


if __name__ == "__main__":
    main()
