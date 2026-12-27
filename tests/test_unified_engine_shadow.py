"""[AI-MOTOR 00] Shadow harness regresyonları: uçtan uca zincir + güvenlik sınırları (offline)."""
import json
import os
import subprocess
import sys
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from scripts.unified_engine_shadow import build_bundle_from_case, main  # noqa: E402

FIXTURE = REPO_ROOT / "tests" / "fixtures" / "unified_engine_case.json"


def _run(tmpdir: str) -> tuple[int, Path]:
    out = Path(tmpdir) / "shadow-report.json"
    argv = ["--case", str(FIXTURE), "--out", str(out)]
    code = main(argv)
    return code, out


class ShadowHarnessTests(unittest.TestCase):
    def setUp(self):
        import tempfile

        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)

    def test_harness_runs_offline_end_to_end(self):
        code, out = _run(self.tmp.name)
        self.assertEqual(code, 0)
        self.assertTrue(out.exists() and out.stat().st_size > 0)
        report = json.loads(out.read_text(encoding="utf-8"))
        self.assertEqual(report["mode"], "offline")
        self.assertFalse(report["feature_flag_enabled"], "Feature flag harness'ta KAPALI kalmalı")
        comparison = report["comparison"]
        self.assertEqual(comparison["legacy"]["status"], "uncertain")
        self.assertEqual(comparison["legacy"]["source_count"], 0)
        self.assertEqual(comparison["claude"]["source_count"], 1)
        self.assertEqual(comparison["unified"]["status"], "support")
        self.assertEqual(comparison["unified"]["source_count"], 1)
        bundle = report["bundle"]
        self.assertEqual(len(bundle["facts"]), 5)  # 4 sesli alan (age hariç) + 1 onaylı anamnez
        self.assertEqual(len(bundle["vision"]), 1)
        self.assertTrue(bundle["vision"][0]["candidate_only"])
        self.assertEqual(bundle["engine_result"]["physician_review_required"], True)
        self.assertEqual(len(bundle["engine_result"]["candidates"]), 2)  # oral_medicine + oral_diagnosis_radiology

    def test_harness_never_imports_production_app_or_writes_uploads(self):
        # Use a fresh interpreter: unrelated tests in the full regression shard
        # import app.main, so checking this pytest process' global sys.modules
        # makes the assertion depend on test order rather than harness isolation.
        out = Path(self.tmp.name) / "shadow-isolation-report.json"
        probe = subprocess.run(
            [
                sys.executable,
                "-c",
                (
                    "import runpy, sys; "
                    "ns = runpy.run_path(sys.argv[1], run_name='shadow_harness'); "
                    "code = ns['main'](['--case', sys.argv[2], '--out', sys.argv[3]]); "
                    "print('APP_MAIN_IMPORTED=' + str('app.main' in sys.modules)); "
                    "raise SystemExit(code)"
                ),
                str(REPO_ROOT / "scripts" / "unified_engine_shadow.py"),
                str(FIXTURE),
                str(out),
            ],
            cwd=REPO_ROOT,
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(probe.returncode, 0, probe.stdout + probe.stderr)
        self.assertIn("APP_MAIN_IMPORTED=False", probe.stdout)
        self.assertTrue(out.exists() and out.stat().st_size > 0)
        uploads = REPO_ROOT / "uploads"
        self.assertFalse((uploads / "ai_results").exists(), "Harness uploads/ai_results yazmamalı")

    def test_harness_output_stays_in_artifacts_or_given_path(self):
        code, out = _run(self.tmp.name)
        self.assertEqual(code, 0)
        self.assertTrue(str(out).startswith(self.tmp.name), "Rapor yalnız istenen yola yazılır")

    def test_bundle_builded_from_fixture_respects_fact_separation(self):
        case = json.loads(FIXTURE.read_text(encoding="utf-8"))
        bundle = build_bundle_from_case(case)
        by_field = {fact.field: fact for fact in bundle.facts}
        self.assertEqual(by_field["medications"].verification, "patient_stated")
        self.assertEqual(by_field["medical_history"].verification, "clinician_verified")
        self.assertEqual(by_field["plan"].verification, "model_generated")
        self.assertEqual(by_field["allergies"].source, "structured_anamnesis")
        self.assertEqual(by_field["allergies"].quote, None)
        model_ids = {fact.id for fact in bundle.model_generated_facts()}
        verified_ids = {fact.id for fact in bundle.verified_facts()}
        self.assertFalse(model_ids & verified_ids)

    def test_live_mode_without_key_fails_fast(self):
        out = Path(self.tmp.name) / "live.json"
        env = dict(os.environ)
        try:
            os.environ.pop("GEMINI_API_KEY", None)
            code = main(["--case", str(FIXTURE), "--out", str(out), "--live"])
            self.assertEqual(code, 2)
            self.assertFalse(out.exists())
        finally:
            os.environ.clear()
            os.environ.update(env)


if __name__ == "__main__":
    unittest.main()
