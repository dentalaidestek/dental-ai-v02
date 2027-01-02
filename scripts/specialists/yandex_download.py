#!/usr/bin/env python3
"""Yandex Disk public klasörlerini notes_raw/ altına tam yapıyla indirir.

Kullanım: python3 scripts/yandex_download.py
Çıktı: /home/z/my-project/notes_raw/<root>/<...>/dosya
"""
from __future__ import annotations

import json
import os
import sys
import time
import urllib.parse
import urllib.request

API = "https://cloud-api.yandex.net/v1/disk/public/resources"
DL = API + "/download"
RAW = "/home/z/my-project/notes_raw"

FOLDERS = [
    "https://disk.yandex.com.tr/d/2iPAZVj63exMWw",
    "https://disk.yandex.com.tr/d/a2d3W5IsFEO7ow",
    "https://disk.yandex.com.tr/d/ABd9eyE-_-bbWw",
]

_last_call = 0.0


def _throttle(min_gap: float = 0.35) -> None:
    global _last_call
    wait = _last_call + min_gap - time.time()
    if wait > 0:
        time.sleep(wait)
    _last_call = time.time()


def get_json(url: str, tries: int = 5):
    for attempt in range(tries):
        try:
            _throttle()
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=90) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except Exception as exc:
            if attempt == tries - 1:
                raise
            time.sleep(2.0 * (attempt + 1))
    return None


def list_dir(public_key: str, path: str, offset: int, limit: int = 200) -> dict:
    q = urllib.parse.urlencode({"public_key": public_key, "path": path,
                                "offset": offset, "limit": limit,
                                "sort": "name"})
    return get_json(f"{API}?{q}")


def fetch_bytes(href: str, dest: str) -> str:
    if os.path.exists(dest) and os.path.getsize(dest) > 0:
        return "skip"
    tmp = dest + ".part"
    for attempt in range(3):
        try:
            _throttle()
            req = urllib.request.Request(href, headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=900) as resp, open(tmp, "wb") as out:
                while True:
                    chunk = resp.read(1 << 20)
                    if not chunk:
                        break
                    out.write(chunk)
            os.replace(tmp, dest)
            return "ok"
        except Exception:
            time.sleep(3.0 * (attempt + 1))
    if os.path.exists(tmp):
        os.remove(tmp)
    return "fail"


def download_file(public_key: str, path: str, dest: str) -> str:
    if os.path.exists(dest) and os.path.getsize(dest) > 0:
        return "skip"
    q = urllib.parse.urlencode({"public_key": public_key, "path": path})
    data = get_json(f"{DL}?{q}")
    href = (data or {}).get("href")
    if not href:
        return "no-href"
    return fetch_bytes(href, dest)


def walk(public_key: str, path: str, rel: str) -> int:
    total = 0
    offset = 0
    while True:
        data = list_dir(public_key, path, offset)
        if data is None:
            print(f"LIST-FAIL {path}", flush=True)
            break
        embedded = data.get("_embedded") or {}
        items = embedded.get("items") or []
        for item in items:
            name = item.get("name") or "?"
            item_path = item.get("path") or ""
            if item.get("type") in ("dir", "directory"):
                total += walk(public_key, item_path, os.path.join(rel, name))
            else:
                dest = os.path.join(RAW, rel, name)
                os.makedirs(os.path.dirname(dest), exist_ok=True)
                status = download_file(public_key, item_path, dest)
                size = item.get("size", "?")
                print(f"{status} {dest} ({size} B)", flush=True)
                total += 1
        offset += len(items)
        total_items = embedded.get("total")
        if not items or (total_items is not None and offset >= total_items):
            break
    return total


def main() -> None:
    os.makedirs(RAW, exist_ok=True)
    grand = 0
    for url in FOLDERS:
        _throttle()
        q = urllib.parse.urlencode({"public_key": url})
        root = get_json(f"{API}?{q}")
        if root is None:
            print(f"ROOT-FAIL {url}", flush=True)
            continue
        name = root.get("name") or url.rsplit("/", 1)[-1]
        print(f"ROOT: {name} ({root.get('type')})", flush=True)
        if root.get("type") == "file":
            dest = os.path.join(RAW, name)
            os.makedirs(RAW, exist_ok=True)
            print(download_file(url, root.get("path", ""), dest) + " " + dest, flush=True)
            grand += 1
            continue
        count = walk(url, root.get("path", ""), name)
        print(f"ROOT-DONE {name}: {count} dosya", flush=True)
        grand += count
    print(f"TOPLAM: {grand} dosya", flush=True)


if __name__ == "__main__":
    main()
