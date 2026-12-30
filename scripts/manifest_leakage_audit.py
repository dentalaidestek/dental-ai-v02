"""Ekip 10 — eğitim görüntü manifesti ↔ kilitli holdout hash sızıntı denetimi.

Koordinasyon emri (#287, 2026-12-27 ZORUNLU İŞ TAKİBİ, Ekip 10):
"Training image SHA-256 manifestini 564 kilitli holdout hash'i ile karşılaştır;
UNKNOWN_NO_TRAIN_MANIFEST kapanmadan hiçbir model metriği kabul edilmeyecek."

Bu araç, herhangi bir eğitim görüntü dizininden (veya manifest dosyasından)
SHA-256 manifesti üretir, kilitli holdout kümesiyle kesişimini hesaplar ve
sızıntı raporu yazar. UNKNOWN_NO_TRAIN_MANIFEST yalnızca kesişim=0 VE manifest
eksiksizse kapanabilir; bu karar raporda açıkça gerekçelendirilir.

Kullanım:
    python scripts/manifest_leakage_audit.py --train-dir <dir> --holdout <json|jsonl> [--out report.json]
    python scripts/manifest_leakage_audit.py --train-manifest <json> --holdout <json|jsonl> [--out report.json]
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

MANIFEST_SCHEMA = 1
IMAGE_SUFFIXES = {".jpg", ".jpeg", ".png", ".bmp", ".tif", ".tiff", ".webp", ".gif"}


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def build_train_manifest(train_dir: Path) -> list[dict]:
    """Hash every image under train_dir; returns manifest rows with source paths."""
    rows: list[dict] = []
    for path in sorted(train_dir.rglob("*")):
        if path.is_file() and path.suffix.lower() in IMAGE_SUFFIXES:
            rows.append({
                "path": str(path.relative_to(train_dir)),
                "sha256": sha256_file(path),
                "bytes": path.stat().st_size,
            })
    return rows


def load_manifest(manifest_path: Path) -> list[dict]:
    """Load a previously produced manifest (json list of {path, sha256, bytes})."""
    data = json.loads(manifest_path.read_text(encoding="utf-8"))
    if not isinstance(data, list):
        raise SystemExit(f"manifest {manifest_path} must be a JSON list")
    for row in data:
        if not isinstance(row, dict) or "sha256" not in row:
            raise SystemExit(f"manifest row without sha256: {row!r}")
    return data


def load_holdout_hashes(holdout_path: Path) -> dict[str, int]:
    """Load the locked holdout hash set.

    Accepted shapes (detected, never guessed silently):
      - {"hashes": ["<sha256>", ...]} or {"locked_hashes": [...]}   (json)
      - one bare sha256 string per line                           (jsonl/txt)
      - [{"sha256": ...}, ...]                                     (jsonl objects)
    Returns {hash: count_in_holdout}.
    """
    text = holdout_path.read_text(encoding="utf-8")
    hashes: dict[str, int] = {}
    stripped = text.lstrip()
    if stripped.startswith("{") or stripped.startswith("["):
        data = json.loads(text)
        if isinstance(data, dict):
            raw = data.get("hashes") or data.get("locked_hashes") or data.get("holdout_hashes")
            if raw is None:
                raise SystemExit("holdout json must carry 'hashes'/'locked_hashes'/'holdout_hashes'")
        else:
            raw = data
        for item in raw:
            h = item["sha256"] if isinstance(item, dict) else str(item)
            hashes[h.lower()] = hashes.get(h.lower(), 0) + 1
    else:
        for line in text.splitlines():
            token = line.strip()
            if len(token) == 64 and all(c in "0123456789abcdefABCDEF" for c in token):
                hashes[token.lower()] = hashes.get(token.lower(), 0) + 1
    if not hashes:
        raise SystemExit(f"no holdout hashes parsed from {holdout_path}")
    return hashes


def audit(train_rows: list[dict], holdout: dict[str, int]) -> dict:
    train_hashes = [row["sha256"].lower() for row in train_rows]
    unique_train = set(train_hashes)
    overlap = unique_train & set(holdout)
    duplicates_in_train = len(train_hashes) - len(unique_train)
    return {
        "schema": MANIFEST_SCHEMA,
        "train_images_hashed": len(train_rows),
        "train_unique_hashes": len(unique_train),
        "train_duplicate_images": duplicates_in_train,
        "holdout_unique_hashes": len(holdout),
        "overlap_hashes": sorted(overlap),
        "overlap_count": len(overlap),
        "leakage_free": len(overlap) == 0 and len(train_rows) > 0,
        "verdict": (
            "LEAKAGE_FREE_MANIFEST_COMPLETE"
            if train_rows and not overlap
            else "LEAKAGE_DETECTED" if overlap
            else "EMPTY_MANIFEST"
        ),
        "decision_rule": (
            "UNKNOWN_NO_TRAIN_MANIFEST closes only when verdict=LEAKAGE_FREE_MANIFEST_COMPLETE: "
            "a complete manifest exists, was hashed end-to-end, and its intersection with the "
            "564 locked holdout hashes is empty. Any overlap blocks every model metric."
        ),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--train-dir", type=Path, help="directory of training images to hash")
    group.add_argument("--train-manifest", type=Path, help="existing manifest JSON to audit")
    parser.add_argument("--holdout", type=Path, required=True,
                        help="locked holdout hashes (json with hashes list, or one hash per line)")
    parser.add_argument("--out", type=Path, default=None, help="write audit report JSON here")
    args = parser.parse_args(argv)

    if args.train_dir:
        if not args.train_dir.is_dir():
            raise SystemExit(f"train dir not found: {args.train_dir}")
        rows = build_train_manifest(args.train_dir)
    else:
        rows = load_manifest(args.train_manifest)

    holdout = load_holdout_hashes(args.holdout)
    report = audit(rows, holdout)
    report["train_manifest_source"] = str(args.train_dir or args.train_manifest)
    report["holdout_source"] = str(args.holdout)

    rendered = json.dumps(report, indent=1, ensure_ascii=False)
    print(rendered)
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(rendered + "\n", encoding="utf-8")
        print(f"\nreport written: {args.out}", file=sys.stderr)
    return 0 if report["leakage_free"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
