"""Generate the registered synthetic shadow-case library (deterministic).

Run: python scripts/generate_shadow_cases.py
Writes ai_motor/fixtures/shadow_cases.json. All cases are drafts; no human
approval is claimed. Output is byte-stable for a library version.
"""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from ai_motor.synthetic_cases import FIXTURE_PATH, generate_library, registry_entries


def main() -> int:
    library = generate_library()
    cases = library['cases']
    assert all(case['label_status'] == 'draft' and case['human_approval'] is False
               for case in cases), 'Bütün vakalar draft işaretli olmalı.'
    registry = registry_entries(library)
    payload = json.dumps(library, ensure_ascii=False, sort_keys=True, indent=2)
    FIXTURE_PATH.parent.mkdir(parents=True, exist_ok=True)
    FIXTURE_PATH.write_text(payload + '\n', encoding='utf-8')
    digest = hashlib.sha256(payload.encode('utf-8')).hexdigest()
    print(f'cases={len(cases)} registry_entries={len(registry)} library_sha256={digest}')
    print(f'written={FIXTURE_PATH}')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
