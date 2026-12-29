#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
SEMANTİK BİLGİ TABANI KURUCU (dental-ai-v02)
============================================
Sahibin ~20.000+ bilgisini (dişhekimliği okul notu PDF'lerinden çıkarılan birimler +
LiteraDent hastalık/ilaç/referans kayıtları) TEK bir normalize edilmiş semantik depoda
birleştirir ve varlık bağlarıyla (hastalık ↔ ilaç ↔ uzmanlık ↔ konu) köprüler.

Girdi (specialists_knowledge/):
  - specialties/*/units.jsonl            774  küratörlü klinik birim (21 unit_kind)
  - specialties/*/units_full.jsonl     9.646  ham PDF bölüm çıkarımı (gürültü filtreli)
  - specialties/*/units_references.jsonl 8.263 literatür referansı (PMID'li)
  - specialties/*/units_* diğer          ~150 tedavi/resmî/yöntem referansları
  - literadent_references/hastalik_dizini.jsonl      2.114 hastalık kartı (PMID + kanıt)
  - literadent_references/hastalik_kunyeler.jsonl    3.678 künye
  - literadent_references/ilac_esleme.jsonl           2.227 ilaç kartı (INN, ATC, resmî belge)
  - literadent_references/hastalik_maddeler.jsonl      154 madde (kanıt cümleli)
  - literadent_references/hastalik_denetim_degisikleri.jsonl 153

Çıktı (dental_rag/semantic_kb/):
  - semantic_units.jsonl.gz   birleşik normalize edilmiş semantik birim deposu
  - entities.json.gz           hastalık/ilaç varlık kartları + köprüler
  - stats.json                 sayım ve kalite istatistikleri

Yöntem: tamamen deterministik (z-ai kotasına bağımlı değil).
"""
import gzip
import json
import re
import sys
import unicodedata
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

BASE = Path(__file__).resolve().parents[2]          # /home/z/my-project
REPO = BASE / "work" / "wt-kaggle"                  # dal: ai-motor/semantic-knowledge-20261229
SK = REPO / "specialists_knowledge"
OUT = REPO / "dental_rag" / "semantic_kb"

# --------------------------------------------------------------------------
# Türkçe normalizasyon — eşleştirmenin kalbi
# --------------------------------------------------------------------------
_TR_LOWER_MAP = str.maketrans("ABCÇDEFGĞHIİJKLMNOÖPRSŞTUÜVYZ", "abcçdefgğhıijklmnoöprsştuüvyz")

def norm_tr(s: str) -> str:
    """Türkçe-duyarlı küçük harf (İ→i, I→ı) + NFKC normalizasyonu."""
    if not s:
        return ""
    return unicodedata.normalize("NFC", s.translate(_TR_LOWER_MAP))

TOKEN_RE = re.compile(r"[a-zçğıöşü0-9]+", re.IGNORECASE)

_SUFFIXES = [
    "larımızdan", "lerimizden", "lanan", "lerinden", "larımız", "lerimiz",
    "ları", "leri", "ların", "lerin", "ında", "inde", "unda", "ünde",
    "dır", "dir", "dur", "dür", "tır", "tir", "tur", "tür",
    "dan", "den", "tan", "ten", "nun", "nün", "nın", "nin", "un", "ün", "ın", "in",
    "mız", "miz", "umuz", "ümüz", "nız", "niz", "unuz", "ünüz",
    "sınız", "siniz", "larız", "leriz",
    "yor", "acak", "ecek", "mış", "miş", "muş", "müş",
    "mı", "mi", "mu", "mü", "sı", "si", "su", "sü",
    "lar", "ler", "la", "le",
    "da", "de", "ta", "te",
    "a", "e", "ı", "i", "u", "ü",
    "m", "n",
]

def _stem(w: str) -> str:
    for _ in range(2):
        for suf in _SUFFIXES:
            if w.endswith(suf) and len(w) - len(suf) >= 4:
                w = w[: -len(suf)]
                break
    return w

def tokens(s: str):
    return [_stem(t) for t in TOKEN_RE.findall(norm_tr(s))]

# --------------------------------------------------------------------------
# Klinik rol eşlemesi — unit_kind → anlamsal rol (hangi soruya cevap verir)
# --------------------------------------------------------------------------
CLINICAL_ROLE = {
    "definition":            ("TANIM",         "nedir / ne demek"),
    "classification":         ("SINIFLAMA",     "hangi türleri var"),
    "etiology":               ("NEDEN",         "neden olur"),
    "pathogenesis":           ("PATOGENEZ",     "nasıl gelişir"),
    "clinical_finding":       ("BULGU",         "hangi belirtiler"),
    "diagnostic_method":      ("TEŞHİS",        "nasıl teşhis edilir"),
    "differential_diagnosis": ("AYIRICI TANI",  "neyden ayırt edilir"),
    "treatment":              ("TEDAVİ",        "nasıl tedavi edilir"),
    "treatment_stage":        ("TEDAVİ AŞAMASI","tedavinin adımları"),
    "technique":              ("TEKNİK",        "nasıl uygulanır"),
    "material":               ("MATERYAL",      "hangi malzeme kullanılır"),
    "indication":             ("ENDİKASYON",    "ne zaman uygulanır"),
    "contraindication":       ("KONTRENDİKASYON","ne zaman uygulanmaz"),
    "advantage":              ("AVANTAJ",       "avantajları neler"),
    "disadvantage":           ("DEZAVANTAJ",    "dezavantajları neler"),
    "complication":           ("KOMPLİKASYON",  "riskleri neler"),
    "decision_rule":          ("KARAR KURALI",  "hangi koşulda hangi karar"),
    "reference_value":        ("REFERANS DEĞER","hangi sayısal değerler"),
    "prognosis":              ("PROGNOZ",       "sonuç nasıl olur"),
    "exception":              ("İSTİNA",        "hangisi hariç"),
    "note_section":           ("NOT",           "ders notu bölümü"),
    "reference":              ("KAYNAK",        "literatür dayanağı"),
    "evidence_claim":         ("KANIT İDDİASI", "dayanaklı klinik iddia"),
}

# --------------------------------------------------------------------------
def iter_jsonl(path: Path):
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if line:
                try:
                    yield json.loads(line)
                except json.JSONDecodeError:
                    continue

def is_noise(st: str, dt: str) -> bool:
    """Ham PDF bölümünde başlık-tekrarı / sayfa gürültüsü tespiti."""
    st, dt = st.strip(), dt.strip()
    if not st and not dt:
        return True
    if len(st) <= 25 and (len(dt) < 30 or dt.upper() == st.upper()):
        return True
    return False

def build():
    OUT.mkdir(parents=True, exist_ok=True)
    units_out = []
    stats = {
        "generated_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "by_corpus": Counter(),
        "by_specialty": Counter(),
        "by_role": Counter(),
        "noise_dropped": 0,
        "pmid_links": 0,
    }

    # ---- 1) UZMANLIK BİRİMLERİ (units*.jsonl) ----------------------------
    role_of_specialty_files = {
        "units.jsonl": "curated",
        "units_full.jsonl": "full",
        "units_references.jsonl": "references",
        "units_tedavi_referansi.jsonl": "treatment_reference",
        "units_official.jsonl": "official",
        "units_yontem.jsonl": "method",
        "units_tedavi.jsonl": "treatment",
    }
    seen = set()  # (specialty, topic, statement, details) tekilleştirme
    for spec_dir in sorted((SK / "specialties").iterdir()):
        if not spec_dir.is_dir():
            continue
        specialty = spec_dir.name
        for fname, corpus in role_of_specialty_files.items():
            fpath = spec_dir / fname
            if not fpath.exists():
                continue
            for rec in iter_jsonl(fpath):
                st = (rec.get("statement") or "").strip()
                dt = (rec.get("details") or "").strip()
                if corpus == "full" and is_noise(st, dt):
                    stats["noise_dropped"] += 1
                    continue
                key = (specialty, rec.get("topic", ""), st, dt[:200])
                if key in seen:
                    continue
                seen.add(key)
                kind = rec.get("unit_kind") or "note_section"
                role, role_desc = CLINICAL_ROLE.get(kind, ("NOT", "genel"))
                uid = f"U{len(units_out)+1:05d}"
                units_out.append({
                    "uid": uid,
                    "corpus": corpus,
                    "specialty": specialty,
                    "topic": rec.get("topic", ""),
                    "subtopic": rec.get("subtopic", ""),
                    "unit_kind": kind,
                    "role": role,             # anlamsal klinik rol
                    "role_desc": role_desc,   # hangi soruya cevap verir
                    "statement": st,
                    "details": dt,
                    "source_file": rec.get("source_file", ""),
                    "source_page": rec.get("source_page"),
                })
                stats["by_corpus"][corpus] += 1
                stats["by_specialty"][specialty] += 1
                stats["by_role"][role] += 1

    # ---- 2) LITERADENT HASTALIK/İLAÇ VARLIK KARTLARI ---------------------
    entities = {"diseases": [], "drugs": [], "bridges": []}
    for rec in iter_jsonl(SK / "literadent_references" / "hastalik_dizini.jsonl"):
        pmids = []
        for k in rec.get("kaynaklar", []) or []:
            if k.get("pmid"):
                pmids.append(k["pmid"])
                stats["pmid_links"] += 1
        entities["diseases"].append({
            "name": rec.get("kayit", ""),
            "group": rec.get("grup", ""),
            "evidence_level": rec.get("kanit_duzeyi", ""),
            "pmids": pmids,
            "claim_modules": rec.get("kilavuz_iddialari", []),
        })
    for rec in iter_jsonl(SK / "literadent_references" / "ilac_esleme.jsonl"):
        entities["drugs"].append({
            "name": rec.get("ilac", ""),
            "inn": rec.get("etkin_madde", ""),
            "atc": rec.get("atc", ""),
            "official_docs": rec.get("resmi_belge", ""),
            "guideline_sources": rec.get("kilavuz_kaynaklari", []),
        })

    # ---- 3) KÖPRÜLER: birim metinlerinde varlık adı geçişi ---------------
    # (gerçek anlamsal bağ: okul notunda geçen hastalık/ilaç adı →
    #  PMID/ATC kanıt kartına bağlanır — başlık eşleştirmesi DEĞİL)
    #
    # AYIRT EDİCİLİK KURALI (yanlış köprü önleme):
    #   - token blok listesi: genel Türkçe/klinik kelimeler (yumuşak, protein, ...)
    #   - korpus belge sıklığı < %0.5 olmalı (yüzlerce birimde geçen kelime
    #     "ilaç adı" olamaz)
    #   - çok tokenli adlarda ilk (etkin madde) token eşleşmeli
    BLOCK = {
        "yumuşak", "protein", "beslenme", "vitamin", "hasta", "tedavi", "agiz", "dis",
        "kan", "krem", "merhem", "asi", "plazma", "suyu", "yagi", "beyaz", "yapa",
        "parafin", "normal", "takviye", "konsantresi", "glukonat", "karisim",
        "toplu", "sistem", "kullanim", "uygulama", "klinik", "hastalik", "sendrom",
        "tedavisi", "kronik", "akut", "turleri", "cesitli", "diger", "olarak",
        # dozaj/katıyon taşıyıcıları — yüzlerce ilaç adında geçer, ilaç adı değildir
        "sodyum", "potasyum", "kalsiyum", "alüminyum", "magnezyum", "demir",
        "çinko", "hidrojen", "karbon", "serum", "klorür", "klorur", "sülfat",
        "sulfat", "asetat", "sitrat", "fosfat", "nitrat", "karbonat", "bikarbonat",
        "oksit", "donmuş", "kaynaklı", "ilişkili", "bağlı", "taze", "eski",
        "yeni", "oral", "dental", "jeneralize", "lokalize", "primer", "sekonder",
        # çap-anlamli kelimeler: dişte cihaz, ilaçta dozaj formu / genel sıfat
        "implant", "enjeksiyon", "reversibl", "ireversibl", "kronolojik",
    }
    unit_tok_sets = [set(tokens(u["statement"] + " " + u["details"])) for u in units_out]
    token_df = Counter()
    for ts in unit_tok_sets:
        for t in ts:
            token_df[t] += 1
    n_units = max(len(units_out), 1)

    def distinctive(t: str) -> bool:
        return (
            len(t) >= 7
            and t not in BLOCK
            and token_df.get(t, 0) / n_units < 0.005
        )

    drug_lookup = {}
    for i, d in enumerate(entities["drugs"]):
        name_toks = tokens(d["name"])
        inn_toks = tokens(d["inn"])
        if len(name_toks) >= 2:
            # çok tokenli adlarda ilk token genelde katyon/taşıyıcı (Sodyum..., Alüminyum...)
            # → ayırt edici olan kuyruk ve INN (etkin madde) tokenleri kullanılır
            cand = name_toks[1:] + inn_toks
        else:
            cand = name_toks + inn_toks
        for t in set(cand):
            if distinctive(t):
                drug_lookup.setdefault(t, []).append(i)
    dis_lookup = {}
    for i, d in enumerate(entities["diseases"]):
        cand = tokens(d["name"])
        for t in set(cand):
            if distinctive(t):
                dis_lookup.setdefault(t, []).append(i)

    bridged_units = 0
    for idx, u in enumerate(units_out):
        text_tokens = unit_tok_sets[idx]
        drug_hits, dis_hits = set(), set()
        for t in text_tokens:
            if t in drug_lookup:
                drug_hits.update(drug_lookup[t][:4])
            if t in dis_lookup:
                dis_hits.update(dis_lookup[t][:4])
        if drug_hits or dis_hits:
            u["drug_links"] = [entities["drugs"][i]["name"] for i in sorted(drug_hits)][:6]
            u["disease_links"] = [entities["diseases"][i]["name"] for i in sorted(dis_hits)][:6]
            bridged_units += 1
            for i in sorted(drug_hits)[:4]:
                entities["bridges"].append({"unit": u["uid"], "entity_type": "drug", "entity": entities["drugs"][i]["name"]})
            for i in sorted(dis_hits)[:4]:
                entities["bridges"].append({"unit": u["uid"], "entity_type": "disease", "entity": entities["diseases"][i]["name"]})

    # ---- 4) KANIT MADDELERİ (hastalık_maddeler) --------------------------
    for rec in iter_jsonl(SK / "literadent_references" / "hastalik_maddeler.jsonl"):
        uid = f"U{len(units_out)+1:05d}"
        cites = "; ".join(
            ((c.get("yazarlar", "") or "")[:80] + (" — " + str(c["yil"]) if c.get("yil") else ""))
            for c in (rec.get("atiflar") or [])[:2]
        )
        units_out.append({
            "uid": uid, "corpus": "evidence_claim", "specialty": "general",
            "topic": rec.get("madde_id", ""), "subtopic": "",
            "unit_kind": "evidence_claim", "role": "KANIT İDDİASI", "role_desc": "dayanaklı klinik iddia",
            "statement": rec.get("iddia", ""), "details": cites,
            "source_file": "literadent.com/hastalik-maddeler", "source_page": None,
        })
        stats["by_corpus"]["evidence_claim"] += 1
        stats["by_role"]["KANIT İDDİASI"] += 1

    stats["total_units"] = len(units_out)
    stats["total_diseases"] = len(entities["diseases"])
    stats["total_drugs"] = len(entities["drugs"])
    stats["total_bridges"] = len(entities["bridges"])
    stats["bridged_units"] = bridged_units

    # ---- 5) YAZ ------------------------------------------------------------------------
    with gzip.open(OUT / "semantic_units.jsonl.gz", "wt", encoding="utf-8") as fh:
        for u in units_out:
            fh.write(json.dumps(u, ensure_ascii=False) + "\n")
    with gzip.open(OUT / "entities.json.gz", "wt", encoding="utf-8") as fh:
        json.dump(entities, fh, ensure_ascii=False)
    stats["by_corpus"] = dict(stats["by_corpus"])
    stats["by_specialty"] = dict(stats["by_specialty"])
    stats["by_role"] = dict(stats["by_role"])
    (OUT / "stats.json").write_text(json.dumps(stats, ensure_ascii=False, indent=2), encoding="utf-8")

    print(json.dumps(stats, ensure_ascii=False, indent=2)[:3500])
    print(f"\nOK: {OUT/'semantic_units.jsonl.gz'}")
    return 0

if __name__ == "__main__":
    sys.exit(build())
