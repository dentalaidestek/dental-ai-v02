#!/usr/bin/env python3
"""Build eval-v4 kernel source (Tufts T-fixed model evaluation on lock v2 90 cases).

Derived from the pulled eval-v3 source (byte-except surgical changes):
  1. expected tracks -> T only (P evaluated+published in eval-v3 v1; parallel-run rule)
  2. run_type -> SPECIALISTS_TUFTS_V2_EVAL
  3. header note documenting the division
Decision rule UNCHANGED: TP>=13 TN>=13 loc>=0.80 conf 0.5 IoU 0.3 (guard lowering forbidden).
"""
import py_compile
from pathlib import Path

src = Path("/tmp/eval_v3_source.py").read_text(encoding="utf-8")

# 1) guard loop: expect only the T track
old_guard = '''    for t in ("T_tufts_research", "P_apical3926_pai"):'''
new_guard = '''    # v4: bu koşu yalnız T'yi değerlendirir (P eval-v3 v1'de yayımlandı; paralel-koşu kuralı)
    for t in ("T_tufts_research",):'''
assert old_guard in src
src = src.replace(old_guard, new_guard)

# 2) run_type
old_rt = '"run_type": "SPECIALISTS_V3_EVAL",'
new_rt = '"run_type": "SPECIALISTS_TUFTS_V2_EVAL",'
assert old_rt in src
src = src.replace(old_rt, new_rt)

# 3) header note after the existing header comment (find first import and inject before)
header_note = '''# v4 NOTU (2026-12-29): bu sürüm yalnızca DÜZELTİLMİŞ T modelini değerlendirir
# (dentalai-vision48-specialists-tufts-v2 çıktısı; KNOWN_ISSUE_T_VAL_ZERO düzeltmesi).
# P (PAI) değerlendirmesi eval-v3 v1'de tamamlanıp yayımlandı — tekrar koşulmaz.
# Karar kuralı ve guard'lar birebir korunur (düşürülmesi yasak).
'''
imp_anchor = "import base64"
i = src.find(imp_anchor)
assert i > 0
src = src[:i] + header_note + "\n" + src[i:]

out_dir = Path("/home/z/my-project/work/eval_v4_kernel")
out_dir.mkdir(parents=True, exist_ok=True)
(out_dir / "kernel.py").write_text(src, encoding="utf-8")
py_compile.compile(str(out_dir / "kernel.py"), doraise=True)
print(f"eval-v4 kernel written: {len(src)} chars, compile OK")
assert "SPECIALISTS_TUFTS_V2_EVAL" in src
assert '("T_tufts_research",)' in src
