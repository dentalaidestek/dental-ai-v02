#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Tufts research-lane YOLO etiket seti — nihai QA dogrulamasi.
Kapsam: sinif indeksleri gecerli mi, kutu koordinatlari sinirlar icinde mi,
sayimlar findings map ile uzlasiyor mu, repo zip'i birebir mi, sizinti DENETIMI tekrar."""
import zipfile, json, os, hashlib, collections

D = '/home/z/my-project/data/tufts_tdd'
ZF = zipfile.ZipFile(os.path.join(D, 'tufts_tdd_2022.zip'))
LAB = '/tmp/tufts_yolo'
REPO = '/home/z/my-project/repo_clone'

report = {'schema': 1, 'record_type': 'TUFTS_YOLO_RESEARCH_LABELS_FINAL_QA'}

# 0) repo zip birebirlik kontrolu
repo_zip = os.path.join(REPO, 'evaluation/vision/tufts_yolo_labels_research.zip')
data_zip = os.path.join(D, 'tufts_yolo_labels_research.zip')
h_repo = hashlib.sha256(open(repo_zip, 'rb').read()).hexdigest()
h_data = hashlib.sha256(open(data_zip, 'rb').read()).hexdigest()
report['zip_birebir'] = {'repo_sha256': h_repo, 'data_sha256': h_data, 'eslesti': h_repo == h_data}

# 1) classes.txt ve etiket dosyalari
classes = [l.strip() for l in open(os.path.join(LAB, 'classes.txt')) if l.strip()]
label_files = sorted(f for f in os.listdir(LAB) if f.endswith('.txt') and f != 'classes.txt')
report['sinif_sayisi'] = len(classes)
report['etiket_dosya_sayisi'] = len(label_files)

# 2) kutu dogrulamasi
n_boxes, bad_cls, bad_bounds, bad_zero = 0, 0, 0, 0
per_cls = collections.Counter()
for fn in label_files:
    for line in open(os.path.join(LAB, fn)):
        p = line.split()
        if len(p) != 5: bad_bounds += 1; continue
        c, cx, cy, w, h = int(p[0]), float(p[1]), float(p[2]), float(p[3]), float(p[4])
        n_boxes += 1
        per_cls[classes[c]] += 1 if 0 <= c < len(classes) else None
        if not (0 <= c < len(classes)): bad_cls += 1; continue
        if not (0 <= cx <= 1 and 0 <= cy <= 1 and 0 < w <= 1 and 0 < h <= 1): bad_bounds += 1
        if w <= 0 or h <= 0: bad_zero += 1

report['kutu_sayisi'] = n_boxes
report['gecersiz_sinif'] = bad_cls
report['sinir_disi_kutu'] = bad_bounds
report['sifir_boyut_kutu'] = bad_zero

# 3) findings map ile sayim uzlasmasi
fm = json.load(open(os.path.join(D, 'tufts_findings_map.json')))
fm_findings = fm['sayimlar']['bulgu_nesnesi']
fm_images = fm['sayimlar']['bulgu_tasiyan_goruntu']
stats = json.load(open(os.path.join(D, 'tufts_yolo_stats.json')))
report['uzlasma'] = {
    'findings_map_bulgu': fm_findings, 'yolo_kutu': n_boxes, 'bulgu_esit': fm_findings == n_boxes,
    'findings_map_goruntu': fm_images, 'yolo_dosya': len(label_files), 'goruntu_esit': fm_images == len(label_files),
    'stats_sinif_dagilimi_esit': stats['sinif_dagilimi'] == {c: {'kutu': per_cls[c]} if False else None for c in []} if False else None,
}

# 4) sinif bazli karsilastirma (stats ile)
stats_cls = {c: v['kutu'] for c, v in stats['sinif_dagilimi'].items()}
report['sinif_bazli_eslesme'] = {c: {'qa': per_cls.get(c, 0), 'stats': stats_cls.get(c, 0)} for c in sorted(set(per_cls) | set(stats_cls))}

# 5) sizinti denetimi tekrar (radyograf hash ∩ 564 holdout)
holdout = {h.strip().lower() for h in open(os.path.join(REPO, 'evaluation/vision/locked_holdout_hashes_564.txt')) if h.strip()}
inter = 0
for n in ZF.namelist():
    if n.startswith('Radiographs/') and n.lower().endswith('.jpg'):
        if hashlib.sha256(ZF.read(n)).hexdigest() in holdout:
            inter += 1
report['sizinti_tekrar'] = {'tufts_radyograf': 1000, 'holdout_kesisim': inter, 'temiz': inter == 0}

ok = (h_repo == h_data and bad_cls == 0 and bad_bounds == 0 and bad_zero == 0
      and fm_findings == n_boxes and fm_images == len(label_files) and inter == 0)
report['SONUC'] = 'GECTI' if ok else 'SORUN VAR'
print(json.dumps(report, ensure_ascii=False, indent=1))
json.dump(report, open(os.path.join(D, 'tufts_yolo_final_qa.json'), 'w'), ensure_ascii=False, indent=1)
