#!/usr/bin/env python3
"""Kernel çıktısından hedefli kanıt indirme (örüntü 8 — kalıcı yardımcı).

Tam `kaggle kernels output` (binlerce dosya) zaman aşımına öldüğünde: API'yi
sayfala, görsel OLMAYAN kanıt dosyalarını seç, imzalı URL'lerle indir.

Kullanım:
  python scripts/kernel_output_fetch.py <owner> <kernel_slug> <out_dir> \
      [--must contain1 contain2 ...]
--must: çıktıda mutlaka bulunması istenen ad alt dizeleri (yoksa uyar).
Not: `log` alanı URL olmayabilir (InvalidSchema) — yalnız http(s) kabul edilir.
"""
import argparse
import json
import os
import sys

import requests


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("owner")
    ap.add_argument("slug")
    ap.add_argument("out_dir")
    ap.add_argument("--must", nargs="*", default=[])
    args = ap.parse_args()

    tok_path = os.path.expanduser("~/.kaggle/access_token")
    tok = open(tok_path).read().strip()
    h = {"Authorization": f"Bearer {tok}"}

    files, token = {}, None
    for page in range(30):
        params = {"userName": args.owner, "kernelSlug": args.slug}
        if token:
            params["pageToken"] = token
        r = requests.get("https://www.kaggle.com/api/v1/kernels/output",
                         params=params, headers=h, timeout=90)
        r.raise_for_status()
        d = r.json()
        for f in d.get("files", []):
            files[f["fileName"]] = f.get("url")
        token = d.get("nextPageToken")
        if not token:
            break

    print(f"listed {len(files)} files")
    interesting = [k for k in sorted(files)
                   if not k.lower().endswith((".jpg", ".jpeg", ".png"))]
    os.makedirs(args.out_dir, exist_ok=True)

    ok = fail = 0
    for name in interesting:
        hit = (not args.must) or any(m in name for m in args.must)
        if not hit:
            continue
        url = files.get(name)
        if not url:
            continue
        dest = os.path.join(args.out_dir, name)
        try:
            os.makedirs(os.path.dirname(dest) or ".", exist_ok=True)
            with requests.get(url, stream=True, timeout=300) as resp:
                resp.raise_for_status()
                with open(dest, "wb") as fh:
                    for chunk in resp.iter_content(1 << 20):
                        fh.write(chunk)
            print(f"OK {os.path.getsize(dest):>10}B {name}")
            ok += 1
        except Exception as exc:  # noqa: BLE001
            print(f"FAIL {name}: {exc}")
            fail += 1

    json.dump(sorted(files), open(os.path.join(args.out_dir, "_filelist.json"), "w"))
    print(f"ok={ok} fail={fail}")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
