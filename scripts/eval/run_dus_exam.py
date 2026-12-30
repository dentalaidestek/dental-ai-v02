#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""DUS kör sınav koşucusu — GERÇEK ÖSYM soruları, cevap anahtarı MOTORA ASLA görünmez.

Akış (sahibin talimatı):
  gerçek soru → DentalAI motoru → A/B/C/D/E yanıtı → gizli anahtarla karşılaştırma
  → hata kaydı → analiz.

Koridorlar (motor bileşenleri kendi görevinde sınanır):
  llm_direct   : glm-4-plus doğrudan (Akademik AI katmanı)
  kb_grounded  : semantik KB retrieval (GeneralMotor) + glm-4-plus kanıtla
                  (ClinicalThinkingEngine/birleşik klinik hat temsili)

ALTIN DİSİPLİN:
  - Soru kayıtlarından 'answer' alanı koşum öncesi atılır; anahtar dosyası
    (work/exam_data/answer_keys/dus_keys_LOCAL.jsonl) yalnız PUANLAMA adımında okunur.
  - Anahtarın kendisi istemlere, motor aramalarına, KB'ye ASLA girmez.

Kullanım:
  python3 run_dus_exam.py --lane llm_direct [--limit 50] [--tag v1]
  python3 run_dus_exam.py --score --tag v1     (tahminleri anahtarla puanlar)
"""
import argparse
import json
import re
import subprocess
import sys
import time
from pathlib import Path

BASE = Path("/home/z/my-project")
DATA = BASE / "work" / "exam_data"
PRED_DIR = DATA / "predictions"
PRED_DIR.mkdir(parents=True, exist_ok=True)

# ---- uzmanlık sınıflandırma (deterministik etiket — soru ÜRETMEZ) ------------
SPECIALTY_RULES = [
    ("Anatomi", r"\b(nervus|musculus|arteria|vena|ligamentum|ganglion|foramen|sinir|mandibula|maksilla|temporomandibular|tmj)\b|anatomi|kemi(k|ğ)in?\b"),
    ("Histoloji ve Embriyoloji", r"(histoloji|embriyo|ameloblast|odontoblast|sementoblast|diş gelişimi|mineralizasyon|mine matrisi)"),
    ("Fizyoloji", r"(fizyoloji|tükürü(k|ğ)e|kan basıncı|kalp debisi|osmolal|hipoksi|solunum|endokrin|hormon|salgılanan organ)"),
    ("Biyokimya", r"(sitrik asit|atp|enzim|substrat|metaboliz(a|ı)|protein sentezi|lipid|karbonhidrat|vitamin)"),
    ("Mikrobiyoloji", r"(bakteri|virü(s|sü)|mantar|strepto\w*|stafil\w*|laktobasil|antibiyotik diren\w*|sterilizasyon|dezenfeksiyon)"),
    ("Patoloji", r"(patoloji|kist|tümör|neoplaz\w*|karsinom|displazi|hiperplazi|atrofi|nekroz|inflamasyon|granülom)"),
    ("Farmakoloji", r"(\bmg\b|dozu?|anestezik|adrenalin|ibuprofen|parasetamol|antibiyoti(k|ğ)|penisilin|amoksisilin|metronidazol|klindamisin|tetrasiklin|ilac(ı|ın)?\b|etki mekanizması)"),
    ("Periodontoloji", r"(periodont|gingiv\w*|diş eti|ataşman|kepektaş\w*|cep derinliği|resesyon)"),
    ("Endodonti", r"(endodont|pulp(a|al)|kanal tedavi|apeks|guta|obtürasyon|nailo\w*|file)"),
    ("Ortodonti", r"(ortodont|maloklüzyon|retainer|braket|tork|overjet|overbite|angle sınıf)"),
    ("Protetik Diş Tedavisi", r"(protez|kroşe|porselen|tam protez|köprü|abutment|dökü(m|üm))"),
    ("Ağız, Diş ve Çene Cerrahisi", r"(cerrahi|osteotomi|travma|fraktür|kırı(k|ğı)|impaksiyon|ekstraksiyon|flap|greft|abs(e|esi)|insizyon|dren)"),
    ("Ağız, Diş ve Çene Radyolojisi", r"(radyograf\w*|panoramik|periapikal|cbct|tomografi|radyasyon doz|kontrast|görüntüleme)"),
    ("Pedodonti", r"(çocuk|süt diş|pedodont|fissür örtü|flor|davranış yönetimi)"),
    ("Restoratif Diş Tedavisi", r"(kompozit|amalgam|restorasyon|kavite|siman|cam iyonomer|bonding|adheziv|polisaj|matris)"),
]


def classify_specialty(text: str) -> str:
    low = text.lower()
    best, score = "Diş Hekimliği (genel)", 0
    for name, pat in SPECIALTY_RULES:
        n = len(re.findall(pat, low, re.I))
        if n > score:
            best, score = name, n
    return best


# ---- z-ai motor çağrısı (üretim beyniyle aynı arayüz) ------------------------
def zai(prompt, system=None, retries=5):
    waits = [30, 60, 120, 180, 240]
    for attempt in range(retries):
        try:
            cmd = ["z-ai", "chat", "-p", prompt, "-o", "/tmp/_zai_exam_out.json"]
            if system:
                cmd += ["-s", system]
            r = subprocess.run(cmd, capture_output=True, text=True, timeout=180)
            if r.returncode != 0:
                raise RuntimeError(f"rc={r.returncode}")
            d = json.loads(Path("/tmp/_zai_exam_out.json").read_text(encoding="utf-8"))
            content = (d.get("choices") or [{}])[0].get("message", {}).get("content", "")
            if content.strip():
                return content.strip()
            raise RuntimeError("boş yanıt")
        except Exception as e:
            wait = waits[min(attempt, len(waits) - 1)]
            print(f"  [yeniden {attempt+1}/{retries}] {str(e)[:60]} — {wait}s", flush=True)
            time.sleep(wait)
    return ""


SYS_DUS = ("DUS (Diş Hekimliğinde Uzmanlık Eğitimi Giriş Sınavı) koşucususun. "
           "Soruyu dikkatle oku ve YALNIZCA doğru seçeneğin harfini (A, B, C, D veya E) "
           "yaz. Açıklama yok, sadece tek harf.")


def build_prompt(rec, evidence=None):
    opts = "\n".join(f"{k}) {v}" for k, v in sorted(rec["options"].items()))
    p = ""
    if evidence:
        p += "İLGİLİ BİLGİ (motorun bilgi tabanından):\n" + evidence.strip() + "\n\n"
    p += ("SORU:\n" + rec["text"] + "\n\nSEÇENEKLER:\n" + opts +
          "\n\nYanıt: yalnız A/B/C/D/E harfi.")
    return p


def extract_letter(text):
    m = re.search(r"\b([A-E])\b", (text or "").strip().upper())
    return m.group(1) if m else None


# ---- KB kanıtı (GeneralMotor — genişletilmiş staged KB) ----------------------
_MOTOR = None


def kb_evidence(question_text, top_k=5):
    """Sorunun kendisi KB aramasına gider; KB'de sınav anahtarı YOKTUR
    (bütünlük testi bunu doğrular)."""
    global _MOTOR
    if _MOTOR is None:
        sys.path.insert(0, str(BASE / "work" / "wt-brain"))
        from dental_rag.semantic_kb.motor import GeneralMotor
        _MOTOR = GeneralMotor(BASE / "work" / "kb_expansion" / "staged_kb")
    try:
        ans = _MOTOR.answer(question_text[:400])
        secs = (ans.get("sections") or [])[:4]
        lines = []
        for sec in secs:
            for u in (sec.get("units") or [])[:2]:
                st = (u.get("statement") or "").strip()
                if st:
                    lines.append("- " + st[:280])
        return "\n".join(lines[:top_k]) if lines else None
    except Exception:
        return None


def load_questions():
    recs = []
    with open(DATA / "dus_records_LOCAL.jsonl", encoding="utf-8") as f:
        for line in f:
            if not line.strip():
                continue
            r = json.loads(line)
            rec = {k: r[k] for k in ("qid", "session", "test", "number",
                                     "text", "options", "scope")}
            rec["specialty"] = classify_specialty(r["text"])
            recs.append(rec)
    return recs


def run(lane, tag, limit=None, offset=0):
    assert lane in ("llm_direct", "kb_grounded")
    preds_path = PRED_DIR / f"dus_{lane}_{tag}.jsonl"
    done = set()
    if preds_path.exists():
        for line in open(preds_path, encoding="utf-8"):
            if line.strip():
                done.add(json.loads(line)["qid"])
    recs = [r for r in load_questions() if r["qid"] not in done]
    if offset:
        recs = recs[offset:]
    if limit:
        recs = recs[:limit]
    print(f"[{lane}] {len(recs)} soru koşulacak ({len(done)} zaten var)", flush=True)
    t0 = time.time()
    for i, rec in enumerate(recs):
        ev = None
        if lane == "kb_grounded":
            ev = kb_evidence(rec["text"])
        out = zai(build_prompt(rec, ev), SYS_DUS)
        letter = extract_letter(out)
        if letter is None:
            # kota/hata: kayıt YAZMA — qid 'done' olmasın, sonraki turda tekrar dene
            print("  [atlandı]", rec["qid"], "— yanıt yok", flush=True)
            time.sleep(60)
            continue
        pred = {"qid": rec["qid"], "session": rec["session"], "test": rec["test"],
                "number": rec["number"], "specialty": rec["specialty"],
                "lane": lane, "pred": letter,
                "raw": (out or "")[:80], "has_evidence": bool(ev),
                "sec": round(time.time() - t0, 1)}
        with open(preds_path, "a", encoding="utf-8") as f:
            f.write(json.dumps(pred, ensure_ascii=False) + "\n")
        if (i + 1) % 5 == 0:
            print(f"  {i+1}/{len(recs)} (%.0f sn)" % (time.time() - t0), flush=True)
    print(f"[{lane}] bitti: {preds_path}", flush=True)


def score(tag):
    """PUANLAMA — tahminler bittikten sonra anahtar okunur (koşumda ASLA)."""
    KEYS = DATA / "answer_keys" / "dus_keys_LOCAL.jsonl"
    keys = {}
    for line in open(KEYS, encoding="utf-8"):
        if line.strip():
            d = json.loads(line)
            keys[d["qid"]] = d["answer"]
    report = {}
    for lane in ("llm_direct", "kb_grounded"):
        p = PRED_DIR / f"dus_{lane}_{tag}.jsonl"
        if not p.exists():
            continue
        preds = [json.loads(l) for l in open(p, encoding="utf-8") if l.strip()]
        n = ok = blank = 0
        by_spec = {}
        for pred in preds:
            key = keys.get(pred["qid"])
            if not key or key == "IPTAL":
                continue  # anahtarsız/iptal: puanlanmaz
            n += 1
            if pred["pred"] is None:
                blank += 1
            if pred["pred"] == key:
                ok += 1
            s = by_spec.setdefault(pred["specialty"], [0, 0])
            s[0] += 1
            if pred["pred"] == key:
                s[1] += 1
        if n:
            report[lane] = {
                "n_scored": n, "correct": ok, "blank": blank,
                "accuracy_pct": round(100 * ok / n, 1),
                "by_specialty": {k: {"n": v[0],
                                     "acc_pct": round(100 * v[1] / v[0], 1)}
                                 for k, v in sorted(by_spec.items())},
            }
    out = DATA / "reports" / f"dus_score_{tag}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps({k: {kk: v[kk] for kk in ("n_scored", "correct", "accuracy_pct")}
                      for k, v in report.items()}, ensure_ascii=False, indent=1))
    print("rapor:", out)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--lane", default="llm_direct")
    ap.add_argument("--tag", default="v1")
    ap.add_argument("--limit", type=int, default=None)
    ap.add_argument("--offset", type=int, default=0)
    ap.add_argument("--score", action="store_true")
    a = ap.parse_args()
    if a.score:
        score(a.tag)
    else:
        run(a.lane, a.tag, a.limit, a.offset)


if __name__ == "__main__":
    main()
