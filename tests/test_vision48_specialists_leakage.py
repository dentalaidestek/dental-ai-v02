"""Ekip 10 — vision48_specialists.py holdout-leakage guards (regression tests).

Coordination order (issue #287, 2026-12-27): the 564 locked holdout image hashes
are the LOCKED TEST POOL and must never enter any training/validation pool.
vision48_specialists.py must (1) exclude holdout images during split remapping,
(2) fail-closed when the holdout file is missing, and (3) refuse to train when
the prepared train manifest still intersects the holdout set.
"""
from __future__ import annotations

import sys
import json
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from PIL import Image

from training.vision48_specialists import (
    assert_no_holdout_leak,
    load_holdout_hashes,
    remap_split,
)


def _make_image(path: Path, color: tuple) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", (24, 16), color).save(path)
    return path


class HoldoutLeakageGuards(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    # ------------------------------------------------------------------
    def test_remap_split_excludes_holdout_images(self):
        src_img = self.root / "src" / "images"
        src_lbl = self.root / "src" / "labels"
        keep = _make_image(src_img / "keep.png", (255, 0, 0))
        drop = _make_image(src_img / "drop.png", (0, 255, 0))
        src_lbl.mkdir(parents=True, exist_ok=True)
        (src_lbl / "keep.txt").write_text("0 0.5 0.5 0.2 0.2\n", encoding="utf-8")
        (src_lbl / "drop.txt").write_text("0 0.5 0.5 0.2 0.2\n", encoding="utf-8")

        import hashlib

        def sha(p: Path) -> str:
            return hashlib.sha256(p.read_bytes()).hexdigest()

        holdout = {sha(drop)}
        exclusions: list = []
        stats = remap_split(
            src_img, src_lbl,
            self.root / "dst" / "images", self.root / "dst" / "labels",
            {0: 0}, negative_fraction=0.0,
            holdout=holdout, exclusions=exclusions,
        )
        produced = sorted(p.name for p in (self.root / "dst" / "images").glob("*"))
        self.assertEqual(produced, ["keep.png"])
        self.assertEqual(stats["excluded_holdout_images"], 1)
        self.assertEqual(len(exclusions), 1)
        self.assertEqual(exclusions[0]["sha256"], holdout.pop())
        self.assertFalse((self.root / "dst" / "labels" / "drop.txt").exists())

    # ------------------------------------------------------------------
    def test_assert_no_holdout_leak_raises_on_intersection(self):
        rows = [
            {"path": "a.png", "sha256": "a" * 64, "bytes": 1},
            {"path": "b.png", "sha256": "b" * 64, "bytes": 1},
        ]
        with self.assertRaises(RuntimeError):
            assert_no_holdout_leak(rows, {"b" * 64}, label="unit")
        verdict = assert_no_holdout_leak(rows, {"c" * 64}, label="unit")
        self.assertEqual(verdict["intersection"], 0)
        self.assertEqual(verdict["manifest_images"], 2)

    # ------------------------------------------------------------------
    def test_load_holdout_hashes_accepts_txt_and_json_shapes(self):
        txt = self.root / "holdout.txt"
        txt.write_text(("a" * 64) + "\n" + ("b" * 64) + "\n", encoding="utf-8")
        hashes, file_sha = load_holdout_hashes(txt)
        self.assertEqual(hashes, {"a" * 64, "b" * 64})
        self.assertEqual(len(file_sha), 64)

        js = self.root / "holdout.json"
        js.write_text(json.dumps({"locked_hashes": ["c" * 64]}), encoding="utf-8")
        hashes2, _ = load_holdout_hashes(js)
        self.assertEqual(hashes2, {"c" * 64})

        empty = self.root / "empty.txt"
        empty.write_text("", encoding="utf-8")
        with self.assertRaises(SystemExit):
            load_holdout_hashes(empty)

    # ------------------------------------------------------------------
    def test_main_fail_closes_without_holdout_file(self):
        import subprocess

        proc = subprocess.run(
            [sys.executable, "-m", "training.vision48_specialists",
             "--workspace", str(self.root / "ws"),
             "--holdout", str(self.root / "missing_holdout.txt")],
            capture_output=True, text=True, timeout=60,
            cwd=str(Path(__file__).resolve().parent.parent),
        )
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn("HOLDOUT REQUIRED", proc.stdout + proc.stderr)
        # Fail-closed: no prepared workspace dirs may be created.
        self.assertFalse((self.root / "ws" / "prepared_datasets").exists())


    # ------------------------------------------------------------------
    def test_prepare_31_env_override_fails_closed_on_missing_dir(self):
        import os
        import training.vision48_specialists as v48
        env = {"DENTALAI_KAGGLE31_INPUT_DIR": str(self.root / "no_such_input")}
        old = {k: os.environ.get(k) for k in env}
        os.environ.update(env)
        try:
            with self.assertRaises(RuntimeError):
                v48.prepare_31(self.root / "data_out", holdout=set(), exclusions=[])
        finally:
            for k, v in old.items():
                if v is None:
                    os.environ.pop(k, None)
                else:
                    os.environ[k] = v


if __name__ == "__main__":
    unittest.main()

