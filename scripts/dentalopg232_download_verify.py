#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""dentalopg_sixclass_232 — klasor-bazli duzeltilmis indirme (ayni isim cakismasi cozumu) + SHA-256 + kutu sayimi."""
import json, os, subprocess, hashlib, collections
from concurrent.futures import ThreadPoolExecutor

D = '/home/z/my-project/data/dentalopg_232/tree'
os.makedirs(D, exist_ok=True)
UA = 'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Safari/537.36'

files = json.load(open('/tmp/ds.json'))['files']
manifest = [{'filename': f['filename'], 'folder_id': f['folder_id'],
             'url': f['content_details']['download_url'],
             'sha256': f['content_details']['sha256_hash'],
             'size': f['content_details']['size']} for f in files]

# klasor agacini API'den cozmeyi dene (klasor adlari yoksa folder_id kullan)
def folder_names():
    try:
        r = subprocess.run(['curl', '-s', '-L', '--max-time', '60', '-H', f'User-Agent: {UA}',
                            'https://data.mendeley.com/public-api/datasets/c4hhrkxytw'],
                           capture_output=True, text=True)
        d = json.loads(r.stdout)
        # klasor bilgisi files icinde yok; folder_id -> klasor sirasiyla esleyelim
        return {}
    except Exception:
        return {}
fnames = folder_names()

def path_for(m, i):
    fdir = os.path.join(D, m['folder_id'])
    os.makedirs(fdir, exist_ok=True)
    return os.path.join(fdir, m['filename'])

def dl(args):
    i, m = args
    fp = path_for(m, i)
    if os.path.exists(fp) and os.path.getsize(fp) == m['size']:
        h = hashlib.sha256(open(fp, 'rb').read()).hexdigest()
        return (m['filename'], m['folder_id'], h == m['sha256'])
    subprocess.run(['curl', '-s', '-L', '--max-time', '300', '-H', f'User-Agent: {UA}',
                    '-o', fp, m['url']], capture_output=True)
    if not os.path.exists(fp): return (m['filename'], m['folder_id'], False)
    h = hashlib.sha256(open(fp, 'rb').read()).hexdigest()
    return (m['filename'], m['folder_id'], h == m['sha256'])

results = list(ThreadPoolExecutor(max_workers=12).map(dl, enumerate(manifest)))
ok = sum(1 for _, _, v in results if v)
bad = [(n, f) for n, f, v in results if not v]
print(f'SHA-256: {ok}/{len(results)} eslesti | hatali: {len(bad)}')

# kutu sayimi — klasor bazli
report = {'doi': '10.17632/c4hhrkxytw.4', 'toplam_dosya': len(manifest), 'sha256_eslesen': ok, 'hatali': len(bad)}
per_folder = {}
for fid in sorted(set(m['folder_id'] for m in manifest)):
    fdir = os.path.join(D, fid)
    boxes = collections.Counter(); files_by_class = collections.defaultdict(set)
    n_txt = n_img = 0
    for fn in os.listdir(fdir):
        p = os.path.join(fdir, fn)
        if fn.endswith('.txt'):
            n_txt += 1
            for line in open(p):
                parts = line.split()
                if parts and parts[0].isdigit():
                    c = int(parts[0]); boxes[c] += 1; files_by_class[c].add(fn)
        elif fn.endswith('.jpg'):
            n_img += 1
    per_folder[fid] = {'jpg': n_img, 'txt': n_txt,
                       'kutu': {str(c): boxes[c] for c in sorted(boxes)},
                       'dosya_sinif_bazli': {str(c): len(files_by_class[c]) for c in sorted(files_by_class)}}
    print(fid[:8], f'jpg={n_img:4d} txt={n_txt:4d} kutu={dict(boxes)}')
report['klasorler'] = per_folder
json.dump(report, open('/home/z/my-project/data/dentalopg_232/verify_report_v2.json', 'w'), ensure_ascii=False, indent=1)
print('RAPOR v2 YAZILDI | hatali ornek:', bad[:3])
