from __future__ import annotations

"""Resumable specialist training for Vision48 panoramic motors.

This script deliberately excludes the already-pinned 9 findings. It prepares two
public panoramic sources and trains only missing specialist/helper outputs. Every
run writes checkpoints into a persistent workspace and resumes from last.pt.

Leakage discipline (AI-MOTOR/10, order of 2026-12-27 in issue #287):
    the 564 locked holdout image hashes (evaluation/vision/locked_holdout_hashes_564.txt)
    are the LOCKED TEST POOL and must never enter any training/validation pool.
    This script fail-closes unless a holdout hash file is supplied, excludes any
    prepared image whose SHA-256 is in the holdout set, writes a full SHA-256 train
    manifest per track, and refuses to train if the manifest still intersects the
    holdout set.

Typical GPU execution:
    python training/vision48_specialists.py --workspace /content/drive/MyDrive/DentalAI_Vision48_Training
"""

import argparse
import hashlib
import json
import os
import random
import shutil
import zipfile
from collections import Counter
from pathlib import Path


IMG_EXTS = {".jpg", ".jpeg", ".png", ".bmp", ".tif", ".tiff", ".webp"}

SOURCE31 = {
    0: "Caries", 1: "Crown", 2: "Filling", 3: "Implant", 4: "Malaligned",
    5: "Mandibular Canal", 6: "Missing teeth", 7: "Periapical lesion",
    8: "Retained root", 9: "Root Canal Treatment", 10: "Root Piece",
    11: "Impacted tooth", 12: "Maxillary sinus", 13: "Bone Loss",
    14: "Fracture teeth", 15: "Permanent Teeth", 16: "Supra Eruption",
    17: "TAD", 18: "Abutment", 19: "Attrition", 20: "Bone defect",
    21: "Gingival former", 22: "Metal band", 23: "Orthodontic brackets",
    24: "Permanent retainer", 25: "Post-core", 26: "Plating", 27: "Wire",
    28: "Cyst", 29: "Root resorption", 30: "Primary teeth",
}

# Track A is a fallback specialist/helper source. Existing nine findings are not
# included as training targets even though the source dataset contains them.
MAP31 = {
    8: 0, 10: 0,                       # residual root
    14: 1,                              # tooth fracture
    29: 2,                              # generic root resorption helper
    25: 3,                              # endo post / post-core
    17: 4, 22: 4, 23: 4, 24: 4, 27: 4, # orthodontic appliance union
    30: 5,                              # primary-tooth helper
    5: 6,                               # mandibular-canal helper
    13: 7,                              # generic bone-loss helper
    28: 8,                              # cyst helper
    20: 9,                              # bone-defect helper
}

# apico_715 sınıf eşlemesi (v3 eğitim takviyesi — Ekip 10 protokolü 2026-12-29):
# sınıf 0 = RCT diş → ENDO_POST (Track A sınıf 3); sınıf 1 = apikoektomi → karşılık yok.
APICO_CLASS_MAP = {0: 3}

# vzrad2-v6 sınıf eşlemesi (v5 eğitim takviyesi — 2026-12-29; kaynak: Roboflow vzrad2 v6,
# Kaggle aynası rojannessari1/dental-vzrad2-yolo26, CC BY 4.0, 8.423 görüntü/14 sınıf).
# Sınıf adları → Track A: Retained root(8)→RESIDUAL_ROOT · Root Piece(10)→RESIDUAL_ROOT ·
# Root Canal Treatment(9)→ENDO_POST (apico_715 RCT eşlemesiyle aynı semantik; kaggle31'in
# MAP31 dışı bıraktığı RCT etiketlerini kazandırır) · Mandibular Canal(5)→MANDIBULAR_CANAL_HELPER.
# KALAN 10 SINIF (Caries/Crown/Filling/Implant/Malaligned/Missing teeth/Periapical lesion/
# croen/impacted tooth/maxillary sinus) Track A'da karşılığı yok → eğitime ALINMAZ.
VZRAD2_CLASS_MAP = {8: 0, 10: 0, 9: 3, 5: 6}
NAMES31 = {
    0: "RESIDUAL_ROOT",
    1: "TOOTH_FRACTURE",
    2: "ROOT_RESORPTION_GENERIC",
    3: "ENDO_POST",
    4: "ORTHODONTIC_APPLIANCE",
    5: "PRIMARY_TOOTH_HELPER",
    6: "MANDIBULAR_CANAL_HELPER",
    7: "BONE_LOSS_GENERIC",
    8: "CYST_HELPER",
    9: "BONE_DEFECT_HELPER",
}

ZENODO_URL = (
    "https://zenodo.org/records/15487430/files/"
    "panoramic_radiography_yolo_dataset_14_classes.zip?download=1"
)
MAP_Z = {
    5: 0,   # BON -> generic bone loss
    8: 1,   # ROT -> residual root
    9: 2,   # FUR -> furcation bone loss
    10: 3,  # APS -> apical surgery
    11: 4,  # ROR -> generic root resorption
    12: 5,  # ORD -> orthodontic appliance
}
NAMES_Z = {
    0: "BONE_LOSS_GENERIC",
    1: "RESIDUAL_ROOT",
    2: "FURCATION_BONE_LOSS",
    3: "APICAL_SURGERY",
    4: "ROOT_RESORPTION_GENERIC",
    5: "ORTHODONTIC_APPLIANCE",
}


def image_for_label(img_dir: Path, stem: str) -> Path | None:
    for p in img_dir.glob(stem + ".*"):
        if p.is_file() and p.suffix.lower() in IMG_EXTS:
            return p
    return None


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def load_holdout_hashes(path: Path) -> tuple[set[str], str]:
    """Load the locked holdout SHA-256 set; returns (hashes, holdout_file_sha256).

    Accepted shapes: one bare sha256 per line (txt/jsonl), or a JSON dict with
    'hashes'/'locked_hashes'/'holdout_hashes'. Mirrors scripts/manifest_leakage_audit.py.
    """
    raw = path.read_text(encoding="utf-8")
    file_sha = hashlib.sha256(raw.encode("utf-8")).hexdigest()
    stripped = raw.lstrip()
    if stripped.startswith("{"):
        data = json.loads(raw)
        rows = data.get("hashes") or data.get("locked_hashes") or data.get("holdout_hashes")
        if rows is None:
            raise SystemExit(f"holdout file {path} has no hashes/locked_hashes/holdout_hashes key")
    else:
        rows = [ln.strip() for ln in raw.splitlines()]
    hashes = {h for h in (str(r).strip().lower() for r in rows) if h and len(h) == 64 and all(c in "0123456789abcdef" for c in h)}
    if not hashes:
        raise SystemExit(f"holdout file {path} contains no valid sha256 hashes")
    return hashes, file_sha


def yolo_line_to_bbox(parts):
    if len(parts) < 5:
        return None
    try:
        cls = int(float(parts[0])); vals = [float(x) for x in parts[1:]]
    except Exception:
        return None
    if len(vals) == 4:
        return cls, *vals
    if len(vals) >= 6 and len(vals) % 2 == 0:
        xs, ys = vals[0::2], vals[1::2]
        x1, x2, y1, y2 = min(xs), max(xs), min(ys), max(ys)
        return cls, (x1+x2)/2, (y1+y2)/2, max(1e-6, x2-x1), max(1e-6, y2-y1)
    return None


def remap_split(src_img: Path, src_lbl: Path, dst_img: Path, dst_lbl: Path, class_map: dict[int, int], *, negative_fraction: float, holdout: set[str] | None = None, exclusions: list | None = None, name_prefix: str = "") -> dict:
    dst_img.mkdir(parents=True, exist_ok=True); dst_lbl.mkdir(parents=True, exist_ok=True)
    positives = 0; negatives = []; class_counts = Counter(); image_counts = Counter(); excluded_holdout = 0
    for lf in sorted(src_lbl.glob("*.txt")):
        img = image_for_label(src_img, lf.stem)
        if img is None:
            continue
        if holdout is not None:
            digest = sha256_file(img)
            if digest in holdout:
                excluded_holdout += 1
                if exclusions is not None:
                    exclusions.append({"sha256": digest, "source_image": img.name, "split": dst_img.name})
                continue
        kept = []; present = set(); text = lf.read_text(encoding="utf-8", errors="ignore").strip()
        for raw in text.splitlines() if text else []:
            parsed = yolo_line_to_bbox(raw.split())
            if parsed is None:
                continue
            old_id, x, y, w, h = parsed
            if old_id not in class_map:
                continue
            new_id = class_map[old_id]
            x=max(0,min(1,x)); y=max(0,min(1,y)); w=max(1e-6,min(1,w)); h=max(1e-6,min(1,h))
            kept.append(f"{new_id} {x:.7f} {y:.7f} {w:.7f} {h:.7f}")
            class_counts[new_id] += 1; present.add(new_id)
        if kept:
            shutil.copy2(img, dst_img / (name_prefix + img.name))
            (dst_lbl / f"{name_prefix}{lf.stem}.txt").write_text("\n".join(kept)+"\n", encoding="utf-8")
            positives += 1
            for cid in present: image_counts[cid] += 1
        else:
            negatives.append((img, lf.stem))
    random.shuffle(negatives)
    nneg = min(len(negatives), int(round(positives * negative_fraction)))
    for img, stem in negatives[:nneg]:
        shutil.copy2(img, dst_img / (name_prefix + img.name)); (dst_lbl / f"{name_prefix}{stem}.txt").write_text("", encoding="utf-8")
    return {"positive_images": positives, "negative_images": nneg, "annotations": dict(class_counts), "images_per_class": dict(image_counts), "excluded_holdout_images": excluded_holdout}


def write_yaml(root: Path, names: dict[int, str]) -> Path:
    import yaml
    payload = {"path": str(root), "train": "train/images", "val": "valid/images", "test": "test/images", "names": names, "nc": len(names)}
    path = root / "data.yaml"; path.write_text(yaml.safe_dump(payload, sort_keys=False, allow_unicode=True), encoding="utf-8")
    return path


def find_standard_root(start: Path) -> Path | None:
    candidates = []
    for p in start.rglob("train"):
        if not p.is_dir() or not (p/"images").is_dir() or not (p/"labels").is_dir():
            continue
        root = p.parent
        if (root/"valid"/"images").is_dir() or (root/"val"/"images").is_dir():
            candidates.append(root)
    return max(candidates, key=lambda r: len(list((r/"train"/"images").glob("*")))) if candidates else None


def build_train_manifest(prepared_root: Path) -> list[dict]:
    """SHA-256 manifest of every prepared image (train+valid+test) under prepared_root."""
    rows = []
    for path in sorted(prepared_root.rglob("*")):
        if path.is_file() and path.suffix.lower() in IMG_EXTS:
            rows.append({"path": str(path.relative_to(prepared_root)), "sha256": sha256_file(path), "bytes": path.stat().st_size})
    return rows


def assert_no_holdout_leak(manifest_rows: list[dict], holdout: set[str], *, label: str) -> dict:
    leaked = sorted({row["sha256"] for row in manifest_rows} & holdout)
    verdict = {"label": label, "manifest_images": len(manifest_rows), "holdout_hashes": len(holdout), "intersection": len(leaked), "leaked_hashes": leaked[:20]}
    if leaked:
        raise RuntimeError(f"HOLDOUT_LEAK in {label}: {len(leaked)} prepared image(s) are locked-test-pool images; training is refused")
    return verdict


def prepare_31(data_out: Path, *, holdout: set[str] | None = None, exclusions: list | None = None) -> tuple[Path, dict]:
    # Attached-input override for non-interactive kernel sessions: kagglehub
    # dataset_download cannot ATTACH new datasets there (BackendError,
    # kernel v1 2026-12-27T22:21Z). Kernels attach the dataset at push time and
    # point this env var at the mounted /kaggle/input path (fail-closed).
    env_dir = os.environ.get("DENTALAI_KAGGLE31_INPUT_DIR", "").strip()
    if env_dir:
        source = Path(env_dir)
        if not source.is_dir():
            raise RuntimeError(f"DENTALAI_KAGGLE31_INPUT_DIR={env_dir} is not a directory")
    else:
        import kagglehub
        source = Path(kagglehub.dataset_download("lokisilvres/dental-disease-panoramic-detection-dataset"))
    root = find_standard_root(source)
    if root is None:
        raise RuntimeError("31-class panoramik dataset yapısı bulunamadı")
    out = data_out / "track_A_core31"
    if out.exists(): shutil.rmtree(out)
    stats = {}
    for split in ("train", "valid", "test"):
        src_split = split
        if split == "valid" and not (root/src_split/"images").is_dir(): src_split = "val"
        if not (root/src_split/"images").is_dir(): continue
        stats[split] = remap_split(root/src_split/"images", root/src_split/"labels", out/split/"images", out/split/"labels", MAP31, negative_fraction=0.10 if split == "train" else 0.0, holdout=holdout, exclusions=exclusions)
    return write_yaml(out, NAMES31), stats


def download(url: str, path: Path):
    import requests
    if path.is_file() and path.stat().st_size > 10_000_000:
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    with requests.get(url, stream=True, timeout=120) as r:
        r.raise_for_status()
        with path.open("wb") as f:
            for chunk in r.iter_content(chunk_size=8*1024*1024):
                if chunk: f.write(chunk)


def prepare_zenodo(data_out: Path, cache: Path, *, holdout: set[str] | None = None, exclusions: list | None = None) -> tuple[Path, dict]:
    z = cache / "panoramic14.zip"; extracted = cache / "panoramic14"
    download(ZENODO_URL, z)
    if not extracted.exists():
        extracted.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(z) as arc: arc.extractall(extracted)
    root = find_standard_root(extracted)
    if root is None:
        raise RuntimeError("Zenodo14 standard train/valid yapısı bulunamadı")
    out = data_out / "track_B_zenodo14"
    if out.exists(): shutil.rmtree(out)
    stats = {}
    for split in ("train", "valid", "test"):
        src_split = split
        if split == "valid" and not (root/src_split/"images").is_dir(): src_split = "val"
        if not (root/src_split/"images").is_dir(): continue
        stats[split] = remap_split(root/src_split/"images", root/src_split/"labels", out/split/"images", out/split/"labels", MAP_Z, negative_fraction=0.10 if split == "train" else 0.0, holdout=holdout, exclusions=exclusions)
    return write_yaml(out, NAMES_Z), stats


def prepare_apico(track_out: Path, *, holdout: set[str] | None = None, exclusions: list | None = None, ood_holdout: list | None = None) -> dict:
    """apico_715 (Mendeley 9d8mcyp284, CC BY 4.0; pinned ayna: cihanakak47/dentalai-apico715).

    Ekip 10 v3 eğitim takviyesi (protokol: new_sources_20261229/next_training_protocol_20261229.md):
    - sınıf 0 (RCT diş) → ENDO_POST (Track A sınıf 3) — 2.056 kutu / 535 dosya
    - sınıf 1 (apikoektomi gerekli) Track A'da karşılığı YOK → eğitime ALINMAZ (dürüst kayıt)
    - kaynağın KENDİ train bölmesi (577 görüntü) Track A eğitim havuzuna 'apico_' önekiyle
      birleşir; test bölmesi (138 görüntü) OOD (farklı-bölme) doğrulama havuzu olarak
      dışarıda tutulur — asla eğitime girmez; GT kutularıyla export edilir.
    - kilitli havuz hash denetimi fail-closed aynen çalışır (kaynak-öncesi ölçüm: ∩564=0).
    """
    env_dir = os.environ.get("DENTALAI_APICO_INPUT_DIR", "").strip()
    if env_dir:
        source = Path(env_dir)
        if not source.is_dir():
            raise RuntimeError(f"DENTALAI_APICO_INPUT_DIR={env_dir} is not a directory")
    else:
        import kagglehub
        source = Path(kagglehub.dataset_download("cihanakak47/dentalai-apico715"))
    roots = [p for p in source.rglob("paper_data") if p.is_dir() and (p / "train" / "images").is_dir()]
    if not roots:
        raise RuntimeError("apico_715 paper_data/train yapısı bulunamadı")
    root = max(roots, key=lambda r: len(list((r / "train" / "images").glob("*.jpg"))))
    stats = {"source_root": str(root), "class_map": {0: "ENDO_POST"}, "excluded_class": {"1": "apicoectomy — Track A sınıfı yok, eğitime alınmadı"}}
    # 1) train bölmesi → Track A eğitim havuzuna (önekli)
    stats["train"] = remap_split(root / "train" / "images", root / "train" / "labels",
                                track_out / "train" / "images", track_out / "train" / "labels",
                                APICO_CLASS_MAP, negative_fraction=0.10,
                                holdout=holdout, exclusions=exclusions, name_prefix="apico_")
    # 2) test bölmesi → OOD doğrulama havuzu (eğitim DIŞI; GT kutularıyla kayıt)
    ood_rows = []
    if (root / "test" / "labels").is_dir():
        for lf in sorted((root / "test" / "labels").glob("*.txt")):
            img = image_for_label(root / "test" / "images", lf.stem)
            if img is None:
                continue
            digest = sha256_file(img)
            if holdout is not None and digest in holdout:
                continue  # kilitli test havuzu malzemesi OOD kaydına da girmez
            boxes = []
            for raw in (lf.read_text(encoding="utf-8", errors="ignore").strip().splitlines() or []):
                parsed = yolo_line_to_bbox(raw.split())
                if parsed is None:
                    continue
                old_id, x, y, w, h = parsed
                if old_id in APICO_CLASS_MAP:
                    boxes.append([APICO_CLASS_MAP[old_id], x, y, w, h])
            ood_rows.append({"stem": lf.stem, "image": img.name, "sha256": digest, "boxes_yolo": boxes})
    stats["ood_holdout_images"] = len(ood_rows)
    stats["ood_positive_images"] = sum(1 for r in ood_rows if r["boxes_yolo"])
    stats["ood_boxes"] = sum(len(r["boxes_yolo"]) for r in ood_rows)
    if ood_holdout is not None:
        ood_holdout.extend(ood_rows)
    return stats


def prepare_vzrad2(track_out: Path, *, holdout: set[str] | None = None, exclusions: list | None = None) -> dict:
    """vzrad2-v6 (Roboflow vzrad2 v6, CC BY 4.0; Kaggle aynası rojannessari1/dental-vzrad2-yolo26).

    Track A v5 eğitim takviyesi (2026-12-29 sahibi 'doğruluk oranları artsın' emri;
    Ekip 10 kuyruğundaki 'vzrad2-v6 ile Track A zenginleştirme' maddesi):
    - Retained root + Root Piece → RESIDUAL_ROOT; Root Canal Treatment → ENDO_POST
      (apico_715 RCT eşlemesiyle aynı semantik); Mandibular Canal → MANDIBULAR_CANAL_HELPER.
    - Kalan 10 sınıf Track A'da karşılığı yok → eğitime ALINMAZ (dürüst kayıt).
    - Görüntüler kaggle31 ailesiyle AYNI → kilitli havuz hash dışlaması ZORUNLU
      (kaynak-öncesi ölçüm: 8.423 görüntü ∩ kilit v2 654 = 192 çakışma — hepsi dışlanır).
    - SHA-bazlı BİRLEŞTİRME: kaggle31/apico tarafından hazırlanmış aynı görüntü varsa
      yeni sınıf kutuları mevcut etiket dosyasına EKLENİR (görüntü kopyalanmaz);
      yoksa görüntü 'vz_' önekiyle ilgili bölme kopyasına eklenir.
    """
    env_dir = os.environ.get("DENTALAI_VZRAD2_INPUT_DIR", "").strip()
    if env_dir:
        source = Path(env_dir)
        if not source.is_dir():
            raise RuntimeError(f"DENTALAI_VZRAD2_INPUT_DIR={env_dir} is not a directory")
    else:
        import kagglehub
        source = Path(kagglehub.dataset_download("rojannessari1/dental-vzrad2-yolo26"))
    roots = [p for p in source.rglob("data.yaml")]
    root = None
    for cand in roots:
        parent = cand.parent
        if (parent / "train" / "images").is_dir():
            root = parent
            break
    if root is None:
        raise RuntimeError("vzrad2 train/images yapısı bulunamadı")

    # 1) Hazır Track A havuzunun SHA indeksi (birleştirme için)
    prepared_index: dict[str, tuple[Path, Path]] = {}
    for split in ("train", "valid", "test"):
        img_dir = track_out / split / "images"
        lbl_dir = track_out / split / "labels"
        if not img_dir.is_dir():
            continue
        for img in img_dir.glob("*"):
            if not img.is_file() or img.suffix.lower() not in IMG_EXTS:
                continue
            digest = sha256_file(img)
            prepared_index[digest] = (img, lbl_dir / (img.stem + ".txt"))

    stats = {"source_root": str(root), "class_map": {names: idx for names, idx in
              (("Retained root", 0), ("Root Piece", 0), ("Root Canal Treatment", 3), ("Mandibular Canal", 6))},
             "excluded_class": "Caries/Crown/Filling/Implant/Malaligned/Missing teeth/Periapical lesion/croen/impacted tooth/maxillary sinus — Track A karşılığı yok"}
    merged_boxes = 0; merged_files = 0; added_images = 0; added_boxes = 0
    excluded_locked = 0; split_counts = {"train": 0, "valid": 0, "test": 0}

    for split in ("train", "valid", "test"):
        img_dir = root / split / "images"; lbl_dir = root / split / "labels"
        if not lbl_dir.is_dir():
            continue
        for lf in sorted(lbl_dir.glob("*.txt")):
            if lf.name == "classes.txt":
                continue
            img = image_for_label(img_dir, lf.stem)
            if img is None:
                continue
            digest = sha256_file(img)
            if holdout is not None and digest in holdout:
                excluded_locked += 1
                if exclusions is not None:
                    exclusions.append({"sha256": digest, "source_image": img.name, "split": f"vzrad2_{split}"})
                continue
            mapped = []
            for raw in (lf.read_text(encoding="utf-8", errors="ignore").strip().splitlines() or []):
                parsed = yolo_line_to_bbox(raw.split())
                if parsed is None:
                    continue
                old_id, x, y, w, h = parsed
                if old_id not in VZRAD2_CLASS_MAP:
                    continue
                new_id = VZRAD2_CLASS_MAP[old_id]
                x = max(0, min(1, x)); y = max(0, min(1, y))
                w = max(1e-6, min(1, w)); h = max(1e-6, min(1, h))
                mapped.append(f"{new_id} {x:.7f} {y:.7f} {w:.7f} {h:.7f}")
            if not mapped:
                continue
            existing = prepared_index.get(digest)
            if existing is not None:
                # Aynı görüntü hazır havuzda → yeni kutuları mevcut etikete EKLE (dedupe)
                _, lbl_path = existing
                current = set(l for l in lbl_path.read_text(encoding="utf-8").splitlines() if l.strip())
                new_lines = [m for m in mapped if m not in current]
                if new_lines:
                    lbl_path.write_text("\n".join(sorted(current | set(new_lines))) + "\n", encoding="utf-8")
                    merged_boxes += len(new_lines)
                    merged_files += 1
            else:
                # Yeni görüntü → ilgili bölme kopyasına ekle
                dst_img = track_out / split / "images"; dst_lbl = track_out / split / "labels"
                dst_img.mkdir(parents=True, exist_ok=True); dst_lbl.mkdir(parents=True, exist_ok=True)
                shutil.copy2(img, dst_img / (name_prefix_vz(img.name)))
                (dst_lbl / f"vz_{lf.stem}.txt").write_text("\n".join(mapped) + "\n", encoding="utf-8")
                added_images += 1; added_boxes += len(mapped)
                split_counts[split] += 1

    stats.update({"merged_into_existing_files": merged_files, "merged_new_boxes": merged_boxes,
                  "added_new_images": added_images, "added_new_boxes": added_boxes,
                  "added_split_counts": split_counts, "excluded_holdout_images": excluded_locked})
    return stats


def name_prefix_vz(name: str) -> str:
    return "vz_" + name


def train_or_resume(data_yaml: Path, run_dir: Path, *, epochs: int, imgsz: int, batch: int):
    import torch
    from ultralytics import YOLO
    if not torch.cuda.is_available():
        raise RuntimeError("CUDA GPU gerekli; CPU üzerinde eğitim başlatılmadı")
    last_pt = run_dir / "weights" / "last.pt"
    if last_pt.is_file():
        return YOLO(str(last_pt)).train(resume=True)
    run_dir.parent.mkdir(parents=True, exist_ok=True)
    return YOLO("yolo11s.pt").train(
        data=str(data_yaml), imgsz=imgsz, epochs=epochs, batch=batch, device=0,
        workers=2, cache=False, project=str(run_dir.parent), name=run_dir.name,
        exist_ok=True, patience=15, save=True, save_period=5, plots=True,
        verbose=True, seed=42, deterministic=True,
    )


def export_run(run_dir: Path, export_dir: Path, stable_name: str, data_yaml: Path, imgsz: int) -> dict:
    from ultralytics import YOLO
    export_dir.mkdir(parents=True, exist_ok=True)
    best = run_dir / "weights" / "best.pt"; last = run_dir / "weights" / "last.pt"
    result = {"run": run_dir.name, "best": str(best) if best.is_file() else None, "last": str(last) if last.is_file() else None}
    if best.is_file():
        metrics = YOLO(str(best)).val(data=str(data_yaml), imgsz=imgsz, device=0, verbose=False)
        try:
            result.update(map50=float(metrics.box.map50), map50_95=float(metrics.box.map), map75=float(metrics.box.map75))
        except Exception as exc:
            result["metric_parse_error"] = str(exc)
        stable = export_dir / stable_name; shutil.copy2(best, stable); result["export_best"] = str(stable)
    return result


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--workspace", default="/content/drive/MyDrive/DentalAI_Vision48_Training")
    p.add_argument("--track", choices=["A", "B", "all"], default="all")
    p.add_argument("--epochs", type=int, default=80)
    p.add_argument("--imgsz", type=int, default=960)
    p.add_argument("--batch", type=int, default=4)
    p.add_argument("--holdout", default=str(Path(__file__).resolve().parent.parent / "evaluation" / "vision" / "locked_holdout_hashes_564.txt"),
                   help="locked holdout SHA-256 file (fail-closed: training refuses to start without it)")
    args = p.parse_args()

    random.seed(42)
    holdout_path = Path(args.holdout)
    if not holdout_path.is_file():
        raise SystemExit(f"HOLDOUT REQUIRED: {holdout_path} not found — the 564 locked test-pool hashes must be supplied; training is refused (leakage discipline, issue #287)")
    holdout, holdout_file_sha = load_holdout_hashes(holdout_path)
    ws = Path(args.workspace); data_out = ws/"prepared_datasets"; runs = ws/"runs"; export = ws/"export"; cache = ws/"cache"
    for d in (data_out, runs, export, cache): d.mkdir(parents=True, exist_ok=True)
    manifest = {"workspace": str(ws), "holdout_file": str(holdout_path), "holdout_file_sha256": holdout_file_sha, "holdout_hash_count": len(holdout), "tracks": {}}

    if args.track in {"A", "all"}:
        exclusions_a: list = []
        apico_ood: list = []
        yaml_a, stats_a = prepare_31(data_out, holdout=holdout, exclusions=exclusions_a)
        stats_apico = prepare_apico(data_out / "track_A_core31", holdout=holdout, exclusions=exclusions_a, ood_holdout=apico_ood)
        stats_vz = prepare_vzrad2(data_out / "track_A_core31", holdout=holdout, exclusions=exclusions_a)
        yaml_a = write_yaml(data_out / "track_A_core31", NAMES31)  # apico + vzrad2 birleşimi sonrası yeniden yaz
        rows_a = build_train_manifest(data_out/"track_A_core31")
        verdict_a = assert_no_holdout_leak(rows_a, holdout, label="track_A_core31")
        (export/"train_manifest_track_A.json").write_text(json.dumps(rows_a, ensure_ascii=False), encoding="utf-8")
        (export/"holdout_exclusions_track_A.json").write_text(json.dumps(exclusions_a, ensure_ascii=False, indent=1), encoding="utf-8")
        (export/"apico_ood_holdout.json").write_text(json.dumps({
            "note": "apico_715 test split — ASLA eğitime girmedi; ENDO_POST OOD doğrulama havuzu (GT kutulu)",
            "class_map": {"0": "ENDO_POST"}, "rows": apico_ood,
        }, ensure_ascii=False, indent=1), encoding="utf-8")
        train_or_resume(yaml_a, runs/"vision48_core31_v5", epochs=args.epochs, imgsz=args.imgsz, batch=args.batch)
        manifest["tracks"]["A"] = {"stats": stats_a, "apico": stats_apico, "vzrad2": stats_vz, "leakage_verdict": verdict_a, "excluded_holdout_images": len(exclusions_a), "result": export_run(runs/"vision48_core31_v5", export, "vision48_core31v5_best.pt", yaml_a, args.imgsz)}

    if args.track in {"B", "all"}:
        exclusions_b: list = []
        yaml_b, stats_b = prepare_zenodo(data_out, cache, holdout=holdout, exclusions=exclusions_b)
        rows_b = build_train_manifest(data_out/"track_B_zenodo14")
        verdict_b = assert_no_holdout_leak(rows_b, holdout, label="track_B_zenodo14")
        (export/"train_manifest_track_B.json").write_text(json.dumps(rows_b, ensure_ascii=False), encoding="utf-8")
        (export/"holdout_exclusions_track_B.json").write_text(json.dumps(exclusions_b, ensure_ascii=False, indent=1), encoding="utf-8")
        train_or_resume(yaml_b, runs/"vision48_zenodo14_v2", epochs=args.epochs, imgsz=args.imgsz, batch=args.batch)
        manifest["tracks"]["B"] = {"stats": stats_b, "leakage_verdict": verdict_b, "excluded_holdout_images": len(exclusions_b), "result": export_run(runs/"vision48_zenodo14_v2", export, "vision48_zenodo14_best.pt", yaml_b, args.imgsz)}

    path = export / "vision48_training_manifest.json"
    path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(manifest, ensure_ascii=False, indent=2))
    print(f"MANIFEST={path}")


if __name__ == "__main__":
    main()
