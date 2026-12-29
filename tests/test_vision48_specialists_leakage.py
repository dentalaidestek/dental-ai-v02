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



class ApicoAugmentationTests(unittest.TestCase):
    """v3 eğitim takviyesi (apico_715 → ENDO_POST) sözleşme testleri."""

    def _make_apico_source(self, root: Path) -> Path:
        # Minimal apico_715 aynası: paper_data/{train,test}/{images,labels}
        src = root / "apico_src"
        for split, n in (("train", 3), ("test", 2)):
            img_d = src / "main_data_V1" / "paper_data" / split / "images"
            lbl_d = src / "main_data_V1" / "paper_data" / split / "labels"
            img_d.mkdir(parents=True, exist_ok=True); lbl_d.mkdir(parents=True, exist_ok=True)
            prefix = "tr" if split == "train" else "te"
            for i in range(n):
                stem = f"{prefix}_case{i}"
                Image.new("RGB", (64, 64), color=(i * 20, 100, 120)).save(img_d / f"{stem}.jpg")
                lines = []
                if i % 2 == 0:  # sınıf 0 (RCT) kutuları — ENDO_POST'a eşlenir
                    lines.append(f"0 0.5 0.5 0.2 0.2")
                if i == 1:      # sınıf 1 (apikoektomi) — Track A'da karşılığı YOK
                    lines.append(f"1 0.3 0.3 0.1 0.1")
                (lbl_d / f"{stem}.txt").write_text("\n".join(lines) + ("\n" if lines else ""), encoding="utf-8")
        return src

    def test_prepare_apico_merges_train_and_holds_out_test(self):
        import os
        import training.vision48_specialists as v48
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            src = self._make_apico_source(root)
            track_out = root / "track_A_core31"
            (track_out / "train" / "images").mkdir(parents=True)
            (track_out / "train" / "labels").mkdir(parents=True)
            ood: list = []
            env = {"DENTALAI_APICO_INPUT_DIR": str(src)}
            old = {k: os.environ.get(k) for k in env}
            os.environ.update(env)
            try:
                stats = v48.prepare_apico(track_out, holdout=set(), exclusions=[], ood_holdout=ood)
            finally:
                for k, v in old.items():
                    if v is None:
                        os.environ.pop(k, None)
                    else:
                        os.environ[k] = v
            # train: sınıf-0 kutulu 2 görüntü pozitif (case0, case2); case1 yalnız sınıf-1 → negatif
            merged = list((track_out / "train" / "images").glob("apico_*.jpg"))
            self.assertTrue(merged, "apico train görüntüleri 'apico_' önekiyle birleşmeli")
            lbl = (track_out / "train" / "labels" / "apico_tr_case0.txt").read_text().strip()
            self.assertTrue(lbl.startswith("3 "), f"sınıf 0 → ENDO_POST(3) olmalı, gelen: {lbl[:20]}")
            # sınıf 1 asla eğitime girmez
            for lf in (track_out / "train" / "labels").glob("apico_*.txt"):
                for line in lf.read_text().splitlines():
                    if line.strip():
                        self.assertTrue(line.startswith("3 "), "yalnız ENDO_POST sınıfı kalmalı")
            # test bölmesi OOD havuzunda; eğitim dizininde apico test görüntüsü YOK
            self.assertEqual(len(ood), 2, "test bölmesi OOD'a kaydedilmeli")
            train_names = {p.name for p in merged}
            for row in ood:
                self.assertNotIn(f"apico_{row['image']}", train_names,
                                 "OOD (test bölmesi) görüntüsü eğitim havuzunda olmamalı")
            self.assertEqual(stats["ood_holdout_images"], 2)
            # sınıf-0 kutulu OOD satırları GT taşır
            pos_ood = [r for r in ood if r["boxes_yolo"]]
            self.assertTrue(pos_ood and all(b[0] == 3 for r in pos_ood for b in r["boxes_yolo"]))

    def test_prepare_apico_env_override_fails_closed_on_missing_dir(self):
        import os
        import training.vision48_specialists as v48
        with tempfile.TemporaryDirectory() as tmp:
            env = {"DENTALAI_APICO_INPUT_DIR": str(Path(tmp) / "no_such_input")}
            old = {k: os.environ.get(k) for k in env}
            os.environ.update(env)
            try:
                with self.assertRaises(RuntimeError):
                    v48.prepare_apico(Path(tmp) / "out", holdout=set(), exclusions=[], ood_holdout=[])
            finally:
                for k, v in old.items():
                    if v is None:
                        os.environ.pop(k, None)
                    else:
                        os.environ[k] = v


class Vzrad2AugmentationTests(unittest.TestCase):
    """v5 eğitim takviyesi (vzrad2-v6 → ENDO_POST/RESIDUAL_ROOT/MANDIBULAR_CANAL) sözleşme testleri."""

    def _make_vzrad2_source(self, root: Path) -> Path:
        src = root / "vzrad2_src"
        plan = {  # stem → (renk, etiket satırları) — içerik/bölme bağımsız ve benzersiz
            "vzA": ((10, 90, 150), ["9 0.5 0.5 0.2 0.2"]),                                   # RCT → ENDO_POST
            "vzB": ((40, 90, 150), ["10 0.3 0.3 0.1 0.1", "5 0.7 0.7 0.15 0.1"]),            # RootPiece + MandibularCanal
            "vzC": ((70, 90, 150), ["0 0.5 0.5 0.2 0.2", "2 0.6 0.6 0.1 0.1"]),             # yalnız eşlenmeyen sınıflar
        }
        for split, stems in (("train", ["vzA", "vzB"]), ("valid", ["vzC"])):
            img_d = src / split / "images"; lbl_d = src / split / "labels"
            img_d.mkdir(parents=True, exist_ok=True); lbl_d.mkdir(parents=True, exist_ok=True)
            for stem in stems:
                color, lines = plan[stem]
                Image.new("RGB", (64, 64), color=color).save(img_d / f"{stem}.jpg")
                (lbl_d / f"{stem}.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
        (src / "data.yaml").write_text("train: train/images\nval: valid/images\nnc: 14\nnames: [...]\n")
        return src

    def test_prepare_vzrad2_merges_and_respects_lock(self):
        import os
        import training.vision48_specialists as v48
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            src = self._make_vzrad2_source(root)
            track_out = root / "track_A_core31"
            (track_out / "train" / "images").mkdir(parents=True)
            (track_out / "train" / "labels").mkdir(parents=True)
            # Hazır havuzda bir görüntü: vzA ile AYNI dosya (birleştirme yolu) + kendi etiketi
            Image.new("RGB", (64, 64), color=(10, 90, 150)).save(track_out / "train" / "images" / "prepared_same.jpg")  # vzA ile aynı içerik
            (track_out / "train" / "labels" / "prepared_same.txt").write_text("4 0.4 0.4 0.2 0.2\n", encoding="utf-8")
            import hashlib
            same_sha = hashlib.sha256((src / "train" / "images" / "vzA.jpg").read_bytes()).hexdigest()
            lock = {same_sha}  # vzA kilitli → DIŞLANMALI; birleştirme testi vzB ile yapılır

            env = {"DENTALAI_VZRAD2_INPUT_DIR": str(src)}
            old = {k: os.environ.get(k) for k in env}
            os.environ.update(env)
            try:
                stats = v48.prepare_vzrad2(track_out, holdout=lock, exclusions=[])
            finally:
                for k, v in old.items():
                    if v is None:
                        os.environ.pop(k, None)
                    else:
                        os.environ[k] = v
            # vzA kilitli → dışlandı; eğitime girmedi
            self.assertEqual(stats["excluded_holdout_images"], 1)
            # vzB: yeni görüntü (hazır havuzda SHA'sı yok) → 'vz_' önekiyle eklendi
            self.assertEqual(stats["added_new_images"], 1)
            self.assertTrue((track_out / "train" / "labels" / "vz_vzB.txt").read_text().strip())
            lbl_b = (track_out / "train" / "labels" / "vz_vzB.txt").read_text()
            self.assertIn("0 ", lbl_b.splitlines()[0])   # Root Piece → RESIDUAL_ROOT(0)
            self.assertTrue(any(l.startswith("6 ") for l in lbl_b.splitlines()))  # Mandibular Canal → 6
            # vzC: yalnız eşlenmeyen sınıflar → hiç eklenmedi
            self.assertFalse((track_out / "valid" / "labels" / "vz_vzC.txt").exists())
            # prepared_same'in etiketi DEĞİŞMEDİ (vzA dışlandığından birleştirme olmadı)
            self.assertEqual((track_out / "train" / "labels" / "prepared_same.txt").read_text().strip(),
                             "4 0.4 0.4 0.2 0.2")

    def test_prepare_vzrad2_merge_appends_new_classes_to_existing_label(self):
        import os
        import training.vision48_specialists as v48
        import hashlib
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            src = self._make_vzrad2_source(root)
            track_out = root / "track_A_core31"
            (track_out / "train" / "images").mkdir(parents=True)
            (track_out / "train" / "labels").mkdir(parents=True)
            # vzB aynı dosya olarak hazır havuzda (farklı ad) → birleştirme yolu
            shutil_copy = v48.shutil.copy2
            (root / "prep").mkdir()
            shutil_copy(src / "train" / "images" / "vzB.jpg", track_out / "train" / "images" / "existing_copy.jpg")
            (track_out / "train" / "labels" / "existing_copy.txt").write_text("3 0.2 0.2 0.1 0.1\n", encoding="utf-8")
            env = {"DENTALAI_VZRAD2_INPUT_DIR": str(src)}
            old = {k: os.environ.get(k) for k in env}
            os.environ.update(env)
            try:
                stats = v48.prepare_vzrad2(track_out, holdout=set(), exclusions=[])
            finally:
                for k, v in old.items():
                    if v is None:
                        os.environ.pop(k, None)
                    else:
                        os.environ[k] = v
            # vzB hazır havuzda bulundu → mevcut etikete yeni sınıflar EKLENDİ;
            # vzA (kilit DIŞI, hazır havuzda yok) → yeni görüntü olarak eklendi (doğru davranış)
            self.assertEqual(stats["merged_into_existing_files"], 1)
            self.assertEqual(stats["added_new_images"], 1)
            content = (track_out / "train" / "labels" / "existing_copy.txt").read_text()
            lines = [l for l in content.splitlines() if l.strip()]
            classes = sorted(int(l.split()[0]) for l in lines)
            self.assertEqual(classes, [0, 3, 6])  # eski ENDO_POST(3) + yeni RESIDUAL_ROOT(0) + MANDIBULAR(6)

    def test_prepare_vzrad2_env_override_fails_closed_on_missing_dir(self):
        import os
        import training.vision48_specialists as v48
        with tempfile.TemporaryDirectory() as tmp:
            env = {"DENTALAI_VZRAD2_INPUT_DIR": str(Path(tmp) / "no_such_input")}
            old = {k: os.environ.get(k) for k in env}
            os.environ.update(env)
            try:
                with self.assertRaises(RuntimeError):
                    v48.prepare_vzrad2(Path(tmp) / "out", holdout=set(), exclusions=[])
            finally:
                for k, v in old.items():
                    if v is None:
                        os.environ.pop(k, None)
                    else:
                        os.environ[k] = v
