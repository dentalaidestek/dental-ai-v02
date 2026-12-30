from __future__ import annotations

"""Real unit tests for training/baseline_test_harness.py using synthetic fixtures.

The harness guards the locked test pool (dedup, patient-polarity separation,
integrity, leakage) - these tests prove the guards actually fire on synthetic
images instead of trusting the code by inspection.
"""

import json
import os
import shutil
import struct
import sys
import tempfile
import unittest
import zlib
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

# The harness creates its ROOT at import time (defaults to /kaggle/working/...).
# Point it at a temp dir BEFORE the first import so these tests run on any machine.
_HARNESS_TMP = Path(tempfile.mkdtemp(prefix="harness_test_"))
os.environ["DENTALAI_BASELINE_ROOT"] = str(_HARNESS_TMP)

from training.baseline_test_harness import (  # noqa: E402
    Case,
    assert_training_pool_clean,
    balanced_select,
    bbox_iou,
    case_key,
    evaluate_target,
    forbidden_test_hashes,
    lock_cases,
    validate_locked_pool,
    write_manifest,
)


def _cleanup_harness_tmp() -> None:
    # Safety guard (CodeRabbit #286 "Check the harness root before deleting test
    # directories"): the harness reads DENTALAI_BASELINE_ROOT at first import; if a
    # different test/plugin imported the harness BEFORE this module set the env var,
    # the cached module root can point elsewhere. Never delete outside _HARNESS_TMP.
    import training.baseline_test_harness as _h

    cached_root = Path(_h.ROOT).resolve()
    expected_root = _HARNESS_TMP.resolve()
    if cached_root != expected_root:
        raise RuntimeError(
            f"Refusing destructive cleanup: harness ROOT {cached_root} does not match "
            f"this module's temp dir {expected_root} (module imported elsewhere first?)"
        )
    shutil.rmtree(_HARNESS_TMP, ignore_errors=True)


import atexit  # noqa: E402

atexit.register(_cleanup_harness_tmp)


def make_gray_png(path: Path, width: int = 32, height: int = 32, shade: int = 128) -> Path:
    raw = b"".join(b"\x00" + bytes([shade] * width) for _ in range(height))

    def chunk(tag: bytes, data: bytes) -> bytes:
        return (struct.pack(">I", len(data)) + tag + data
                + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF))

    ihdr = struct.pack(">IIBBBBB", width, height, 8, 0, 0, 0, 0)
    png = (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr)
           + chunk(b"IDAT", zlib.compress(raw, 6)) + chunk(b"IEND", b""))
    path.write_bytes(png)
    return path


class HarnessGuardTests(unittest.TestCase):
    def setUp(self):
        self.tmp = _HARNESS_TMP
        self.h = sys.modules["training.baseline_test_harness"]
        for sub in (self.h.POOL, self.h.STATE, self.h.REPORTS, self.h.RAW):
            sub.mkdir(parents=True, exist_ok=True)
        self.img_dir = self.tmp / "imgs"
        self.img_dir.mkdir(parents=True, exist_ok=True)

    def tearDown(self):
        # Remove per-test artifacts but keep the temp ROOT for the next test.
        # Same safety guard as _cleanup_harness_tmp: never delete outside this
        # module's temp root if the harness was imported elsewhere first.
        cached_root = Path(self.h.ROOT).resolve()
        expected_root = _HARNESS_TMP.resolve()
        if cached_root != expected_root:
            raise RuntimeError(
                f"Refusing destructive teardown: harness ROOT {cached_root} != {expected_root}"
            )
        for sub in (self.h.POOL, self.h.STATE, self.h.REPORTS, self.h.RAW):
            if sub.exists():
                shutil.rmtree(sub, ignore_errors=True)
        (self.tmp / "locked_test_manifest.json").unlink(missing_ok=True)
        self.img_dir.mkdir(parents=True, exist_ok=True)

    def _case(self, cid, polarity, patient="", shade=100) -> Case:
        img_path = self.img_dir / f"{cid}.png"
        if img_path.exists():
            img_path.unlink()
        img = make_gray_png(img_path, shade=shade)
        return Case(cid, "PANORAMIC", "CARIES", polarity, str(img),
                    "synthetic", source_id=cid, patient_id=patient)

    def test_lock_cases_hashes_and_copies(self):
        cases = [self._case("a", "positive"), self._case("b", "negative")]
        locked = self.h.lock_cases(cases)
        self.assertEqual(len(locked), 2)
        for c in locked:
            self.assertEqual(c.sha256, self.h.sha256_file(c.image_path))
            self.assertTrue(Path(c.image_path).is_file())

    def test_lock_cases_rejects_duplicate_content(self):
        # Two identical files (same bytes -> same sha256) for the same target+polarity.
        first = make_gray_png(self.img_dir / "d1.png", shade=77)
        shutil.copy2(first, self.img_dir / "d2.png")
        cases = [Case("d1", "PANORAMIC", "CARIES", "positive", str(first), "synthetic"),
                 Case("d2", "PANORAMIC", "CARIES", "positive", str(self.img_dir / "d2.png"), "synthetic")]
        locked = self.h.lock_cases(cases)
        self.assertEqual(len(locked), 1)

    def test_lock_cases_blocks_same_patient_opposite_polarity(self):
        cases = [self._case("p1", "positive", patient="PX9"),
                 self._case("p2", "negative", patient="PX9")]
        locked = self.h.lock_cases(cases)
        pol = [c.polarity for c in locked]
        self.assertIn(pol, [["positive"], ["negative"]])
        self.assertNotEqual(pol, ["positive", "negative"])

    def test_validate_locked_pool_detects_hash_mismatch(self):
        cases = [self._case("v1", "positive")]
        locked = self.h.lock_cases(cases)
        # Overwrite with a DIFFERENT VALID image: file reads fine but the hash no longer matches.
        make_gray_png(Path(locked[0].image_path), shade=250)
        with self.assertRaises(RuntimeError) as ctx:
            validate_locked_pool(locked)
        self.assertIn("hash mismatch", str(ctx.exception))

    def test_training_pool_clean_guards_leakage(self):
        cases = [self._case("l1", "positive"), self._case("l2", "negative")]
        locked = self.h.lock_cases(cases)
        write_manifest(locked, {"synthetic": {"note": "test"}})
        forbidden = forbidden_test_hashes(self.h.ROOT / "locked_test_manifest.json")
        self.assertTrue(locked and all(c.sha256 in forbidden for c in locked))
        with self.assertRaises(RuntimeError) as ctx:
            assert_training_pool_clean([c.image_path for c in locked], self.h.ROOT / "locked_test_manifest.json")
        self.assertIn("TEST LEAKAGE", str(ctx.exception))

    def test_balanced_select_requires_target_counts(self):
        pos = [self._case(f"bp{i}", "positive", patient=f"P{i}") for i in range(15)]
        neg = [self._case(f"bn{i}", "negative", patient=f"N{i}") for i in range(15)]
        picked, status = balanced_select(pos + neg)
        self.assertEqual(status, "READY")
        self.assertEqual(sum(c.polarity == "positive" for c in picked), 15)
        self.assertEqual(sum(c.polarity == "negative" for c in picked), 15)
        short, status2 = balanced_select(pos[:5] + neg)
        self.assertEqual(status2, "TEST_DATA_INSUFFICIENT")

    def test_balanced_select_rejects_patient_overlap_across_polarity(self):
        pos = [self._case(f"op{i}", "positive", patient=f"S{i}") for i in range(15)]
        neg = [self._case(f"on{i}", "negative", patient=f"S{i}") for i in range(15)]
        picked, _ = balanced_select(pos + neg)
        pos_patients = {c.patient_id for c in picked if c.polarity == "positive"}
        neg_patients = {c.patient_id for c in picked if c.polarity == "negative"}
        self.assertFalse(pos_patients & neg_patients)

    def test_evaluate_target_counts_confusion_and_localization(self):
        pos = [self._case(f"ep{i}", "positive", patient=f"EP{i}", shade=100 + i) for i in range(15)]
        neg = [self._case(f"en{i}", "negative", patient=f"EN{i}", shade=160 + i) for i in range(15)]
        polarity_by_hash = {self.h.sha256_file(c.image_path): c.polarity for c in pos + neg}
        locked = self.h.lock_cases(pos + neg)
        self.assertEqual(len(locked), 30)
        locked = [dataclasses_replace(c, annotation={"yolo_xywh": [[0.5, 0.5, 0.4, 0.4]]}) for c in locked]

        def infer(path, modality):
            # Detect CARIES with a near-perfect box only for known positive images.
            if polarity_by_hash.get(self.h.sha256_file(path)) == "positive":
                return {"findings": [{"finding_code": "CARIES", "bbox": [0.32, 0.32, 0.68, 0.68]}]}
            return {"findings": []}

        result = evaluate_target(locked, infer, "CARIES", "PANORAMIC")
        self.assertEqual(result["TP"], 15)
        self.assertEqual(result["FN"], 0)
        self.assertEqual(result["TN"], 15)
        self.assertEqual(result["FP"], 0)
        self.assertEqual(result["sensitivity"], 1.0)
        self.assertEqual(result["specificity"], 1.0)
        self.assertGreaterEqual(result["localization_iou20_rate"], 0.99)
        self.assertGreaterEqual(result["localization_iou50_rate"], 0.99)

    def test_bbox_iou_math(self):
        self.assertAlmostEqual(bbox_iou([0, 0, 1, 1], [0, 0, 1, 1]), 1.0)
        self.assertAlmostEqual(bbox_iou([0, 0, 1, 1], [1, 1, 2, 2]), 0.0)
        self.assertEqual(bbox_iou(None, [0, 0, 1, 1]), 0.0)

    def test_case_key_stable(self):
        c = Case("x1", "PANORAMIC", "CARIES", "positive", "p", "s")
        self.assertEqual(case_key(c), "PANORAMIC:CARIES:positive:x1")


def dataclasses_replace(c: Case, **changes) -> Case:
    from dataclasses import replace
    return replace(c, **changes)


if __name__ == "__main__":
    unittest.main()
