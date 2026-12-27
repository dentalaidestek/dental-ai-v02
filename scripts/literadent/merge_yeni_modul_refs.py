#!/usr/bin/env python3
"""Gecis 6 sonucunu tedavi_referans_dogrulama.json'a ekle (idempotent).

50 yeni atif (Periodontoloji / Endodonti / Cerrahi-Implantoloji / Restoratif)
+ onceki 59 atif = 109. Kurator kararlari asagida satir satir kodludur;
her karar yukaridaki aday raporlarina dayanir (g6/g6b/g6c + web).
"""
from __future__ import annotations

import argparse
import json
import os

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

# id -> (durum, doi, pmid, uyusmazlik, yakin_kaynak)
KARAR = {
    "PER-01": ("DOGRULANAMADI", "", "",
               "Bu künyeyle birincil kayıt bulunamadı (PubMed/Crossref): 'Biologics and regenerative periodontal therapy: a systematic review, J Periodontol 86(2-s), S142-S160' başlığıyla kayıt yok. Sculean & Nikolidakis'in 2015 Perio 2000 derlemesi farklı başlık/sayfa taşır.",
               "Sculean A, Nikolidakis D, Nikou G, et al. Biomaterials for promoting periodontal regeneration in human intrabony defects: a systematic review. Periodontol 2000. 2015;68(1):182-216. doi:10.1111/prd.12086 (PMID 25867987)"),
    "PER-02": ("DOGRULANDI", "10.1111/prd.12059", "",
               "Kanonik başlık 'Periodontal plastic surgery' — LiteraDent 'for mucogingival defects' eki taşır; dergi/yıl/cilt/sayfa (Perio 2000 2015;68(1):333-368) birebir.", ""),
    "PER-03": ("DOGRULANAMADI", "", "",
               "'Lasers in periodontics: a review of the literature' başlıklı Cobb derlemesi J Periodontol 2006;77(4):545-564'te (PMID 16584335); LiteraDent'in verdiği 2017/J Periodontol 88(8):743-764 künyesiyle eşleşen kayıt yok. Cobb'un 2017 tarihli lazer derlemesi farklı başlık/dergide: 'Lasers and the treatment of periodontitis: the essence and the noise' (Periodontol 2000 2017;75(1):205-295, PMID 28758295).",
               "Cobb CM. Lasers in periodontics: a review of the literature. J Periodontol. 2006;77(4):545-564. doi:10.1902/jop.2006.050417 (PMID 16584335)"),
    "PER-04": ("DOGRULANDI", "10.1111/jcpe.13290", "32383274", "", ""),
    "PER-05": ("DOGRULANDI", "10.1002/jper.18-0006", "29926952", "", ""),
    "PER-06": ("KISMEN_DOGRULANDI", "10.1002/JPER.16-0517", "29926938",
               "Sayfa aralığı (S9-S16) ve yazarlar PMID 29926938 ('Periodontal health.', J Periodontol 2018;89 Suppl 1) ile birebir; LiteraDent'in yazdığı uzun başlık ise farklı bir kayda (PMID 29926944, Chapple ve ark., S74-S84) ait — künye iki kaydı birleştirmiş görünüyor.", ""),
    "PER-07": ("DOGRULANDI", "10.1002/jper.16-0671", "29926948",
               "Kanonik başlık '…Narrative review, case definitions, diagnostic considerations and treatment goals' — LiteraDent '…and consensus report' yazıyor; sayfa aralığı birebir (S204-S213).", ""),
    "PER-08": ("DOGRULANDI", "10.1111/jcpe.12939", "29926492", "", ""),
    "PER-09": ("KISMEN_DOGRULANDI", "10.1111/prd.12201", "28758300",
               "Yazarlar/dergi/yıl/cilt birebir (Graziani F, Karapetsa D, Alonso B, Herrera D; Periodontol 2000 2017;75(1)); LiteraDent başlığı ('…Where are we now? A systematic review') ve sayfası (174-202) kanonik kayıtla uyuşmuyor — kanonik: 'Nonsurgical and surgical treatment of periodontitis: how many options for one disease?', s.152-188.", ""),
    "PER-10": ("DOGRULANDI", "10.1002/JPER.17-0719", "29926944",
               "Kanonik başlık 'Periodontal health and gingival diseases and conditions on an intact and a reduced periodontium' (uzlaşının tam adı); LiteraDent kısa '…: Consensus report' biçimi kullanıyor; yazarlar/sayfa birebir (S74-S84).", ""),
    "PER-11": ("DOGRULANDI", "10.1111/jcpe.12947", "29926500",
               "Kanonik başlıkta '…and developmental and acquired conditions' ifadesi geçer; LiteraDent kısaltılmış yazar listesi veriyor; dergi/sayı/sayfa birebir (J Clin Periodontol 2018;45 Suppl 20:S219-S229).", ""),
    "PER-12": ("DOGRULANDI", "10.1902/jop.2001.72.11.1624", "11759876", "", ""),
    "PER-13": ("DOGRULANAMADI", "", "",
               "'The effects of anti-infective periodontal therapy on systemic parameters… J Clin Periodontol 41(S15), S44-S65' künyesiyle birincil kayıt bulunamadı; Salvi & Zitzmann'ın 2014 kaydı farklı başlıkta ve IJOMI'de: 'The effects of anti-infective preventive measures on the occurrence of biologic implant complications and implant survival' (Int J Oral Maxillofac Implants 2014;29 Suppl:292-307).",
               "Salvi GE, Zitzmann NU. The effects of anti-infective preventive measures on the occurrence of biologic implant complications and implant survival. Int J Oral Maxillofac Implants. 2014;29 Suppl:292-307. doi:10.11607/jomi.2014suppl.g5.1 (PMID 24660205)"),
    "PER-14": ("DOGRULANAMADI", "", "",
               "'Risk indicators, diagnosis and non-surgical treatment of peri-implantitis. J Clin Periodontol 45(S20), S287-S298' künyesiyle birincil kayıt bulunamadı; 2017 Dünya Atölyesi'nin tanım/teşhis kaydı farklı sayfa ve yazarlarda (J Periodontol 2018;89 Suppl 1:S304-S312).",
               "Peri-implant health, peri-implant mucositis, and peri-implantitis: case definitions and diagnostic considerations. J Periodontol. 2018;89 Suppl 1:S304-S312 (PMID 29926953)"),
    "PER-15": ("DOGRULANDI", "10.1002/JPER.16-0350", "29926957", "", ""),
    "END-01": ("DOGRULANAMADI", "", "",
               "'Will calcium silicate cements replace calcium hydroxide in endodontics? Int Endod J 53(7), 899-901' künyesiyle birincil kayıt bulunamadı (PubMed/Crossref/hedefli web araması).",
               "Camilleri J. Hydraulic calcium silicate-based endodontic cements. In: Endodontic Advances and Evidence-Based Clinical Practice. Wiley; 2022:311-346. doi:10.1002/9781119553939.ch14"),
    "END-02": ("KISMEN_DOGRULANDI", "10.3389/fbioe.2018.00139", "30364277",
               "Murray'un 2018 PRP/PRF apikal kapanma çalışması Front Bioeng Biotechnol'da (2018;6:139); LiteraDent'in verdiği J Endod 44(8):1183-1191 künyesi kanıtlanamadı; kanonik başlık 'Platelet-Rich Plasma and Platelet-Rich Fibrin Can Induce Apical Closure More Frequently Than Blood Clot in Revascularization'.", ""),
    "END-03": ("DOGRULANAMADI", "", "",
               "'New technologies in endodontic irrigation: A review. J Endod 45(6), 663-674' künyesiyle birincil kayıt bulunamadı; Plotino'nun 2019 irrigation incelemesi farklı dergi/başlıkta (J Appl Oral Sci 2019;27:e20180045).",
               "Plotino G, Grande NM, Mercadè M, et al. Efficacy of sonic and ultrasonic irrigation devices in the removal of debris from canal irregularities. J Appl Oral Sci. 2019;27:e20180045 (PMID 30624461)"),
    "END-04": ("KISMEN_DOGRULANDI", "10.1111/iej.13783", "35670053",
               "Setzer & Kratchman'ın 2022 cerrahi endodonti derlemesi Int Endod J 2022;55 Suppl 4:1020-1058'de ('Present status and future directions: Surgical endodontics'); LiteraDent'in verdiği Dent Clin North Am 66(1):1-17 künyesi kanıtlanamadı.", ""),
    "END-05": ("KISMEN_DOGRULANDI", "10.1111/iej.12841", "28836288",
               "Kanonik kayıt 'Mineral trioxide aggregate and other bioactive endodontic cements: an updated overview' Int Endod J 2018;51(2):177-205; LiteraDent sayfa aralığını 177-188, başlık ekini 'a review' veriyor.", ""),
    "END-06": ("KISMEN_DOGRULANDI", "10.1038/sj.bdj.2014.204", "24651335",
               "Ekranda yalnızca yazarlar (Haapasalo M, Shen Y, Wang Z, Gao Y) ve yıl (2014) göründü; başlık/dergi/sayfa ekranda kesildi. Yazar dörtlüsü ve yıl, PubMed'deki tek eşleşme olan 'Irrigation in endodontics' (Br Dent J 2014;216(6):299-303) kaydıyla birebir örtüşüyor.", ""),
    "END-07": ("KISMEN_DOGRULANDI", "", "30147418",
               "Dioguardi ve ark.'nın 2018 irrigation etkinliği derlemesi Eur J Dent 2018;12(3):459-466'da ('Endodontic irrigants: Different methods to improve efficacy and related factors on dentinal tubule infection'); LiteraDent'in verdiği 'Journal of Healthcare Engineering, 2018, 1-10' künyesi kanıtlanamadı.", ""),
    "END-08": ("DOGRULANDI", "10.1016/j.joen.2005.12.010", "16793466", "", ""),
    "END-09": ("KISMEN_DOGRULANDI", "10.1111/iej.12629", "26990236",
               "ESE konum bildirisinin kanonik başlığı 'Revitalization procedures' ve künyesi Int Endod J 2016;49(8):717-723; LiteraDent başlığı 'Regenerative endodontic procedures' ve künyesi 49(10):917-923 veriyor.", ""),
    "END-10": ("KISMEN_DOGRULANDI", "10.1111/iej.13739", "35338652",
               "Boutsioukis & Arias'ın irrigation derlemesi Int Endod J 2022;55 Suppl 3:588-612'de ('Present status and future directions - irrigants and irrigation methods'); LiteraDent'in 2019;52(8):1118-1135 künyesi kanıtlanamadı — büyük olasılıkla aynı çalışmanın yanlış yıllı künyesi.", ""),
    "END-11": ("DOGRULANDI", "10.1097/01.don.0000129039.59003.9d", "15273636", "", ""),
    "END-12": ("DOGRULANDI", "10.1016/j.joen.2006.02.007", "16554195",
               "Orijinal makale 1967'de Dent Clin North Am'de yayımlandı (PMID 5262492); J Endod 2006;32(4):281-290 klasik yeniden basımdır — LiteraDent künyesi yeniden basımı izliyor.", ""),
    "END-13": ("DOGRULANDI", "10.1016/j.joen.2009.09.009", "20171353", "", ""),
    "END-14": ("KISMEN_DOGRULANDI", "10.1111/j.1365-2591.2010.01745.x", "20609024",
               "Kanonik sayfa aralığı 782-791; LiteraDent 784-791 yazıyor.", ""),
    "END-15": ("DOGRULANDI", "10.1016/j.joen.2005.09.014", "16631834", "", ""),
    "CERR-01": ("KISMEN_DOGRULANDI", "10.1111/clr.13346", "30328191",
                "Kanonik başlık 'The accuracy of static computer-aided implant surgery: A systematic review and meta-analysis'; 5. yazar Evans C (LiteraDent 'Derksen W' yazıyor); dergi/cilt/sayfa birebir (Clin Oral Implants Res 2018;29 Suppl 16:416-435).", ""),
    "CERR-02": ("KISMEN_DOGRULANDI", "10.1002/14651858.cd003878.pub5", "",
                "Cochrane derlemesinin kanonik yayını 2013, Sayı 5 (CD003878.pub5); LiteraDent 2014, Sayı (3) veriyor; başlık/yazarlar birebir.", ""),
    "CERR-03": ("KISMEN_DOGRULANDI", "10.5037/jomr.2017.8303", "",
                "JOMR kaydının künyesi 2017;8(3) (Crossref) ve kanonik başlık 'Maxillary Sinus Floor Augmentation: a Review of Selected Treatment Modalities'; LiteraDent 8(2):e1 ve 'A systematic review' başlık eki veriyor.", ""),
    "CERR-04": ("DOGRULANDI", "10.1016/j.ijom.2010.11.013", "21176870", "", ""),
    "CERR-05": ("KISMEN_DOGRULANDI", "10.1111/prd.12185", "28000280",
                "Kanonik başlık 'Modern implant dentistry based on osseointegration: 50 years of progress, current status, and future perspectives' — LiteraDent 'based on 25 years of progress' yazıyor (doğrusu 50 yıl); dergi/sayı/sayfa birebir (Periodontol 2000 2017;73(1):7-21).", ""),
    "CERR-06": ("DOGRULANAMADI", "", "",
                "'Osseointegrated oral implants: A 40-year response. Clin Implant Dent Relat Res 21(1), 190-194' künyesiyle birincil kayıt bulunamadı; Albrektsson'un CIDRR 2019;21(1) makalesi farklı başlık/sayfa taşıyor ('On inflammation-immunological balance theory…', s.183-189).",
                "Albrektsson T, Jemt T, Mölne J, Tengvall P, Wennerberg A. On inflammation-immunological balance theory—a critical apprehension of disease concepts around osseointegrated implants. Clin Implant Dent Relat Res. 2019;21(1):183-189. doi:10.1111/cid.12711 (PMID 30592373)"),
    "CERR-07": ("DOGRULANDI", "10.1016/c2009-0-42440-1", "",
                "Kitap kaydı (Elsevier, Dental Implant Prosthetics 2. baskı, 2015) yayıncı DO'su ile doğrulandı; cilt/sayfa uygulanmaz.", ""),
    "CERR-08": ("DOGRULANAMADI", "", "",
                "'Immediate loading in implant dentistry: Surgical protocols and clinical outcomes. Int J Periodontics Restorative Dent 39(2), 189-198' künyesiyle birincil kayıt bulunamadı (PubMed/Crossref/hedefli web araması).",
                "Del Fabbro M, Testori T, Kekovic V, et al. A systematic review of survival rates of osseointegrated implants in fully and partially edentulous jaws following immediate loading. J Clin Med. 2019;8(12):2142. doi:10.3390/jcm8122142 (PMID 31817177)"),
    "CERR-09": ("DOGRULANAMADI", "", "",
                "'Vertical ridge augmentation using a collagen membrane and a particulate autogenous bone graft. Int J Periodontics Restorative Dent 39(5), 621-630' künyesiyle birincil kayıt bulunamadı; Urban'ın dikey krest augmentasyonu kanıtı farklı dergi/künyede.",
                "Urban IA, Montero E, Monje A, Sanz-Sánchez I. Effectiveness of vertical ridge augmentation interventions: a systematic review and meta-analysis. J Clin Periodontol. 2019;46 Suppl 21:319-339. doi:10.1111/jcpe.13061 (PMID 30667522)"),
    "CERR-10": ("DOGRULANDI", "10.1111/j.1600-051x.2005.00642.x", "15691354",
                "Kanonik başlıkta 'An experimental study in the dog' eki var; LiteraDent kısaltıyor; dergi/sayı/sayfa birebir (J Clin Periodontol 2005;32(2):212-218).", ""),
    "CERR-11": ("DOGRULANAMADI", "", "",
                "'Consensus statements and recommended clinical procedures regarding implant survival. Clin Oral Implants Res 23(s6), 172-177' künyesiyle birincil kayıt bulunamadı; aynı yazar beşlisi (Lang, Pun, Lau, Li, Wong) 2012'de COIR 23 Suppl 5'te farklı başlıklı sistematik derleme yayımladı (s.39-66); 23 Suppl 6'daki uzlaşı kaydı farklı sayfada ('Implant survival and complications', s.63-65, doi:10.1111/j.1600-0501.2012.02557.x).",
                "Lang NP, Pun L, Lau KY, Li KY, Wong MC. A systematic review on survival and success rates of implants placed immediately into fresh extraction sockets. Clin Oral Implants Res. 2012;23 Suppl 5:39-66. doi:10.1111/j.1600-0501.2012.02372.x (PMID 22211305)"),
    "CERR-12": ("DOGRULANDI", "10.11607/prd.1288", "24116362",
                "Kanonik başlık 'Long-term implant survival in the grafted maxillary sinus: a systematic review' ve sayfa 773-783; LiteraDent başlık varyantı ve 773-782 veriyor.", ""),
    "CERR-13": ("KISMEN_DOGRULANDI", "10.1563/aaid-joi-D-14-00138", "24945603",
                "Ghanaati ve ark.'nın A-PRF makalesi J Oral Implantol 2014;40(6):679-689'da ('Advanced platelet-rich fibrin: a new concept for cell-based tissue engineering by means of inflammation'); LiteraDent'in verdiği J Cranio-Maxillofac Surg 42(7):1162-1172 künyesi kanıtlanamadı.", ""),
    "CERR-14": ("DOGRULANDI", "10.1016/j.joms.2015.09.022", "26452429",
                "Kanonik başlık 'Static or Dynamic Navigation for Implant Placement—Choosing the Method of Delivery'; LiteraDent kısa varyant kullanıyor; dergi/sayı/sayfa birebir (J Oral Maxillofac Surg 2016;74(2):269-277).", ""),
    "CERR-00": ("DOGRULANAMADI", "", "",
                "Girdi 01-11-48 ekranının altında kısmen göründü ('Surgical protocols and ridge…'); bu başlık parçasıyla birincil kayıt doğrulanamadı. Aynı yazar beşlisi (Chappuis V, Rahman L, Buser R, Janner SF, Buser D) ve 2018 yılı PMID 29073362 ile örtüşüyor ancak o makalenin başlığı ekrandaki parçayla uyuşmuyor — eşleşme kesin değil; sıra numarası ekran görüntüleri arasında çelişkili.",
                "Chappuis V, Rahman L, Buser R, Janner SFM, Belser UC, Buser D. Effectiveness of contour augmentation with guided bone regeneration: 10-year results. J Dent Res. 2018;97(3):266-274. doi:10.1177/0022034517737755 (PMID 29073362)"),
    "RES-11": ("DOGRULANAMADI", "", "",
               "'Micro-invasive preparation concepts for porcelain veneers. Int J Computized Dent 18(2), 111-125' künyesiyle birincil kayıt bulunamadı (PubMed'de yok; Crossref'te bu dergi/başlık için kayıt yok). Modül başlığı ekranda görünmedi — Restoratif atfı içerikten çıkarımdır; bu modülün kaynak 1-10 arası girdileri kullanıcı ekran görüntülerinde bulunmuyor.", ""),
    "RES-12": ("DOGRULANDI", "10.1016/j.jpor.2013.09.001", "24140561",
               "Kanonik başlık 'Current status of zirconia restoration'; LiteraDent 'restorative materials' ekliyor ve yazar listesini kısaltıyor (kanonik 7 yazar); dergi/sayı/sayfa birebir (J Prosthodont Res 2013;57(4):236-261). Modül başlığı ekranda görünmedi (çıkarım); kaynak 1-10 ekranlarda yok.", ""),
    "RES-13": ("DOGRULANAMADI", "", "",
               "'Zirconia restorations: Clinical success and complications. Dent Mater 35(1), 38-47' künyesiyle birincil kayıt bulunamadı; Zarone'nin 2019 zirkonya derlemesi farklı dergi/başlıkta (BMC Oral Health 2019;19(1):134). Modül başlığı ekranda görünmedi (çıkarım); kaynak 1-10 ekranlarda yok.",
               "Zarone F, Di Mauro MI, Ausiello P, Ruggiero G, Sorrentino R. Current status on lithium disilicate and zirconia: a narrative review. BMC Oral Health. 2019;19(1):134. doi:10.1186/s12903-019-0838-x (PMID 31272441)"),
    "RES-14": ("DOGRULANDI", "10.1186/s12903-017-0442-x", "29233132",
               "Kanonik başlık '…a review of the current literature'; LiteraDent '…of the literature' yazıyor; dergi/sayı/sayfa birebir (BMC Oral Health 2017;17(1):149). Modül başlığı ekranda görünmedi (çıkarım); kaynak 1-10 ekranlarda yok.", ""),
    "RES-15": ("DOGRULANDI", "", "25646166",
               "Künye (J Adhes Dent 2015;17(1):7-26) PMID 25646166 ile birebir; dergi 2015 sayıları için açık DOI kaydı taşımıyor. Modül başlığı ekranda görünmedi (çıkarım); kaynak 1-10 ekranlarda yok.", ""),
}


def main() -> None:
    parser = argparse.ArgumentParser(description="Doğrulama kararlarını referans audit JSON'una idempotent biçimde ekle.")
    parser.add_argument("--input", required=True, help="g6 aday girdisi yeni_modul_refs.json")
    parser.add_argument("--repo-root", default=REPO, help="Repo kökü (varsayılan: bu scriptin repo kökü)")
    args = parser.parse_args()
    ref_path = os.path.join(args.repo_root, "specialists_knowledge", "literadent_references", "tedavi_referans_dogrulama.json")
    yeni = json.load(open(args.input, encoding="utf-8"))
    data = json.load(open(ref_path, encoding="utf-8"))
    mevcut_idler = {r["id"] for r in data["referanslar"]}

    eklenecek = []
    for ref in yeni:
        rid = ref["id"]
        if rid in mevcut_idler:
            print(f"  ATLA (zaten var): {rid}")
            continue
        durum, doi, pmid, uyusmazlik, yakin = KARAR[rid]
        not_ = ref.get("not", "")
        if not_ and durum == "DOGRULANAMADI" and rid.startswith("RES"):
            if not_ not in uyusmazlik:
                uyusmazlik = (uyusmazlik + " " + not_).strip()
        entry = {
            "id": rid,
            "modul": ref["modul"],
            "specialty": ref["specialty"],
            "sira": ref.get("sira"),
            "tur": ref.get("tur", "dergi"),
            "konu": ref["konu"],
            "yazarlar": ref["yazarlar"],
            "yil": ref["yil"],
            "baslik": ref["baslik"],
            "yayin": ref.get("yayin", ""),
            "cilt_sayfa": ref.get("cilt_sayfa", ""),
            "doi": doi,
            "pmid": pmid,
            "durum": durum,
            "literadent_alintisi": ref["literadent_alintisi"],
            "uyusmazlik": uyusmazlik,
            "yakin_kaynak": yakin,
        }
        eklenecek.append(entry)

    data["referanslar"].extend(eklenecek)
    data["kaynak"] = ("LiteraDent Tedavi Yöntemleri modülü — kullanıcı ekran görüntülerindeki 109 referans "
                      "(59 atıf 2026-12-27/28 + 50 atıf 2026-12-28: Periodontoloji, Endodonti-Rejenerasyon-Mikro-cerrahi, "
                      "Ağız-Diş-Çene Cerrahisi & İmplantoloji, Restoratif modülleri)")
    from collections import Counter
    data["durum_dagilimi"] = dict(Counter(r["durum"] for r in data["referanslar"]))
    with open(ref_path, "w", encoding="utf-8") as fh:
        json.dump(data, fh, ensure_ascii=False, indent=1)

    print(f"EKLENEN: {len(eklenecek)} | TOPLAM: {len(data['referanslar'])}")
    print("Durum dağılımı (yeni):", dict(Counter(KARAR[r['id']][0] for r in yeni)))
    print("Durum dağılımı (toplam):", data["durum_dagilimi"])
    # ozet: modul bazli
    mods = Counter(r["modul"] for r in data["referanslar"])
    for m, n in sorted(mods.items()):
        print(f"  {m}: {n}")


if __name__ == "__main__":
    main()
