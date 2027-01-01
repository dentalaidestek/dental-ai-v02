#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""analyze_motor_tur4.py — TUR 4 (2027-01-02): sıralama kalitesi + dil-ek dersleri SONRASI koşu + hükümler.

Değişiklikler tur-2 tablosuna göre: S01(+1), S07(+1), B02(0→2), B16(0→1),
B18(kısmi, içerik iyileşti), B19(0→1), V26(0→1). Kalan hükümler birebir.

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
RUN = BASE / "evaluation/motor_qa/runs/tur4-final2-20270102.json"
OUT = BASE / "evaluation/motor_qa/verdicts_tur4.json"

# qid -> (iliski 0/1/2, yonlendirme_ok, kok_neden, not)
V = {
    "T2-S01": (1, True, "tur4-dil-eki", "'Soğukla artan' ek değişimi kalıba alındı; endodonti havuzundan biyofilm/inatçı enfeksiyon birimleri geliyor (kısmi; pulpit ayrımı birimi değil)."),
    "T2-S02": (2, True, "-", "Bisfosfonat->kemik nekrozu birimi doğrudan soruyu kapsıyor (MRONJ riski)."),
    "T2-S03": (0, True, "icerik", "Oral cerrahide antikoagülan/INR birimi yok; farmakolojide varfarin birimleri mevcut."),
    "T2-S04": (1, True, "icerik", "Penisilin alerjisi senaryo birimleri; hangi antibiyotikten kaçınılacağı net değil."),
    "T2-S05": (2, True, "-", "ACOG gebelik-dental + radyasyon güvenliği referansı doğrudan cevap."),
    "T2-S06": (0, True, "icerik", "Diyabet-implant birimi surgical_disease havuzunda; oral_surgery içinde yok."),
    "T2-S07": (1, True, "tur4-dizim", "'Kırılan bir dolgunun' ters söz dizimi kalıba alındı; restoratif havuzdan ART/tedavi birimleri (kısmi; kırık restorasyon tamiri özgül değil)."),
    "T2-S13": (1, False, "dil-esleme", "Gıda sıkışması birimi kısmen ilgili; çatlak diş/pulpit ayrımı yok."),
    "T2-S14": (2, False, "yonlendirme(icerik isabet)", "Fenitoin/KKB/siklosporin birimleri isabetli (yönlendirme oral_diag)."),
    "T2-S18": (2, True, "-", "Koronal sızıntı->yeniden enfeksiyon birimi doğrudan ilgili."),
    "T2-S19": (0, True, "icerik-eksigi", "Kuru soket/alveolar osteit mekanizma-tedavi birimi depoda yok (sonda)."),
    "T2-S20": (2, True, "-", "Hatalı protez->konuşma bozukluğu + plak/gingivitis artışı birimleri isabetli."),
    "T2-B01": (1, True, "kismi", "Biofilm/koronal sızıntı birimleri ilgili ama bütünlük yok."),
    "T2-B02": (2, True, "tur4-yonlendirme", "Yönlendirme dental_anesthesiology; AAPD altın birimi 'Lidokain pediatrik maksimum 4.4 mg/kg, MRD 7 mg/kg' listede (6. slot)."),
    "T2-B03": (0, False, "icerik-eksigi", "İmplantolojide yalnız İngilizce bibliyografik başlıklar; Türkçe kontrendikasyon yok."),
    "T2-B16": (1, True, "tur4-kalite", "Sınav sorusu satırları demote edildi; E. faecalis/inatçı enfeksiyon flare-up içerik birimleri geldi (kısmi; 'değildir' seçeneği bilinmiyor)."),
    "T2-B17": (1, True, "kismi", "Diş folikülü birimi cevabın parçası ama öznesi kopuk."),
    "T2-B18": (1, True, "tur4-kalite", "'Çevresel kroşelerin çeşitleri :' başlık kalıntısı demote; gerçek kroşe içerik birimleri geldi (kısmi)."),
    "T2-B19": (1, True, "tur4-kalite", "Sınav satırı demote; maloklüzyon/iskeletsel gelişim içerik birimleri geldi (kısmi)."),
    "T2-B20": (0, False, "yonlendirme", "Oklüzal travma anesteziyolojiye gitti (soru kalıbı çakışması)."),
    "T2-B21": (0, False, "kb-dolgu", "Notlarda eşik geçen birim yok; İngilizce referanslar slotları doldurdu."),
    "T2-B22": (0, False, "icerik-eksigi", "İmipenem birimi Türkçe notlarda yok (sonda)."),
    "T2-B23": (1, True, "kismi", "Duktile/brittle tanımları yakın; creep terimi birimlerde yok."),
    "T2-B24": (0, False, "kapsam", "DİŞ DIŞI TYT sorusuna periodontoloji içeriği döndü."),
    "T2-V25": (1, False, "kismi", "Radyolojik DDx birimleri uzaktan ilgili."),
    "T2-V26": (1, True, "tur4-yonlendirme", "'Diş etlerimin belirgin ... büyüdüğünü' + 'kanama da oluyor' kalıpları: periodontology primary (ilaca bağlı büyüme evi), farmakoloji 2. hedef; fenitoin özgül birim pedodonti havuzunda (tek uzmanlık bataryasında erişilmez)."),
    "T2-V27": (1, True, "kismi", "Kemik kaybı/implant birimleri kısmen; peri-implantitis yönetimi eksik."),
    "T2-V28": (0, False, "yonlendirme+icerik", "Baş+çene ağrısı oklüzyon mekaniğine gitti."),
    "T2-V29": (2, True, "-", "'İşlem invaziv mi' + 'mutlak kontrendikasyon değildir' birimleri doğrudan ilgili."),
    "T2-V30": (0, False, "yonlendirme(esitlik)", "Beraberlikte sıralama kuralı ortho'yu öne geçirdi."),
    "T2-V31": (1, False, "kismi", "Radyografi kaygısı + profilaktik antibiyotik birimleri kısmen ilgili."),
    "T2-V32": (2, True, "-", "Kök rezorpsiyonu tedavi birimi doğrudan ilgili."),
    "T2-V33": (0, False, "yonlendirme+icerik", "Sürme geriliği ortodontik kapanış; patoloji yok."),
    "T2-V34": (0, False, "yonlendirme", "Diş eti şişliği oklüzyona gitti."),
    "T2-V35": (0, True, "icerik-eksigi", "Yönlendirme oral_diag doğru; genişleme 'trigeminal nevralji' üretiyor ama oral_diag havuzunda içerik birimi yok (TN-EAN-2019 birimi OKLÜZYON havuzunda — tam motor hedef 3'te ulaşırdı; tek uzmanlık bataryası ulaşıamaz)."),
    "T2-V36": (1, False, "kismi", "Aşırı kuvvet birimleri uzaktan; süper-erüpsiyon yok."),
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
        "degerlendiren": "Kral (saha bilgisi; tur-4 dürüst yeniden hüküm — yalnız birim/yönlendirme gerçekte değişen 8 soru güncellendi, 28 birebir taşındı)",
        "kanit": "evaluation/motor_qa/runs/tur4-final2-20270102.json",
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
