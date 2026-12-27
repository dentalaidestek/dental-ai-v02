#!/usr/bin/env python3
"""Başarısız .ppt/.doc dosyalarını izole soffice profiliyle seri biçimde yeniden dener."""
import json
import os
import sys

sys.path.insert(0, "/home/z/my-project/scripts")
import extract_notes as ex  # noqa: E402


def main() -> None:
    retry = []
    for name in sorted(os.listdir(ex.OUT)):
        if not name.endswith(".json"):
            continue
        path = os.path.join(ex.OUT, name)
        with open(path, encoding="utf-8") as handle:
            data = json.load(handle)
        if data.get("status") == "extracted":
            continue
        extension = os.path.splitext(data.get("rel", ""))[1].lower()
        if extension in {".ppt", ".doc"}:
            retry.append((data["rel"], path))
    print(f"yeniden denenecek: {len(retry)}")
    for rel, _path in retry:
        raw = os.path.join(ex.RAW, rel)
        summary = ex.extract_one(raw)
        flag = "" if summary["status"] == "extracted" else " <<< " + summary["status"]
        print(f"  {rel} ({summary['method']}, {summary['chars']} kar){flag}", flush=True)


if __name__ == "__main__":
    main()
