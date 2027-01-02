# -*- coding: utf-8 -*-
"""Klinik akıl yürütme katmanı — soruyu ANLAR, kanıta dayalı yapılandırılmış cevap kurar.

Nasıl çalışır (başlık eşleştirmesi DEĞİL):
  1. NİYET tespiti: "hangi ilaç", "ne zaman uygulanır", "nedir", "riskleri"...
     → hangi klinik rolün (TANIM/ENDİKASYON/KONTRENDİKASYON/...) aranacağını söyler
  2. UZMANLIK tespiti: sorgudaki uzmanlık sinyalleri (protez, kanal, dişeti...)
  3. BM25 + rol filtresiyle GERÇEK İÇERİK üzerinden erişim (18.371 birim)
  4. Varlık köprüleri: geçen hastalık/ilaç adları → PMID/ATC kanıt kartları
  5. Cevabı klinik mantık sırasıyla kurar: TANIM → ENDİKASYON → KONTRENDİKASYON
     → TEDAVİ → İLAÇ/MATERYAL → RİSK → kaynaklar

Çıktı hem insan okunur metin hem de yapı (dict) olarak döner; LLM katmanı
(kota açıkken) bu yapıyı polisaj için kullanabilir — ama mantık burada kurulur.
"""
from __future__ import annotations

import re
from collections import Counter, defaultdict
from typing import Callable

from .store import SemanticKB, norm_tr, tokens

# --------------------------------------------------------------------------
# Uzmanlık sinyal sözlüğü (sorgu → uzmanlık)
# --------------------------------------------------------------------------
SPECIALTY_SIGNALS: dict[str, set[str]] = {
    "prosthodontics": {"protez", "protetik", "kron", "köprü", "kopru", "abutment", "overdenture",
                       "ferrule", "post", "kappa", "iskelet", "tam protez", "gerodonti",
                       "maksillofasiyal", "obturator", "kaide"},
    "orthodontics": {"ortodonti", "teleröntgen", "telerontgen", "sefalometrik", "braket", "tel",
                     "retainer", "maloklüzyon", "malokluzyon", "çapraşıklık", "caprasilik",
                     "kanin", "sürme", "surme", "ankiloz", "distalizasyon"},
    "endodontics": {"endodonti", "kanal", "pulpa", "pulpit", "apeks", "apikal", "nekroz",
                    "vitalite", "kuafaj", "pulpektomi", "rezorpsiyon", "obtürasyon",
                    "obturation", "apikoektomi", "trı", "trepanasyon", "kalsiyum hidroksit"},
    "periodontology": {"periodontoloji", "dişeti", "diseti", "gingiv", "periodontit", "cep",
                       "srp", "küretaj", "kuretaj", "greft", "kemik tozu", "enamel", "mine",
                       "attachment", "atama", "furkasyon", "mobilit"},
    "restorative": {"restoratif", "kompozit", "amalgam", "kavite", "çürük", "curuk",
                    "inley", "onley", "cam iyonomer", "bonding", "asit", "rezin", "sdf"},
    "oral_surgery": {"cerrahi", "çekim", "cekim", "gömülü", "gomulu", "üçüncü molar", "impaksiyon",
                     "biyopsi", "osteotomi", "mronj", "travma", "fraktür", "fraktur", "flep"},
    "implantology": {"implant", "implantoloji", "osseointegrasyon", "abutment", "vida",
                     "greft", "sinüs", "sinus", "bone", "bas", "stability"},
    "pedodontics": {"çocuk", "cocuk", "süt dişi", "sut disi", "pedodonti", "milk", "fissür",
                    "fissur", "çürük", "sdf", "davranış", "davranis", "hipomineralizasyon"},
    "oral_pathology": {"patoloji", "kist", "tümör", "tumor", "lezyon", "displazi", "lökoplaki",
                       "lokoplaki", "eritroplaki", "mukozit", "ülser", "ulser", "amalgam dövmesi"},
    "oral_diagnosis_radiology": {"radyoloji", "röntgen", "rontgen", "panoramik", "periapikal",
                                 "cbct", "radyograf", "görüntüleme", "goruntuleme", "tanı", "tani"},
    "pharmacology": {"ilaç", "ilac", "antibiyotik", "analjezik", "anestezi", "sedasyon",
                     "amoksisilin", "ibuprofen", "parasetamol", "klindamisin", "metronidazol",
                     "reçete", "recete", "doz", "etkileşim", "etkilesim", "endikasyon"},
    "dental_anesthesiology": {"anestezi", "blok", "inferior alveolar", "-artikain", "lidokain",
                              "prilokain", "mepivakain", "adrenalin", "vazokonstriktör"},
    "laser_dentistry": {"lazer", "erbium", "diode", "er:ydag", "nd:yag"},
    "occlusion": {"oklüzyon", "okluzyon", "tırmalama", "tirmalama", "bruxism", "bruksizm",
                  "santül", "artikülasyon", "artikulasyon", "kapanış", "kapanis", "mikroestetik"},
    "public_health": {"halk sağlığı", "halk sagligi", "epidemiyoloji", "flor", "screening",
                      "tarama", "uhc", "eğitim", "egitim"},
    "forensic_dentistry": {"adli", "identification", "kimlendirme", "yaş tayini", "yas tayini"},
    "emergency_first_aid": {"acil", "first aid", "yeniden canlandırma", "anafilaksi", "kanama"},
    "surgical_disease": {"tükürük", "tukuruk", "salivary", "tmj", "tme", "eklem", "parotis",
                        "submandibüler", "submandibuler", "taş", "tas", "sialolit"},
    "dental_materials": {"materyal", "malzeme", "alaşım", "alasim", "seramik", "zirkonyum",
                        "porsele", "pvsk", "aljinat", "silikon", "döküm", "dokum"},
}

# --------------------------------------------------------------------------
# Niyet (soru tipi) → klinik rol + rolün terimleri
# --------------------------------------------------------------------------
INTENTS: dict[str, dict] = {
    "definition": {
        "signals": {"nedir", "ne demek", "tanımı", "tanim", "ne anlama", "açıkla", "acikla",
                    "what is", "tanımla"},
        "role": "TANIM", "label": "Tanım",
    },
    "indication": {
        "signals": {"endikasyon", "hangi durumlarda", "ne zaman uygulanır", "ne zaman yapılır",
                    "kimlerde", "hangi hastada", "hangi vakada", "ne zaman kullanılır"},
        "role": "ENDİKASYON", "label": "Endikasyonlar (ne zaman uygulanır)",
    },
    "contraindication": {
        "signals": {"kontrendikasyon", "ne zaman uygulanmaz", "kimlerde yapılmaz", "sakınca",
                    "yasak", "riskli hasta", "hangi durumlarda yapılmaz"},
        "role": "KONTRENDİKASYON", "label": "Kontrendikasyonlar (ne zaman uygulanmaz)",
    },
    "treatment": {
        "signals": {"tedavi", "nasıl tedavi", "nasil tedavi", "tedavisi nedir", "yapılır",
                    "uygulama", "protokol"},
        "role": "TEDAVİ", "label": "Tedavi",
    },
    "technique": {
        "signals": {"nasıl yapılır", "nasil yapilir", "teknik", "adım", "adim", "aşama", "asama",
                    "nasıl uygulanır", "yöntem", "yontem"},
        "role": "TEKNİK", "label": "Teknik / uygulama",
    },
    "drug": {
        "signals": {"hangi ilaç", "hangi ilac", "ilaç", "ilac", "antibiyotik", "analjezik",
                    "verilir mi", "reçete", "recete", "profilaksi", "doz", "mg",
                    "ne için kullanılır", "ne için verilir", "hangi antibiyotik"},
        "role": None, "label": "İlaç / farmakoloji",
    },
    "material": {
        "signals": {"hangi malzeme", "materyal", "malzeme", "hangi madde", "neyden yapılır",
                    "ağız içi", "agiz ici", "kullanılan materyal"},
        "role": "MATERYAL", "label": "Materyaller",
    },
    "diagnosis": {
        "signals": {"teşhis", "teshis", "tanı konur", "tani konur", "nasıl anlaşılır",
                    "nasıl anlasilir", "bulgu", "belirti", "semptom"},
        "role": "TEŞHİS", "label": "Teşhis",
    },
    "complication": {
        "signals": {"komplikasyon", "risk", "yan etki", "zarar", "sorun", "başarısızlık",
                    "basarisizlik", "dikkat"},
        "role": "KOMPLİKASYON", "label": "Riskler / komplikasyonlar",
    },
    "advantage": {
        "signals": {"avantaj", "artısı", "fayda", "neden tercih", "hangisi daha iyi"},
        "role": "AVANTAJ", "label": "Avantajlar",
    },
    "mechanism": {
        "signals": {"neden olur", "mekanizma", "patogenez", "nasıl gelişir", "etiyoloji",
                    "köken", "koken"},
        "role": "NEDEN", "label": "Etiyoloji / mekanizma",
    },
    "overview": {"signals": set(), "role": None, "label": "Genel bakış"},
}

# Cevabın klinik mantık sırası
ANSWER_ORDER = [
    ("definition", "TANIM"), ("mechanism", "NEDEN"), ("diagnosis", "TEŞHİS"),
    ("indication", "ENDİKASYON"), ("contraindication", "KONTRENDİKASYON"),
    ("treatment", "TEDAVİ"), ("technique", "TEKNİK"), ("material", "MATERYAL"),
    ("advantage", "AVANTAJ"), ("complication", "KOMPLİKASYON"),
]

SPECIALTY_TR = {
    "prosthodontics": "Protetik Diş Tedavisi", "orthodontics": "Ortodonti",
    "endodontics": "Endodonti", "periodontology": "Periodontoloji",
    "restorative": "Restoratif Diş Tedavisi", "oral_surgery": "Ağız Cerrahisi",
    "implantology": "İmplantoloji", "pedodontics": "Pedodonti",
    "oral_pathology": "Ağız Patolojisi", "oral_diagnosis_radiology": "Ağız Tanı ve Radyoloji",
    "pharmacology": "Farmakoloji", "dental_anesthesiology": "Diş Anesteziyoloji",
    "laser_dentistry": "Lazer Diş Hekimliği", "occlusion": "Oklüzyon",
    "public_health": "Halk Sağlığı", "forensic_dentistry": "Adli Diş Hekimliği",
    "emergency_first_aid": "Acil Yardım", "surgical_disease": "Cerrahi Hastalıkları",
    "dental_materials": "Diş Hekimliği Malzemeleri", "general": "Genel",
}

# --------------------------------------------------------------------------
def detect_specialties(query: str) -> list[str]:
    q = set(tokens(query))
    hits = []
    for spec, sigs in SPECIALTY_SIGNALS.items():
        # sinyaller de aynı stemmer'dan geçer (sorgu tarafıyla tutarlı)
        sig_stemmed = {t for sig in sigs for t in tokens(sig)}
        overlap = q & sig_stemmed
        if overlap:
            hits.append((len(overlap), spec))
    hits.sort(reverse=True)
    return [s for _, s in hits[:2]] or ["general"]

def detect_intents(query: str) -> list[str]:
    q = norm_tr(query)
    qtok = set(tokens(query))
    hits = []
    for name, spec in INTENTS.items():
        for sig in spec["signals"]:
            if " " in sig:
                if sig in q:
                    hits.append(name)
                    break
            elif sig in qtok or any(t == sig or t.startswith(sig) for t in qtok):
                hits.append(name)
                break
    if not hits:
        hits = ["overview"]
    return hits

def _clip(s: str, n: int = 320) -> str:
    s = (s or "").strip().replace("\n", " ")
    return s if len(s) <= n else s[:n].rsplit(" ", 1)[0] + "…"

def _display(u: dict) -> tuple[str, str]:
    """Zayıf başlık (numara/kısa başlık) içeren kayıtlar için konu başlığından
    anlamlı görüntü üretir. Gerçek içerik asla değiştirilmez."""
    st = (u.get("statement") or "").strip()
    if len(st) <= 4 or st.replace(".", "").isdigit():
        dt = _clip(u.get("details") or "", 300)
        return (f"[{u.get('topic') or u.get('specialty')}] {dt[:150]}", dt[150:] if len(dt) > 150 else "")
    return st, _clip(u.get("details") or "")

# --------------------------------------------------------------------------
class ClinicalReasoner:
    """Soru anlama + kanıt erişimi + yapılandırılmış klinik cevap."""

    def __init__(self, kb: SemanticKB | None = None):
        self.kb = kb or SemanticKB()

    # ---- yapı taşları ------------------------------------------------------
    def units_by_role(self, query: str, specialties: list[str], role: str,
                      top_k: int = 4) -> list[dict]:
        """Rol filtreli arama — KADEMELİ GEVŞETME, tüm katmanlar birleşik puanlanır:
          T1 (+3): uzmanlık + rol        T2 (+2): uzmanlık (rol serbest)
          T3 (+1): tüm korpus + rol      T4 (+0): tüm korpus (rol serbest)
        Böylece 'implant endikasyonu' gibi sorular ilgili uzmanlıkların (cerrahi,
        protez) gerçek içeriğine düşerken endikasyon-rollu birimler de öne çıkar.
        İçerik yoksa yok denir — uydurulmaz."""
        def pool(specialty=None, role=None, top=None):
            return {u["uid"]: (u, s) for u, s in self.kb.search(
                query, top_k=top or top_k, specialty=specialty, role=role)
                if u["corpus"] != "references"}

        cands: dict[str, tuple[float, dict]] = {}

        def add(poolmap, bonus):
            for uid, (u, s) in poolmap.items():
                prev = cands.get(uid)
                sc = s + bonus + (0.4 if u["role"] == role else 0.0)
                if prev is None or sc > prev[0]:
                    cands[uid] = (sc, u)
        for s in specialties:
            add(pool(specialty=s, role=role), 3.0)
        for s in specialties:
            add(pool(specialty=s), 2.0)
        add(pool(role=role), 1.0)
        add(pool(), 0.0)

        best = sorted(cands.values(), key=lambda x: -x[0])
        out, seen_stmt = [], set()
        for _, u in best:
            k = u["statement"][:80]
            if k in seen_stmt:
                continue
            seen_stmt.add(k)
            out.append(u)
            if len(out) >= top_k:
                break
        return out

    def drug_evidence(self, query: str, specialties: list[str]) -> list[dict]:
        """'Hangi ilaç' soruları — dürüst kademeli arama:
        1) sorulan uzmanlıkta GERÇEKTEN ilaç bağlantılı birimler (hepsi değerli,
           az sayıdalarsa bu korpusun gerçeğidir ve gösterilir)
        2) uzmanlık bağlam kelimesi (protez, kanal, implant...) geçen farmakoloji birimleri
        3) hâlâ boşsa: dişhekimliğinde en sık kullanılan ilaç sınıfları
        Uzmanlıkta ilaç içeriği sınırlıysa cevapta açıkça söylenir."""
        qtok = set(tokens(query))
        spec_ctx = set()
        for s in specialties:
            spec_ctx |= SPECIALTY_SIGNALS.get(s, set())
        # bağlam uzmanlıkları: farmakoloji DEĞİL (o bilgi kaynağıdır, bağlam değil)
        ctx_specs = [s for s in specialties if s != "pharmacology"] or ["pharmacology"]

        # TİER 0 — varlık köprüsü: sorguda adı geçen ilacın bağlı olduğu birimler
        tier0: list[tuple[float, dict]] = []
        for name in self._entities_in(query):
            for u in self.kb.entity_units(name, top_k=6):
                if u["corpus"] != "references":
                    tier0.append((10.0, u))
        if tier0:
            return [u for _, u in sorted(tier0, key=lambda x: -x[0])[:5]]

        tier1: list[tuple[float, dict]] = []
        score_map = {}
        for spec in ctx_specs:
            for u, s in self.kb.search(query, top_k=60, specialty=spec):
                score_map[u["uid"]] = s
        for u in self.kb.units:
            if u["specialty"] not in ctx_specs or not u.get("drug_links"):
                continue
            if u["corpus"] == "references":
                continue
            from .store import QUERY_STOP
            qtok_real = {t for t in qtok if t not in QUERY_STOP}
            overlap = len(qtok_real & set(tokens(u["statement"] + " " + u["details"] + " " + u["topic"])))
            tier1.append((3.0 * overlap + score_map.get(u["uid"], 0.0), u))

        tier1.sort(key=lambda x: -x[0])
        tier1 = [u for _, u in tier1[:5]]

        tier2: list[tuple[float, dict]] = []
        for u, s in self.kb.search(query, top_k=30, specialty="pharmacology"):
            if not u.get("drug_links") or u["corpus"] == "references":
                continue
            text = set(tokens(u["statement"] + " " + u["details"] + " " + u["topic"]))
            ctx_overlap = len(text & spec_ctx)
            if ctx_overlap:
                tier2.append((s + ctx_overlap, u))
        tier2.sort(key=lambda x: -x[0])

        seen, out = set(), []
        for u in tier1 + [u for _, u in tier2]:
            if u["uid"] in seen:
                continue
            seen.add(u["uid"])
            out.append(u)
            if len(out) >= 7:
                break
        return out

    # ---- ana giriş ---------------------------------------------------------
    def answer(self, query: str) -> dict:
        specialties = detect_specialties(query)
        intents = detect_intents(query)
        primary_intent = intents[0]

        sections = []
        used_uids: set[str] = set()

        # 1) Niyete göre rol bazlı bölümler
        wanted_roles: list[tuple[str, str]] = []
        if primary_intent == "drug":
            wanted_roles = [("drug", "İLAÇLAR")]
        elif primary_intent == "overview":
            wanted_roles = ANSWER_ORDER
        else:
            wanted_roles = [i for i in ANSWER_ORDER if i[0] in intents]
            if not wanted_roles:
                wanted_roles = [("definition", "TANIM")]
            if primary_intent == "indication":
                wanted_roles = [("indication", "ENDİKASYON"), ("contraindication", "KONTRENDİKASYON"), ("treatment", "TEDAVİ")]

        for intent_key, role in wanted_roles:
            if role == "İLAÇLAR":
                units = self.drug_evidence(query, specialties)
            else:
                units = self.units_by_role(query, specialties, role)
            units = [u for u in units if u["uid"] not in used_uids]
            if not units:
                continue
            for u in units:
                used_uids.add(u["uid"])
            label = INTENTS.get(intent_key, {}).get("label", role)
            if role == "İLAÇLAR" and units:
                in_spec = [u for u in units if u["specialty"] in specialties]
                if not in_spec:
                    label += f" — {SPECIALTY_TR.get(specialties[0], specialties[0])} notlarında ilaç içeriği sınırlı; ilgili farmakoloji bilgisi:"
            sections.append({
                "role": role,
                "title": label,
                "units": [
                    dict(
                        zip(("statement", "details"), _display(u)),
                        topic=u["topic"],
                        specialty=u["specialty"],
                        source=(u.get("source_file") or "")[:120],
                        page=u.get("source_page"),
                        drug_links=u.get("drug_links", []),
                        disease_links=u.get("disease_links", []),
                    )
                    for u in units
                ],
            })

        # 2) Varlık kartları: sorguda/kayıtlarda geçen somut ilaç/hastalık
        entity_cards = []
        for name in self._entities_in(query):
            d = self.kb.drug(name)
            if d and not any(c["name"] == d["name"] for c in entity_cards):
                entity_cards.append({"type": "ilaç", **d})
            h = self.kb.disease(name)
            if h and not any(c["name"] == h["name"] for c in entity_cards):
                entity_cards.append({"type": "hastalık", **h})

        # 3) Genel içerik erişimi (hiçbir bölüm bulunamadıysa dürüst yedek)
        if not sections:
            for u, _ in self.kb.search(query, top_k=8):
                if u["corpus"] == "references":
                    continue
                used_uids.add(u["uid"])
                sections.append({
                    "role": "NOT", "title": "İlgili bilgi",
                    "units": [
                        dict(zip(("statement", "details"), _display(u)),
                             topic=u["topic"], specialty=u["specialty"],
                             source=(u.get("source_file") or "")[:120], page=u.get("source_page"),
                             drug_links=u.get("drug_links", []),
                             disease_links=u.get("disease_links", []))
                    ],
                })
                break

        return {
            "query": query,
            "specialties": specialties,
            "specialties_tr": [SPECIALTY_TR.get(s, s) for s in specialties],
            "intent": primary_intent,
            "intent_label": INTENTS[primary_intent]["label"],
            "sections": sections,
            "entity_cards": entity_cards[:4],
            "n_units_used": len(used_uids),
            "corpus_stats": {
                "total_units": self.kb.stats["total_units"],
                "total_diseases": self.kb.stats["total_diseases"],
                "total_drugs": self.kb.stats["total_drugs"],
            },
        }

    def _entities_in(self, query: str) -> list[str]:
        q = norm_tr(query)
        names = []
        for d in self.kb.entities["drugs"]:
            if d["name"] and norm_tr(d["name"]) in q:
                names.append(d["name"])
        for d in self.kb.entities["diseases"]:
            if d["name"] and norm_tr(d["name"]) in q:
                names.append(d["name"])
        return names

    # ---- metin çıktısı -------------------------------------------------------
    def render(self, query: str) -> str:
        a = self.answer(query)
        lines = []
        lines.append(f"SORU: {a['query']}")
        lines.append(f"Anlaşılan uzmanlık: {', '.join(a['specialties_tr'])} | "
                     f"Soru tipi: {a['intent_label']}")
        lines.append("")
        for sec in a["sections"]:
            lines.append(f"▸ {sec['title'].upper()}")
            for u in sec["units"]:
                lines.append(f"  • {u['statement']}")
                if u["details"]:
                    lines.append(f"    {u['details']}")
                src = f"    Kaynak: {u['specialty']} — {u['topic']}"
                if u["page"]:
                    src += f", s.{u['page']}"
                lines.append(src)
                if u["drug_links"]:
                    lines.append(f"    Bağlı ilaç kartları: {', '.join(u['drug_links'][:3])}")
                if u["disease_links"]:
                    lines.append(f"    Bağlı hastalık kartları: {', '.join(u['disease_links'][:3])}")
            lines.append("")
        for c in a["entity_cards"]:
            if c["type"] == "ilaç":
                lines.append(f"💊 {c['name']} — ATC: {c['atc']} | {c['official_docs'][:80]}")
            else:
                pm = ", ".join(str(p) for p in c.get("pmids", [])[:3])
                lines.append(f"🩺 {c['name']} — kanıt: {c['evidence_level']}"
                             + (f" | PMID: {pm}" if pm else ""))
        lines.append("")
        lines.append(f"[{a['n_units_used']} birim kullanıldı — depo: "
                     f"{a['corpus_stats']['total_units']} birim, "
                     f"{a['corpus_stats']['total_diseases']} hastalık kartı, "
                     f"{a['corpus_stats']['total_drugs']} ilaç kartı]")
        return "\n".join(lines)


if __name__ == "__main__":
    import sys
    r = ClinicalReasoner()
    for q in sys.argv[1:]:
        print("=" * 78)
        print(r.render(q))
        print()
