#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Kör sınav koşucuları için ortak katman.

KÖR SÖZLEŞME (görev tanımı madde 5):
  - Soru kayıtları cevap bilgisi TAŞIMAZ.
  - Anahtar dosyası yalnız CEVAPLAMA fazı bittikten SONRA açılır.
  - LLM'e anahtar/kaynak açıklaması/çözüm ipucu ASLA verilmez.
"""
from __future__ import annotations

import json
import random
import re
import subprocess
import time
from pathlib import Path

LETTERS = "ABCDE"


# ------------------------------------------------------------------ dosya yardımcıları
def load_jsonl(path: Path) -> list[dict]:
    return [json.loads(l) for l in Path(path).read_text(encoding="utf-8").splitlines() if l.strip()]


def append_jsonl(path: Path, rec: dict) -> None:
    with open(path, "a", encoding="utf-8") as fh:
        fh.write(json.dumps(rec, ensure_ascii=False) + "\n")


def sha256_file(path: Path) -> str:
    import hashlib
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


# ------------------------------------------------------------------ LLM köprüsü (z-ai)
def zai_chat(prompt: str, system: str | None = None, max_attempts: int = 6,
             first_sleep: int = 90) -> tuple[str, float, int]:
    """z-ai CLI üzerinden chat tamamlama. 429/hata penceresinde üstel bekleme.

    Dönen: (content, latency_s, attempts). Başarısızsa ("", toplam_süre, attempts).
    """
    out = Path("/tmp/zai_exam_out.json")
    cmd = ["z-ai", "chat", "-p", prompt]
    if system:
        cmd += ["-s", system]
    cmd += ["-o", str(out)]
    t0 = time.time()
    sleep = first_sleep
    last_err = ""
    for attempt in range(1, max_attempts + 1):
        # BAYATLIK KORUMASI: her çağrıdan önce çıktı dosyasını sil.
        # 429'da CLI dosya yazmaz; eski dosya okunursa yanlış yanıt kaydedilirdi.
        if out.exists():
            out.unlink()
        try:
            proc = subprocess.run(cmd, capture_output=True, text=True, timeout=300)
            if out.exists():
                data = json.loads(out.read_text(encoding="utf-8", errors="ignore"))
                content = (data.get("choices") or [{}])[0].get("message", {}).get("content", "")
                if content and content.strip():
                    return content.strip(), time.time() - t0, attempt
                last_err = "bos_yanit"
            else:
                # CLI hata verdi (429 vb.) — stderr'den sebabi al
                err = (proc.stderr or "")[-200:]
                last_err = ("429_pencere_kapali" if "429" in err or "Too many" in err
                            else f"cli_hata: {err[-80:]}")
        except subprocess.TimeoutExpired:
            last_err = "timeout"
        except Exception as e:  # noqa: BLE001
            last_err = str(e)[:80]
        if attempt < max_attempts:
            time.sleep(sleep)
            sleep = min(sleep * 2, 480)
    return "", time.time() - t0, max_attempts


ANS_RE = re.compile(r"cevap\s*[:\-]?\s*\**\s*([A-E])", re.IGNORECASE)
STANDALONE_RE = re.compile(r"(?:^|[\s\.\,\;\:\)\]])(([A-E])(?:$|[\s\.\,\;\:\)\]]))")


def extract_answer(content: str) -> str:
    """Model yanıtından tek harf çıkar. Öncelik: 'Cevap: X' kalıbı -> son bağımsız harf."""
    if not content:
        return ""
    m = ANS_RE.search(content)
    if m:
        return m.group(1)
    matches = list(STANDALONE_RE.finditer(content))
    if matches:
        return matches[-1].group(2)
    m2 = re.search(r"^\s*\**([A-E])\s*\**\s*$", content.strip(), re.M)
    if m2:
        return m2.group(1)
    return ""


# ------------------------------------------------------------------ soru sunumu
def normalize_question(q: dict, exam: str) -> dict:
    """Depo şemasını (qid/session/test/text) koşucu şemasına çevirir.

    Gerçek kayıtlar: {qid, session|year, test, number, text, options, ...}
    Koşucu sözleşmesi: {question_id, stem, passage?, options, year, section}
    Metin DEĞİŞTİRİLMEZ — yalnız alan eşlemesi yapılır.
    """
    if q.get("question_id") and q.get("stem"):
        return q
    n = dict(q)
    n["question_id"] = q.get("qid") or q.get("question_id")
    n["stem"] = q.get("text") or q.get("stem") or ""
    if exam == "DUS":
        m = re.search(r"(20\d{2})", str(q.get("session", "")))
        n["year"] = int(m.group(1)) if m else 0
        n["section"] = q.get("test") or ""
    else:
        y = q.get("year")
        n["year"] = y if y is not None else "deneme"
        n["section"] = "TURKCE"
    if not q.get("passage"):
        n["passage"] = None
    return n


def render_question(q: dict, exam: str) -> str:
    parts: list[str] = []
    if exam == "TYT" and q.get("passage") and q["passage"] != q.get("stem"):
        parts.append("PARAGRAF:\n" + q["passage"] + "\n")
    parts.append("SORU:\n" + q["stem"])
    opts = "\n".join(f"{L}) {q['options'].get(L, '')}" for L in LETTERS)
    parts.append("SEÇENEKLER:\n" + opts)
    return "\n\n".join(parts)


SYSTEM_BASE = (
    "Sen DentalAI'nin sınav cevaplama motorusun. Sana verilen çoktan seçmeli soruyu "
    "inceleyip YALNIZCA doğru seçeneğin harfini cevaplayacaksın. "
    "Cevabın TEK HARF olmalı (A, B, C, D veya E). Açıklama yazma."
)

SYSTEM_STEPWISE = (
    "Sen DentalAI'nin sınav cevaplama motorusun. Türkçe paragraf sorusunu ADIM ADIM çöz:\n"
    "1) Paragrafın konusunu ve ana düşüncesini tek cümle belirle.\n"
    "2) Soru kökünün ne istediğini tanımla (ana düşünce/çıkarım/yazar tutumu/akış vb.).\n"
    "3) Her seçeneği paragrafla tek tek karşılaştır, elenene gerekçe yaz.\n"
    "4) Kalan doğru seçeneği seç.\n"
    "SONUNDA 'Cevap: X' (X=A..E) biçiminde tek satır yaz."
)

SYSTEM_THINKING = (
    "Sen DentalAI'nin klinik muhakeme motorusun. Sana verilen deterministik düşünce izini ve "
    "soru bilgisini kullanarak EN DOĞRU seçeneği seçeceksin. "
    "Önce izdeki hipotez/kanıt satırlarını değerlendir, sonra karar ver. "
    "SONUNDA 'Cevap: X' (X=A..E) biçiminde tek satır yaz."
)


def kb_context(q: dict, kb, top_k: int = 6) -> str:
    """Semantik bilgi tabanı (deterministik BM25 + varlık kartları) bağlamı."""
    query = q["stem"] + " " + " ".join(q["options"].values())
    hits = kb.search(query, top_k=top_k * 4)
    lines: list[str] = []
    for unit, score in hits:
        stmt_full = (unit.get("statement") or "") + " " + (unit.get("details") or "")
        if len(stmt_full.strip()) < 60:
            continue  # başlık-kalıntısı birimler gürültüdür
        src = f"{unit.get('specialty', '')}/{unit.get('topic', '')}"
        stmt = stmt_full.strip()[:340]
        lines.append(f"- [{src}] {stmt}")
        if len(lines) >= top_k:
            break
    # varlık kartları: soruda geçen ilaç/hastalık adları
    from dental_rag.semantic_kb.store import norm_tr
    for name in list(kb.drug_by_name.values())[:0]:  # yer tutucu; kartlar ada göre aranır
        break
    for card_src in ("disease", "drug"):
        lookup = kb.disease_by_name if card_src == "disease" else kb.drug_by_name
        for name, card in lookup.items():
            if name and len(name) > 4 and name in norm_tr(query):
                lines.append(f"- [{card_src.upper()} KARTI] {card.get('name', '')}: "
                             f"{str(card.get('definition', card.get('evidence', '')))[:200]}")
                if len([l for l in lines if card_src.upper() in l]) >= 2:
                    break
    if not lines:
        return "(bilgi tabanında ilgili birim bulunamadı)"
    return "\n".join(lines[: top_k + 2])


def thinking_trace(q: dict, engine) -> str:
    """ClinicalThinkingEngine deterministik izi (ANLAMA→HİPOTEZ→KANIT→AYIRIM→KALİBRASYON)."""
    try:
        trace = engine.think(q["stem"])
        return engine.render_trace(trace)
    except Exception as e:  # noqa: BLE001
        return f"(düşünce izi üretilemedi: {e})"


# ------------------------------------------------------------------ örneklem
def sample_questions(questions: list[dict], limit: int | None, seed: int,
                     years: list[int] | None, sections: list[str] | None) -> list[dict]:
    pool = questions
    if years:
        yset = {str(y) for y in years}
        pool = [q for q in pool if str(q.get("year")) in yset]
    if sections:
        pool = [q for q in pool if q.get("section") in sections]
    if limit and limit < len(pool):
        rng = random.Random(seed)
        pool = rng.sample(pool, limit)
    return pool
