#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""dentalopg_sixclass_232 radyograflarinin 564 kilitli holdout ile kesişim denetimi.
Not: dentalopg radyograflari telefon cekimi (android) — holdout'un zip/sikistirma farklari
hash eslesmesini pratikte imkansiz kilar, ama kural kuraldir: olc ve kaydet."""
import os, hashlib, json

TREE = '/home/z/my-project/data/dentalopg_232/tree'
HOLDOUT = '/home/z/my-project/repo_clone/evaluation/vision/locked_holdout_hashes_564.txt'

holdout = {h.strip().lower() for h in open(HOLDOUT) if h.strip()}
print('holdout hash sayisi:', len(holdout))

jpgs = []
for root, _, fns in os.walk(TREE):
    for fn in fns:
        if fn.lower().endswith('.jpg'):
            jpgs.append(os.path.join(root, fn))
print('dentalopg jpg sayisi:', len(jpgs))

manifest, inter = {}, []
for p in jpgs:
    h = hashlib.sha256(open(p, 'rb').read()).hexdigest()
    rel = os.path.relpath(p, TREE)
    manifest[rel] = h
    if h in holdout:
        inter.append(rel)
print('KESISIM (dentalopg ∩ 564 holdout):', len(inter))
if inter: print('CARPISANLAR:', inter[:10])

json.dump({
 'kaynak': 'Mendeley c4hhrkxytw v4 (dentalopg_sixclass_232)',
 'yontem': 'tum jpg dosyalari SHA-256 lenmis, 564 kilitli holdout hash seti ile kesisim sayildi',
 'jpg_sayisi': len(jpgs), 'holdout_hash': len(holdout), 'kesisim': len(inter),
 'kesisen_dosyalar': inter,
 'sha256_manifest_dosya': 'dentalopg_232_sha256_manifest.json (ayni dizine yazildi)',
}, open('/home/z/my-project/data/dentalopg_232/holdout_leakage_check.json', 'w'), ensure_ascii=False, indent=1)
json.dump(manifest, open('/home/z/my-project/data/dentalopg_232/dentalopg_232_sha256_manifest.json', 'w'), indent=1)
print('YAZILDI: holdout_leakage_check.json + manifest')
