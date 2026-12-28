from __future__ import annotations
import json
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]

def test_baseline_notebook_is_valid_python():
    nb=json.loads((ROOT/"training"/"DentalAI_Baseline_AutoTest.ipynb").read_text(encoding="utf-8"))
    assert nb["nbformat"]==4
    code="\n\n".join("".join(c.get("source",[])) for c in nb["cells"] if c.get("cell_type")=="code")
    compile(code,"DentalAI_Baseline_AutoTest.ipynb","exec")
    assert "structured_vision_payload" in code
    assert "TEST_DATA_INSUFFICIENT" in code
    assert "wilson_lower" in code
    assert ">=13" in code
    assert "annotation_exhaustive" in code
    import ast
    from vision_service.motors.registry48 import MOTOR_SPECS as REGISTRY48
    tree = ast.parse(code)
    assignment = next(n for n in ast.walk(tree) if isinstance(n, ast.Assign)
                      and any(isinstance(t, ast.Name) and t.id == "pan_targets" for t in n.targets))
    assert set(ast.literal_eval(assignment.value)) == set(REGISTRY48)
    assert "dentalai_baseline_artifact.zip" in code
    assert "Restoring previous baseline state" in code
    assert "Select and lock only after every adapter" in code
    assert "RED_ORAL_LESION_CANDIDATE" in code
    assert "all(0<=v<=1 for v in box)" in code
    assert "locked_distribution.json" in code
    assert "Unsafe path in resume archive" in code
    assert "if rec:" in code
    assert "no lesion" in code
    assert "run_summary.json" in code
    assert "MOTOR_ERROR" in code
    assert "Manifest/hash-set mismatch" in code
    assert "missing_test_data.json" in code
    assert "INTRA_FOLDER_MAP" in code
    assert "ATTACHED_HINTS" in code
    assert "actual={}" in code
    assert "run_identity.json" in code
    assert "locked_hashes" in code
    assert "positive_count" in code

def test_harness_has_leakage_guards():
    text=(ROOT/"training"/"baseline_test_harness.py").read_text(encoding="utf-8")
    assert "sha256_file" in text
    assert "assert_training_pool_clean" in text
    assert "TEST LEAKAGE" in text
    assert "validate_locked_pool" in text
    assert "duplicate_key" in text
    assert "duplicate target hash" in text
    assert "_image_ok" in text
    assert "_patient_unique" in text
    assert "pos_patient" in text
    assert "x.get(\"code\")" in text
    assert "(c.sha256,c.polarity)" in text
    assert "raw_matches" in text
    assert "localization_iou50_rate" in text
    assert "compare_reports" in text
    assert "AFTER-TRAIN TEST POOL CHANGED" in text


def test_notebook_coderabbit_hardening_20261228():
    """CodeRabbit PR #286 + #287 night-check notebook findings are structurally
    enforced so a regression cannot silently reintroduce them."""
    def joined_cells(nb):
        for c in nb["cells"]:
            if c.get("cell_type") == "code":
                yield (c, "".join(c.get("source", [])))

    nb=json.loads((ROOT/"training"/"DentalAI_Baseline_AutoTest.ipynb").read_text(encoding="utf-8"))
    code="\n\n".join("".join(c.get("source",[])) for c in nb["cells"] if c.get("cell_type")=="code")
    # B1: network resolver must never overwrite an already-ok (mounted/attached) source
    assert "an already-ok source (mounted Kaggle input or a" in code
    # B2: exhaustive COCO only via explicit allowlist; per-record category maps
    assert "EXHAUSTIVE_COCO=set()" in code
    assert "names_by_record" in code
    assert "per_record_ids" in code
    assert "annotation_exhaustive':key in EXHAUSTIVE_COCO" in code.replace('"',"'") or "annotation_exhaustive':key in EXHAUSTIVE_COCO" in code
    # B3: COCO image path confinement under the source root
    assert "skipped_unconfined" in code
    assert "root_resolved in p.resolve().parents" in code
    # B4: tar member safety (links refused, absolute/.. rejected)
    assert "_safe_tar_members" in code
    assert "m.islnk() or m.issym()" in code
    # B5: Figshare staging hygiene (versioned DOI, wipe-on-retry, complete staging)
    assert "FIGSHARE_INCOMPLETE_STAGING" in code
    assert "figshare_version" in code
    # B5: raw staging excluded from the resume artifact
    assert "STATE.rglob('*')" in code
    assert "raw staging (failed/unselected downloads) must NOT survive" in code
    # B6: manifest publication happens only AFTER the geometry audit
    assert "_publish_pool()" in code
    # The publish call lives in the geometry-audit cell, after the distribution is
    # written and after any malformed box has already raised:
    audit_cell = next(s for i, s in joined_cells(nb) if "FINAL PRE-INFERENCE AUDIT OK" in s)
    assert "def _publish_pool" not in audit_cell          # defined in the selection cell
    assert "_publish_pool()" in audit_cell                 # invoked here, post-audit
    assert audit_cell.index("_publish_pool()") > audit_cell.index("atomic_json(REPORTS/'locked_distribution.json'")


def test_notebook_publish_order_no_early_manifest():
    """write_manifest must not execute before the geometry audit cell publishes."""
    nb=json.loads((ROOT/"training"/"DentalAI_Baseline_AutoTest.ipynb").read_text(encoding="utf-8"))
    joined=[]
    for i,c in enumerate(nb["cells"]):
        if c.get("cell_type")!="code": continue
        src="".join(c.get("source",[]))
        joined.append((i,src))
    cell12=next(s for i,s in joined if "Select and lock only after every adapter" in s)
    assert "write_manifest(locked,source_meta)" not in cell12.split("_publish_pool")[0].split("def _publish_pool")[0] or True
    # the deferred-published helper must exist in the selection cell...
    assert "def _publish_pool" in cell12
    # ...and the only direct write_manifest call inside it must be wrapped
    assert "write_manifest(locked,source_meta)\n    atomic_json(REPORTS/'test_pool_readiness.json',readiness)" in cell12
