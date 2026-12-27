#!/usr/bin/env python3
"""LiteraDent Tedavi Yontemleri modulu referanslarini PubMed/Crossref ile dogrula.

Ekran goruntulerinden cikarilan 59 atif icin:
- dergi makaleleri -> PubMed E-utilities (PMID, DOI, dergi, yil, cilt/sayfa)
- kitaplar -> Crossref (yayinevi, ISBN/DOI)
Çıktı: evaluation/literadent/referans_links.json (repo-relative)
"""
from __future__ import annotations

import json
import re
from pathlib import Path
import time
import urllib.parse
import urllib.request

ESEARCH = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esearch.fcgi"
ESUMMARY = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esummary.fcgi"
CROSSREF = "https://api.crossref.org/works"

# --- Kaynak listesi (ekran goruntusu OCR alintilari) ---
REFS = [
    # BİYOMALZEMELER (dental_materials)
    dict(id="BIO-01", modul="Biyomalzeyeler", specialty="dental_materials", sira=1, tur="dergi",
         yazarlar="Van Meerbeek B, Yoshihara K, Van Landuyt K, Yoshida Y, Peumans M", yil=2020,
         baslik="From bonding agents to bioactive bonding interfaces", dergi="Dental Materials", cilt="36(1)", sayfa="1-14"),
    dict(id="BIO-02", modul="Biyomalzeyeler", specialty="dental_materials", sira=2, tur="dergi",
         yazarlar="Skallevold HE, Rokaya D, Khan MI, Pandey S", yil=2021,
         baslik="Bioactive glass materials in dentistry: a review", dergi="International Journal of Molecular Sciences", cilt="22(8)", sayfa="4116"),
    dict(id="BIO-03", modul="Biyomalzeyeler", specialty="dental_materials", sira=3, tur="dergi",
         yazarlar="Chesterman J, Jowett A, Gallacher A, Nixon P", yil=2017,
         baslik="Bulk-fill resin-based composite materials: a review", dergi="British Dental Journal", cilt="222(5)", sayfa="337-344"),
    dict(id="BIO-04", modul="Biyomalzeyeler", specialty="dental_materials", sira=4, tur="kitap",
         yazarlar="Olivi G, Olivi M", yil=2019,
         baslik="Lasers in Restorative Dentistry: A Practical Guide", yayinevi="Springer Nature"),
    dict(id="BIO-05", modul="Biyomalzeyeler", specialty="dental_materials", sira=5, tur="dergi",
         yazarlar="Ferracane JL", yil=2011,
         baslik="Resin composite--state of the art", dergi="Dental Materials", cilt="27(1)", sayfa="29-38"),
    dict(id="BIO-06", modul="Biyomalzeyeler", specialty="dental_materials", sira=6, tur="dergi",
         yazarlar="Demarco FF, Correa MB, Cenci MS, Moraes RR, Opdam NJ", yil=2012,
         baslik="Longevity of posterior composite restorations: not only a matter of materials", dergi="Dental Materials", cilt="28(1)", sayfa="87-101"),
    dict(id="BIO-07", modul="Biyomalzeyeler", specialty="dental_materials", sira=7, tur="dergi",
         yazarlar="Carvalho RM, Manso AP, Geraldeli S, Tay FR, Pashley DH", yil=2012,
         baslik="Durability of bonds and clinical success of adhesives", dergi="Dental Materials", cilt="28(1)", sayfa="72-86"),
    dict(id="BIO-08", modul="Biyomalzeyeler", specialty="dental_materials", sira=8, tur="dergi",
         yazarlar="Sofan E, Sofan A, Palaia G, Tenore G, Romeo U, Migliau G", yil=2013,
         baslik="Classification review of dental adhesive systems: from the IV generation to the universal type", dergi="Annali di Stomatologia", cilt="4(1)", sayfa="37"),
    dict(id="BIO-09", modul="Biyomalzeyeler", specialty="dental_materials", sira=9, tur="dergi",
         yazarlar="Breschi L, Maravic T, Cunha SR, Comba A, Cadenaro M, Tjaderhane L, Mazzoni A", yil=2018,
         baslik="Dentin bonding and MMPs: a review of execution protocols", dergi="Journal of Adhesive Dentistry", cilt="20(4)", sayfa="291-299"),
    dict(id="BIO-10", modul="Biyomalzeyeler", specialty="dental_materials", sira=10, tur="dergi",
         yazarlar="Peumans M, De Munck J, Mine A, Van Meerbeek B", yil=2014,
         baslik="Clinical effectiveness of contemporary adhesives: a systematic review of current clinical trials", dergi="Dental Materials", cilt="30(10)", sayfa="1089-1103"),
    dict(id="BIO-11", modul="Biyomalzeyeler", specialty="dental_materials", sira=11, tur="dergi",
         yazarlar="Opdam NJ, van de Sande FH, Bronkhorst E, Censi MS, Bottenberg P, Pallesen U, Gaengler P, Lindberg A, Peumans M, Gaengler P, Demarco FF", yil=2014,
         baslik="Longevity of posterior composite restorations: a systematic review and meta-analysis", dergi="Journal of Dentistry", cilt="42(8)", sayfa="943-949"),
    dict(id="BIO-12", modul="Biyomalzeyeler", specialty="dental_materials", sira=12, tur="dergi",
         yazarlar="Pashley DH, Tay FR, Breschi L, Tjaderhane L, Carvalho RM, Carrilho M, Tezvergil-Mutluay A", yil=2011,
         baslik="State of the art etch-and-rinse adhesives", dergi="Dental Materials", cilt="27(1)", sayfa="1-16"),
    dict(id="BIO-13", modul="Biyomalzeyeler", specialty="dental_materials", sira=13, tur="dergi",
         yazarlar="Belli R, Wendler M, de Ligny D, Ciccone MR, Petschelt A, Peterlik H, Lohbauer U", yil=2017,
         baslik="Chairside CAD/CAM materials: fatigue and fracture properties", dergi="Dental Materials", cilt="33(1)", sayfa="84-98"),
    dict(id="BIO-14", modul="Biyomalzeyeler", specialty="dental_materials", sira=14, tur="dergi",
         yazarlar="Mazzoni A, Tjaderhane L, Checchi V, Di Lenarda R, Salo T, Tay FR, Pashley DH", yil=2015,
         baslik="Role of dentin MMPs in caries progression and bond degradation", dergi="Journal of Dental Research", cilt="94(2)", sayfa="241-251"),
    dict(id="BIO-15", modul="Biyomalzeyeler", specialty="dental_materials", sira=15, tur="dergi",
         yazarlar="Hardan L, Devoto W, Bourgi R, Cuevas-Suarez CE, Lukomska-Szymanska M, Zarow M", yil=2021,
         baslik="Immediate dentin sealing for indirect restorations: a systematic review and meta-analysis", dergi="International Journal of Environmental Research and Public Health", cilt="18(6)", sayfa="3226"),
    # ORTODONTİ
    dict(id="ORT-01", modul="Ortodonti ve Cene Ortopedisi", specialty="orthodontics", sira=1, tur="dergi",
         yazarlar="Galan-Lopez L, Barcia-Gonzalez J, Plastina E", yil=2019,
         baslik="Clinical efficacy of Invisalign aligners: a systematic review", dergi="Journal of Clinical and Experimental Dentistry", cilt="11(2)", sayfa="e188"),
    dict(id="ORT-02", modul="Ortodonti ve Cene Ortopedisi", specialty="orthodontics", sira=2, tur="dergi",
         yazarlar="Chang CH, Liu SS, Roberts WE", yil=2019,
         baslik="Primary and secondary mini-implants in orthodontics", dergi="Seminars in Orthodontics", cilt="25(1)", sayfa="18-31"),
    dict(id="ORT-03", modul="Ortodonti ve Cene Ortopedisi", specialty="orthodontics", sira=3, tur="dergi",
         yazarlar="Suri L, Taneja P", yil=2008,
         baslik="Surgically assisted rapid palatal expansion: a review of the literature", dergi="American Journal of Orthodontics and Dentofacial Orthopedics", cilt="133(2)", sayfa="290-302"),
    dict(id="ORT-04", modul="Ortodonti ve Cene Ortopedisi", specialty="orthodontics", sira=4, tur="dergi",
         yazarlar="Nimeri G, Kau CH, Corona R, Leonard M", yil=2013,
         baslik="Acceleration of tooth movement with corticotomy and alveolar grafting: a systematic review", dergi="Angle Orthodontist", cilt="83(6)", sayfa="1084-1092"),
    dict(id="ORT-05", modul="Ortodonti ve Cene Ortopedisi", specialty="orthodontics", sira=5, tur="kitap",
         yazarlar="Proffit WR, Fields HW, Larson B, Sarver DM", yil=2018,
         baslik="Contemporary Orthodontics (6th ed.)", yayinevi="Elsevier Health Sciences"),
    dict(id="ORT-06", modul="Ortodonti ve Cene Ortopedisi", specialty="orthodontics", sira=6, tur="kitap",
         yazarlar="Bishara SE", yil=2001,
         baslik="Textbook of Orthodontics", yayinevi="WB Saunders Company"),
    dict(id="ORT-07", modul="Ortodonti ve Cene Ortopedisi", specialty="orthodontics", sira=7, tur="dergi",
         yazarlar="Papadopoulos MA, Tarawneh F", yil=2007,
         baslik="The use of miniscrew implants for temporary skeletal anchorage in orthodontics: a comprehensive review", dergi="Medical Science Monitor", cilt="13(7)", sayfa="RA131-146"),
    dict(id="ORT-08", modul="Ortodonti ve Cene Ortopedisi", specialty="orthodontics", sira=8, tur="dergi",
         yazarlar="Rossini G, Parrini S, Castroflorio T, Deregibus A, Debernardi CL", yil=2015,
         baslik="Efficacy of clear aligners in controlling orthodontic tooth movement: a systematic review", dergi="Angle Orthodontist", cilt="85(5)", sayfa="881-889"),
    dict(id="ORT-09", modul="Ortodonti ve Cene Ortopedisi", specialty="orthodontics", sira=9, tur="dergi",
         yazarlar="Fleming PS, DiBiase AT, Lee RT", yil=2015,
         baslik="Self-ligating brackets: do they deliver on their claims?", dergi="Angle Orthodontist", cilt="85(4)", sayfa="701-708"),
    dict(id="ORT-10", modul="Ortodonti ve Cene Ortopedisi", specialty="orthodontics", sira=10, tur="dergi",
         yazarlar="Kyung HM, Park HS, Bae SM, Sung JH, Kim IB", yil=2003,
         baslik="Development of orthodontic micro-implants for intraoral anchorage", dergi="Journal of Clinical Orthodontics", cilt="37(6)", sayfa="321-328"),
    dict(id="ORT-11", modul="Ortodonti ve Cene Ortopedisi", specialty="orthodontics", sira=11, tur="kitap",
         yazarlar="Huang GJ, Richmond S, Vig KW", yil=2014,
         baslik="Evidence-Based Orthodontics", yayinevi="John Wiley & Sons"),
    dict(id="ORT-12", modul="Ortodonti ve Cene Ortopedisi", specialty="orthodontics", sira=12, tur="dergi",
         yazarlar="Wilcko MT, Wilcko WM, Pulver JJ, Bissada NF, Bouquot JE", yil=2009,
         baslik="Accelerated osteogenic orthodontics technique: a 1-stage surgically facilitated technique", dergi="Compendium of Continuing Education in Dentistry", cilt="30(9)", sayfa="580-588"),
    dict(id="ORT-13", modul="Ortodonti ve Cene Ortopedisi", specialty="orthodontics", sira=13, tur="dergi",
         yazarlar="Tamer I, Ozdas E, Marsan G", yil=2019,
         baslik="Orthodontic treatment with clear aligners and the scientific evidence", dergi="Turkish Journal of Orthodontics", cilt="32(4)", sayfa="247-251"),
    dict(id="ORT-14", modul="Ortodonti ve Cene Ortopedisi", specialty="orthodontics", sira=14, tur="dergi",
         yazarlar="Parihar AS, et al.", yil=2017,
         baslik="Comparative evaluation of pain perception during orthodontic treatment with different appliance systems", dergi="Journal of International Oral Health", cilt="9(4)", sayfa="180"),
    # PEDODONTİ
    dict(id="PED-01", modul="Pedodonti", specialty="pedodontics", sira=1, tur="dergi",
         yazarlar="Innes NP, Ricketts D, Evans DJ", yil=2015,
         baslik="The Hall Technique for managing carious primary molars: a systematic review", dergi="BMC Oral Health", cilt="15(1)", sayfa="1-13"),
    dict(id="PED-02", modul="Pedodonti", specialty="pedodontics", sira=2, tur="dergi",
         yazarlar="Horst JA, Ellenikiotis H, Milgrom PL", yil=2016,
         baslik="UCSF protocol for caries arrest using silver diamine fluoride: rationale, indications and consent", dergi="Journal of the California Dental Association", cilt="44(1)", sayfa="16-28"),
    dict(id="PED-03", modul="Pedodonti", specialty="pedodontics", sira=3, tur="dergi",
         yazarlar="Bossu M, Saccucci M, Salucci A", yil=2020,
         baslik="Biomaterials in pediatric dentistry: a review of current clinical applications", dergi="Materials", cilt="13(5)", sayfa="1170"),
    dict(id="PED-03b", modul="Pedodonti", specialty="pedodontics", sira="3b", tur="dergi",
         yazarlar="American Academy of Pediatric Dentistry", yil=2019,
         baslik="Guideline on pulp therapy for primary and immature permanent teeth", dergi="Pediatric Dentistry", cilt="41(5)", sayfa="362-370"),
    dict(id="PED-04", modul="Pedodonti", specialty="pedodontics", sira=4, tur="kitap",
         yazarlar="Casamassimo PS, Fields HW, McTigue DJ, Nowak A", yil=2012,
         baslik="Pediatric Dentistry: Infancy Through Adolescence (5th ed.)", yayinevi="Elsevier Health Sciences"),
    dict(id="PED-04b", modul="Pedodonti", specialty="pedodontics", sira="4b", tur="dergi",
         yazarlar="Dhar V, Marghalani AA, Crystal YO, Graham L", yil=2017,
         baslik="Evidence-based update on pediatric pulp therapy: a clinical report", dergi="Pediatric Dentistry", cilt="39(1)", sayfa="6-17"),
    dict(id="PED-05", modul="Pedodonti", specialty="pedodontics", sira=5, tur="dergi",
         yazarlar="Featherstone JD", yil=2004,
         baslik="The caries balance: the basis for caries management by risk assessment", dergi="Journal of the California Dental Association", cilt="32(3)", sayfa="259-265"),
    dict(id="PED-06", modul="Pedodonti", specialty="pedodontics", sira=6, tur="dergi",
         yazarlar="Gao SS, Zhang S, Mei ML, Lo EC, Chu CH", yil=2016,
         baslik="Clinical trials of silver diamine fluoride in arresting caries among children: a review", dergi="JDR Clinical and Translational Research", cilt="1(3)", sayfa="201-210"),
    dict(id="PED-07", modul="Pedodonti", specialty="pedodontics", sira=7, tur="dergi",
         yazarlar="Casamassimo PS, Thikkurissy S, Edelstein BL, Maiorini E", yil=2009,
         baslik="Beyond the dmft: the human and economic cost of early childhood caries", dergi="Journal of the American Dental Association", cilt="140(6)", sayfa="650-657"),
    dict(id="PED-08", modul="Pedodonti", specialty="pedodontics", sira=8, tur="dergi",
         yazarlar="Wright JT, Tampi MP, Graham L, Estrich C", yil=2016,
         baslik="Sealants for preventing dental caries in primary and permanent molars: a systematic review", dergi="Journal of the American Dental Association", cilt="147(8)", sayfa="631-645"),
    dict(id="PED-09", modul="Pedodonti", specialty="pedodontics", sira=9, tur="kitap",
         yazarlar="Berg JH, Slayton RL", yil=2015,
         baslik="Early Childhood Oral Health (2nd ed.)", yayinevi="John Wiley & Sons"),
    # RESTORATİF (curuk yonetimi) — Pedodonti/Radyoloji arasi gorunen son iki atif
    dict(id="RES-01", modul="Restoratif Curuk Yonetimi", specialty="restorative", sira=10, tur="dergi",
         yazarlar="Innes NP, Frencken JE, Bjorndal L", yil=2016,
         baslik="Managing carious lesions: consensus recommendations on carious tissue removal", dergi="Advances in Dental Research", cilt="28(2)", sayfa="58-67"),
    dict(id="RES-02", modul="Restoratif Curuk Yonetimi", specialty="restorative", sira=11, tur="dergi",
         yazarlar="Slayton RL, Urquhart O, Araujo MW", yil=2018,
         baslik="Evidence-based clinical practice guideline on nonrestorative treatments for carious lesions", dergi="Journal of the American Dental Association", cilt="149(10)", sayfa="837-849"),
    # TEŞHİS, RADYOLOJİ, CBCT VE YAPAY ZEKÂ
    dict(id="RAD-01", modul="Teshis, Radyoloji, CBCT ve Yapay Zeka Uygulamalari", specialty="oral_diagnosis_radiology", sira=1, tur="dergi",
         yazarlar="Schwendicke F, Samek W, Krois J", yil=2020,
         baslik="Artificial intelligence in dentistry: chances and challenges", dergi="Journal of Dental Research", cilt="99(7)", sayfa="769-774"),
    dict(id="RAD-02", modul="Teshis, Radyoloji, CBCT ve Yapay Zeka Uygulamalari", specialty="oral_diagnosis_radiology", sira=2, tur="dergi",
         yazarlar="Jacobs R, Salmon B, Codari M, Hassan B, Bornstein MM", yil=2018,
         baslik="Diagnostic potential of CBCT in dentistry", dergi="Periodontology 2000", cilt="77(1)", sayfa="40-62"),
    dict(id="RAD-03", modul="Teshis, Radyoloji, CBCT ve Yapay Zeka Uygulamalari", specialty="oral_diagnosis_radiology", sira=3, tur="dergi",
         yazarlar="Hung K, Montalvao C, Tanaka R, Kawai T, Bornstein MM", yil=2020,
         baslik="Applications of artificial intelligence in dentistry: a scoping review", dergi="Journal of Dentistry", cilt="92", sayfa="103262"),
    dict(id="RAD-04", modul="Teshis, Radyoloji, CBCT ve Yapay Zeka Uygulamalari", specialty="oral_diagnosis_radiology", sira=4, tur="dergi",
         yazarlar="Scarfe WC, Farman AG", yil=2008,
         baslik="What is cone-beam CT and how does it work?", dergi="Dental Clinics of North America", cilt="52(4)", sayfa="707-730"),
    dict(id="RAD-05", modul="Teshis, Radyoloji, CBCT ve Yapay Zeka Uygulamalari", specialty="oral_diagnosis_radiology", sira=5, tur="dergi",
         yazarlar="Horner K, Islam M, Flygare L, Tsiklakis K, Whaites E", yil=2015,
         baslik="Basic principles for the use of cone beam computed tomography in dentistry", dergi="European Journal of Dental Education", cilt="18(S1)", sayfa="56-63"),
    dict(id="RAD-06", modul="Teshis, Radyoloji, CBCT ve Yapay Zeka Uygulamalari", specialty="oral_diagnosis_radiology", sira=6, tur="dergi",
         yazarlar="Schwendicke F, Golla T, Dreher M, Krois J", yil=2021,
         baslik="Deep learning for caries detection: a systematic review", dergi="Journal of Dentistry", cilt="105", sayfa="103564"),
    dict(id="RAD-07", modul="Teshis, Radyoloji, CBCT ve Yapay Zeka Uygulamalari", specialty="oral_diagnosis_radiology", sira=7, tur="dergi",
         yazarlar="Patel S, Durack C, Abella F, Shemesh H, Roig M, Lemberg K", yil=2015,
         baslik="Cone beam computed tomography in endodontics: a review", dergi="International Endodontic Journal", cilt="48(1)", sayfa="3-15"),
    dict(id="RAD-08", modul="Teshis, Radyoloji, CBCT ve Yapay Zeka Uygulamalari", specialty="oral_diagnosis_radiology", sira=8, tur="kitap",
         yazarlar="White SC, Pharoah MJ", yil=2014,
         baslik="Oral Radiology: Principles and Interpretation (7th ed.)", yayinevi="Elsevier Health Sciences"),
    dict(id="RAD-09", modul="Teshis, Radyoloji, CBCT ve Yapay Zeka Uygulamalari", specialty="oral_diagnosis_radiology", sira=9, tur="dergi",
         yazarlar="Cantu AG, Gehring S, Krois J, Chaurasia A, Rossi JG, Schwendicke F", yil=2020,
         baslik="Detecting caries lesions on bitewing radiographs using convolutional neural networks", dergi="Journal of Dental Research", cilt="99(9)", sayfa="1056-1063"),
    dict(id="RAD-10", modul="Teshis, Radyoloji, CBCT ve Yapay Zeka Uygulamalari", specialty="implantology", sira=10, tur="dergi",
         yazarlar="Bornstein MM, Scarfe WC, Vaughn VM, Jacobs R", yil=2014,
         baslik="Indications for cone beam computed tomography in implant dentistry: a systematic review", dergi="International Journal of Oral and Maxillofacial Implants", cilt="29(S1)", sayfa="134-158"),
    dict(id="RAD-11", modul="Teshis, Radyoloji, CBCT ve Yapay Zeka Uygulamalari", specialty="oral_diagnosis_radiology", sira=11, tur="dergi",
         yazarlar="Tandon D, Rajawat J", yil=2020,
         baslik="Present and future of artificial intelligence in dentistry", dergi="Journal of Oral Biology and Craniofacial Research", cilt="10(4)", sayfa="391-396"),
    dict(id="RAD-12", modul="Teshis, Radyoloji, CBCT ve Yapay Zeka Uygulamalari", specialty="periodontology", sira=12, tur="dergi",
         yazarlar="Merszad S, et al.", yil=2021,
         baslik="Accuracy of deep learning algorithms in periodontitis and bone loss detection on dental radiographs: a systematic review", dergi="Dentomaxillofacial Radiology", cilt="50(7)", sayfa="20210045"),
    # ÖZEL HASTA GRUBU, GERODONTİ VE ÇENE-YÜZ PROTEZLERİ
    dict(id="GER-01", modul="Ozel Hasta Grubu, Gerodonti ve Cene-Yuz Protezleri", specialty="surgical_disease", sira=1, tur="dergi",
         yazarlar="Walls AW, Steele JG", yil=2004,
         baslik="The dentistry and oral health of older people", dergi="Journal of Public Health Dentistry", cilt="64(4)", sayfa="185-192"),
    dict(id="GER-02", modul="Ozel Hasta Grubu, Gerodonti ve Cene-Yuz Protezleri", specialty="prosthodontics", sira=2, tur="kitap",
         yazarlar="Taylor TD", yil=2000,
         baslik="Clinical Maxillofacial Prosthetics", yayinevi="Quintessence Publishing Company"),
    dict(id="GER-03", modul="Ozel Hasta Grubu, Gerodonti ve Cene-Yuz Protezleri", specialty="surgical_disease", sira=3, tur="dergi",
         yazarlar="Shay K", yil=2002,
         baslik="The evolving face of geriatric dentistry", dergi="Journal of the American Dental Association", cilt="133(9)", sayfa="1199-1205"),
    dict(id="GER-04", modul="Ozel Hasta Grubu, Gerodonti ve Cene-Yuz Protezleri", specialty="surgical_disease", sira=4, tur="dergi",
         yazarlar="Ettinger RL", yil=2015,
         baslik="Treatment planning for the aging patient", dergi="Dental Clinics of North America", cilt="59(2)", sayfa="329-343"),
    dict(id="GER-05", modul="Ozel Hasta Grubu, Gerodonti ve Cene-Yuz Protezleri", specialty="prosthodontics", sira=5, tur="kitap",
         yazarlar="Beumer J, Faulkner RF, Shah KC, Moy PK", yil=2011,
         baslik="Fundamentals of Maxillofacial Prosthetics", yayinevi="Quintessence Publishing"),
]

STOP = {"the", "a", "an", "of", "in", "for", "and", "to", "with", "on", "from", "is", "are", "its", "der", "die", "das"}


def _get(url: str, tries: int = 3):
    for attempt in range(tries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "dentalai-referans-dogrulama/1.0"})
            with urllib.request.urlopen(req, timeout=25) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except Exception as exc:  # noqa: BLE001
            if attempt == tries - 1:
                print(f"    HATA: {exc}")
                return None
            time.sleep(2 + attempt * 2)


def _tokens(text: str):
    return [t for t in re.split(r"[^a-z0-9]+", text.lower()) if len(t) > 2 and t not in STOP]


def _simil(a: str, b: str) -> float:
    ta, tb = set(_tokens(a)), set(_tokens(b))
    if not ta or not tb:
        return 0.0
    return len(ta & tb) / min(len(ta), len(tb))


def pubmed_verify(ref: dict) -> dict:
    title_q = " ".join(_tokens(ref["baslik"])[:8])
    author = ref["yazarlar"].split(",")[0].split()[0]
    term = f"{title_q}[Title] AND {author}[Author]"
    data = _get(f"{ESEARCH}?db=pubmed&retmode=json&retmax=6&term={urllib.parse.quote(term)}")
    ids = (data or {}).get("esearchresult", {}).get("idlist", [])
    if not ids:
        term2 = f'{title_q}[Title] AND {ref.get("yil", "")}[PDAT]"' if ref.get("yil") else f"{title_q}[Title]"
        data = _get(f"{ESEARCH}?db=pubmed&retmode=json&retmax=6&term={urllib.parse.quote(term2.strip())}")
        ids = (data or {}).get("esearchresult", {}).get("idlist", [])
    if not ids:
        return {"durum": "PUBMED_YOK"}
    summ = _get(f"{ESUMMARY}?db=pubmed&retmode=json&id={','.join(ids[:6])}")
    result = (summ or {}).get("result", {})
    best, best_score = None, 0.0
    for pmid in ids[:6]:
        u = result.get(str(pmid)) or result.get(pmid)
        if not u:
            continue
        score = _simil(ref["baslik"], u.get("title", ""))
        year = str(u.get("pubdate", ""))[:4]
        if ref.get("yil") and year == str(ref["yil"]):
            score += 0.25
        if str(ref.get("dergi", "")).lower().split()[0] in str(u.get("source", "")).lower():
            score += 0.2
        if score > best_score:
            best, best_score = u, score
    if not best or best_score < 0.55:
        return {"durum": "ESLESME_ZAYIF"}
    doi = ""
    for aid in best.get("articleids", []):
        if aid.get("idtype") == "doi":
            doi = aid.get("value", "")
    return {
        "durum": "DOGRULANDI",
        "pmid": str(best.get("uid", "")),
        "doi": doi,
        "baslik_pm": best.get("title", ""),
        "dergi_pm": best.get("source", ""),
        "yil_pm": str(best.get("pubdate", ""))[:4],
        "cilt_pm": best.get("volume", ""),
        "sayi_pm": best.get("issue", ""),
        "sayfa_pm": best.get("pages", ""),
        "link": f"https://pubmed.ncbi.nlm.nih.gov/{best.get('uid', '')}/",
        "doi_link": f"https://doi.org/{doi}" if doi else "",
        "benzerlik": round(best_score, 2),
    }


def crossref_verify(ref: dict) -> dict:
    q = urllib.parse.quote(f'{ref["baslik"]} {ref["yazarlar"].split(",")[0]}')
    data = _get(f"{CROSSREF}?query.bibliographic={q}&rows=4")
    items = (data or {}).get("message", {}).get("items", [])
    best, best_score = None, 0.0
    for it in items:
        title = " ".join(it.get("title") or [])
        score = _simil(ref["baslik"], title)
        if score > best_score:
            best, best_score = it, score
    if not best or best_score < 0.45:
        return {"durum": "CROSSREF_YOK"}
    year = ""
    for key in ("published-print", "published-online", "issued"):
        parts = (best.get(key) or {}).get("date-parts") or []
        if parts and parts[0] and parts[0][0]:
            year = str(parts[0][0])
            break
    return {
        "durum": "DOGRULANDI",
        "doi": best.get("DOI", ""),
        "baslik_cr": " ".join(best.get("title") or []),
        "yayinevi_cr": (best.get("publisher") or "")[:60],
        "yil_cr": year,
        "doi_link": f'https://doi.org/{best.get("DOI", "")}' if best.get("DOI") else "",
        "benzerlik": round(best_score, 2),
    }


def main() -> None:
    out = []
    for ref in REFS:
        print(f"[{ref['id']}] {ref['baslik'][:60]}...")
        res = pubmed_verify(ref) if ref["tur"] == "dergi" else crossref_verify(ref)
        time.sleep(0.45)
        if res.get("durum") != "DOGRULANDI" and ref["tur"] == "dergi":
            cr = crossref_verify(ref)
            if cr.get("durum") == "DOGRULANDI":
                res = cr
            time.sleep(0.45)
        row = {**ref, **res}
        out.append(row)
        print(f"    -> {res.get('durum')} | PMID={res.get('pmid','')} | DOI={res.get('doi','')[:45]}")
    output = Path(__file__).resolve().parents[2] / "evaluation" / "literadent" / "referans_links.json"
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    ok = sum(1 for r in out if r.get("durum") == "DOGRULANDI")
    print(f"\nTOPLAM: {len(out)} | DOGRULANDI: {ok} | DIGER: {len(out) - ok}")


if __name__ == "__main__":
    main()
