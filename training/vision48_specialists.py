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


def load_active_holdout(path: Path, manifest_path: Path) -> tuple[set[str], str, str]:
    """Load only the manifest-declared ACTIVE locked pool, fail-closed.

    Historical lock_v1_564 remains in the repository for reproducing old runs;
    all new training must use the active lock_v2_654 and match its exact SHA-256.
    """
    if not manifest_path.is_file():
        raise RuntimeError(f"ACTIVE HOLDOUT MANIFEST REQUIRED: {manifest_path}")
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except Exception as exc:
        raise RuntimeError("ACTIVE HOLDOUT MANIFEST is not valid JSON") from exc
    versions = manifest.get("versions") or {}
    active = [
        (key, value) for key, value in versions.items()
        if str((value or {}).get("status", "")).startswith("ACTIVE")
    ]
    if len(active) != 1:
        raise RuntimeError(f"Expected exactly one ACTIVE holdout version, found {len(active)}")
    version, spec = active[0]
    expected_name = Path(str(spec.get("file") or "")).name
    if not expected_name or path.name != expected_name:
        raise RuntimeError(
            f"STALE HOLDOUT REFUSED: active version {version} requires {expected_name}; got {path.name}"
        )
    hashes, file_sha = load_holdout_hashes(path)
    expected_count = int(spec.get("unique_hashes") or 0)
    expected_sha = str(spec.get("sha256") or "").lower()
    if len(hashes) != expected_count or not expected_sha or file_sha.lower() != expected_sha:
        raise RuntimeError(
            "ACTIVE HOLDOUT INTEGRITY FAILURE: "
            f"version={version} expected_count={expected_count} actual_count={len(hashes)} "
            f"expected_sha256={expected_sha or 'missing'} actual_sha256={file_sha}"
        )
    return hashes, file_sha, version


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


def prepare_apico(
    track_out: Path,
    *,
    holdout: set[str] | None = None,
    exclusions: list | None = None,
    ood_holdout: list | None = None,
    ood_root: Path | None = None,
) -> dict:
    """Merge apico_715 train images and materialize its original test split as OOD.

    The OOD set is physically separate from the training directory. Every test
    image with a label file is preserved (including empty/background labels),
    mapped class-0 annotations become ENDO_POST, and any active locked-holdout
    overlap is excluded and recorded. Missing annotation files fail closed.
    """
    env_dir = os.environ.get("DENTALAI_APICO_INPUT_DIR", "").strip()
    if env_dir:
        source = Path(env_dir)
        if not source.is_dir():
            raise RuntimeError(f"DENTALAI_APICO_INPUT_DIR={env_dir} is not a directory")
    else:
        import kagglehub
        source = Path(kagglehub.dataset_download("cihanakak47/dentalai-apico715"))
    roots = [
        p for p in source.rglob("paper_data")
        if p.is_dir() and (p / "train" / "images").is_dir()
    ]
    if not roots:
        raise RuntimeError("apico_715 paper_data/train yapısı bulunamadı")
    root = max(roots, key=lambda r: len(list((r / "train" / "images").glob("*.jpg"))))
    stats = {
        "source_root": str(root),
        "class_map": {"0": "ENDO_POST"},
        "excluded_class": {"1": "apicoectomy — Track A sınıfı yok, eğitime alınmadı"},
    }
    stats["train"] = remap_split(
        root / "train" / "images",
        root / "train" / "labels",
        track_out / "train" / "images",
        track_out / "train" / "labels",
        APICO_CLASS_MAP,
        negative_fraction=0.10,
        holdout=holdout,
        exclusions=exclusions,
        name_prefix="apico_",
    )

    if ood_root is None:
        ood_root = track_out.parent / "track_A_apico_ood"
    if ood_root.resolve() == track_out.resolve() or track_out.resolve() in ood_root.resolve().parents:
        raise RuntimeError("OOD holdout must live outside the training dataset directory")
    if ood_root.exists():
        shutil.rmtree(ood_root)
    ood_images = ood_root / "test" / "images"
    ood_labels = ood_root / "test" / "labels"
    ood_images.mkdir(parents=True, exist_ok=True)
    ood_labels.mkdir(parents=True, exist_ok=True)

    test_images = root / "test" / "images"
    test_labels = root / "test" / "labels"
    if not test_images.is_dir() or not test_labels.is_dir():
        raise RuntimeError("apico_715 test/images and test/labels are both required for OOD validation")

    ood_rows = []
    seen_hashes: set[str] = set()
    missing_label_files = []
    locked_exclusions = []
    for img in sorted(p for p in test_images.iterdir() if p.is_file() and p.suffix.lower() in IMG_EXTS):
        label_path = test_labels / f"{img.stem}.txt"
        if not label_path.is_file():
            missing_label_files.append(img.name)
            continue
        digest = sha256_file(img)
        if digest in (holdout or set()):
            locked_exclusions.append({"sha256": digest, "image": img.name, "split": "apico_ood_test"})
            continue
        if digest in seen_hashes:
            raise RuntimeError(f"DUPLICATE_OOD_IMAGE_HASH: {img.name}")
        seen_hashes.add(digest)

        mapped_labels = []
        boxes = []
        raw_lines = label_path.read_text(encoding="utf-8", errors="ignore").splitlines()
        for raw in raw_lines:
            parsed = yolo_line_to_bbox(raw.split())
            if parsed is None:
                continue
            old_id, x, y, w, h = parsed
            if old_id not in APICO_CLASS_MAP:
                continue
            new_id = APICO_CLASS_MAP[old_id]
            x = max(0, min(1, x)); y = max(0, min(1, y))
            w = max(1e-6, min(1, w)); h = max(1e-6, min(1, h))
            mapped_labels.append(f"{new_id} {x:.7f} {y:.7f} {w:.7f} {h:.7f}")
            boxes.append([new_id, x, y, w, h])

        shutil.copy2(img, ood_images / img.name)
        (ood_labels / f"{img.stem}.txt").write_text(
            "\n".join(mapped_labels) + ("\n" if mapped_labels else ""),
            encoding="utf-8",
        )
        ood_rows.append({
            "stem": img.stem,
            "image": img.name,
            "sha256": digest,
            "boxes_yolo": boxes,
        })

    if missing_label_files:
        raise RuntimeError(
            "apico_715 OOD split has images without label files; refusing to guess negatives: "
            + ", ".join(missing_label_files[:10])
        )
    positive_images = sum(1 for row in ood_rows if row["boxes_yolo"])
    box_count = sum(len(row["boxes_yolo"]) for row in ood_rows)
    if not ood_rows or positive_images == 0 or box_count == 0:
        raise RuntimeError("apico_715 OOD split has no mapped ENDO_POST ground-truth boxes")

    stats.update({
        "ood_root": str(ood_root),
        "ood_test_images_seen": len(list(p for p in test_images.iterdir() if p.is_file() and p.suffix.lower() in IMG_EXTS)),
        "ood_holdout_images": len(ood_rows),
        "ood_positive_images": positive_images,
        "ood_boxes": box_count,
        "ood_locked_holdout_excluded": len(locked_exclusions),
        "ood_missing_label_files": len(missing_label_files),
    })
    if ood_holdout is not None:
        ood_holdout.extend(ood_rows)
    if exclusions is not None:
        exclusions.extend(locked_exclusions)
    return stats


def write_ood_yaml(root: Path, names: dict[int, str]) -> Path:
    import yaml

    payload = {
        "path": str(root),
        "train": "test/images",
        "val": "test/images",
        "test": "test/images",
        "names": names,
        "nc": len(names),
    }
    path = root / "data.yaml"
    path.write_text(yaml.safe_dump(payload, sort_keys=False, allow_unicode=True), encoding="utf-8")
    return path


def evaluate_ood_checkpoint(
    checkpoint: Path,
    data_yaml: Path,
    *,
    imgsz: int,
    image_count: int,
    annotation_count: int,
) -> dict:
    """Evaluate ENDO_POST on the source's untouched test split, separate from model val."""
    from ultralytics import YOLO

    metrics = YOLO(str(checkpoint)).val(data=str(data_yaml), split="test", imgsz=imgsz, device=0, verbose=False)
    box = metrics.box
    per_class_ap50 = list(getattr(box, "ap50", []))
    per_class_ap = list(getattr(box, "ap", []))
    return {
        "status": "evaluated",
        "evaluation_pool": "apico_715_original_test_split_ood",
        "image_count": image_count,
        "ground_truth_box_count": annotation_count,
        "target_class": "ENDO_POST",
        "target_class_id": 3,
        "target_class_precision": float(box.p[3]) if len(getattr(box, "p", [])) > 3 else None,
        "target_class_recall": float(box.r[3]) if len(getattr(box, "r", [])) > 3 else None,
        "target_class_map50": float(per_class_ap50[3]) if len(per_class_ap50) > 3 else None,
        "target_class_map50_95": float(per_class_ap[3]) if len(per_class_ap) > 3 else None,
        "overall_map50": float(box.map50),
        "overall_map50_95": float(box.map),
        "note": "OOD split is reported separately; it is not the locked 654-image acceptance pool.",
    }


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
    repo_root = Path(__file__).resolve().parent.parent
    p.add_argument(
        "--holdout",
        default=str(repo_root / "evaluation" / "vision" / "locked_holdout_hashes_654_v2.txt"),
        help="active 654-image locked holdout hash file; historical lock_v1_564 is rejected",
    )
    p.add_argument(
        "--holdout-manifest",
        default=str(repo_root / "evaluation" / "vision" / "locked_holdout_version_manifest.json"),
        help="version manifest used to prove that --holdout is the active locked pool",
    )
    args = p.parse_args()

    random.seed(42)
    holdout_path = Path(args.holdout)
    holdout_manifest_path = Path(args.holdout_manifest)
    if not holdout_path.is_file():
        raise SystemExit(f"HOLDOUT REQUIRED: active lock file {holdout_path} not found; training is refused (issue #287)")
    try:
        holdout, holdout_file_sha, holdout_version = load_active_holdout(
            holdout_path, holdout_manifest_path
        )
    except RuntimeError as exc:
        raise SystemExit(str(exc)) from exc
    ws = Path(args.workspace); data_out = ws/"prepared_datasets"; runs = ws/"runs"; export = ws/"export"; cache = ws/"cache"
    for d in (data_out, runs, export, cache): d.mkdir(parents=True, exist_ok=True)
    manifest = {
        "workspace": str(ws),
        "holdout_file": str(holdout_path),
        "holdout_file_sha256": holdout_file_sha,
        "holdout_hash_count": len(holdout),
        "holdout_version": holdout_version,
        "holdout_status": "ACTIVE",
        "tracks": {},
    }

    if args.track in {"A", "all"}:
        exclusions_a: list = []
        apico_ood: list = []
        yaml_a, stats_a = prepare_31(data_out, holdout=holdout, exclusions=exclusions_a)
        apico_ood_root = data_out / "track_A_apico_ood"
        stats_apico = prepare_apico(
            data_out / "track_A_core31",
            holdout=holdout,
            exclusions=exclusions_a,
            ood_holdout=apico_ood,
            ood_root=apico_ood_root,
        )
        yaml_a = write_yaml(data_out / "track_A_core31", NAMES31)
        rows_a = build_train_manifest(data_out / "track_A_core31")
        verdict_a = assert_no_holdout_leak(rows_a, holdout, label="track_A_core31")
        ood_manifest = build_train_manifest(apico_ood_root)
        ood_verdict = assert_no_holdout_leak(ood_manifest, holdout, label="apico_715_ood")
        train_hashes = {row["sha256"] for row in rows_a}
        ood_hashes = {row["sha256"] for row in ood_manifest}
        train_ood_overlap = sorted(train_hashes & ood_hashes)
        if train_ood_overlap:
            raise RuntimeError(
                f"OOD_LEAK: {len(train_ood_overlap)} apico_715 test image(s) also occur in Track A train/valid/test"
            )
        if len(ood_manifest) != stats_apico["ood_holdout_images"]:
            raise RuntimeError("OOD_MANIFEST_COUNT_MISMATCH: OOD copied-image count does not match its manifest")
        (export / "train_manifest_track_A.json").write_text(
            json.dumps(rows_a, ensure_ascii=False), encoding="utf-8"
        )
        (export / "apico_ood_manifest.json").write_text(
            json.dumps(ood_manifest, ensure_ascii=False), encoding="utf-8"
        )
        (export / "holdout_exclusions_track_A.json").write_text(
            json.dumps(exclusions_a, ensure_ascii=False, indent=1), encoding="utf-8"
        )
        (export / "apico_ood_holdout.json").write_text(json.dumps({
            "note": "apico_715 original test split; kept outside training data and scored separately",
            "class_map": {"0": "ENDO_POST"},
            "rows": apico_ood,
            "leakage_verdict": ood_verdict,
            "train_ood_overlap": len(train_ood_overlap),
        }, ensure_ascii=False, indent=1), encoding="utf-8")
        ood_yaml = write_ood_yaml(apico_ood_root, NAMES31)

        train_or_resume(
            yaml_a, runs / "vision48_core31_v3",
            epochs=args.epochs, imgsz=args.imgsz, batch=args.batch,
        )
        train_result = export_run(
            runs / "vision48_core31_v3", export, "vision48_core31v3_best.pt", yaml_a, args.imgsz
        )
        best_checkpoint = train_result.get("export_best")
        if best_checkpoint and Path(best_checkpoint).is_file():
            ood_result = evaluate_ood_checkpoint(
                Path(best_checkpoint), ood_yaml, imgsz=args.imgsz,
                image_count=len(ood_manifest), annotation_count=stats_apico["ood_boxes"],
            )
            (export / "apico_ood_metrics.json").write_text(
                json.dumps(ood_result, ensure_ascii=False, indent=2), encoding="utf-8"
            )
        else:
            ood_result = {"status": "not_evaluated_no_best_checkpoint"}
        manifest["tracks"]["A"] = {
            "stats": stats_a,
            "apico": stats_apico,
            "leakage_verdict": verdict_a,
            "ood_leakage_verdict": ood_verdict,
            "train_ood_overlap": len(train_ood_overlap),
            "excluded_holdout_images": len(exclusions_a),
            "result": train_result,
            "apico_ood_evaluation": ood_result,
        }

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
