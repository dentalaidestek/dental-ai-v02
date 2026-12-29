#!/usr/bin/env python3
"""Team 10 — Kaggle kernel completion handler (V4.3 baseline / vision48 specialists).

Runs when a Team-10 kernel reaches COMPLETE (or ERROR, in which case evidence is
recorded for diagnosis). Part of the continuation protocol in
evaluation/vision/kaggle_v43_launch.json — any session can run it.

Steps:
  1. verify terminal status via authenticated API (Bearer KGAT; NEVER printed/stored)
  2. list + download all kernel output files (kaggle CLI, KAGGLE_API_TOKEN env)
  3. SHA-256 every downloaded artifact -> <outdir>/artifacts_sha256.json
  4. audit every JSON *manifest* artifact against the filed 564 locked holdout
     hashes via scripts/manifest_leakage_audit.py (LEAKAGE_FREE_MANIFEST_COMPLETE
     required to close UNKNOWN_NO_TRAIN_MANIFEST)
  5. write completion_state_<slug>.json with the full evidence chain

Usage:
  export KAGGLE_API_TOKEN=...   # KGAT token, environment only
  python3 scripts/kaggle_kernel_completion_handler.py <slug> <outdir>

  slug in {dentalai-80x80-v4-3-continue, dentalai-vision48-specialists-v1}
"""
from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
HOLDOUT = REPO / "evaluation" / "vision" / "locked_holdout_hashes_564.txt"
KAGGLE_USER = "cihanakak47"


def api(path: str) -> dict:
    tok = os.environ.get("KAGGLE_API_TOKEN", "")
    if not tok:
        raise SystemExit("KAGGLE_API_TOKEN (KGAT) not set in environment")
    req = urllib.request.Request(f"https://www.kaggle.com/api/v1{path}", headers={
        "Authorization": f"Bearer {tok}", "User-Agent": "dentalai-team10"})
    with urllib.request.urlopen(req, timeout=120) as r:
        return json.loads(r.read().decode())


def sha256_file(p: Path) -> str:
    d = hashlib.sha256()
    with open(p, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            d.update(chunk)
    return d.hexdigest()


def main() -> int:
    slug = sys.argv[1]
    outdir = Path(sys.argv[2])
    outdir.mkdir(parents=True, exist_ok=True)

    status = api(f"/kernels/status?user_name={KAGGLE_USER}&kernel_slug={slug}")
    now = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    print(f"[{now}] {slug} status: {json.dumps(status)}")
    st = status.get("status", "")
    if "complete" not in st.lower():
        (outdir / "status_not_complete.json").write_text(json.dumps(status, indent=1), encoding="utf-8")
        print("NOT COMPLETE — evidence recorded only.")
        return 1

    listing = api(f"/kernels/output?user_name={KAGGLE_USER}&kernel_slug={slug}")
    files = listing.get("files", [])
    log = listing.get("log", "") or listing.get("logNullable", "") or ""
    (outdir / "output_listing.json").write_text(json.dumps(
        {"queried_utc": now, "slug": slug, "files": files}, indent=1, ensure_ascii=False), encoding="utf-8")
    (outdir / "kernel_run.log").write_text(log, encoding="utf-8", errors="replace")
    print(f"output files: {len(files)}")

    dl = outdir / "download"
    dl.mkdir(exist_ok=True)
    proc = subprocess.run(["kaggle", "kernels", "output", "-k", f"{KAGGLE_USER}/{slug}", "-p", str(dl)],
                          capture_output=True, text=True, timeout=1800)
    (outdir / "download_cmd.log").write_text(proc.stdout + "\n" + proc.stderr, encoding="utf-8")
    print("download rc:", proc.returncode)

    artifacts = []
    for p in sorted(dl.rglob("*")):
        if p.is_file():
            artifacts.append({"path": str(p.relative_to(dl)), "bytes": p.stat().st_size,
                              "sha256": sha256_file(p)})
    (outdir / "artifacts_sha256.json").write_text(json.dumps(artifacts, indent=1), encoding="utf-8")
    print(f"hashed {len(artifacts)} artifacts")

    audit_results = {}
    for m in sorted(dl.rglob("*manifest*")):
        if m.suffix.lower() != ".json":
            continue
        report_path = outdir / f"leakage_audit_{m.stem}.json"
        proc = subprocess.run([sys.executable, str(REPO / "scripts" / "manifest_leakage_audit.py"),
                               "--train-manifest", str(m), "--holdout", str(HOLDOUT),
                               "--out", str(report_path)],
                              capture_output=True, text=True, timeout=600)
        verdict = None
        if report_path.is_file():
            try:
                verdict = json.loads(report_path.read_text(encoding="utf-8")).get("verdict")
            except Exception:
                verdict = None
        audit_results[str(m.name)] = {"rc": proc.returncode, "verdict": verdict,
                                      "stdout_tail": proc.stdout[-400:], "stderr_tail": proc.stderr[-400:]}
        print(f"audit {m.name}: rc={proc.returncode} verdict={verdict}")

    state = {
        "schema": 1,
        "slug": slug,
        "completed_check_utc": now,
        "status": status,
        "output_file_count": len(files),
        "artifacts": artifacts,
        "leakage_audits": audit_results,
        "note": "UNKNOWN_NO_TRAIN_MANIFEST closes only if a TRAIN manifest audit yields LEAKAGE_FREE_MANIFEST_COMPLETE",
    }
    (outdir / f"completion_state_{slug}.json").write_text(json.dumps(state, indent=1, ensure_ascii=False), encoding="utf-8")
    print("state ->", outdir / f"completion_state_{slug}.json")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
