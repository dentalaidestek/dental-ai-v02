#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Tufts TDD poligonlarindan research-lane YOLO kutu seti uret.
Sinif adlari KAYNAK etiketlerini korur (ust_kategori x dansite); hedef crosswalk ayri tabloda.
Etiket dosyalari kucuk bir zip olarak repoya konur; goruntuler zip icinde kalir."""
import zipfile, json, io, os, collections
from PIL import Image

D = '/home/z/my-project/data/tufts_tdd'
OUT = '/tmp/tufts_yolo'
os.makedirs(OUT, exist_ok=True)
zf = zipfile.ZipFile(os.path.join(D, 'tufts_tdd_2022.zip'))
exp = json.loads(zf.read('Expert/Expert/expert.json'))

def densite_of(o):
    for c in o.get('classifications') or []:
        if isinstance(c, dict) and 'level two' in (c.get('title') or '').lower():
            return (c.get('answer') or {}).get('value', '?')
    return '?'

def bbox_of(poly):
    xs, ys = [], []
    if isinstance(poly, list):
        for pt in poly:
            if isinstance(pt, list) and len(pt) >= 2:
                xs.append(pt[0]); ys.append(pt[1])
    if not xs: return None
    return min(xs), min(ys), max(xs), max(ys)

def cls_name(o):
    cat = (o.get('value') or o.get('title') or '?').replace('-', '_').replace('/', '_').replace(' ', '_').lower()
    dens = (densite_of(o) or '?').replace('-', '_').replace('/', '_').replace(' ', '_').lower()
    return f'{cat}__{dens}'

# 1. tur: sinif envanteri
class_set = collections.Counter()
for rec in exp:
    for o in rec['Label'].get('objects', []):
        if isinstance(o, dict) and o.get('classifications') not in (None, 'none', 'None'):
            class_set[cls_name(o)] += 1
classes = sorted(class_set)
cls_idx = {c: i for i, c in enumerate(classes)}
print('sinif sayisi:', len(classes))

# 2. tur: etiket dosyalari
img_sizes = {}
n_img, n_box, skips = 0, 0, 0
per_cls_img = collections.defaultdict(set)
for rec in exp:
    objs = [o for o in rec['Label'].get('objects', [])
             if isinstance(o, dict) and o.get('classifications') not in (None, 'none', 'None')]
    if not objs: continue
    rid = rec['External ID']
    if rid not in img_sizes:
        try:
            im = Image.open(io.BytesIO(zf.read('Radiographs/Radiographs/' + rid)))
            img_sizes[rid] = im.size
        except Exception:
            skips += 1; continue
    W, H = img_sizes[rid]
    lines = []
    for o in objs:
        best = None
        polys = o.get('polygons')
        if isinstance(polys, list):
            for poly in polys:
                bb = bbox_of(poly)
                if bb:
                    best = bb if best is None else (min(best[0], bb[0]), min(best[1], bb[1]), max(best[2], bb[2]), max(best[3], bb[3]))
        if best is None: continue
        x1, y1, x2, y2 = best
        cx, cy = (x1 + x2) / 2 / W, (y1 + y2) / 2 / H
        w, h = (x2 - x1) / W, (y2 - y1) / H
        c = cls_name(o)
        lines.append(f'{cls_idx[c]} {cx:.6f} {cy:.6f} {w:.6f} {h:.6f}')
        per_cls_img[c].add(rid)
        n_box += 1
    if lines:
        n_img += 1
        open(os.path.join(OUT, rid.rsplit('.', 1)[0] + '.txt'), 'w').write('\n'.join(lines) + '\n')

with open(os.path.join(OUT, 'classes.txt'), 'w') as f:
    f.write('\n'.join(classes) + '\n')

print(f'etiketli goruntu: {n_img} | kutu: {n_box} | atlanan: {skips}')
for c in classes:
    print(f'  {class_set[c]:4d} kutu / {len(per_cls_img[c]):4d} goruntu  {c}')

json.dump({'etiketli_goruntu': n_img, 'toplam_kutu': n_box, 'atlanan': skips,
           'siniflar': classes,
           'sinif_dagilimi': {c: {'kutu': class_set[c], 'goruntu': len(per_cls_img[c])} for c in classes},
           'radyograf_boyut_ornek': {'1.JPG': img_sizes.get('1.JPG')}},
          open(os.path.join(D, 'tufts_yolo_stats.json'), 'w'), ensure_ascii=False, indent=1)

# labels zip
import zipfile as zfw
zp = os.path.join(D, 'tufts_yolo_labels_research.zip')
with zfw.ZipFile(zp, 'w', zfw.ZIP_DEFLATED) as z:
    z.write(os.path.join(OUT, 'classes.txt'), 'classes.txt')
    for fn in sorted(os.listdir(OUT)):
        if fn.endswith('.txt'):
            z.write(os.path.join(OUT, fn), 'labels/' + fn)
print('zip:', zp, os.path.getsize(zp), 'bayt')
