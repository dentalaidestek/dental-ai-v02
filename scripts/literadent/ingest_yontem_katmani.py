#!/usr/bin/env python3
"""LiteraDent YÖNTEM (kaynakça metodolojisi) katmanını erişim katmanına işler.

Kapsam — kullanıcının "onu unutmuşsun" dediği eksik başlık:
- hastalik_yontem.json (15 kayıt): BÖLÜM A hastalık modülü kaynakçasının
  yöntem metinleri (bilgi nereden geliyor, kaynak nasıl seçildi, doğrulama
  derinliği, künye/madde/sayı katmanları, denetimler, yasal uyarılar)
- ilac_yontem.json (1 kayıt): resmî veri tabanları ve kurumsal kaynaklar
  (TİTCK, KÜB, openFDA, EMA, Health Canada, ADA)

İlke: MEVCUT BİRİMLERE DOKUNULMAZ; yalnızca EKLER (additive ingestion).
Çıktı: specialties/<spec>/units_yontem.jsonl — knowledge_pack units*.jsonl
glob'u otomatik yükler.
"""
from __future__ import annotations

import json
import os

PACK = os.environ.get("LITERADENT_PACK", "specialists_knowledge")
REFDIR = "literadent_references"
SRC_HAS = "literadent.com/hastalik-kaynaklar"
SRC_ILAC = "literadent.com/ilac-kaynaklar"


def unit(spec: str, topic: str, subtopic: str, statement: str, details: str,
         source_file: str, source_section: str) -> dict:
    return {"specialty": spec, "topic": topic, "subtopic": (subtopic or "")[:180],
            "unit_kind": "reference", "statement": (statement or "").strip()[:500],
            "details": (details or "").strip()[:1600],
            "source_file": source_file, "source_section": (source_section or "")[:300],
            "source_page": None}


def main() -> None:
    targets: list[tuple[str, str, list[dict], str]] = []

    # 1) HASTALIK YÖNTEMİ (BÖLÜM A metodolojisi) → surgical_disease
    with open(os.path.join(PACK, REFDIR, "hastalik_yontem.json"), encoding="utf-8") as fh:
        hy = json.load(fh)
    has_units = [
        unit("surgical_disease", "LiteraDent kaynakça yöntemi — hastalık modülü",
             r.get("baslik") or "", (r.get("baslik") or "") + ": " + (r.get("metin") or "")[:350],
             (r.get("metin") or "")[:1600], SRC_HAS, r.get("bolum") or "")
        for r in hy]
    targets.append(("surgical_disease", "hastalik_yontem", has_units, SRC_HAS))

    # 2) İLAÇ YÖNTEMİ (resmî veri tabanları) → pharmacology
    with open(os.path.join(PACK, REFDIR, "ilac_yontem.json"), encoding="utf-8") as fh:
        iy = json.load(fh)
    ilac_units = [
        unit("pharmacology", "LiteraDent kaynakça yöntemi — ilaç modülü",
             r.get("baslik") or "", (r.get("baslik") or "") + ": " + (r.get("aciklama") or "")[:350],
             (r.get("aciklama") or "")[:1600], SRC_ILAC, r.get("bolum") or "")
        for r in iy]
    targets.append(("pharmacology", "ilac_yontem", ilac_units, SRC_ILAC))

    # --- yaz (idempotent: aynı statement varsa atla) ---
    total = 0
    for spec, label, items, _src in targets:
        path = os.path.join(PACK, "specialties", spec, "units_yontem.jsonl")
        existing = []
        if os.path.exists(path):
            with open(path, encoding="utf-8") as fh:
                existing = [json.loads(x) for x in fh if x.strip()]
        seen = {(u.get("statement") or "")[:200] for u in existing}
        new_items = [u for u in items if (u["statement"] or "")[:200] not in seen]
        if not new_items:
            print(f"{spec}: yeni birim yok (idempotent)")
            continue
        merged = existing + new_items
        with open(path, "w", encoding="utf-8") as fh:
            for u in merged:
                fh.write(json.dumps(u, ensure_ascii=False) + "\n")
        print(f"{spec}/units_yontem.jsonl: +{len(new_items)} yöntem birimi ({label}, toplam {len(merged)})")
        total += len(new_items)
    print(f"TOPLAM YENİ YÖNTEM BİRİMİ: {total}")


if __name__ == "__main__":
    main()
