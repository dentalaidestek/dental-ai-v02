#!/usr/bin/env python3
"""Build eval-v6-tracka kernel source (Track A v5 = core31v5 + vzrad2-supplemented model
on locked pool v1 covered targets, old-vs-new).

Surgically derived from the eval-v5-tracka notebook (the run that passed all guards and
published the valid core31v3 comparison). Changes:
  1. SPECIALISTS_EXPECTED -> only vision48_core31v5_best.pt (sha passed as --ckpt-sha)
  2. TRAIN_MANIFEST_EXPECTED -> only v5 train_manifest_track_A.json (sha passed as --manifest-sha)
  3. model loading loop / ck_name -> core31v5
  4. TRAINING_REVISION 2 -> 3 (evaluated training round label)
  5. header/markdown notes -> v6
Decision rule UNCHANGED: TP>=13 TN>=13 loc>=0.80 conf 0.5 IoU 0.3 (guard lowering forbidden).

Usage:
  python scripts/build_eval_v6_kernel.py --ckpt-sha <sha256> --manifest-sha <sha256> [--out-dir DIR]

The source notebook is the committed eval-v5-tracka copy (blob-stable), so this build is
double-verifiable from the repo alone.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
SRC = REPO / "evaluation" / "vision" / "kaggle_specialists_eval_v5_kernel.ipynb"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--ckpt-sha", required=True,
                    help="sha256 of vision48_core31v5_best.pt (vzrad2 Track A v5 eğitimi çıktısı)")
    ap.add_argument("--manifest-sha", required=True,
                    help="sha256 of v5 train_manifest_track_A.json")
    ap.add_argument("--out-dir", default=str(REPO / "evaluation" / "vision"),
                    help="çıktı dizini (kernel + metadata)")
    args = ap.parse_args()

    nb = json.loads(SRC.read_text(encoding="utf-8"))

    def cell_src(c):
        return "".join(c["source"]) if isinstance(c["source"], list) else c["source"]

    def set_cell_src(c, s):
        c["source"] = s.splitlines(keepends=True)

    full = "\n".join(cell_src(c) for c in nb["cells"])

    patches = [
        # 1) checkpoint expectation dict
        (
            """SPECIALISTS_EXPECTED = {
 'vision48_core31v3_best.pt': '664a7d54f6126eadaa5bb4d92c034e52321138851b24109c78d7a352b87975bc',
}""",
            """SPECIALISTS_EXPECTED = {
 'vision48_core31v5_best.pt': '%s',
}""" % args.ckpt_sha,
        ),
        # 2) train manifest expectation dict
        (
            """TRAIN_MANIFEST_EXPECTED = {
 'train_manifest_track_A.json': '4b18cf2f0c519709830f0105d1a73ec63660747aeb053d75ec05e146ff91b154',
}""",
            """TRAIN_MANIFEST_EXPECTED = {
 'train_manifest_track_A.json': '%s',
}""" % args.manifest_sha,
        ),
        # 3) model loading loop tuple
        (
            "for _track,_f in (('track_A','vision48_core31v3_best.pt'),):",
            "for _track,_f in (('track_A','vision48_core31v5_best.pt'),):",
        ),
        # 4) ck_name ternary (if present)
        (
            "ck_name='vision48_core31_best.pt' if track=='track_A' else 'vision48_zenodo14_best.pt'",
            "ck_name='vision48_core31v5_best.pt'",
        ),
        (
            "ck_name='vision48_core31v3_best.pt' if track=='track_A' else 'vision48_zenodo14_best.pt'",
            "ck_name='vision48_core31v5_best.pt'",
        ),
        # 5) training revision label
        (
            "TRAINING_REVISION = 2   # specialists v2 eğitim turunun kilitli havuz değerlendirmesi",
            "TRAINING_REVISION = 3   # Track A v5 (vzrad2 zenginleştirmeli) eğitim turunun değerlendirmesi",
        ),
        # 6) v6 header notes
        (
            "# v5: yalnız Track A v4 (vision48_core31v3_best.pt — apico_715 takviyeli ENDO_POST havuzu; specialists-v1 v4 çıktısı) değerlendirilir. Track B bu koşuda bağlı değildir.",
            "# v6: yalnız Track A v5 (vision48_core31v5_best.pt — kaggle31 + apico_715 + vzrad2-v6 zenginleştirmeli; specialists-v1 v5 çıktısı) değerlendirilir. Track B bu koşuda bağlı değildir.",
        ),
    ]

    for old, new in patches:
        if old not in full:
            # 3/4/5/6 yamalar kaynakta yoksa sessiz geç (idempotent derleme)
            if any(marker in old for marker in ("for _track,_f", "ck_name=", "TRAINING_REVISION", "# v5: yalnız")):
                continue
            raise SystemExit(f"PATCH SOURCE NOT FOUND: {old[:80]}…")
        full = full.replace(old, new)

    for c in nb["cells"]:
        s = cell_src(c)
        for old, new in patches:
            if old and old in s:
                s = s.replace(old, new)
        set_cell_src(c, s)

    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    nb_path = out_dir / "kaggle_specialists_eval_v6_tracka_kernel.ipynb"
    nb_path.write_text(json.dumps(nb, ensure_ascii=False, indent=1), encoding="utf-8")

    meta = {
        "id": "cihanakak47/dentalai-vision48-specialists-eval-v6-tracka",
        "title": "DentalAI Vision48 Specialists Eval V6 TrackA",
        "code_file": "kaggle_specialists_eval_v6_tracka_kernel.ipynb",
        "language": "python",
        "kernel_type": "notebook",
        "is_private": True,
        "enable_gpu": True,
        "enable_tpu": False,
        "enable_internet": True,
        "keywords": [],
        "dataset_sources": json.loads((REPO / "evaluation" / "vision" /
                                        "kaggle_specialists_eval_v5_kernel_metadata.json").read_text())["dataset_sources"],
        "kernel_sources": ["cihanakak47/dentalai-vision48-specialists-v1"],
        "competition_sources": [],
        "model_sources": [],
    }
    meta_path = out_dir / "kaggle_specialists_eval_v6_tracka_kernel_metadata.json"
    meta_path.write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8")

    print(f"yazıldı: {nb_path.name}")
    print(f"  checkpoint: vision48_core31v5_best.pt sha256={args.ckpt_sha[:16]}…")
    print(f"  manifest:   train_manifest_track_A.json (v5) sha256={args.manifest_sha[:16]}…")
    print(f"  karar kuralı DEĞİŞMEDİ: TP>=13 TN>=13 loc>=0.80 conf 0.5 IoU 0.3")


if __name__ == "__main__":
    main()
