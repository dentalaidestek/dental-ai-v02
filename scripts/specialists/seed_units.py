#!/usr/bin/env python3
"""Ders notu bölümlerinden yapılandırılmış bilgi birimleri üretir (LLM tohumlama).

app/specialists/ingest.py ile AYNI sözleşmeyi kullanır (sağlayıcı: z-ai CLI shim).
Her uzmanlık için: ders niteliğindeki en iyi dosyalar seçilir (sınav kağıtları
önceliklendirilmez), her dosyadan sınırlı bölüm gönderilir, dönen birimler
kaynak referanslarıyla units.jsonl'e yazılır. Bütçe: dosya ve bölüm sınırları.

Çıktı: repo/specialists_knowledge/specialties/<key>/units.jsonl
       + topic_inventory.json durum güncellemesi + kapsam matrisi yeniden hesap.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor

sys.path.insert(0, "/home/z/my-project/repo")
from app.specialists.ingest import _INGEST_CONTRACT, _UNIT_KINDS  # noqa: E402
from app.specialists.registry import SPECIALTIES, specialty_for_folder  # noqa: E402

EXTRACTED = "/home/z/my-project/extracted"
PACK = "/home/z/my-project/repo/specialists_knowledge"
INVENTORY_PATH = os.path.join(PACK, "topic_inventory.json")

MAX_FILES_PER_SPECIALTY = 3
MAX_SECTIONS_PER_FILE = 2
SECTION_CHARS = 3600
WORKERS = 3
EXAM_HINTS = ("vize", "çıkmış", "cikmis", "final", "quiz", "sınav", "sinav", "soru",
              "2024-03-20", "tekrarlı")

_print_lock = threading.Lock()


def log(message: str) -> None:
    with _print_lock:
        print(message, flush=True)


def load_inventory() -> list[dict]:
    with open(INVENTORY_PATH, encoding="utf-8") as handle:
        return json.load(handle)


def pick_files(inventory: list[dict]) -> dict[str, list[dict]]:
    """Her uzmanlık için ders dosyalarını kaliteye göre sırala (sınav kağıdı geride)."""
    files: dict[str, dict[str, dict]] = {}
    for row in inventory:
        if row.get("depth") != 1 or row.get("status") != "extracted":
            continue
        specialty = row["specialty"]
        entry = files.setdefault(specialty, {}).get(row["source_file"])
        if entry is None:
            entry = files[specialty][row["source_file"]] = {
                "specialty": specialty, "source_file": row["source_file"],
                "topic": row["topic"], "chars": row.get("chars", 0),
                "pages": row.get("pages", 0)}
    ranked: dict[str, list[dict]] = {}
    for specialty, items in files.items():
        def score_key(item: dict):
            is_exam = any(hint in item["source_file"].casefold() for hint in EXAM_HINTS)
            # Cok kisa veya cok dev dosyalar orta boyutlular kadar verimli degil.
            size_fit = 1.0 if 4000 <= item["chars"] <= 200000 else 0.5
            return (0 if not is_exam else 1, -item["chars"] * size_fit)
        ranked[specialty] = sorted(items.values(), key=score_key)[:MAX_FILES_PER_SPECIALTY]
    return ranked


def load_extracted(source_file: str) -> dict | None:
    path = os.path.join(EXTRACTED, source_file.replace("/", "__") + ".json")
    if not os.path.isfile(path):
        return None
    with open(path, encoding="utf-8") as handle:
        return json.load(handle)


def build_sections(data: dict) -> list[dict]:
    """Sayfa metinlerini ~SECTION_CHARS'lik bölümlere gruplar (sayfa referansı korunur)."""
    pages = data.get("page_texts") or []
    if not pages and data.get("text"):
        pages = [{"page": 1, "text": data["text"]}]
    sections, buffer, start_page, size = [], [], None, 0
    for page in pages:
        text = (page.get("text") or "").strip()
        if not text:
            continue
        if start_page is None:
            start_page = page["page"]
        if size + len(text) > SECTION_CHARS and buffer:
            sections.append({"start_page": start_page, "text": "\n\n".join(buffer)})
            buffer, start_page, size = [], page["page"], 0
        buffer.append(f"[sayfa {page['page']}]\n{text}")
        size += len(text) + 12
    if buffer:
        sections.append({"start_page": start_page, "text": "\n\n".join(buffer)})
    if len(sections) <= MAX_SECTIONS_PER_FILE:
        return sections
    # ilk, orta ve son bölümlerden sınırlı seçim
    middle = len(sections) // 2
    picked = {0, middle}
    for index in range(len(sections)):
        if len(picked) >= MAX_SECTIONS_PER_FILE:
            break
        picked.add(index)
    return [sections[i] for i in sorted(picked)[:MAX_SECTIONS_PER_FILE]]


def call_llm(system_prompt: str, prompt: str, retries: int = 2) -> str:
    last_error = ""
    import tempfile, threading
    for attempt in range(retries + 1):
        out_file = os.path.join(tempfile.mkdtemp(prefix="zai_seed_"),
                                f"resp_{threading.get_ident()}.json")
        result = subprocess.run(
            ["z-ai", "chat", "-p", prompt[:60000], "-s", system_prompt[:8000],
             "-o", out_file],
            capture_output=True, text=True, timeout=300)
        if result.returncode == 0 and os.path.isfile(out_file):
            with open(out_file, encoding="utf-8") as handle:
                payload = json.load(handle)
            content = (payload.get("choices") or [{}])[0].get("message", {}).get("content", "")
            if content.strip():
                return content
        last_error = (result.stderr or result.stdout or "empty")[-200:]
        try:
            os.remove(out_file)
        except OSError:
            pass
        time.sleep(3 * (attempt + 1))
    raise RuntimeError(f"z-ai call failed: {last_error}")


def parse_units(raw: str) -> list[dict]:
    cleaned = raw.strip()
    if cleaned.startswith("```"):
        cleaned = cleaned.strip("`")
        if cleaned.lower().startswith("json"):
            cleaned = cleaned[4:]
    try:
        data = json.loads(cleaned)
    except ValueError:
        start, end = cleaned.find("{"), cleaned.rfind("}")
        if start < 0 or end <= start:
            return []
        try:
            data = json.loads(cleaned[start:end + 1])
        except ValueError:
            return []
    units = data.get("units") if isinstance(data, dict) else None
    return units if isinstance(units, list) else []


def validate_units(units: list[dict], specialty_key: str, source_file: str,
                   fallback_page: int) -> list[dict]:
    out = []
    for unit in units[:24]:
        if not isinstance(unit, dict):
            continue
        statement = str(unit.get("statement") or "").strip()
        if not statement or len(statement) > 1200:
            continue
        unit_kind = str(unit.get("unit_kind") or "definition").strip().lower()
        if unit_kind not in _UNIT_KINDS:
            unit_kind = "definition"
        page = unit.get("source_page")
        if not isinstance(page, int) or page < 1:
            page = fallback_page
        out.append({
            "specialty": specialty_key,
            "topic": str(unit.get("topic") or "").strip()[:160] or source_file,
            "subtopic": str(unit.get("subtopic") or "").strip()[:160],
            "unit_kind": unit_kind,
            "statement": statement,
            "details": str(unit.get("details") or "").strip()[:3000],
            "source_file": source_file,
            "source_section": str(unit.get("source_section") or "").strip()[:200],
            "source_page": page,
        })
    return out


SYSTEM_PROMPT = ("Sen ders notlarını yapılandırılmış akademik bilgi birimlerine dönüştüren "
                 "bir içerik mimarısın. Yalnızca kaynaktaki bilgiyi işler, ekleme yapmazsın. "
                 "Sadece geçerli JSON döndür.")


def seed_file_section(specialty_key: str, spec_label: str, file_entry: dict,
                      section: dict) -> list[dict]:
    prompt = (
        f"UZMANLIK: {spec_label}\nKAYNAK DOSYA: {file_entry['source_file']} "
        f"(bölüm başlangıç sayfası {section['start_page']})\n"
        f"KONU: {file_entry['topic']}\n\nKAYNAK METIN:\n{section['text'][:6000]}\n\n{_INGEST_CONTRACT}"
    )
    raw = call_llm(SYSTEM_PROMPT, prompt)
    units = parse_units(raw)
    return validate_units(units, specialty_key, file_entry["source_file"],
                          section["start_page"])


def main() -> None:
    inventory = load_inventory()
    ranked = pick_files(inventory)
    total_units = 0
    os.makedirs(os.path.join(PACK, "specialties"), exist_ok=True)
    for specialty_key in SPECIALTIES:
        os.makedirs(os.path.join(PACK, "specialties", specialty_key), exist_ok=True)

    jobs = []
    for specialty_key, entries in sorted(ranked.items()):
        for entry in entries:
            data = load_extracted(entry["source_file"])
            if not data:
                continue
            for section in build_sections(data):
                jobs.append((specialty_key, entry, section))

    log(f"toplam LLM görevi: {len(jobs)} (dosya-bölüm)")
    results: dict[str, list[dict]] = {}
    pages_hit: dict[str, list[int]] = {}

    def run_job(job):
        specialty_key, entry, section = job
        label = SPECIALTIES[specialty_key].label
        try:
            units = seed_file_section(specialty_key, label, entry, section)
        except Exception as exc:
            log(f"  HATA {entry['source_file']} s.{section['start_page']}: {type(exc).__name__}")
            return
        if not units:
            log(f"  bos yanit {entry['source_file']} s.{section['start_page']}")
            return
        with _print_lock:
            results.setdefault(specialty_key, []).extend(units)
            pages_hit.setdefault(entry["source_file"], []).extend(
                unit["source_page"] for unit in units)
            log(f"  + {len(units)} birim | {label} | {os.path.basename(entry['source_file'])} "
                f"bölüm s.{section['start_page']}")

    with ThreadPoolExecutor(max_workers=WORKERS) as pool:
        list(pool.map(run_job, jobs))

    for specialty_key, units in results.items():
        seen, unique = set(), []
        for unit in units:
            key = (unit["topic"].casefold(), unit["unit_kind"],
                   " ".join(unit["statement"].casefold().split()))
            if key in seen:
                continue
            seen.add(key)
            unique.append(unit)
        path = os.path.join(PACK, "specialties", specialty_key, "units.jsonl")
        with open(path, "w", encoding="utf-8") as handle:
            for unit in unique:
                handle.write(json.dumps(unit, ensure_ascii=False) + "\n")
        total_units += len(unique)
        log(f"yazıldı: {specialty_key} -> {len(unique)} birim")

    # Envanter durumlarını güncelle: birim üretilen sayfalardaki alt başlıklar 'structured'
    updated = 0
    for row in inventory:
        if row.get("depth") != 2:
            continue
        hit_pages = pages_hit.get(row.get("source_file", ""), [])
        if not hit_pages:
            continue
        page = row.get("page") or 1
        if any(abs(page - hit) <= 2 for hit in hit_pages):
            row["status"] = "structured"
            updated += 1
    with open(INVENTORY_PATH, "w", encoding="utf-8") as handle:
        json.dump(inventory, handle, ensure_ascii=False, indent=1)
    log(f"envanterde 'structured' işaretlenen alt başlık: {updated}")
    log(f"TOPLAM benzersiz birim: {total_units}")


if __name__ == "__main__":
    main()
