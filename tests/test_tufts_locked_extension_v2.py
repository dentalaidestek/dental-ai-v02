"""Tufts kilitli test uzatması v2 — bütünlük ve kararlılık denetimi.

Kanıt zinciri (docs/tufts_crosswalk_approval_20261228.md):
- crosswalk onayı + 3 hedef uzatması (PERIAPICAL_RADIOPACITY / JAW_RADIOPAQUE /
  JAW_RADIOLUCENT) + v2 kilit dosyası (654) + çift sızıntı denetimi.
Bu test, teslim edilen kanıt dosyalarının sessizce bozulmasını/kaymasını engeller.
"""
import json
import zipfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
EV = REPO_ROOT / "evaluation" / "vision"

TARGETS = {"PANORAMIC:PERIAPICAL_RADIOPACITY", "PANORAMIC:JAW_RADIOPAQUE_LESION",
           "PANORAMIC:JAW_RADIOLUCENT_LESION"}


def _payload():
    path = EV / "tufts_locked_test_extension_v2_cases.json"
    assert path.is_file(), "uzatma kanıtı eksik: scripts/tufts_locked_extension_v2.py koşun"
    return json.loads(path.read_text(encoding="utf-8"))


def _old_lock():
    return set((EV / "locked_holdout_hashes_564.txt").read_text(encoding="utf-8").split())


def _v2_lock():
    return set((EV / "locked_holdout_hashes_654_v2.txt").read_text(encoding="utf-8").split())


def test_extension_shape_and_targets():
    payload = _payload()
    cases = payload["cases"]
    assert {c["finding_code"] for c in cases} == TARGETS
    for target in TARGETS:
        rows = [c for c in cases if c["finding_code"] == target]
        pos = [c for c in rows if c["polarity"] == "positive"]
        neg = [c for c in rows if c["polarity"] == "negative"]
        assert len(pos) == 15 and len(neg) == 15, target
        # pozitiflerin tamamında en az bir GT kutusu; negatiflerde kutu yok
        assert all(c["gt_boxes_yolo"] for c in pos), target
        assert all(not c["gt_boxes_yolo"] for c in neg), target
        assert all(c["modality"] == "PANORAMIC" for c in rows)


def test_files_are_disjoint_and_negatives_are_none_images():
    payload = _payload()
    images = [c["image"] for c in payload["cases"]]
    assert len(images) == len(set(images)) == 90, "dosya-düzeyi ayrıklık bozuldu"

    # negatifler yalnız 'none' (etiket dosyası olmayan) görüntülerden gelir
    z = zipfile.ZipFile(EV / "tufts_yolo_labels_research.zip")
    labeled = {n.split("/", 1)[1][:-4] + ".JPG" for n in z.namelist()
               if n.startswith("labels/") and n.endswith(".txt") and n != "labels/classes.txt"}
    negs = {c["image"] for c in payload["cases"] if c["polarity"] == "negative"}
    assert negs and not (negs & labeled), "negatifler arasında etiketli görüntü var"


def test_v2_lock_is_v1_union_extension_hashes():
    old, v2 = _old_lock(), _v2_lock()
    payload = _payload()
    ext = {c["sha256"] for c in payload["cases"]}
    assert len(old) == 564 and len(ext) == 90
    assert v2 == old | ext, "v2 kilit = v1 ∪ 90 uzatma hash'i olmalı"
    assert len(v2) == 654
    assert not (ext & old), "uzatma eski kilit ile çakışıyor"


def test_leakage_audits_are_free():
    for track in ("A", "B"):
        audit = json.loads((EV / f"tufts_v2_leakage_audit_track_{track}.json").read_text(encoding="utf-8"))
        assert audit["verdict"] == "LEAKAGE_FREE_MANIFEST_COMPLETE", track
        assert audit["overlap_count"] == 0, track


def test_version_manifest_tags_both_locks():
    manifest = json.loads((EV / "locked_holdout_version_manifest.json").read_text(encoding="utf-8"))
    versions = manifest["versions"]
    assert set(versions) == {"lock_v1_564", "lock_v2_654"}
    assert versions["lock_v1_564"]["status"].startswith("ARCHIVED")
    assert versions["lock_v2_654"]["status"].startswith("ACTIVE")
    assert manifest["comparison_rule"], "eski-yeni karşılaştırmada sürüm etiketi kuralı eksik"
