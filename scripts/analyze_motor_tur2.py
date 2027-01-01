#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""analyze_motor_tur2.py — tur 2 koşusu + değerlendirici hükümlerini birleştirir.

Hükümler (verdicts) GLM'in saha bilgisiyle verdiği dürüst değerlendirmedir;
DUS/TYT anahtarları repoda held-out olduğu için sınav doğruluğu anahtarsız
değerlendirmedir. Kök-neden etiketleri sondalarla kanıtlanmıştır
(lidokain: bilgi VAR, dental_anesthesiology'de; fenitoin: bilgi VAR,
oral_diag_rad'da; trigeminal: bilgi VAR, hasta dili eşleşmiyor; kuru soket /
imipenem Türkçe birimi / implant kontrendikasyon listesi: içerik eksiği).
"""
from __future__ import annotations

import json
from pathlib import Path

BASE = Path(__file__).resolve().parents[1]
RUN = BASE / "evaluation/motor_qa/runs/tur2-sesli-bilgi-vaka-20270101.json"
OUT = BASE / "evaluation/motor_qa/verdicts_tur2.json"

# qid -> (iliski 0/1/2, yonlendirme_ok, kok_neden, not)
V = {
    "T2-S01": (0, False, "yonlendirme+dil", "Pulpit sorusu periodontolojiye gitti; endodontics hedeflerde bile yok. Endo notlarında biyofilm içeriği var ama semptom diliyle eşleşmiyor."),
    "T2-S02": (2, True, "-", "Bisfosfonat->kemik nekrozu birimi doğrudan soruyu kapsıyor (MRONJ riski); alendronat özgülü/yok-gün-aralığı detayı yok."),
    "T2-S03": (0, True, "yonlendirme(bilgi baska alanda)", "Oral cerrahide antikoagülan/INR birimi yok; farmakolojide varfarin senaryo ve 'Diş Hekimi Uyarısı' birimleri mevcut."),
    "T2-S04": (1, True, "icerik", "Penisilin alerjisi örnek reçete/senaryo birimleri geldi; hangi antibiyotikten kaçınılacağı net değil."),
    "T2-S05": (2, True, "-", "ACOG gebelik-dental birimi + radyasyon güvenliği PMID 38500900 referansı doğrudan cevap."),
    "T2-S06": (0, False, "icerik", "Diyabet-implant içeriği primary (oral_surgery) içinde yok; 'diyabet implant için mutlak kontrendikasyon değildir' birimi İç hastalıkları notlarında (surgical_disease'ta değil)."),
    "T2-S07": (0, False, "yonlendirme", "Kırık dolgu -> restorative olmalıydı; restorative hedeflerde bile yok, periodontoloji notları döndü."),
    "T2-S13": (1, False, "dil-esleme", "Gıda sıkışması birimi kısmen ilgili; çatlak diş/pulpit ayrımı yok."),
    "T2-S14": (2, False, "yonlendirme(icerik isabet)", "Yönlendirme oral_diag_rad'ı seçti (perio olmalıydı) ama 'Fenitoin, KKB, siklosporin' + 'Dişeti büyümesi (KKB)' birimleri isabetli."),
    "T2-S18": (2, True, "-", "Koronal sızıntı->yeniden enfeksiyon birimi doğrudan ilgili; diğer retreatment nedenleri eksik."),
    "T2-S19": (0, True, "icerik-eksigi", "Kuru soket/alveolar osteit mekanizma ve tedavisi depoda bulunamadı (sonda ile doğrulandı)."),
    "T2-S20": (2, True, "-", "Hatalı protez->konuşma bozukluğu + plak/gingivitis artışı birimleri isabetli."),
    "T2-B01": (1, True, "kismi", "Biofilm/koronal sızıntı birimleri ilgili ama 'nedir/tedavi' bütünlüğü yok."),
    "T2-B02": (0, False, "yonlendirme(bilgi VAR)", "Cevap depoda VAR (AAPD: lidokain pediatrik 4,4 mg/kg, MRD 7 mg/kg) ama primary oral_surgery(7.0) oldu; anestezi(4.0) hedefte 2. sıradaydı."),
    "T2-B03": (0, False, "icerik-eksigi", "İmplantoloji yalnız İngilizce bibliyografik başlıklar döndürdü; Türkçe kontrendikasyon bilgisi yok."),
    "T2-B16": (0, True, "kb-kalitesi(soru bankasi)", "Doğru alan ama retrieval soru bankası birimleri döndürdü (DOC-...WA000.pdf: 'aşağıdakilerden hangisi ... değildir?' satırları)."),
    "T2-B17": (1, True, "kismi", "'Periodontal ligamentin taslağıdır' (diş folikülü) birimi cevabın parçası ama öznesi kopuk."),
    "T2-B18": (1, True, "kb-kalitesi(soru bankasi)", "'Çevresel kroşelerin çeşitleri:' başlık birimi geldi; içerik soru bankası satırları."),
    "T2-B19": (0, True, "kb-kalitesi", "İlgisiz birimler + kaynaksız, OCR bozuk birim (source_file boş)."),
    "T2-B20": (0, False, "yonlendirme", "Oklüzal travma anesteziyolojiye gitti (soru kalıbı çakışması); anestezi notları döndü."),
    "T2-B21": (0, False, "kb-dolgu", "Notlarda eşik geçen birim yok; İngilizce literadent referansları slotları doldurdu."),
    "T2-B22": (0, False, "icerik-eksigi", "İmipenem birimi Türkçe notlarda bulunamadı (farmakoloji sondasında CNS ilaç mekanizmaları geldi)."),
    "T2-B23": (1, True, "kismi", "Duktile/brittle tanımları yakın; 'creep/sürünme' terimi birimlerde yok."),
    "T2-B24": (0, False, "kapsam(duru-bosluk-yok)", "DİŞ DIŞI TYT sorusuna periodontoloji içeriği döndü (5,4 puanla); app katmanı dürüst boşluğu hiç tetiklemedi."),
    "T2-V25": (1, False, "kismi", "Radyolojik DDx birimleri uzaktan ilgili; 22 diş tekrarlayan şişlik yanıtlanmadı."),
    "T2-V26": (0, False, "yonlendirme(bilgi VAR)", "Fenitoin diş eti büyümesi bilgisi oral_diag_rad notlarında VAR ('Fenitoin, KKB, siklosporin'); yönlendirme ortodontiye gitti."),
    "T2-V27": (1, True, "kismi", "Kemik kaybı/implant hastası birimleri kısmen; peri-implantitis yönetimi eksik."),
    "T2-V28": (0, False, "yonlendirme+icerik", "Baş+çene ağrısı/ göz sulanması oklüzyon mekaniğine gitti; ağrı ayrımı içeriği yok."),
    "T2-V29": (2, True, "-", "'İşlem invaziv mi' risk çerçevesi + 'Diyabet implant için mutlak kontrendikasyon değildir' birimi doğrudan ilgili."),
    "T2-V30": (0, False, "yonlendirme(esitlik)", "Orthodontics 5,8 = oral_surgery 5,8 beraberliğinde sıralama kuralı ortho'yu öne geçirdi; çene tümörü vakası orto notlarıyla yanıtlandı."),
    "T2-V31": (1, False, "kismi", "Özel gereksinimli hasta radyografi kaygısı + profilaktik antibiyotik birimleri kısmen ilgili."),
    "T2-V32": (2, True, "-", "Kök rezorpsiyonu tedavisi birimi doğrudan vaka ile ilgili (kanal tedavisi rezorpsiyonu durdurabilir)."),
    "T2-V33": (0, False, "yonlendirme+icerik", "Sürme geriliği/vakaya ortodontik kapanış birimleri döndü; patoloji yok."),
    "T2-V34": (0, False, "yonlendirme", "Diş eti şişliği + ters kapanış oklüzyona gitti; perio/pedo içeriği alınmadı."),
    "T2-V35": (0, True, "dil-esleme", "Bilgi depoda VAR ('tetik noktası trigeminal nevralji ataklarına neden olabilir', oral_diag) ama hasta anlatımı ('elektrik çarpması gibi') sözcüksel eşleşmedi."),
    "T2-V36": (1, False, "kismi", "Aşırı kuvvet/tek diş teması birimleri uzaktan ilgili; süper-erüpsiyon (karşı dişin uzaması) bilgisi yok."),
}

LABELS = {2: "isabet", 1: "kismi", 0: "yoksun"}


def main() -> None:
    run = json.loads(RUN.read_text(encoding="utf-8"))
    by = {q["qid"]: q for q in run["results"]}
    rows = []
    for qid, (rel, rok, cause, note) in V.items():
        q = by[qid]
        units = q["retrieval"]["units"]
        rows.append({
            "qid": qid, "kategori": q["kategori"],
            "iliski": rel, "iliski_etiket": LABELS[rel],
            "yonlendirme_ok": rok,
            "yonlendirme_primary": q["route"]["primary"],
            "hedefler": [t["specialty"] for t in q["route"]["targets"]],
            "birim_sayisi": q["retrieval"]["n_units"],
            "kaynakli_birim": sum(1 for u in units if u["source_file"]),
            "literature_dolgu": sum(1 for u in units if u["origin"] != "notes" or u["unit_kind"] == "reference"),
            "celiski_aday": len(q["retrieval"]["contradictions"]),
            "kok_neden": cause, "not": note,
        })

    n = len(rows)
    agg = {
        "soru": n,
        "isaret_orani": sum(1 for r in rows if r["iliski"] == 2),
        "kismi_orani": sum(1 for r in rows if r["iliski"] == 1),
        "yoksun_orani": sum(1 for r in rows if r["iliski"] == 0),
        "yonlendirme_dogru": sum(1 for r in rows if r["yonlendirme_ok"]),
        "duru_bosluk": sum(1 for q in run["results"] if q["honest_gap"]),
        "celiski_aday_toplam": sum(r["celiski_aday"] for r in rows),
        "ortalama_ms": round(sum(q["total_ms"] for q in run["results"]) / n, 1),
        "saglayici_cagrisi": run["motor"]["saglayici_cagrisi"],
    }
    per_cat = {}
    for cat in ("sesli_dialog", "bilgi", "vaka"):
        rs = [r for r in rows if r["kategori"] == cat]
        per_cat[cat] = {
            "soru": len(rs),
            "isabet": sum(1 for r in rs if r["iliski"] == 2),
            "kismi": sum(1 for r in rs if r["iliski"] == 1),
            "yoksun": sum(1 for r in rs if r["iliski"] == 0),
            "yonlendirme_dogru": sum(1 for r in rs if r["yonlendirme_ok"]),
        }
    causes = {}
    for r in rows:
        if r["kok_neden"] != "-":
            causes[r["kok_neden"]] = causes.get(r["kok_neden"], 0) + 1

    out = {
        "degerlendiren": "GLM (saha bilgisi; DUS/TYT anahtarları repoda held-out)",
        "kanit": "evaluation/motor_qa/runs/tur2-sesli-bilgi-vaka-20270101.json",
        "sondalar": {
            "B02-lidokain": "Bilgi VAR: AAPD 2025 (dental_anesthesiology) 'lidokain pediatrik maksimum 4,4 mg/kg, MRD 7 mg/kg' — yönlendirme oral_surgery seçti.",
            "V26-fenitoin": "Bilgi VAR: 'Fenitoin, kalsiyum kanal blokerleri ve siklosporin' (oral_diagnosis_radiology) — yönlendirme orthodontics seçti.",
            "V35-trigeminal": "Bilgi VAR: 'Bir tetik noktası, trigeminal nevralji ataklarına neden olabilir' (oral_diag) — hasta dili ('elektrik çarpması gibi') eşleşmedi.",
            "S03-warfarin": "Bilgi KISMEN VAR: farmakolojide varfarin senaryosu + 'Diş Hekimi Uyarısı' birimleri; oral cerrahide yok.",
            "S19-kuru-soket": "Bilgi YOK: alveolar osteit mekanizma/tedavi birimi bulunamadı.",
            "B22-imipenem": "Bilgi YOK: Türkçe imipenem birimi bulunamadı.",
            "B03-implant": "Bilgi YOK: yalnız İngilizce bibliyografik başlıklar.",
        },
        "hukumler": rows,
        "ozet": {"genel": agg, "kategoriler": per_cat, "kok_nedenler": causes},
    }
    OUT.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(out["ozet"], ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
