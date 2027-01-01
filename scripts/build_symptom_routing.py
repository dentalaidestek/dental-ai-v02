#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""build_symptom_routing.py — SEMPTOM→UZMANLIK sinyal tablosunu ÜRETİR.

Kaynak: TEK BİLGİ DEPOSU (knowledge_unified, PR #306 dalı) — 114.563 birim.
Motora dışarıdan semptom bilgisi verilmez; hangi semptomun hangi uzmanlığa
ait olduğu BU DALDA TOPLANAN veriden ölçülür:

  her belirti için, metni belirti terimlerini içeren birimler sayılır ve
  uzmanlıklara normalize ağırlık (pay/tümü) yazılır.

Çıktı: dental_rag/data/symptom_specialty.json
  {"belirti": {"terimler": [...], "uzmanliklar": {"endodontics": 0.82, ...},
               "birim_sayisi": 123}, ...}

Deterministiktir; ağ çağrısı yoktur. Yeniden üretim:
  python3 scripts/build_symptom_routing.py
"""
from __future__ import annotations

import json
import sys
from collections import Counter
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]

# Belirti anahtarı → depoda TARANACAK klinik terimler (colloquial değil,
# ders notlarında geçen biçimler). Algılama (colloquial) tarafı
# dental_rag/understanding.py'dedir; iki taraf aynı anahtarları kullanır.
SYMPTOM_TERMS: dict[str, list[str]] = {
    "dis_agrisi": ["diş ağrısı", "dişte ağrı", "ağrı diş", "odontalji"],
    "sizi": ["sızı"],
    "sicak_hassasiyeti": [("sıcak", "ağrı"), ("sıcak", "hassas"), "sıcak uyaran",
                          "sıcakla artan ağrı", "sıcak hassasiyet"],
    "soguk_hassasiyeti": [("soğuk", "ağrı"), ("soğuk", "hassas"), "soğuk uyaran",
                          "soğukla artan ağrı", "soğuk hassasiyet"],
    "gece_agrisi": [("gece", "ağrı"), "gece ağrısı", "gece uykudan uyandır"],
    "isirma_agrisi": ["perküsyon", ("ısırdığında", "hassas"), "oklüzyonda ağrı",
                      ("oklüzyon", "ağrı")],
    "spontan_agri": ["kendiliğinden ağrı", "spontan ağrı", "sürekli ağrı",
                     "uyaran olmaksızın ağrı", "dinmeyen ağrı"],
    "mobilite": ["mobilite", "diş sallanır", "sallanan diş", "gevşemiş diş",
                 "diş gevşemesi"],
    "diseti_kanamasi": ["dişeti kanaması", "diş eti kanaması", "gingival kanama",
                        "fırçalamada kanama", "kanayan dişeti", "spontan gingival kanama"],
    "agiz_kokusu": ["ağız kokusu", "halitozis", "fetor ex ore", "nefes kokusu"],
    "curuk": ["çürük", "karies", "çürüğe", "çürük lezyonu"],
    "sislik": ["şişlik", "ödem", "şişme", "swelling"],
    "apse": ["apse", "cerahat", "püy"],
    "dis_tasi": ["diş taşı", "taş birikimi", "kalculus", "tartar"],
    "cekim_sonrasi_kanama": [("çekim sonrası", "kanama"), ("ekstraksiyon", "kanama"),
                             "soket kanaması", ("ameliyat sonrası", "kanama")],
    "kuru_soket": ["kuru soket", "alveolit", "alveol ostit"],
    "dis_kirilmasi": ["diş kırığı", "kırılmış diş", "fraktüre diş", "kırık diş"],
    "yara": ["ağız yarası", "ülser", "aft", "lezyon ağız"],
    "tirmalama": ["parafonksiyon", "bruksizm", "diş gıcırdatma", "tırmalama"],
    "implant_cevresi": [("implant çevresi", "iltihap"), ("implant", "mukozit"),
                         ("implant", "perimplant"), ("implant", "peri-implant")],
    "kanser_yarasi": ["malignite şüphesi", "iyileşmeyen yara", "malign ülser"],
    "sut_disi_agrisi": [("süt dişi", "ağrı"), ("süt dişi", "çürük"),
                         "süt dişi ağrısı", "çocuk diş ağrısı"],
    "estetik_sikayet": ["renk değişimi", "estetik şikayet", "diş rengi bozuk"],
    "disini_surtme": ["aşınma", "atrition", "abrazyon", "erozyon diş"],
}

MIN_UNITS_FOR_SIGNAL = 5


def main() -> None:
    data_dir = REPO / 'knowledge_unified'
    if not data_dir.is_dir():
        print('knowledge_unified yok', file=sys.stderr)
        sys.exit(1)

    # 1) belirti → {uzmanlık: birim sayısı}
    counts: dict[str, Counter] = {k: Counter() for k in SYMPTOM_TERMS}
    total_lines = 0
    import glob
    for shard in sorted(glob.glob(str(data_dir / 'units-shard-*.jsonl'))):
        with open(shard, encoding='utf-8') as handle:
            for line in handle:
                line = line.strip()
                if not line:
                    continue
                try:
                    row = json.loads(line)
                except ValueError:
                    continue
                if row.get('candidate_only') is True or row.get('clinical_use') is False:
                    continue
                text = ' '.join([str(row.get(k) or '') for k in
                                ('topic', 'subtopic', 'statement', 'details')]).casefold()
                if not text.strip():
                    continue
                total_lines += 1
                spec = row.get('specialty') or 'literature'
                for key, terms in SYMPTOM_TERMS.items():
                    for term in terms:
                        hit = (all(part.casefold() in text for part in term)
                               if isinstance(term, (tuple, list))
                               else term.casefold() in text)
                        if hit:
                            counts[key][spec] += 1
                            break   # bir birim, bir belirti için bir kez sayılır

    # 2) normalize ağırlıklar → JSON
    out: dict[str, dict] = {}
    for key, per_spec in counts.items():
        total = sum(per_spec.values())
        entry = {"terimler": SYMPTOM_TERMS[key], "birim_sayisi": total,
                 "uzmanliklar": {}}
        if total >= MIN_UNITS_FOR_SIGNAL:
            top = per_spec.most_common(4)
            for spec, cnt in top:
                entry["uzmanliklar"][spec] = round(cnt / total, 3)
        out[key] = entry

    dest = REPO / 'dental_rag' / 'data' / 'symptom_specialty.json'
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(json.dumps({
        "kaynak": "knowledge_unified (Tek Bilgi Deposu, PR #306 dalı)",
        "taranan_birim": total_lines,
        "belirtiler": out,
    }, ensure_ascii=False, indent=1), encoding='utf-8')
    print('yazıldı:', dest)
    for key, entry in out.items():
        if entry['uzmanliklar']:
            print('%-22s %5d birim → %s' % (
                key, entry['birim_sayisi'],
                ', '.join('%s:%.2f' % (s, w) for s, w in
                          list(entry['uzmanliklar'].items())[:3])))


if __name__ == '__main__':
    main()
