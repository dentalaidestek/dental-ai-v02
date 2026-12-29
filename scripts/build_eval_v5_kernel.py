#!/usr/bin/env python3
"""Build eval-v5 kernel source (Track A v4 = core31v3 + apico-supplemented model
on locked pool v1 covered targets, old-vs-new).

Surgically derived from the eval-v1 v2 notebook (the run that passed all guards
and published the valid specialists comparison). Changes:
  1. SPECIALISTS_EXPECTED -> only vision48_core31v3_best.pt (sha from v4 evidence)
  2. TRAIN_MANIFEST_EXPECTED -> only v4 train_manifest_track_A.json (sha of repo byte-copy)
  3. model loading loop -> track_A only
  4. ck_name ternary -> fixed core31v3
  5. COVERED lists -> ['track_A'] only
  6. title markdown + v5 header note
Decision rule UNCHANGED: TP>=13 TN>=13 loc>=0.80 conf 0.5 IoU 0.3 (guard lowering forbidden).
"""
import json
from pathlib import Path

SRC = Path("/home/z/my-project/work/kernel_specialists_eval_v2/dentalai-vision48-specialists-eval-v1.ipynb")
OUT_DIR = Path("/home/z/my-project/work/eval_v5_kernel")
OUT_DIR.mkdir(parents=True, exist_ok=True)

SHA_CORE31V3 = "664a7d54f6126eadaa5bb4d92c034e52321138851b24109c78d7a352b87975bc"
SHA_MANIFEST_A_V4 = "4b18cf2f0c519709830f0105d1a73ec63660747aeb053d75ec05e146ff91b154"

nb = json.loads(SRC.read_text(encoding="utf-8"))


def cell_src(c):
    return "".join(c["source"]) if isinstance(c["source"], list) else c["source"]


def set_cell_src(c, s):
    c["source"] = s.splitlines(keepends=True)


full = "\n".join(cell_src(c) for c in nb["cells"])

patches = [
    # 1) checkpoint expectation dict
    (
        """SPECIALISTS_EXPECTED = {
 'vision48_core31_best.pt': '32d56db6625c7e5e29f20f922676824df87dd51b0fc51995b336186a3bb984ad',
 'vision48_zenodo14_best.pt': '5e1cf00380133e31a9bc1e2e0be818f6220300b0f8e596e8bc4f8ec4bcaa8771',
}""",
        """SPECIALISTS_EXPECTED = {
 'vision48_core31v3_best.pt': '%s',
}""" % SHA_CORE31V3,
    ),
    # 2) train manifest expectation dict
    (
        """TRAIN_MANIFEST_EXPECTED = {
 'train_manifest_track_A.json': 'ee710982f43fee4a0ede8a480fddce0b2a97273d0499701642136e4c8368a914',
 'train_manifest_track_B.json': '2443ed2a50a37edf8ee739a2c2201d2251ecfd02ec7a611a87e9356c4560df97',
}""",
        """TRAIN_MANIFEST_EXPECTED = {
 'train_manifest_track_A.json': '%s',
}""" % SHA_MANIFEST_A_V4,
    ),
    # 3) model loading loop
    (
        "for _track,_f in (('track_A','vision48_core31_best.pt'),('track_B','vision48_zenodo14_best.pt')):",
        "for _track,_f in (('track_A','vision48_core31v3_best.pt'),):",
    ),
    # 4) ck_name ternary
    (
        "ck_name='vision48_core31_best.pt' if track=='track_A' else 'vision48_zenodo14_best.pt'",
        "ck_name='vision48_core31v3_best.pt'",
    ),
]

for old, new in patches:
    assert old in full, f"PATCH TARGET NOT FOUND: {old[:80]}"
    assert full.count(old) == 1, f"PATCH TARGET NOT UNIQUE: {old[:80]}"
    full = full.replace(old, new)

# 5) COVERED lists (2 occurrences)
old_covered = "['track_A','track_B']"
assert full.count(old_covered) == 2, full.count(old_covered)
full = full.replace(old_covered, "['track_A']")

for c in nb["cells"]:
    s = cell_src(c)
    if not s.strip():
        continue
    for old, new in patches + [(old_covered, "['track_A']")]:
        if old in s:
            set_cell_src(c, s.replace(old, new))
            s = cell_src(c)
    if c is nb["cells"][0] and c["cell_type"] == "markdown":
        old_title = "# Dental AI — 80/80 V4.3 → SPECIALIST LOCKED-POOL EVAL (after training) — v2"
        new_title = ("# Dental AI — 80/80 → SPECIALIST LOCKED-POOL EVAL — v5 (Track A v4: core31v3 + apico takviyeli)\n\n"
                     "**v5 NOTU (2026-12-29):** bu sürüm YALNIZCA `dentalai-vision48-specialists-v1` v4 çıktısındaki "
                     "`vision48_core31v3_best.pt` (Track A — ENDO_POST apico takviyeli) modelini, eval-v1 v2 ile AYNI kilitli v1 "
                     "havuzunda eski-yeni değerlendirir (BASELINE_COVERED_POOL birebir korunur). Track B (zenodo14) bu koşuda yok. "
                     "Karar kuralı ve guard'lar birebir: TP>=13 · TN>=13 · loc>=0.80 · conf 0.5 · IoU 0.3 (düşürülmesi yasak).")
        assert old_title in s
        set_cell_src(c, s.replace(old_title, new_title))

# v5 header note in the 6S cell
c6 = nb["cells"][7]
s = cell_src(c6)
anchor = "# 6S) SPECIALIST MODEL TESTİ"
assert anchor in s
note = ("# v5: yalnız Track A v4 (vision48_core31v3_best.pt — apico_715 takviyeli ENDO_POST havuzu; "
        "specialists-v1 v4 çıktısı) değerlendirilir. Track B bu koşuda bağlı değildir.\n")
set_cell_src(c6, note + s)

out_name = "dentalai-vision48-specialists-eval-v5.ipynb"
(OUT_DIR / out_name).write_text(json.dumps(nb, ensure_ascii=False, indent=1), encoding="utf-8")

# validate: JSON loads + each code cell compiles
chk = json.loads((OUT_DIR / out_name).read_text(encoding="utf-8"))
compile("\n".join(cell_src(c) for c in chk["cells"] if c["cell_type"] == "code"), "v5", "exec")
print(f"eval-v5 notebook written: {out_name}, {len(chk['cells'])} cells, compile OK")
for token in ("vision48_core31v3_best.pt", SHA_MANIFEST_A_V4, "['track_A']", "SPECIALISTS_TUFTS"):
    print(f"  contains {token[:44]}:", token in json.dumps(chk, ensure_ascii=False))
assert "vision48_core31_best.pt" not in json.dumps(chk)
assert "vision48_zenodo14_best.pt" not in json.dumps(chk)
assert "track_B" in json.dumps(chk)  # MODEL_CLASSES/loop leftovers OK (unused), COVERED patched
print("OK: no stale core31/zenodo14 references; COVERED track_A-only")

meta = {
    "id": "cihanakak47/dentalai-vision48-specialists-eval-v5",
    "title": "DentalAI Vision48 Specialists Eval V5 TrackA",
    "code_file": out_name,
    "language": "python",
    "kernel_type": "notebook",
    "is_private": True,
    "enable_gpu": True,
    "enable_tpu": False,
    "enable_internet": True,
    "keywords": [],
    "dataset_sources": json.loads(
        Path("/home/z/my-project/work/kernel_specialists_eval_v2/kernel-metadata.json").read_text()
    )["dataset_sources"],
    "kernel_sources": ["cihanakak47/dentalai-vision48-specialists-v1"],
    "competition_sources": [],
    "model_sources": [],
}
(OUT_DIR / "kernel-metadata.json").write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")
print("kernel-metadata.json written:", meta["id"], "| datasets:", len(meta["dataset_sources"]), "| kernel_sources:", meta["kernel_sources"])
