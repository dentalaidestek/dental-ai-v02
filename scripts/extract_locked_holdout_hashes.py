#!/usr/bin/env python3
"""Ekip 10 — 564 kilitli holdout SHA-256 hash setini gömülü 80x80 artifact'tan çıkarır ve dosyalar.

Koordinasyon emri (#287 ZORUNLU İŞ TAKİBİ, Ekip 10 + çapraz kontrol):
"Eğitim görüntülerinin SHA-256 manifestini 564 kilitli holdout hash'i ile karşılaştır" —
karşılaştırmanın ÇALIŞMASI için hash setinin repoda dosya olarak durması gerekir. Bu
script hash setini `state/holdout_exclusion_sha256.txt` kaynağından çıkarır, doğrular ve
`evaluation/vision/locked_holdout_hashes_564.txt` + provenance JSON yazar.

Kanıt zinciri (2026-12-28 probe):
  - Kaggle'da KOŞAN `dentalai-80x80-v4-3-continue` kernel'ının gömülü artifact'ı
    (sha256 550a94f59e03c60d7594c7c4597adeb67f9fd5569e0c6810b455528a99936715, 150020 B)
    yerel V4.2 artifact kopyasıyla bayt-bayt aynıdır; hash seti bu artifact'ın
    `state/holdout_exclusion_sha256.txt` üyesinden gelir.
Ayrıntı: evaluation/vision/kaggle_v43_status_probe.json

Kullanım:
  python3 scripts/extract_locked_holdout_hashes.py --artifact <artifact.zip> \
      [--out evaluation/vision/locked_holdout_hashes_564.txt] \
      [--provenance evaluation/vision/locked_holdout_hashes_564.provenance.json] \
      [--expect-count 564]
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
import time
import zipfile
from pathlib import Path

ARTIFACT_MEMBER = "state/holdout_exclusion_sha256.txt"
ARTIFACT_SHA256 = "550a94f59e03c60d7594c7c4597adeb67f9fd5569e0c6810b455528a99936715"
EXPECTED_COUNT = 564


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--artifact", type=Path, required=True,
                         help="80x80 embedded artifact zip (v4_artifact.zip)")
    parser.add_argument("--out", type=Path,
                        default=Path("evaluation/vision/locked_holdout_hashes_564.txt"))
    parser.add_argument("--provenance", type=Path,
                        default=Path("evaluation/vision/locked_holdout_hashes_564.provenance.json"))
    parser.add_argument("--expect-count", type=int, default=EXPECTED_COUNT)
    args = parser.parse_args(argv)

    blob = args.artifact.read_bytes()
    artifact_sha = hashlib.sha256(blob).hexdigest()
    with zipfile.ZipFile(args.artifact) as z:
        member_names = set(z.namelist())
        if ARTIFACT_MEMBER not in member_names:
            raise SystemExit(f"artifact missing {ARTIFACT_MEMBER}; members: {sorted(member_names)}")
        raw = z.read(ARTIFACT_MEMBER).decode("utf-8")

    hashes = sorted({line.strip().lower() for line in raw.splitlines() if line.strip()})
    bad = [h for h in hashes if len(h) != 64 or any(c not in "0123456789abcdef" for c in h)]
    if bad:
        raise SystemExit(f"non-hex holdout entries: {bad[:3]} ...")
    if len(hashes) != args.expect_count:
        raise SystemExit(f"expected {args.expect_count} unique hashes, got {len(hashes)}")

    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text("\n".join(hashes) + "\n", encoding="utf-8")

    prov = {
        "schema": 1,
        "record_type": "LOCKED_HOLDOUT_HASH_FILE_PROVENANCE",
        "created_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "hash_file": str(args.out),
        "hash_count": len(hashes),
        "hash_file_sha256": hashlib.sha256(("\n".join(hashes) + "\n").encode()).hexdigest(),
        "source_artifact": {
            "path_supplied": str(args.artifact),
            "sha256": artifact_sha,
            "bytes": len(blob),
            "sha256_matches_known_embedded_artifact": artifact_sha == ARTIFACT_SHA256,
            "member": ARTIFACT_MEMBER,
        },
        "evidence_chain": [
            "Kaggle kernel cihanakak47/dentalai-80x80-v4-3-continue (version 1) was probed live via the "
            "authenticated Kaggle API on 2026-12-27T19:43:00Z and found RUNNING (evaluation/vision/kaggle_v43_status_probe.json).",
            "The running kernel's notebook embeds this artifact byte-for-byte (b64 length 200028; decoded 150020 B; "
            "sha256 " + ARTIFACT_SHA256 + ") — verified identical to the local V4.2 artifact copy.",
            "state/holdout_exclusion_sha256.txt inside that artifact carries the locked holdout exclusion set "
            "(570 locked cases / 564 unique image hashes) used by the 80x80 GT-pool guards.",
        ],
        "usage": "scripts/manifest_leakage_audit.py --holdout <this file> — verdict must be "
                 "LEAKAGE_FREE_MANIFEST_COMPLETE before UNKNOWN_NO_TRAIN_MANIFEST may close.",
        "rules": [
            "These hashes are the LOCKED TEST POOL; they must never enter any training/validation pool.",
            "assert_training_pool_clean / manifest_leakage_audit must be run against this file before "
            "any new-vs-old model comparison is published.",
        ],
    }
    args.provenance.parent.mkdir(parents=True, exist_ok=True)
    args.provenance.write_text(json.dumps(prov, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")

    print(json.dumps({
        "hash_count": len(hashes),
        "hash_file": str(args.out),
        "hash_file_sha256": prov["hash_file_sha256"],
        "artifact_sha256": artifact_sha,
        "artifact_matches_embedded": artifact_sha == ARTIFACT_SHA256,
        "provenance": str(args.provenance),
    }, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
