# V4.3 Version 1 Failure Analysis (run 2026-12-27T19:39:26Z → error ~19:48Z)

**Analyzed by:** AI-MOTOR/10 team, from the authenticated Kaggle API `kernels/output` payload
(log 353 entries + output files fetched 2026-12-27T20:00Z; no credential was printed or committed).

## 1. What happened

The V4.3 kernel (version 1, pushed ~19:39:26Z by an actor outside this session) entered `error`
after ~8 minutes. The papermill execution error:

```
Exception encountered at "In [8]":
---> 37 assert len(load_json(STATE_DIR/'locked_manifest.json',{}).get('cases',[])) >= 525, 'Önceki 525 kilitli vaka korunamadı'
AssertionError: Önceki 525 kilitli vaka korunamadı
```

The locked-pool integrity guard itself stopped the run — **by design**, not a bug in the guard.

## 2. Root cause chain (evidence from the run log and output files)

1. **Only 5 datasets were attached to version 1** (kernel metadata pull, 2026-12-27T19:43Z):
   childrens-panoramic, dental-periapical-x-rays, mouth-and-oral-diseases, oral-cancer-images,
   oral-lesions-malignancy. The notebook's `EXISTING_DATASETS` block (13 sources) **only
   symlink-mounts from `/kaggle/input`; it never re-downloads them** ("13 TAMAMLANMIŞ KAYNAĞI
   YENİDEN İNDİRME" is an explicit design decision in the cell header).
2. With the 13 existing sources not attached, `_find_attached()` reported
   `Mevcut Kaggle Input mount bulunamadı` for 6 of them, and the weak token-scoring fallback
   mis-mapped several other existing keys onto the 5 mounted NEW datasets ("Mevcut bağlı: 7 / 13"
   is inflated by fuzzy matches; `source_status.json` shows only the new datasets + mismatches ok).
3. The GT-pool rebuild therefore could re-verify only **17 locked cases** (run_summary.json,
   created 2026-12-27T19:47:38Z: `locked_cases: 17, unique_locked_hashes: 17`), far below the
   ≥525 preservation requirement → guard fired → run error.
4. Separately: `Repo: {'available': False, 'reason': 'GITHUB_MODEL_TOKEN okunamadı: BackendError'}`
   — the Kaggle account secret for cloning the private repo is not configured, so the production
   motor test degraded gracefully (recorded, not fatal).
5. `training_leakage_audit.json` from the failed run confirms again: `UNKNOWN_NO_TRAIN_MANIFEST`,
   `known_train_hashes: 0` — still open, honestly reported.

The successful September V4.2 artifact (embedded, sha256 `550a94f5…`) proves the working
configuration: **19/20 sources mounted** (all except alpha-dent, which needs competition rule
acceptance in the UI).

## 3. Fix applied by Team 10 (this session, 2026-12-27T20:04Z)

- **Version 2 pushed with all 19 dataset slugs attached** (13 existing + 6 new), content
  byte-identical to the prepared V4.3 notebook (only attachments changed — no code change,
  no guard weakening).
- Push output: `Kernel version 2 successfully pushed.` →
  https://www.kaggle.com/code/cihanakak47/dentalai-80x80-v4-3-continue
- Verified via authenticated pull: version 2, `datasetDataSources` = 19 entries, GPU/Internet/Private
  unchanged. Status at 2026-12-27T20:05:16Z: **queued**.
- alpha-dent remains unattached (requires accepting competition rules in the Kaggle UI — an
  owner action; V4.2 also ran without it and succeeded).
- GITHUB_MODEL_TOKEN remains an owner action (Kaggle account secret); without it the motor test
  degrades gracefully and is recorded as such.

## 4. Downloaded v1 output evidence (sha256, from the failed run)

| File | Bytes | sha256 (first 16) |
|---|---|---|
| run_summary.json | 401 | `2bb7c1068faa6c8c` |
| training_leakage_audit.json | 147 | `ac7bd71be0005d2d` |
| source_status.json | 3592 | `0bf9d66942f38866` |
| final_80_status.json | 50140 | `5a263e2940063bd2` |
| target_results.json | 17023 | `decb4a3e5e0311de` |
| case_results.json | 336498 | `7a21ccf4b4749928` |
| run_log.txt (353 entries, full log) | — | saved locally; key excerpts in §2 |

run_summary.json (failed v1, verbatim):

```json
{
  "schema": 1,
  "targets_total": 80,
  "strict_ready": 0,
  "decisions": {"ACCEPT": 1, "HISTORICAL_TESTED_ARTIFACT_REQUIRED": 1, "TEST_DATA_INSUFFICIENT": 62, "TRAIN": 16},
  "locked_cases": 17,
  "unique_locked_hashes": 17,
  "training_leakage_audit": "UNKNOWN_NO_TRAIN_MANIFEST",
  "known_train_overlap": 0,
  "after_training": false,
  "created_utc": "2026-12-27T19:47:38Z"
}
```

## 5. Honesty notes

- v1 was NOT launched by this session; its failure is documented from real API output.
- The relaunch (v2) does not touch any production system, checkpoint, or contract; it uses the
  existing free Kaggle T4 quota. RUNNING/QUEUED is not COMPLETED.
- No metric from the failed run is claimed; the 17-case partial state is a failed-run artifact,
  not a result. UNKNOWN_NO_TRAIN_MANIFEST stays open until a real train manifest is audited
  against `evaluation/vision/locked_holdout_hashes_564.txt`.
