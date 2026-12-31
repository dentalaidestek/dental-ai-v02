#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Scored raporların REPO sürümünü üretir: bireysel resmî anahtar harfleri çıkarılır.

Kural: scored.json'un tam sürümü (hatalar[].true_answer dahil) yalnız yerel ortam +
sahibe teslim paketinde kalır. Repo sürümü (_public.json) agregaları ve anahtarsız hata
listesini taşır.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path


def sanitize(scored: dict) -> dict:
    out = json.loads(json.dumps(scored, ensure_ascii=False))
    errs = out.get("hatalar", [])
    for e in errs:
        e.pop("true_answer", None)
    out["rapor_sozlesi"] = ("bireysel resmî anahtar harfleri repo sürümünde çıkarılmıştır; "
                            "tam sürüm sahibe teslim paketindedir")
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("scored_files", nargs="+")
    args = ap.parse_args()
    for p in args.scored_files:
        src = Path(p)
        data = json.loads(src.read_text(encoding="utf-8"))
        dst = src.with_name(src.stem + "_public.json")
        dst.write_text(json.dumps(sanitize(data), ensure_ascii=False, indent=1), encoding="utf-8")
        print(f"{src.name} -> {dst.name}")


if __name__ == "__main__":
    main()
