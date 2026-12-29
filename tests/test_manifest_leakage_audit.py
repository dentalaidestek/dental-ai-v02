"""Ekip 10 — manifest_leakage_audit sözleşme testleri (koordinasyon emri #287: UNKNOWN_NO_TRAIN_MANIFEST kapanış kuralı)."""
from __future__ import annotations

import hashlib
import json
import tempfile
import unittest
from pathlib import Path

import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from manifest_leakage_audit import audit, build_train_manifest, load_holdout_hashes, main


def _fake_hash(seed: str) -> str:
    return hashlib.sha256(seed.encode()).hexdigest()


class ManifestLeakageAuditTests(unittest.TestCase):
    def _make_train_dir(self, seeds: list[str]) -> Path:
        tmp = Path(tempfile.mkdtemp())
        for i, seed in enumerate(seeds):
            (tmp / f"img_{i:03d}.png").write_bytes(seed.encode())
        return tmp

    def test_holdout_loader_accepts_json_list_and_bare_lines(self):
        with tempfile.TemporaryDirectory() as td:
            td = Path(td)
            h1, h2, h3 = _fake_hash("a"), _fake_hash("b"), _fake_hash("c")
            json_path = td / "holdout.json"
            json_path.write_text(json.dumps({"hashes": [h1, h2]}))
            line_path = td / "holdout.txt"
            line_path.write_text(f"{h2.upper()}\n{h3}\n")
            from_json = load_holdout_hashes(json_path)
            from_lines = load_holdout_hashes(line_path)
        self.assertEqual(set(from_json), {h1, h2})
        self.assertEqual(set(from_lines), {h2, h3})  # case-insensitive

    def test_leakage_detected_when_train_overlaps_holdout(self):
        leak = _fake_hash("leaky-image")
        train_rows = [{"path": "x.png", "sha256": leak, "bytes": 5},
                      {"path": "y.png", "sha256": _fake_hash("clean"), "bytes": 5}]
        report = audit(train_rows, {leak: 1, _fake_hash("holdout-other"): 1})
        self.assertEqual(report["overlap_count"], 1)
        self.assertFalse(report["leakage_free"])
        self.assertEqual(report["verdict"], "LEAKAGE_DETECTED")

    def test_leakage_free_verdict_requires_nonempty_manifest(self):
        clean = _fake_hash("clean")
        empty = audit([], {clean: 1})
        self.assertEqual(empty["verdict"], "EMPTY_MANIFEST")
        self.assertFalse(empty["leakage_free"])
        ok = audit([{"path": "x.png", "sha256": clean, "bytes": 1}], {clean: 1})
        self.assertEqual(ok["verdict"], "LEAKAGE_DETECTED")  # holdout-only image in train == overlap
        truly_clean = audit([{"path": "x.png", "sha256": _fake_hash("train-only"), "bytes": 1}], {clean: 1})
        self.assertEqual(truly_clean["verdict"], "LEAKAGE_FREE_MANIFEST_COMPLETE")
        self.assertTrue(truly_clean["leakage_free"])

    def test_duplicates_in_train_are_counted_not_hidden(self):
        dup = _fake_hash("duplicated")
        rows = [{"path": "a.png", "sha256": dup, "bytes": 1},
                {"path": "b.png", "sha256": dup, "bytes": 1},
                {"path": "c.png", "sha256": _fake_hash("unique"), "bytes": 1}]
        report = audit(rows, {_fake_hash("holdout"): 1})
        self.assertEqual(report["train_images_hashed"], 3)
        self.assertEqual(report["train_unique_hashes"], 2)
        self.assertEqual(report["train_duplicate_images"], 1)

    def test_build_train_manifest_hashes_real_files(self):
        train_dir = self._make_train_dir(["alpha", "beta"])
        rows = build_train_manifest(train_dir)
        self.assertEqual(len(rows), 2)
        by_seed = {r["sha256"] for r in rows}
        self.assertIn(_fake_hash("alpha"), by_seed)
        self.assertIn(_fake_hash("beta"), by_seed)

    def test_cli_exit_code_blocks_on_leakage(self):
        with tempfile.TemporaryDirectory() as td:
            td = Path(td)
            train_dir = self._make_train_dir(["shared", "only-train"])
            holdout = td / "holdout.json"
            holdout.write_text(json.dumps({"hashes": [_fake_hash("shared")]}))
            out = td / "report.json"
            rc = main(["--train-dir", str(train_dir), "--holdout", str(holdout), "--out", str(out)])
            report = json.loads(out.read_text())
        self.assertEqual(rc, 1)                      # leakage -> non-zero exit: CI blocks metrics
        self.assertEqual(report["overlap_count"], 1)
        self.assertFalse(report["leakage_free"])


class FiledLockedHoldoutHashFileTests(unittest.TestCase):
    """Repo'ya dosyalanan 564'lük kilitli holdout hash setinin sözleşmesi.

    Kaynak: KOŞAN dentalai-80x80-v4-3-continue kernel'ının gömülü artifact'ı
    (sha256 550a94f5...), scripts/extract_locked_holdout_hashes.py ile çıkarıldı —
    provenance: evaluation/vision/locked_holdout_hashes_564.provenance.json.
    """

    REPO_ROOT = Path(__file__).resolve().parents[1]
    HASH_FILE = REPO_ROOT / "evaluation" / "vision" / "locked_holdout_hashes_564.txt"
    PROVENANCE = REPO_ROOT / "evaluation" / "vision" / "locked_holdout_hashes_564.provenance.json"

    def test_hash_file_exists_and_parses_via_audit_loader(self):
        self.assertTrue(self.HASH_FILE.is_file(), "locked holdout hash file must be committed")
        hashes = load_holdout_hashes(self.HASH_FILE)          # audit tool must accept it as-is
        self.assertEqual(len(hashes), 564)

    def test_hash_file_is_564_unique_bare_hex_lines(self):
        lines = [l.strip() for l in self.HASH_FILE.read_text(encoding="utf-8").splitlines() if l.strip()]
        self.assertEqual(len(lines), 564)
        self.assertEqual(len(set(lines)), 564)                # unique: matches the 570-case/564-hash pool
        for h in lines:
            self.assertRegex(h, r"^[0-9a-f]{64}$")

    def test_provenance_points_at_verified_artifact_and_file(self):
        prov = json.loads(self.PROVENANCE.read_text(encoding="utf-8"))
        self.assertEqual(prov["hash_count"], 564)
        art = prov["source_artifact"]
        self.assertEqual(art["sha256"], "550a94f59e03c60d7594c7c4597adeb67f9fd5569e0c6810b455528a99936715")
        self.assertTrue(art["sha256_matches_known_embedded_artifact"])

    def test_audit_against_filed_holdout_accepts_clean_manifest(self):
        with tempfile.TemporaryDirectory() as td:
            td = Path(td)
            train_dir = Path(td) / "train"
            train_dir.mkdir()
            (train_dir / "img.png").write_bytes(b"clean-team10-image")
            out = td / "report.json"
            rc = main(["--train-dir", str(train_dir), "--holdout", str(self.HASH_FILE), "--out", str(out)])
            report = json.loads(out.read_text())
        self.assertEqual(rc, 0)
        self.assertEqual(report["verdict"], "LEAKAGE_FREE_MANIFEST_COMPLETE")
        self.assertEqual(report["holdout_unique_hashes"], 564)


if __name__ == "__main__":
    unittest.main()
