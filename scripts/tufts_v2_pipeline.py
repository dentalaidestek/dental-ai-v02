#!/usr/bin/env python3
"""specialists-tufts-v2 (T-track fix retrain) completion pipeline.

Probe, download diagnostic artifacts, verify guards, write verdict JSON.

Usage:
  python3 tufts_v2_pipeline.py            # probe + (if COMPLETE) verify
  python3 tufts_v2_pipeline.py probe      # status probe only

Guards verified (fail-closed — the exact signature of the v3 bug must be impossible):
  G1 manifest per_class_images_train and per_class_images_val all > 0 (positives written)
  G2 results.csv final-epoch metrics/mAP50(B) > 0.0 (val mAP no longer 0.000)
  G3 sampled train/val label files: at least one non-empty in each split
  G4 manifest lock_excluded_images >= 40 (v2 lock positives excluded from training pool)
Auth: KGAT from /tmp/.kagglecred (chmod 600) or /home/z/my-project/.dentalai_env. Never printed.
"""
import json
import pathlib
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

OWNER, SLUG = "cihanakak47", "dentalai-vision48-specialists-tufts-v2"
OUT = pathlib.Path("/home/z/my-project/work/tufts_v2_output")
BASE = "https://www.kaggle.com/api/v1"


def _token() -> str:
    p = pathlib.Path("/tmp/.kagglecred")
    if p.exists() and p.read_text().strip():
        return p.read_text().strip()
    env = pathlib.Path("/home/z/my-project/.dentalai_env")
    if env.exists():
        for line in env.read_text().splitlines():
            line = line.strip()
            if line.startswith("export "):
                line = line[7:]
            if line.startswith(("KAGGLE_KGAT=", "KAGGLE_API_TOKEN=")):
                return line.split("=", 1)[1].strip().strip("'\"")
    raise SystemExit("NO TOKEN: /tmp/.kagglecred or .dentalai_env missing")


TOK = _token()


def api(path, params=None):
    url = BASE + path
    if params:
        url += "?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, method="GET")
    req.add_header("Authorization", "Bearer " + TOK)
    req.add_header("User-Agent", "dentalai-team10-t2pipeline/1.0")
    try:
        with urllib.request.urlopen(req, timeout=90) as r:
            return r.status, json.loads(r.read().decode("utf-8", "replace"))
    except urllib.error.HTTPError as e:
        return e.code, {"raw": e.read().decode("utf-8", "replace")[:1000]}


def utcnow():
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def probe_status():
    code, body = api("/kernels/status", {"userName": OWNER, "kernelSlug": SLUG})
    st = body.get("status", f"http_{code}") if isinstance(body, dict) else f"http_{code}"
    fail = body.get("failureMessage", "") if isinstance(body, dict) else ""
    print(f"[{utcnow()}] {SLUG} -> {st}" + (f" | {fail[:300]}" if fail else ""))
    OUT.mkdir(parents=True, exist_ok=True)
    with (OUT / "probe_history.jsonl").open("a") as f:
        f.write(json.dumps({"utc": utcnow(), "http": code, "status": st,
                            "failureMessage": fail[:400] if fail else ""}) + "\n")
    return st, fail


def fetch_file(name):
    """Download a single output file via the paginated listing."""
    token = None
    for _ in range(40):
        params = {"userName": OWNER, "kernelSlug": SLUG, "pageSize": 500}
        if token:
            params["pageToken"] = token
        code, body = api("/kernels/output", params)
        if code != 200:
            print("listing failed", code)
            return None
        for f in body.get("files", []):
            fn = f.get("fileName") or f.get("name")
            if fn == name:
                url = f.get("url") or f.get("downloadUrl")
                req = urllib.request.Request(url, method="GET")
                req.add_header("Authorization", "Bearer " + TOK)
                with urllib.request.urlopen(req, timeout=600) as r:
                    data = r.read()
                dest = OUT / "download" / name.replace("/", "__")
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_bytes(data)
                print(f"  ok {name} ({len(data)} bytes)")
                return dest
        token = body.get("nextPageToken")
        if not token:
            return None
    return None


def list_output():
    names, token = [], None
    for _ in range(40):
        params = {"userName": OWNER, "kernelSlug": SLUG, "pageSize": 500}
        if token:
            params["pageToken"] = token
        code, body = api("/kernels/output", params)
        if code != 200:
            break
        names += [f.get("fileName") or f.get("name") for f in body.get("files", [])]
        token = body.get("nextPageToken")
        if not token:
            break
    return [n for n in names if n]


def verify_guards():
    v = {"checked_utc": utcnow(), "checks": [], "pass": True}

    def chk(ok, label, detail=""):
        v["checks"].append({"ok": bool(ok), "label": label, "detail": str(detail)[:300]})
        print(("PASS  " if ok else "FAIL  ") + label + (f"  [{detail}]" if detail else ""))
        if not ok:
            v["pass"] = False

    # G1: manifest per-class positives
    mp = fetch_file("vision48_training_v3/vision48_specialists_v3_training_manifest.json")
    if mp:
        m = json.loads(mp.read_text())
        t = m.get("tracks", {}).get("T_tufts_research", {})
        pct, pcv = t.get("per_class_images_train", {}), t.get("per_class_images_val", {})
        chk(all(x > 0 for x in pct.values()) and pct, "G1 per_class_images_train > 0", pct)
        chk(all(x > 0 for x in pcv.values()) and pcv, "G1b per_class_images_val > 0", pcv)
        chk(bool(t.get("checkpoint_sha256")), "manifest checkpoint_sha256 present")
        chk(len(t.get("lock_excluded_images", [])) >= 40,
            "G4 lock-excluded >= 40 (kilitli-pozitifler eğitim dışı)",
            f"n={len(t.get('lock_excluded_images', []))}")
        v["manifest_summary"] = {
            "train_images": t.get("train_images"), "val_images": t.get("val_images"),
            "per_class_train": pct, "per_class_val": pcv,
            "checkpoint_sha256": t.get("checkpoint_sha256"),
            "val_metrics": t.get("val_metrics"),
        }
    else:
        chk(False, "manifest downloaded")

    # G2: results.csv final val mAP > 0
    rp = fetch_file("vision48_training_v3/runs/tufts_research_v3/results.csv")
    if rp:
        rows = [ln.split(",") for ln in rp.read_text().strip().splitlines()]
        hdr = rows[0]
        mi = hdr.index("metrics/mAP50(B)")
        last = rows[-1]
        v["final_epoch"] = int(last[0])
        v["final_map50"] = float(last[mi])
        chk(v["final_map50"] > 0.0, "G2 final val mAP50 > 0.0 (v3 arızasının tekrarı değil)",
            f"epoch {last[0]} mAP50={last[mi]}")
    else:
        chk(False, "results.csv downloaded")

    # G3: sampled labels non-empty
    names = list_output()
    train_lbl = sorted(n for n in names if n.startswith("tufts_train/labels/train/"))[:40]
    val_lbl = sorted(n for n in names if n.startswith("tufts_train/labels/val/"))[:20]
    nonempty_t = nonempty_v = 0
    for n in train_lbl[:12]:
        p = fetch_file(n)
        if p and p.stat().st_size > 0:
            nonempty_t += 1
    for n in val_lbl[:6]:
        p = fetch_file(n)
        if p and p.stat().st_size > 0:
            nonempty_v += 1
    chk(nonempty_t > 0, "G3 sampled train labels non-empty", f"{nonempty_t}/12")
    chk(nonempty_v > 0, "G3b sampled val labels non-empty", f"{nonempty_v}/6")

    (OUT / "verdict.json").write_text(json.dumps(v, ensure_ascii=False, indent=1) + "\n")
    print("VERDICT:", "ALL GUARDS PASS" if v["pass"] else "GUARD FAILURE")
    return v


if __name__ == "__main__":
    mode = sys.argv[1] if len(sys.argv) > 1 else ""
    st, fail = probe_status()
    if mode == "probe":
        sys.exit(0)
    if st == "complete":
        verify_guards()
    else:
        print("not complete; no verification")
