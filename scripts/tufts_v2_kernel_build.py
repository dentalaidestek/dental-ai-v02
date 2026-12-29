#!/usr/bin/env python3
"""Build the T-only fixed Tufts retrain kernel from the v3 kernel source.

Root cause (proven from kernel log + output, 2026-12-29):
  v3 track_t_tufts keyed positive candidates by STEM (zip label "labels/1.txt" -> "1")
  but resolved images with `radiographs_dir / rid` where rid is that stem;
  real files are "1.JPG" -> is_file() False -> ALL 172 positives silently dropped.
  Log proof: "tufts candidates: positives=172 ... per-class images train={0:0,1:0,2:0}"
  and YOLO warning "Labels are missing or empty"; box_loss=dfl_loss=0 from epoch 1.

Fix (surgical):
  1) fname_by_stem map from radiographs_dir listing; resolve positives stem->filename.
  2) FAIL-CLOSED asserts: >0 positive images written in BOTH train and val,
     every crosswalk class has >=1 train label; else the kernel aborts BEFORE training.
"""
import re
from pathlib import Path

src = Path("/tmp/v3_kernel_source.py").read_text(encoding="utf-8")
lines = src.splitlines(keepends=True)

def cut(fn_start, fn_end=None):
    """Remove lines [start-1, end-1) i.e. a whole function block."""
    global lines
    s = next(i for i, l in enumerate(lines) if l.startswith(fn_start))
    if fn_end is None:
        e = len(lines)
    else:
        e = next(i for i, l in enumerate(lines) if l.startswith(fn_end))
    del lines[s:e]

# --- 1) remove track_i_implant + track_p_pai entirely ---
cut("def track_i_implant", "def main()")

src = "".join(lines)

# --- 2) new header ---
header = '''# DentalAI Vision48 Specialists — TUFTS T-Track V2 (root-cause fix retrain)
#
# GÖREV: KNOWN_ISSUE_T_VAL_ZERO kök nedeni bulundu ve kanıtlandı; T hattı tek başına
# yeniden eğitilir. Track I ve Track P DEĞİŞMEDİ (specialists-v3 çıktısı geçerli kalır;
# bu kernel yalnız T'yi yeniden üretir — paralel-koşu kuralı: aynı iş çoğaltılmaz).
#
# KÖK NEDEN (v3 koşusunun gerçek log'u + çıktısından, 2026-12-29):
#   track_t_tufts pozitif adaylarını STEM ile anahtarlıyordu (zip "labels/1.txt" -> "1"),
#   ama görüntüyü `radiographs_dir / rid` ile arıyordu; gerçek dosyalar "1.JPG" biçiminde
#   -> is_file() False -> 172 pozitifin TAMAMI sessizce atıldı. Kanıt:
#   "tufts candidates: positives=172" + "per-class images train={0:0,1:0,2:0}" +
#   YOLO uyarısı "Labels are missing or empty" + 80 epoch box_loss=0/dfl_loss=0.
#
# DÜZELTME (bu dosya):
#   1) radiographs_dir taranarak stem->dosya adı haritası kurulur; pozitifler
#      uzantıyla çözümlenir. Negatifler (expert.json External ID) zaten tam adlıdır.
#   2) FAIL-CLOSED: train VE val'de >0 pozitif görüntü ve her crosswalk sınıfında
#      >=1 train etiketi ZORUNLU; değilse eğitim başlamadan durur (aynı arıza
#      sessizce tekrar edemez).
#
# Provenance (fail-closed gömülü kanıtlar — v3 ile birebir):
#   lock v1 (564) sha256: 6eec33726f6affb7f5b6a27d7a7d01c14c6455a55ce921d7434c4a36c1d104eb
#   lock v2 (654) sha256: 9620b08159d5472d8667d3f9e4df0aae52737988ce6e1acc4221c913c9c2b034   <- ACTIVE test lock
#   tufts_yolo_labels_research.zip sha256: b7ffc38bdce94f1a9479fed84dc1ba3e1b44699f0c688e08f609f8c974c83e64
#
# Beklenen (yerel dry-run, aynı zip+crosswalk): 172 pozitif aday; 45'i kilitli-pozitif
# (v2 lock hash ile eğitim dışı) -> ~127 pozitif + ~615 negatif; per-class görüntü
# {0:43, 1:78, 2:58} -> kilit dışlaması sonrası her sınıfta kalan > 0.
#
# Anti-memorization disiplini değişmedi: sıfır train/lock kesişimi kanıtlanmadan eğitim
# yok; guard düşürme YASAK; lock dosyaları birebir doğrulanır.
'''
# replace old header: everything up to "import base64 as _b64"
idx = src.find("import base64 as _b64")
src = header + src[idx:]

# --- 3) drop unused constants (I/P epochs, implant brands, pai names) ---
src = re.sub(r"EPOCHS_I = 60\nPATIENCE_I = 15\nEPOCHS_P = 70\nPATIENCE_P = 15\n", "", src)
src = re.sub(r"IMPLANT_BRANDS = \[.*?\].*?\n\n", "", src, count=1, flags=re.S)
src = re.sub(r"PAI_NAMES = \{0: \"PAI_3\", 1: \"PAI_4\", 2: \"PAI_5\"\}\n", "", src)

# --- 4) the surgical fix in track_t_tufts ---
# 4a) build the stem->filename map right after expert.json is found
src = src.replace(
    """    tufts_root = WORKING / "tufts_train\"""",
    """    tufts_root = WORKING / "tufts_train\"
    # v2 FIX: pozitif aday anahtarları uzantısız STEM; gerçek dosyalar "<stem>.JPG".
    # Harita kurulumdan sonra kurulur ve pozitifler uzantıyla çözümlenir.
    fname_by_stem = {p.stem: p.name for p in radiographs_dir.iterdir() if p.is_file()}
    log(f"tufts radiograph files={len(fname_by_stem)}")""",
)

# 4b) resolve rid -> actual filename in the pool loop AND in the copy step
src = src.replace(
    """    for pos, (rid, is_pos) in enumerate(pool):
        img_path = radiographs_dir / rid
        if not img_path.is_file():
            continue""",
    """    unresolved = 0
    for pos, (rid, is_pos) in enumerate(pool):
        rid_file = fname_by_stem.get(rid, rid)  # v2 FIX: stem -> "<stem>.JPG"
        img_path = radiographs_dir / rid_file
        if not img_path.is_file():
            unresolved += 1
            continue""",
)
src = src.replace(
    """        shutil.copy2(img_path, img_out[split] / rid)""",
    """        shutil.copy2(img_path, img_out[split] / rid_file)  # v2 FIX: uzantılı dosya adıyla kopyala""",
)

# 4c) fail-closed positive-label guards right after the split loop (before yaml write)
src = src.replace(
    """    log(f"tufts lock-excluded images: {len(lock_hits)} (train havuzundan çıkarıldı, kilit test malzemesi)")
    log(f"tufts split: train={len(train_rows['train'])} val={len(train_rows['val'])} "
        f"| per-class images train={per_class_train} val={per_class_val}")""",
    """    log(f"tufts lock-excluded images: {len(lock_hits)} (train havuzundan çıkarıldı, kilit test malzemesi)")
    log(f"tufts split: train={len(train_rows['train'])} val={len(train_rows['val'])} "
        f"| per-class images train={per_class_train} val={per_class_val} | unresolved={unresolved}")
    pos_train_total = sum(per_class_train.values())
    pos_val_total = sum(per_class_val.values())
    log(f"tufts POSITIVE images written: train={pos_train_total} val={pos_val_total}")
    # v2 FAIL-CLOSED: v3 arızasının (0 pozitif -> 80 epoch boşa) tekrarı imkânsız.
    if pos_train_total == 0 or pos_val_total == 0:
        raise SystemExit("FAIL-CLOSED: TUFTS pozitif etiketleri sıfır — eğitim geçersiz (v3 arızası tekrar ederdi)")
    if any(v == 0 for v in per_class_train.values()):
        raise SystemExit("FAIL-CLOSED: bir crosswalk sınıfının train etiketi 0 — eğitim geçersiz")""",
)

# --- 5) main(): T-only ---
src = src.replace(
    """    master = {"schema": 1, "run_type": "SPECIALISTS_V3_TRAINING", "seed": SEED,
              "imgsz": IMGSZ, "locks": {"v1_sha256": LOCK_V1_SHA, "v2_sha256": LOCK_V2_SHA},
              "tracks": {}, "track_order": ["T", "I", "P"]}
    try:
        master["tracks"]["T_tufts_research"] = track_t_tufts(lock_v2)
    except Exception as exc:  # noqa: BLE001
        master["tracks"]["T_tufts_research"] = {"status": "BLOCKED", "error": f"{type(exc).__name__}: {exc}"}
        log(f"Track T BLOCKED: {exc}")
    try:
        master["tracks"]["I_implant_brand"] = track_i_implant(lock_v2)
    except Exception as exc:  # noqa: BLE001
        master["tracks"]["I_implant_brand"] = {"status": "BLOCKED", "error": f"{type(exc).__name__}: {exc}"}
        log(f"Track I BLOCKED: {exc}")
    try:
        master["tracks"]["P_apical3926_pai"] = track_p_pai(lock_v1, lock_v2)
    except Exception as exc:  # noqa: BLE001
        master["tracks"]["P_apical3926_pai"] = {"status": "BLOCKED", "error": f"{type(exc).__name__}: {exc}"}
        log(f"Track P BLOCKED: {exc}")""",
    """    master = {"schema": 1, "run_type": "SPECIALISTS_TUFTS_V2_TRAINING", "seed": SEED,
              "imgsz": IMGSZ, "locks": {"v1_sha256": LOCK_V1_SHA, "v2_sha256": LOCK_V2_SHA},
              "tracks": {}, "track_order": ["T"],
              "supersedes": "specialists-v3 T-track (KNOWN_ISSUE_T_VAL_ZERO kök nedeni: stem/uzantı çözümleme)",
              "other_tracks_note": "I ve P specialists-v3 çıktısında geçerli kalır; bu kernel T'yi yeniden üretir"}
    try:
        master["tracks"]["T_tufts_research"] = track_t_tufts(lock_v2)
    except Exception as exc:  # noqa: BLE001
        master["tracks"]["T_tufts_research"] = {"status": "BLOCKED", "error": f"{type(exc).__name__}: {exc}"}
        log(f"Track T BLOCKED: {exc}")""",
)

src = src.replace(
    '''    log("== DentalAI Vision48 Specialists V3 — eğitim kerneli başlıyor ==")''',
    '''    log("== DentalAI Vision48 Specialists TUFTS V2 — T-track fix retrain başlıyor ==")''',
)

# --- sanity checks on the patch ---
assert "fname_by_stem" in src, "fix 4a/4b not applied"
assert "TUFTS pozitif etiketleri sıfır" in src, "fail-closed guard not applied"
assert "track_i_implant" not in src, "track I not removed"
assert "track_p_pai" not in src, "track P not removed"
assert "SPECIALISTS_TUFTS_V2_TRAINING" in src, "run_type not updated"
assert "LOCK_V1_B64" in src and "TUFTS_ZIP_B64" in src, "embedded assets lost!"
assert "candidates[stem]" in src, "candidate mapping lost"

out_dir = Path("/home/z/my-project/work/tufts_v2_kernel")
out_dir.mkdir(parents=True, exist_ok=True)
(out_dir / "kernel.py").write_text(src, encoding="utf-8")
print(f"kernel written: {out_dir/'kernel.py'} ({len(src)} chars)")
import py_compile
py_compile.compile(str(out_dir / "kernel.py"), doraise=True)
print("py_compile OK")
