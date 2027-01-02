#!/usr/bin/env python3
"""Çıkarılmış notlardan konu envanteri + manifest + Bilgi Kapsam Matrisi üretir.

Girdi : /home/z/my-project/extracted/*.json  (extract_notes.py çıktısı)
Çıktı : repo/specialists_knowledge/{topic_inventory.json, manifest.json,
         coverage_matrix.json, coverage_matrix.md}

Envanter satırı: her dosya için dosya-düzeyi konu + her alt başlık (slayt başlığı /
sayfa ilk satırı / DOCX başlık stili) bir satırdır. Durumlar dürüst tutulur:
inventoried / extracted / structured / verified / failed.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import sys
from collections import defaultdict

sys.path.insert(0, "/home/z/my-project/repo")
from app.specialists.registry import SPECIALTIES, specialty_for_folder  # noqa: E402

EXTRACTED = "/home/z/my-project/extracted"
PACK = "/home/z/my-project/repo/specialists_knowledge"

_STAMP = re.compile(r"[_-]?\d{6}[_-]?\d{6}|\(\d\)|\s+\d{2}[.-]\d{2}[.-]\d{2,4}", re.I)


def clean_topic(filename: str) -> str:
    name = os.path.splitext(os.path.basename(filename))[0]
    name = _STAMP.sub("", name)
    name = re.sub(r"[_]+", " ", name)
    name = re.sub(r"\s{2,}", " ", name).strip(" -_.")
    return name or os.path.basename(filename)


def _title_like(line: str) -> bool:
    line = line.strip()
    if not (3 <= len(line) <= 110):
        return False
    if line.endswith((".", ",", ";", ":")) and not re.match(r"^\d", line):
        return False
    words = line.split()
    if len(words) > 14:
        return False
    return True


def pdf_subtopics(page_texts: list[dict]) -> list[dict]:
    out = []
    for page in page_texts:
        lines = [l.strip() for l in (page.get("text") or "").splitlines() if l.strip()]
        if not lines:
            continue
        candidates = lines[:2]
        title = next((c for c in candidates if _title_like(c)), "")
        if not title and _title_like(candidates[0]):
            title = candidates[0]
        if title:
            out.append({"subtopic": title[:140], "page": page["page"]})
    # ardışık duplikeleri ele
    deduped = []
    for item in out:
        if deduped and deduped[-1]["subtopic"] == item["subtopic"]:
            continue
        deduped.append(item)
    return deduped


def slide_subtopics(slide_titles: list[dict]) -> list[dict]:
    out, seen_run = [], None
    for item in slide_titles:
        title = (item.get("title") or "").strip()
        if not title or title == seen_run:
            seen_run = title or seen_run
            continue
        seen_run = title
        out.append({"subtopic": title[:140], "page": item.get("slide", 1)})
    return out


def docx_subtopics(headings: list[dict]) -> list[dict]:
    return [{"subtopic": h["text"][:140], "page": 0} for h in headings[:80]]


def split_rel(rel: str) -> tuple[str, str, str]:
    parts = rel.split("/")
    root = parts[0] if parts else ""
    subject = parts[1] if len(parts) > 2 else (parts[1] if len(parts) > 1 else "")
    teacher = parts[2] if len(parts) > 3 else ""
    return subject, teacher, root


def sha1_file(path: str) -> str:
    digest = hashlib.sha1()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def main() -> None:
    rows: list[dict] = []
    manifest: list[dict] = []
    files = sorted(os.listdir(EXTRACTED))
    for name in files:
        if not name.endswith(".json"):
            continue
        with open(os.path.join(EXTRACTED, name), encoding="utf-8") as handle:
            data = json.load(handle)
        rel = data.get("rel") or name[:-5].replace("__", "/")
        subject, teacher, root = split_rel(rel)
        specialty = specialty_for_folder(subject)
        raw_path = os.path.join("/home/z/my-project/notes_raw", rel)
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
        base = {
            "specialty": specialty, "source_file": rel, "subject": subject,
            "teacher": teacher, "topic": topic,
        }
        rows.append({**base, "topic_path": topic, "subtopic": "", "depth": 1,
                     "page": 1, "pages": data.get("pages", 0),
                     "chars": data.get("chars", 0), "method": data.get("method"),
                     "status": "extracted" if file_status == "extracted" else "failed",
                     "note": data.get("notes", "")})
        if file_status != "extracted":
            continue
        if data.get("slide_titles"):
            subs = slide_subtopics(data["slide_titles"])
        elif data.get("headings"):
            subs = docx_subtopics(data["headings"])
        elif data.get("page_texts"):
            subs = pdf_subtopics(data["page_texts"])
        else:
            subs = []
        for item in subs:
            rows.append({**base, "topic_path": f"{topic} > {item['subtopic']}",
                         "subtopic": item["subtopic"], "depth": 2,
                         "page": item["page"], "pages": data.get("pages", 0),
                         "chars": data.get("chars", 0), "method": data.get("method"),
                         "status": "inventoried", "note": ""})

    os.makedirs(PACK, exist_ok=True)
    with open(os.path.join(PACK, "topic_inventory.json"), "w", encoding="utf-8") as handle:
        json.dump(rows, handle, ensure_ascii=False, indent=1)
    with open(os.path.join(PACK, "manifest.json"), "w", encoding="utf-8") as handle:
        json.dump({"files": manifest, "generated": "2026-12-25",
                   "source_roots": ["3. Sınıf DHF", "3. Sınıf", "5. Sınıf"],
                   "inaccessible_sources": [{
                       "url": "https://ogratauniedu-my.sharepoint.com/:f:/g/personal/umral_yildirim23_ogr_atauni_edu_tr/",
                       "folder": "Notlar 4.sınıf ümo",
                       "reason": "403 - kurumsal girişe yönlendiriyor; anonim erişime kapalı"}]},
                  handle, ensure_ascii=False, indent=1)

    # --- Kapsam matrisi ---
    by_topic: dict[tuple[str, str], dict] = {}
    specialty_totals: dict[str, dict] = defaultdict(lambda: {
        "files": 0, "files_extracted": 0, "files_failed": 0, "topics": set(),
        "subtopics": 0, "inventoried": 0, "extracted": 0, "structured": 0,
        "verified": 0, "failed": 0})
    for row in rows:
        totals = specialty_totals[row["specialty"]]
        if row["depth"] == 1:
            totals["files"] += 1
            if row["status"] == "extracted":
                totals["files_extracted"] += 1
            elif row["status"] == "failed":
                totals["files_failed"] += 1
            totals["topics"].add(row["topic"])
            continue
        totals["subtopics"] += 1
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
        totals = specialty_totals.get(key)
        if not totals:
            continue
        summary.append({
            "specialty": key, "label": SPECIALTIES[key].label,
            "files": totals["files"], "files_extracted": totals["files_extracted"],
            "files_failed": totals["files_failed"],
            "topics": len(totals["topics"]), "subtopics": totals["subtopics"],
            "inventoried": totals["inventoried"], "structured": totals["structured"],
            "verified": totals["verified"],
            "coverage_note": "envanter tamam; yapılandırılmış birim üretimi sürüyor"})
    matrix = {"generated": "2026-12-25", "cells": cells, "summary": summary}
    with open(os.path.join(PACK, "coverage_matrix.json"), "w", encoding="utf-8") as handle:
        json.dump(matrix, handle, ensure_ascii=False, indent=1)

    # --- Insan okunur matris ---
    lines = [
        "# Bilgi Kapsam Matrisi (Knowledge Coverage Matrix)",
        "",
        "Oluşturulma: 2026-12-25 · Kaynaklar: 3 Yandex Disk klasörü (218 dosya) · "
        "SharePoint '4. Sınıf' klasörü ERİŞİLEMEDİ (403).",
        "",
        "Durumlar: `inventoried` = başlık envantere alındı · `extracted` = metin çıkarıldı · "
        "`structured` = yapılandırılmış bilgi birimleri üretildi · `verified` = sınavla doğrulandı · "
        "`missing` = envanterde olan ama bilgi birimi henüz üretilmeyen alt başlık.",
        "",
        "Sistem, alt başlıkların tamamı `verified` olmadan kendisini yüzde yüz kapsamda GÖSTERMEZ.",
        "",
        "| Uzmanlık | Dosya | Çıkarılan | Konu | Alt başlık | Env. | Yapılandırılmış | Doğrulanan | Eksik |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    for item in summary:
        missing = item["inventoried"] + 0
        lines.append(
            f"| {item['label']} | {item['files']} | {item['files_extracted']} | "
            f"{item['topics']} | {item['subtopics']} | {item['subtopics']} | "
            f"{item['structured']} | {item['verified']} | {missing} |")
    totals_row = specialty_totals
    total_files = sum(t["files"] for t in totals_row.values())
    total_extracted = sum(t["files_extracted"] for t in totals_row.values())
    total_topics = sum(len(t["topics"]) for t in totals_row.values())
    total_subs = sum(t["subtopics"] for t in totals_row.values())
    lines.append(f"| **TOPLAM** | **{total_files}** | **{total_extracted}** | **{total_topics}** | "
                 f"**{total_subs}** | **{total_subs}** | **0** | **0** | **{total_subs}** |")
    lines += ["", "## Alt konu kırılımı (dosya bazında ilk 40 satır)", "",
              "| Uzmanlık | Konu | Alt başlık | Sayfa |", "|---|---|---|---|"]
    for cell in cells[:40]:
        lines.append(f"| {cell['specialty']} | {cell['topic'][:48]} | {cell['subtopic_count']} | - |")
    with open(os.path.join(PACK, "coverage_matrix.md"), "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines))

    print(f"envanter satırları: {len(rows)} (dosya: {len(manifest)})")
    print(f"matris hücreleri: {len(cells)}")
    failed = [m for m in manifest if m["status"] != "extracted"]
    print(f"çıkarılamayan dosya: {len(failed)}")
    for item in failed:
        print("  -", item["file"], "|", item["method"], "|", item["notes"][:60])


if __name__ == "__main__":
    main()
