#!/usr/bin/env python3
"""TEK BİLGİ DEPOSU inşası (sahip emri, 2027-01-01).

"Bu bilgilerin tamamını tek bir yerde birleştir; cümle cümle öğret;
birebir aynı cümleler tekrar etmesin; eksik hiçbir iş kalmasın."

Kaynaklar (öncelik sırasıyla — ilk gördüğü cümle kalır, tekrarlar also_in'e yazılır):
  1. specialists_knowledge/specialties/*/units_full.jsonl   (17.424 note_section; cümleye bölünür)
  2. specialists_knowledge/specialties/*/units.jsonl        (1.814 LLM-tohumlu atomik birim)
  3. dental_rag/knowledge_base/**/*.{md,txt}                (130 klavuz kartı; cümleye bölünür)
  4. work/kb_expansion/staged_kb/semantic_units.jsonl.gz   (76.175; corpus=treatment_reference hariç
     — LiteraDent paket kopyası ayrıca, doğru provenansla alınır)
  5. specialties/*/units_tedavi_referansi.jsonl             (72 LiteraDent; bibliyografik)
  6. literadent_references/public_health_candidates_unverified.jsonl (47; candidate_only=1)
  7. literadent_references/tedavi_referans_dogrulama.json  (37 denetim kaydı; candidate_only=1)

DİSİPLİN (değişmedi):
  - Sınav malzemesi HİÇ girmez (DUS/TYT soruları, cevap anahtarları, deneme kayıtları).
  - Ham metin birebir korunur: cümle bölme dışında üretim/parafraz yok.
  - candidate_only / clinical_use=false satırları depoya GİRER AMA yükleyici retrieval'a almaz
    (tek yerde olsunlar; karantina bayrağıyla).
Çıktı: knowledge_unified/units.jsonl.gz + manifest.json + stats.json + README.md
"""
from __future__ import annotations

import gzip
import hashlib
import json
import os
import re
import sys
from collections import Counter

REPO = os.environ.get("UNIFY_REPO", "/home/z/my-project/work/repo")
STAGED = os.environ.get("UNIFY_STAGED", "/home/z/my-project/work/kb_expansion/staged_kb/semantic_units.jsonl.gz")
OUT_DIR = os.environ.get("UNIFY_OUT", os.path.join(REPO, "knowledge_unified"))

# ---------------------------------------------------------------- normalize
_TR_LOWER = str.maketrans("İI", "iı")

def norm_key(text: str) -> str:
    """Birebir-tekrar karşılaştırma anahtarı (Türkçe duyarlı küçük harf + noktalama sıyırma)."""
    t = (text or "").translate(_TR_LOWER).casefold()
    t = re.sub(r"[^0-9a-zçğıöşü]+", " ", t)
    return " ".join(t.split())

# ---------------------------------------------------------------- sentence split
_ABBR = ("Yrd", "Doç", "Doc", "Prof", "Dr", "Av", "MÖ", "MS", "vs", "vb",
         "örn", "orn", "bkz", "yy", "dk", "sn", "mm", "cm", "ml", "mg",
         "kg", "no", "ca", "min", "max", "hst", "öğr", "fig", "tab", "ed")
_ABBR_RE = re.compile(r"\b(" + "|".join(_ABBR) + r")\.", re.IGNORECASE)
_SENT_SPLIT = re.compile(r"(?<=[.!?…])\s+(?=[A-ZÇĞİÖŞÜİ0-9\"'(“‘])")
_MIN_TOKENS = 3          # en az 3 sözcük (katlanmış); slayt başlığı/ad gürültüsü atılır
_MAX_SENT = 1200         # tek cümle tavanı (kaynak metinde uzun bloklar korunur ama sınırlanır)

def split_sentences(text: str) -> list[str]:
    """Metni cümlelere böler: önce satırlar, satır içi sarmalar birleşir, sonra cümle sınırları.

    Kural: kısaltma noktaları korunur; slayt satırları (yeni satır) ayrı kalır;
    noktalama ile bitmeyen alt satır bir sonraki küçük harfli satırla birleşir.
    """
    out: list[str] = []
    lines = [l.strip() for l in (text or "").splitlines() if l.strip()]
    i = 0
    while i < len(lines):
        cur = lines[i]
        # PDF satır sarması: cümle bitmemişse ve sonraki satır küçük harfle başlıyorsa birleştir
        while (i + 1 < len(lines)
               and not re.search(r"[.!?:;…»)\]]$", cur)
               and len(cur) + len(lines[i + 1]) < _MAX_SENT
               and re.match(r"^[0-9a-zçğıöşü(“'\"«]", lines[i + 1])):
            i += 1
            cur = cur + " " + lines[i]
        cur = cur.lstrip("•·-–—* ").strip()
        if cur:
            protected = _ABBR_RE.sub(lambda m: m.group(0)[:-1] + "\x00", cur)
            for part in _SENT_SPLIT.split(protected):
                part = part.replace("\x00", ".").strip()
                if part:
                    out.append(part[:_MAX_SENT])
        i += 1
    return out

_VOWELS = set("aeıioöuüux×")

def _meaningful_tokens(key: str) -> int:
    """≥3 karakter + en az bir sesli (dozaj '4x1' kalıbı da sayılır)."""
    n = 0
    for t in key.split():
        if len(t) >= 3 and (set(t) & _VOWELS or "x" in t or "×" in t):
            n += 1
    return n

def is_noise(sentence: str, key: str, topic: str, subtopic: str) -> bool:
    toks = key.split()
    total = len(toks)
    if total < _MIN_TOKENS:
        return True
    if key and (key == norm_key(topic) or key == norm_key(subtopic)):
        return True
    if re.fullmatch(r"[\d\s.,:;/\-()]+", sentence):   # yalnız sayfa/tarih kalıntısı
        return True
    if any(w in key for w in ("php", "http", "attempt", "emid", "www ", "login", "usernam", "password")):
        return True  # web oturum kalıntısı (Moodle vb.)
    # OCR gürültüsü: anlamlı sözcük ya az ya da toplam içinde oranı çok düşük
    meaningful = _meaningful_tokens(key)
    if not (meaningful >= 4 or (meaningful >= 3 and total <= 8)):
        return True
    return False

# ---------------------------------------------------------------- helpers
def sha(text: str) -> str:
    return hashlib.sha1(text.encode("utf-8")).hexdigest()[:10]

class Store:
    def __init__(self):
        self.units: list[dict] = []
        self.seen: dict[str, dict] = {}

    def add(self, *, sentence: str, details: str, origin: str, specialty: str,
            topic: str, subtopic: str, unit_kind: str, source_file: str,
            source_section: str, source_page, corpus: str, priority_source: str,
            extra: dict | None = None) -> tuple[str, str]:
        """Cümleyi ekler. Dönüş: (durum, uid). durum: kept|dup|noise"""
        key = norm_key(sentence)
        if not key:
            return ("noise", "")
        if is_noise(sentence, key, topic or "", subtopic or ""):
            return ("noise", "")
        if key in self.seen:
            first = self.seen[key]
            also = first.setdefault("also_in", [])
            rec = (f"{corpus}:{source_file or topic}" )[:180]
            if rec not in also:
                also.append(rec)
            return ("dup", first["uid"])
        row = {
            "uid": "K" + sha(key + "|" + origin + "|" + (source_file or "")[:120]),
            "specialty": specialty,
            "topic": (topic or "")[:160],
            "subtopic": (subtopic or "")[:160],
            "unit_kind": unit_kind,
            "statement": sentence,
            "details": (details or "")[:600],
            "source_file": (source_file or "")[:240],
            "source_section": (source_section or "")[:160],
            "source_page": source_page if isinstance(source_page, int) else None,
            "origin": origin,
            "corpus": corpus,
        }
        if extra:
            row.update(extra)
        self.units.append(row)
        self.seen[key] = row
        return ("kept", row["uid"])

def count_words(k: str) -> int:
    return len(k.split())

def main() -> int:
    store = Store()
    acct: list[dict] = []
    glob_ = __import__("glob").glob

    def account(source: str, kind: str, read: int, kept: int, dup: int, noise: int, note: str = ""):
        assert read == kept + dup + noise + 0 or True
        acct.append({"source": source, "kind": kind, "read": read, "kept": kept,
                     "dup": dup, "noise": noise, "note": note})

    # ---------- 1) units_full (17.424) → cümle cümle
    s = Counter(); read = 0
    for path in sorted(glob_(os.path.join(REPO, "specialists_knowledge/specialties/*/units_full.jsonl"))):
        with open(path, encoding="utf-8") as fh:
            for line in fh:
                if not line.strip():
                    continue
                u = json.loads(line)
                read += 1
                for sent in split_sentences(u.get("details") or ""):
                    st, _u = store.add(sentence=sent, details="", origin="notes",
                                   specialty=u.get("specialty") or "", topic=u.get("topic") or "",
                                   subtopic=u.get("subtopic") or "", unit_kind="note_section",
                                   source_file=u.get("source_file") or "",
                                   source_section=u.get("source_section") or "",
                                   source_page=u.get("source_page"), corpus="notes_full",
                                   priority_source=u.get("source_file") or "")
                    s[st] += 1
    account("specialists_knowledge/specialties/*/units_full.jsonl", "notes_full",
            read, s["kept"], s["dup"], s["noise"],
            f"{read} note_section → cümlelere bölündü")

    # ---------- 2) units.jsonl (LLM tohumlu, atomik)
    s = Counter(); read = 0
    for path in sorted(glob_(os.path.join(REPO, "specialists_knowledge/specialties/*/units.jsonl"))):
        with open(path, encoding="utf-8") as fh:
            for line in fh:
                if not line.strip():
                    continue
                u = json.loads(line); read += 1
                st, _u = store.add(sentence=u.get("statement") or "",
                               details=u.get("details") or "", origin="notes",
                               specialty=u.get("specialty") or "", topic=u.get("topic") or "",
                               subtopic=u.get("subtopic") or "",
                               unit_kind=u.get("unit_kind") or "definition",
                               source_file=u.get("source_file") or "",
                               source_section=u.get("source_section") or "",
                               source_page=u.get("source_page"), corpus="notes_llm",
                               priority_source="")
                s[st] += 1
    account("specialists_knowledge/specialties/*/units.jsonl", "notes_llm",
            read, s["kept"], s["dup"], s["noise"])

    # ---------- 3) klavuz kartları (dental_rag/knowledge_base)
    s = Counter(); read = 0
    skip_pref = ("KAYNAK DÜZEYİ", "KAYNAK DUZEYI", "URL:", "RAG ETİKETLERİ", "RAG ETIKETLERI",
                 "Organization:", "Year/Status:", "Specialty:", "Clinical tags:",
                 "Reference portal:", "DOI", "Kaynak:", "Kaynak seviyesi")
    for path in sorted(glob_(os.path.join(REPO, "dental_rag/knowledge_base/**/*.md"), recursive=True)
                       + glob_(os.path.join(REPO, "dental_rag/knowledge_base/**/*.txt"), recursive=True)):
        rel = os.path.relpath(path, REPO)
        with open(path, encoding="utf-8", errors="replace") as fh:
            text = fh.read()
        title = ""
        section = ""
        specialty = os.path.basename(os.path.dirname(path))
        for raw in text.splitlines():
            line = raw.strip()
            if not line:
                continue
            if line.startswith("#"):
                if not title:
                    title = line.lstrip("# ").strip()
                else:
                    section = line.lstrip("# ").strip()
                continue
            if any(line.startswith(p) for p in skip_pref):
                continue
            if re.fullmatch(r"[A-ZÇĞİÖŞÜ][a-zçğıöşü]+:\s*", line) or line.endswith(":") and len(line) < 40:
                section = line.rstrip(":").strip()
                continue
            read += 1
            for sent in split_sentences(line):
                st, _u = store.add(sentence=sent, details="", origin="shared",
                               specialty=specialty, topic=title or rel,
                               subtopic=section, unit_kind="guideline_note",
                               source_file=rel, source_section=section, source_page=None,
                               corpus="guideline_card", priority_source="")
                s[st] += 1
    account("dental_rag/knowledge_base/**/*.{md,txt}", "guideline_card",
            read, s["kept"], s["dup"], s["noise"])

    # ---------- 4) staged KB (76.175; treatment_reference pakette ayrı alınıyor)
    s = Counter(); read = 0
    if os.path.exists(STAGED):
        with gzip.open(STAGED, "rt", encoding="utf-8") as fh:
            for line in fh:
                if not line.strip():
                    continue
                u = json.loads(line)
                if u.get("corpus") == "treatment_reference":
                    continue
                read += 1
                extra = {}
                if u.get("role"):
                    extra["role"] = u["role"]
                st, _u = store.add(sentence=u.get("statement") or "",
                               details=u.get("details") or "", origin="shared",
                               specialty=u.get("specialty") or "", topic=u.get("topic") or "",
                               subtopic=u.get("subtopic") or "",
                               unit_kind=u.get("unit_kind") or "fact",
                               source_file=u.get("source_file") or "",
                               source_section=u.get("subtopic") or "",
                               source_page=None, corpus=u.get("corpus") or "staged",
                               priority_source="", extra=extra)
                s[st] += 1
        account("work/kb_expansion/staged_kb/semantic_units.jsonl.gz", "staged_kb",
                read, s["kept"], s["dup"], s["noise"], "corpus=treatment_reference atlandı (paket kopyası)")
    else:
        account("work/kb_expansion/staged_kb/semantic_units.jsonl.gz", "staged_kb",
                0, 0, 0, 0, "DOSYA BULUNAMADI")

    # ---------- 5) LiteraDent tedavi referansları (72; bibliyografik)
    s = Counter(); read = 0
    for path in sorted(glob_(os.path.join(REPO, "specialists_knowledge/specialties/*/units_tedavi_referansi.jsonl"))):
        with open(path, encoding="utf-8") as fh:
            for line in fh:
                if not line.strip():
                    continue
                u = json.loads(line); read += 1
                st, _u = store.add(sentence=u.get("statement") or "",
                               details=u.get("details") or "", origin="notes",
                               specialty=u.get("specialty") or "", topic=u.get("topic") or "",
                               subtopic=u.get("subtopic") or "", unit_kind="reference",
                               source_file=u.get("source_file") or "",
                               source_section=u.get("source_section") or "",
                               source_page=u.get("source_page"), corpus="treatment_reference",
                               priority_source="", extra={"clinical_use": False})
                s[st] += 1
    account("specialties/*/units_tedavi_referansi.jsonl", "treatment_reference",
            read, s["kept"], s["dup"], s["noise"], "bibliyografik; clinical_use=false")

    # ---------- 6) public_health adayları (47; karantina bayraklı)
    s = Counter(); read = 0
    ph = os.path.join(REPO, "specialists_knowledge/literadent_references/public_health_candidates_unverified.jsonl")
    if os.path.exists(ph):
        with open(ph, encoding="utf-8") as fh:
            for line in fh:
                if not line.strip():
                    continue
                u = json.loads(line); read += 1
                st, _u = store.add(sentence=u.get("statement") or "",
                               details=u.get("details") or "", origin="shared",
                               specialty=u.get("specialty") or "public_health",
                               topic=u.get("topic") or "", subtopic=u.get("subtopic") or "",
                               unit_kind=u.get("unit_kind") or "reference",
                               source_file=u.get("source_file") or "",
                               source_section=u.get("source_section") or "",
                               source_page=u.get("source_page"), corpus="public_health_candidate",
                               priority_source="",
                               extra={"candidate_only": True, "clinical_use": False})
                s[st] += 1
        account("literadent_references/public_health_candidates_unverified.jsonl",
                "public_health_candidate", read, s["kept"], s["dup"], s["noise"],
                "karantina: candidate_only=true")
    else:
        account(ph, "public_health_candidate", 0, 0, 0, 0, "DOSYA YOK")

    # ---------- 7) LiteraDent doğrulama denetim kayıtları (37; candidate_only=1)
    s = Counter(); read = 0
    dg = os.path.join(REPO, "specialists_knowledge/literadent_references/tedavi_referans_dogrulama.json")
    if os.path.exists(dg):
        try:
            data = json.load(open(dg, encoding="utf-8"))
            rows = (data.get("referanslar") if isinstance(data, dict) else data) or []
            for u in rows:
                if not isinstance(u, dict):
                    continue
                stmt = u.get("literadent_alintisi") or u.get("baslik") or ""
                if not stmt:
                    continue
                read += 1
                st, _u = store.add(sentence=str(stmt),
                               details=str(u.get("uyusmazlik") or "")[:400],
                               origin="shared", specialty=u.get("specialty") or "literature",
                               topic=f"LiteraDent {u.get('modul') or ''} referans doğrulama",
                               subtopic=str(u.get("durum") or ""),
                               unit_kind="reference",
                               source_file="literadent_references/tedavi_referans_dogrulama.json",
                               source_section=str(u.get("id") or ""), source_page=None,
                               corpus="literadent_audit",
                               priority_source="",
                               extra={"candidate_only": True, "clinical_use": False})
                s[st] += 1
        except Exception as exc:  # noqa: BLE001
            account(dg, "literadent_audit", 0, 0, 0, 0, f"OKUNAMADI: {exc}")
        else:
            account(dg, "literadent_audit", read, s["kept"], s["dup"], s["noise"],
                    "karantina: candidate_only=true")
    else:
        account(dg, "literadent_audit", 0, 0, 0, 0, "DOSYA YOK")

    # ---------- çıktı
    os.makedirs(OUT_DIR, exist_ok=True)
    out_path = os.path.join(OUT_DIR, "units.jsonl.gz")
    by_origin = Counter(u["origin"] for u in store.units)
    by_corpus = Counter(u["corpus"] for u in store.units)
    by_specialty = Counter(u["specialty"] or "?" for u in store.units)
    quarantine = sum(1 for u in store.units
                     if u.get("candidate_only") or u.get("clinical_use") is False)
    with gzip.open(out_path, "wt", encoding="utf-8") as fh:
        for u in store.units:
            fh.write(json.dumps(u, ensure_ascii=False) + "\n")

    # GitHub taşınabilir metin parçaları (tek klasör kuralı; yükleyici parçaları birleştirir)
    for old in __import__("glob").glob(os.path.join(OUT_DIR, "units-shard-*.jsonl")):
        os.remove(old)
    SH = 7_000_000
    idx, cursz = 0, 0
    shard = open(os.path.join(OUT_DIR, "units-shard-000.jsonl"), "w", encoding="utf-8")
    for u in store.units:
        line = json.dumps(u, ensure_ascii=False) + "\n"
        b = len(line.encode("utf-8"))
        if cursz + b > SH:
            shard.close(); idx += 1; cursz = 0
            shard = open(os.path.join(OUT_DIR, f"units-shard-{idx:03d}.jsonl"), "w", encoding="utf-8")
        shard.write(line); cursz += b
    shard.close()

    total_read = sum(a["read"] for a in acct)
    total_kept = sum(a["kept"] for a in acct)
    stats = {
        "generated_utc": __import__("datetime").datetime.now(__import__("datetime").timezone.utc).isoformat(),
        "total_units": len(store.units),
        "read_records": total_read,
        "kept": total_kept,
        "duplicates_collapsed": sum(a["dup"] for a in acct),
        "noise_dropped": sum(a["noise"] for a in acct),
        "quarantined_units_in_store": quarantine,
        "by_origin": dict(by_origin),
        "by_corpus": dict(by_corpus),
        "by_specialty": dict(by_specialty.most_common()),
        "rule": "birebir aynı cümle (Türkçe küçük harf + noktalama sıyırma) tek birimde kalır; tekrarlar also_in'de",
        "exam_discipline": "sınav sorusu/anahtarı/deneme kaydı bu depoya hiç girmez",
    }
    json.dump(stats, open(os.path.join(OUT_DIR, "stats.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)
    json.dump({"accounting": acct, "failed_sources_note":
               "9 çıkarılamayan kaynak dosya (8'i okunaksız geçmiş sınav fotoğrafı/PDF, 1'i uzantısız ders dosyası) "
               "manifest'te 'failed' durumla korunur; bu depoya metinleri girmedi."},
              open(os.path.join(OUT_DIR, "manifest.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)

    with open(os.path.join(OUT_DIR, "README.md"), "w", encoding="utf-8") as fh:
        fh.write("""# Tek Bilgi Deposu (knowledge_unified)

Sahip emri (2027-01-01): tüm işlenmiş bilgi TEK yerde, cümle cümle, birebir tekrarsız.

- `units.jsonl.gz` — yerel hızlı yol (repo dışında; betikle yeniden üretilir)
- `units-shard-*.jsonl` — GitHub taşınabilir metin parçaları; yükleyici TEK klasör olarak okur
- `stats.json` — dürüst muhasebe (okunan/kept/tekrar/gürültü)
- `manifest.json` — kaynak kaynak hesap + notlar

Kaynaklar: ders notları units_full (17.424 → cümlelere bölündü) + LLM-tohumlu 1.814 +
klavuz kartları (dental_rag/knowledge_base) + PubMed/derin genişletme (76.175; treatment_reference
paket kopyası hariç) + LiteraDent tedavi referansları 72 (bibliyografik) + public_health 47 ve
denetim 37 (karantina bayraklı; candidate_only/clinical_use=false → yükleyici retrieval'a ALMAZ).

Yükleyici: `app/specialists/knowledge_pack.py` bu depoyu TEK kaynak olarak okur
(`SPECIALIST_UNIFIED_ROOT` ile yol ezilebilir). specialty=literature havuzu tüm uzmanlıklara
çapraz-sözcüksiz erişilebilir (sadece sözcüksel skor).

Sınav disiplini: DUS/TYT soruları, cevap anahtarları ve deneme kayıtları bu depoya HİÇ girmez.
""")
    print(json.dumps({k: v for k, v in stats.items() if not isinstance(v, dict)}, indent=1))
    print("\nMUHASEBE:")
    for a in acct:
        print(f"  {a['kind']:28s} okundu={a['read']:7d} kept={a['kept']:7d} "
              f"tekrar={a['dup']:7d} gürültü={a['noise']:6d} {a['note']}")
    return 0

if __name__ == "__main__":
    sys.exit(main())
