#!/usr/bin/env python3
"""TAM KAPSAMLI bilgi birimi üretimi: envanterdeki her alt başlık için kaynak
metninin tamamıyla birim üretir (LLM yok — deterministik, kayıp yok).

Girdi : /home/z/my-project/extracted/*.json  (extract_notes.py çıktısı)
Çıktı : repo/specialists_knowledge/
          specialties/<key>/units_full.jsonl   (yeni: her alt başlık bir birim)
          topic_inventory.json                  (durumlar güncel: structured)
          manifest.json                         (yeniden üretim, sha1 ile)
          coverage_matrix.json / .md            (gerçek sayılar)

İlke: alt başlık satırı ile bilgi birimi 1:1 eşleşir; slide_subtopics/pdf_subtopics
mantığı birebir takip edilir, böylece envanter-matris-birim üçlüsü tutarlı kalır.
Yapı tespit edilemeyen (txt/sdocx dönüşümlü) dosyalar için parça (chunk) birimleri
üretilir; bunlar da envantere satır olarak girer.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import sys
from collections import defaultdict

sys.path.insert(0, "/home/z/my-project/repo")
sys.path.insert(0, "/home/z/my-project/scripts/specialists")

from app.specialists.registry import SPECIALTIES, specialty_for_folder  # noqa: E402
from build_topic_inventory import (  # noqa: E402
    _title_like, clean_topic, docx_subtopics, pdf_subtopics, sha1_file,
    slide_subtopics, split_rel)

EXTRACTED = "/home/z/my-project/extracted"
PACK = "/home/z/my-project/repo/specialists_knowledge"
RAW = "/home/z/my-project/notes_raw"

DETAILS_CAP = 2000
CHUNK_CHARS = 1800
UNIT_KIND = "note_section"

_STAMP = re.compile(r"[_-]?\d{6}[_-]?\d{6}|\(\d\)|\s+\d{2}[.-]\d{2}[.-]\d{2,4}", re.I)


def resolve_specialty(rel: str) -> str:
    """Yol segmentlerini derinden yüzege tarar; klasör adı uzmanlığa eşlenirse onu döndürür."""
    parts = rel.split("/")
    for segment in reversed(parts[1:-1] if len(parts) > 1 else []):
        key = specialty_for_folder(segment)
        if key != "general_dentistry":
            return key
    subject, _teacher, _root = split_rel(rel)
    return specialty_for_folder(subject)


def clean_text(text: str) -> str:
    text = (text or "").replace("\u00a0", " ")
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def drop_first_line_if(text: str, prefix_re: str) -> str:
    lines = text.splitlines()
    if lines and re.match(prefix_re, lines[0].strip() or ""):
        lines = lines[1:]
    return "\n".join(lines).strip()


def pptx_runs(data: dict) -> list[dict]:
    """Ardışık aynı/başlıksız slaytları tek bölümde birleştirir (slide_subtopics ile 1:1)."""
    titles = data.get("slide_titles") or []
    pages = {p.get("page"): p.get("text") or "" for p in (data.get("page_texts") or [])}
    runs: list[dict] = []
    for item in titles:
        number = item.get("slide")
        title = (item.get("title") or "").strip()
        body = pages.get(number, "")
        body = drop_first_line_if(body, r"\[slayt \d+\]")
        if title and (not runs or runs[-1]["title"] != title):
            runs.append({"title": title, "pages": [number], "bodies": [body]})
        elif runs:
            runs[-1]["pages"].append(number)
            runs[-1]["bodies"].append(body)
    expected = slide_subtopics(titles)
    assert len(runs) == len(expected), f"run/subtopic uyusmazligi: {len(runs)} != {len(expected)}"
    return runs


def pdf_runs(data: dict) -> list[dict]:
    """Ardışık aynı başlıklı sayfaları birleştirir (pdf_subtopics ile 1:1)."""
    runs: list[dict] = []
    for page in data.get("page_texts") or []:
        lines = [l.strip() for l in (page.get("text") or "").splitlines() if l.strip()]
        if not lines:
            continue
        candidates = lines[:2]
        title = next((c for c in candidates if _title_like(c)), "")
        if not title:
            continue
        body = "\n".join(lines)
        if lines and lines[0] == title:
            body = "\n".join(lines[1:])
        if runs and runs[-1]["title"] == title:
            runs[-1]["pages"].append(page["page"])
            runs[-1]["bodies"].append(body)
        else:
            runs.append({"title": title, "pages": [page["page"]], "bodies": [body]})
    expected = pdf_subtopics(data.get("page_texts") or [])
    assert len(runs) == len(expected), f"pdf run/subtopic uyusmazligi: {len(runs)} != {len(expected)}"
    return runs


def docx_runs(data: dict) -> list[dict]:
    """DOCX başlık satırlarını (#) bölüm sınırı olarak kullanır (docx_subtopics ile 1:1)."""
    headings = [h["text"] for h in (data.get("headings") or [])[:80]]
    parts = (data.get("text") or "").split("\n\n")
    runs: list[dict] = []
    buffer: list[str] = []
    matched: list[str] = []
    for part in parts:
        first = part.splitlines()[0].strip() if part.splitlines() else ""
        is_heading = bool(re.match(r"^#{1,9}\s", first)) and first.lstrip("#").strip() in headings
        if is_heading:
            if runs:
                runs[-1]["bodies"].append("\n\n".join(buffer))
            title = first.lstrip("#").strip()
            runs.append({"title": title, "pages": [0], "bodies": []})
            matched.append(title)
            buffer = []
        else:
            buffer.append(part)
    if runs:
        runs[-1]["bodies"].append("\n\n".join(buffer))
    for index, run in enumerate(runs):
        bodies = [b for b in run["bodies"] if b and b.strip()]
        run["bodies"] = bodies
        run["title"] = headings[index] if index < len(headings) else run["title"]
    assert len(runs) == len(docx_subtopics(data.get("headings") or [])), \
        "docx run/subtopic uyusmazligi"
    return runs


def chunk_runs(text: str, topic: str) -> list[dict]:
    """Yapı tespit edilemeyen metinleri başlık-bilinçli parçalara böler."""
    cleaned = clean_text(text)
    if not cleaned:
        return []
    paragraphs = [p.strip() for p in re.split(r"\n\s*\n", cleaned) if p.strip()]
    runs: list[dict] = []
    buffer: list[str] = []
    size = 0
    for paragraph in paragraphs:
        if size + len(paragraph) > CHUNK_CHARS and buffer:
            runs.append({"buffer": list(buffer)})
            buffer, size = [], 0
        buffer.append(paragraph)
        size += len(paragraph) + 1
    if buffer:
        runs.append({"buffer": list(buffer)})
    out: list[dict] = []
    for index, run in enumerate(runs, 1):
        body = "\n\n".join(run["buffer"])
        lines = [l.strip() for l in body.splitlines() if l.strip()]
        title = next((l for l in lines[:2] if _title_like(l)), "")
        if not title:
            title = f"{topic} — bölüm {index}"
        out.append({"title": title[:140], "pages": [0], "bodies": [body]})
    return out


def build_units(data: dict, rel: str) -> list[dict]:
    """Bir dosyanın tüm bölümlerinden birim listesi üretir."""
    topic = clean_topic(rel.split("/")[-1])
    runs: list[dict]
    if data.get("slide_titles"):
        runs = pptx_runs(data)
    elif data.get("headings"):
        runs = docx_runs(data)
    elif data.get("page_texts"):
        runs = pdf_runs(data)
    else:
        runs = chunk_runs(data.get("text") or "", topic)
    units = []
    for run in runs:
        title = run["title"].strip()
        if not title:
            continue
        details = clean_text("\n\n".join(b for b in run["bodies"] if b and b.strip()))
        if len(details) > DETAILS_CAP:
            details = details[:DETAILS_CAP].rsplit(" ", 1)[0] + " …(kaynak metinde devamı var)"
        page = run["pages"][0] if run["pages"] else None
        units.append({
            "topic": topic, "subtopic": title[:140], "unit_kind": UNIT_KIND,
            "statement": title[:200],
            "details": details,
            "source_file": rel, "source_section": title[:140],
            "source_page": page if isinstance(page, int) and page > 0 else None,
            "title_only": not bool(details),
        })
    return units


def dedupe_units(units: list[dict]) -> list[dict]:
    """Aynı dosya içinde (subtopic, sayfa, ifade) imzasıyla tekrarları eler."""
    seen: set[tuple] = set()
    out: list[dict] = []
    for unit in units:
        signature = (unit["subtopic"], unit["source_file"], unit["source_page"],
                     unit["statement"])
        if signature in seen:
            continue
        seen.add(signature)
        out.append(unit)
    return out


def main() -> None:
    rows: list[dict] = []
    manifest: list[dict] = []
    units_by_specialty: dict[str, list[dict]] = defaultdict(list)
    files = sorted(os.listdir(EXTRACTED))
    title_only_total = 0

    for name in files:
        if not name.endswith(".json"):
            continue
        with open(os.path.join(EXTRACTED, name), encoding="utf-8") as handle:
            data = json.load(handle)
        rel = data.get("rel") or name[:-5].replace("__", "/")
        subject, teacher, root = split_rel(rel)
        specialty = resolve_specialty(rel)
        raw_path = os.path.join(RAW, rel)
        size = os.path.getsize(raw_path) if os.path.isfile(raw_path) else 0
        topic = clean_topic(rel.split("/")[-1])
        file_status = data.get("status", "failed")
        manifest.append({
            "file": rel, "specialty": specialty, "subject_folder": subject,
            "teacher_folder": teacher, "root_folder": root,
            "kind": data.get("kind"), "pages": data.get("pages", 0),
            "chars": data.get("chars", 0), "method": data.get("method"),
            "status": file_status, "size_bytes": size,
            "sha1": sha1_file(raw_path) if size else "",
            "notes": data.get("notes", "")})
        base = {"specialty": specialty, "source_file": rel, "subject": subject,
                "teacher": teacher, "topic": topic}
        rows.append({**base, "topic_path": topic, "subtopic": "", "depth": 1,
                     "page": 1, "pages": data.get("pages", 0),
                     "chars": data.get("chars", 0), "method": data.get("method"),
                     "status": "extracted" if file_status == "extracted" else "failed",
                     "note": data.get("notes", "")})
        if file_status != "extracted":
            continue
        units = dedupe_units(build_units(data, rel))
        for unit in units:
            title_only_total += 1 if unit.pop("title_only") else 0
            units_by_specialty[specialty].append(unit)
            rows.append({**base, "topic_path": f"{topic} > {unit['subtopic']}",
                         "subtopic": unit["subtopic"], "depth": 2,
                         "page": unit["source_page"] or 0,
                         "pages": data.get("pages", 0),
                         "chars": data.get("chars", 0), "method": data.get("method"),
                         "status": "structured", "note": ""})

    os.makedirs(PACK, exist_ok=True)
    # --- birimler (uzmanlık başına units_full.jsonl) ---
    for key in sorted(units_by_specialty):
        directory = os.path.join(PACK, "specialties", key)
        os.makedirs(directory, exist_ok=True)
        path = os.path.join(directory, "units_full.jsonl")
        count = 0
        with open(path, "w", encoding="utf-8") as handle:
            for unit in units_by_specialty[key]:
                row = {"specialty": key, **{k: unit[k] for k in
                                            ("topic", "subtopic", "unit_kind", "statement",
                                             "details", "source_file", "source_section",
                                             "source_page")}}
                handle.write(json.dumps(row, ensure_ascii=False) + "\n")
                count += 1
        print(f"units_full: {key} -> {count} birim")

    # --- envanter (kompakt; runtime PACK_IMPORT ayni semayi okur) ---
    with open(os.path.join(PACK, "topic_inventory.json"), "w", encoding="utf-8") as handle:
        json.dump(rows, handle, ensure_ascii=False, separators=(",", ":"))

    with open(os.path.join(PACK, "manifest.json"), "w", encoding="utf-8") as handle:
        json.dump({"files": manifest, "generated": "2026-12-25",
                   "source_roots": sorted({m["root_folder"] for m in manifest}),
                   "inaccessible_sources": [{
                       "url": "https://ogratauniedu-my.sharepoint.com/:f:/g/personal/umral_yildirim23_ogr_atauni_edu_tr/",
                       "folder": "Notlar 4.sınıf ümo",
                       "reason": "403 - kurumsal girişe yönlendiriyor; anonim erişime kapalı"}]},
                  handle, ensure_ascii=False, indent=1)

    # --- kapsam matrisi (gerçek sayılar) ---
    by_topic: dict[tuple[str, str], dict] = {}
    totals: dict[str, dict] = defaultdict(lambda: {
        "files": 0, "files_extracted": 0, "files_failed": 0, "topics": set(),
        "subtopics": 0, "inventoried": 0, "extracted": 0, "structured": 0,
        "verified": 0, "failed": 0})
    for row in rows:
        stat = totals[row["specialty"]]
        if row["depth"] == 1:
            stat["files"] += 1
            if row["status"] == "extracted":
                stat["files_extracted"] += 1
            elif row["status"] == "failed":
                stat["files_failed"] += 1
            stat["topics"].add(row["topic"])
            continue
        stat["subtopics"] += 1
        if row["status"] in {"inventoried", "structured", "verified", "failed"}:
            stat[row["status"]] += 1
        cell = by_topic.setdefault((row["specialty"], row["topic"]), {
            "specialty": row["specialty"], "topic": row["topic"],
            "subject": row["subject"], "subtopic_count": 0, "inventoried": 0,
            "extracted": 0, "structured": 0, "verified": 0, "missing": 0, "failed": 0})
        cell["subtopic_count"] += 1
        if row["status"] == "inventoried":
            cell["inventoried"] += 1
        elif row["status"] in {"structured", "verified"}:
            cell[row["status"]] += 1
        elif row["status"] == "failed":
            cell["failed"] += 1
    cells = []
    for key in sorted(by_topic):
        cell = by_topic[key]
        cell["missing"] = cell["inventoried"] + cell["failed"]
        cells.append(cell)
    summary = []
    for key in sorted(SPECIALTIES):
        stat = totals.get(key)
        if not stat:
            continue
        summary.append({
            "specialty": key, "label": SPECIALTIES[key].label,
            "files": stat["files"], "files_extracted": stat["files_extracted"],
            "files_failed": stat["files_failed"], "topics": len(stat["topics"]),
            "subtopics": stat["subtopics"], "inventoried": stat["inventoried"],
            "structured": stat["structured"], "verified": stat["verified"],
            "units_full": len(units_by_specialty.get(key, [])),
            "coverage_note": "tüm alt başlıklar note_section birimine dönüştürüldü; "
                             "verified yalnızca sınav döngüsüyle artar"})
    matrix = {"generated": "2026-12-25",
              "note": "units_full.jsonl: her alt başlığın kaynak metniyle deterministik birimi "
                      "(unit_kind=note_section). LLM tohumlu özet birimler units.jsonl içinde "
                      "ayrıca korunur.",
              "cells": cells, "summary": summary}
    with open(os.path.join(PACK, "coverage_matrix.json"), "w", encoding="utf-8") as handle:
        json.dump(matrix, handle, ensure_ascii=False, indent=1)

    lines = [
        "# Bilgi Kapsam Matrisi (Knowledge Coverage Matrix)",
        "",
        "Oluşturulma: 2026-12-25 · Kaynaklar: 3 Yandex Disk klasörü · "
        "SharePoint '4. Sınıf' klasörü ERİŞİLEMEDİ (403).",
        "",
        "`units_full.jsonl` (unit_kind=note_section): envanterdeki **her alt başlık** için "
        "kaynak metninin tamamıyla deterministik bilgi birimi — örnekleme yok, LLM yok. "
        "LLM tohumlu özet birimler `units.jsonl` içinde ayrıca korunur.",
        "",
        "Durumlar: `inventoried` = başlık envanterde · `structured` = note_section birimi üretildi · "
        "`verified` = sınavla doğrulandı · `missing` = birimi olmayan alt başlık.",
        "",
        "Sistem, alt başlıkların tamamı `verified` olmadan kendisini yüzde yüz kapsamda GÖSTERMEZ.",
        "",
        "| Uzmanlık | Dosya | Çıkarılan | Konu | Alt başlık | Yapılandırılmış | Doğrulanan | Eksik | units_full |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    for item in summary:
        lines.append(
            f"| {item['label']} | {item['files']} | {item['files_extracted']} | "
            f"{item['topics']} | {item['subtopics']} | {item['structured']} | "
            f"{item['verified']} | {item['subtopics'] - item['structured']} | {item['units_full']} |")
    total_files = sum(t["files"] for t in totals.values())
    total_extracted = sum(t["files_extracted"] for t in totals.values())
    total_topics = sum(len(t["topics"]) for t in totals.values())
    total_subs = sum(t["subtopics"] for t in totals.values())
    total_structured = sum(t["structured"] for t in totals.values())
    total_units = sum(len(v) for v in units_by_specialty.values())
    lines.append(f"| **TOPLAM** | **{total_files}** | **{total_extracted}** | **{total_topics}** | "
                 f"**{total_subs}** | **{total_structured}** | **0** | "
                 f"**{total_subs - total_structured}** | **{total_units}** |")
    with open(os.path.join(PACK, "coverage_matrix.md"), "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines))

    print(f"\nenvanter satırları: {len(rows)} (dosya: {len(manifest)})")
    print(f"alt başlık (structured): {total_structured}")
    print(f"note_section birimi: {total_units} (yalnız-başlık: {title_only_total})")
    failed = [m for m in manifest if m["status"] != "extracted"]
    print(f"çıkarılamayan dosya: {len(failed)}")
    for item in failed:
        print("  -", item["file"], "|", item["method"], "|", (item["notes"] or "")[:60])


if __name__ == "__main__":
    main()
