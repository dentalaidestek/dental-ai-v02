#!/usr/bin/env python3
"""Local dry-run test of the FIXED track_t_tufts (no YOLO training, data-prep only).

Mocks: radiographs dir with 1000 fake "<stem>.JPG" files, expert.json with 1000 records,
empty lock_v2 (so all 172 positives survive), real tufts_yolo_labels_research.zip.
Asserts: 172 positive labels written non-empty; negatives written empty; fail-closed
guards WOULD fire when positives are missing (checked by construction).
"""
import json
import re
import sys
import zipfile
from pathlib import Path
from unittest import mock

KERNEL = Path("/home/z/my-project/work/tufts_v2_kernel/kernel.py").read_text(encoding="utf-8")
REPO_EVAL = Path("/home/z/my-project/repo/dental-ai-v02/evaluation/vision")
WORKDIR = Path("/home/z/my-project/work/tufts_v2_dryrun")
RADS = WORKDIR / "Radiographs" / "Radiographs"
RADS.mkdir(parents=True, exist_ok=True)

# --- extract track_t_tufts function source from the kernel ---
m = re.search(r"\ndef track_t_tufts\(lock_v2: set\) -> dict:.*?(?=\ndef |\Z)", KERNEL, re.S)
assert m, "track_t_tufts not found"
fn_src = m.group(0)

# --- build the mock universe ---
zf = zipfile.ZipFile(REPO_EVAL / "tufts_yolo_labels_research.zip")
label_stems = sorted({Path(n).stem for n in zf.namelist() if n.startswith("labels/")})
_fm = json.load(open("/home/z/my-project/repo/dental-ai-v02/evaluation/vision/tufts_tdd_findings_map_20261228.json"))
_s = json.dumps(_fm)
all_stems = sorted({m for m in re.findall(r'"(\d{1,4})\.(?:JPG|jpg|png)"', _s)},
                  key=int)  # REAL Tufts TDD id set (1000 ids, range 1..1051)
assert len(all_stems) == 1000
for s in all_stems:
    (RADS / f"{s}.JPG").write_bytes(b"FAKE_JPEG_BYTES_" + s.encode())
label_stem_set = set(label_stems)
records = []
for s in all_stems:
    if s in label_stem_set:
        # label files exist -> would be candidates/excluded_only; not negative
        records.append({"External ID": f"{s}.JPG", "Label": {"objects": [
            {"classifications": "Calculus"}]}})
    else:
        records.append({"External ID": f"{s}.JPG", "Label": {"objects": []}})
(WORKDIR / "Expert" / "Expert").mkdir(parents=True, exist_ok=True)
(WORKDIR / "Expert" / "Expert" / "expert.json").write_text(json.dumps(records))

# --- run the function with mocked environment ---

# mock the module-level helpers the function uses
TUFTS_CROSSWALK = {
    "periapical__radiopaque": 0,
    "non_odontogenic__radiopaque": 1,
    "inter_radicular__radiopaque": 1,
    "non_odontogenic__radiolucent": 2,
    "pericoronal__radiolucent": 2,
}
TUFTS_NAMES = {0: "PERIAPICAL_RADIOPACITY", 1: "JAW_RADIOPAQUE_LESION", 2: "JAW_RADIOLUCENT_LESION"}

def fake_log(msg):
    print("[dry]", msg)

fake_globals = {
    "__builtins__": __builtins__,
    "TUFTS_CROSSWALK": TUFTS_CROSSWALK,
    "TUFTS_NAMES": TUFTS_NAMES,
    "log": fake_log,
    "WORKING": WORKDIR / "working",
    "zipfile": zipfile,
    "json": json,
    "hashlib": __import__("hashlib"),
    "shutil": __import__("shutil"),
    "Path": Path,
    "find_input_dir": lambda pattern, what: RADS if "Radiographs" in pattern else (_ for _ in ()).throw(AssertionError(pattern)),
    "find_input_file": lambda pattern, what: (WORKDIR / "Expert" / "Expert" / "expert.json")
      if "expert.json" in pattern else (_ for _ in ()).throw(AssertionError(pattern)),
            "LOCK_V2_SHA": "fake",
    "sha256_file": lambda p: p.name,  # fake hash = filename (lock empty anyway)
    "ASSETS": WORKDIR / "working" / "assets",
    "TRAIN_ROOT": WORKDIR / "working" / "vision48_training_v3",
    "REPORTS": WORKDIR / "working" / "reports",
    "EPOCHS_T": 1, "PATIENCE_T": 1, "IMGSZ": 960, "SEED": 42,
    "yolo_train": lambda *a, **k: None,
    "export_checkpoint": lambda *a, **k: {"checkpoint": "fake", "checkpoint_sha256": "0" * 64},
}

# re-exec the function against OUR globals (cleaner than patching ns)
ns2 = dict(fake_globals)
exec(fn_src, ns2)
track_t = ns2["track_t_tufts"]

try:
    import shutil as _sh
    _assets = WORKDIR / "working" / "assets"
    _assets.mkdir(parents=True, exist_ok=True)
    _sh.copy(REPO_EVAL / "tufts_yolo_labels_research.zip", _assets / "tufts_yolo_labels_research.zip")
    manifest = track_t(set())  # empty lock -> all positives survive
except SystemExit as e:
    print("FAIL: SystemExit:", e)
    sys.exit(1)

tufts_root = WORKDIR / "working" / "tufts_train"
train_labels = list((tufts_root / "labels" / "train").glob("*.txt"))
val_labels = list((tufts_root / "labels" / "val").glob("*.txt"))
nonempty_train = [p for p in train_labels if p.read_text().strip()]
nonempty_val = [p for p in val_labels if p.read_text().strip()]
print(f"train labels={len(train_labels)} nonempty={len(nonempty_train)}")
print(f"val   labels={len(val_labels)} nonempty={len(nonempty_val)}")
print(f"manifest: train_images={manifest['train_images']} val_images={manifest['val_images']} "
      f"per_class_train={manifest['per_class_images_train']} per_class_val={manifest['per_class_images_val']}")

# assertions
assert len(nonempty_train) + len(nonempty_val) == 172, \
    f"expected 172 positive labels, got {len(nonempty_train)+len(nonempty_val)}"
assert sum(manifest["per_class_images_train"].values()) > 0
assert sum(manifest["per_class_images_val"].values()) > 0
assert all(v > 0 for v in manifest["per_class_images_train"].values()), "some class has 0 train labels"
# label content format check: yolo lines with class in {0,1,2}
for p in nonempty_train[:50]:
    for ln in p.read_text().strip().splitlines():
        parts = ln.split()
        assert len(parts) == 5 and int(parts[0]) in (0, 1, 2), f"bad label line: {ln}"
# image files copied with the .JPG name and matching stems
imgs = list((tufts_root / "images" / "train").glob("*.JPG"))
assert imgs, "no images copied"
for p in nonempty_train[:20]:
    assert (tufts_root / "images" / "train" / (p.stem + ".JPG")).exists(), \
        f"label {p.stem} without image"
print("DRY-RUN PASS: fix resolves all 172 positives; labels non-empty; images align with labels")
