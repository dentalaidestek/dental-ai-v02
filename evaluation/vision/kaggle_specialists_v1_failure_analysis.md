# Kaggle Specialist Kernel v1 — Failure Analysis (real API output) — 2026-12-28

**Kernel:** `cihanakak47/dentalai-vision48-specialists-v1` · **Version 1** · pushed 2026-12-27T21:39:30Z
**Result:** `error` at ~2026-12-27T22:21Z (verified via authenticated Kaggle API at 22:21:41Z).

## Root cause (verbatim from kernel log, fetched via /kernels/output)

```
kagglehub.exceptions.BackendError: POST failed with:
{"errors":["New Datasets cannot be attached in non-interactive sessions.
Found no versions attached for Dataset [lokisilvres/dental-disease-panoramic-detection-dataset]."],
"error":{"code":9},"wasSuccessful":false}
```

`vision48_specialists.py` Track A source prep calls
`kagglehub.dataset_download("lokisilvres/dental-disease-panoramic-detection-dataset")`.
In a **non-interactive** kernel session kagglehub cannot ATTACH a dataset that was not
attached at push time — the attach POST is rejected. Track B (Zenodo direct HTTP) never
ran (failure occurred at 18.1s in Track A prepare).

## What worked before the failure (verified from the same log)

- pip install OK; embedded `vision48_specialists.py` written, SHA-256 `61758dcd…` verified
- embedded `locked_holdout_hashes_564.txt` SHA-256 `6eec3372…` verified (== repo provenance)
- **CUDA available: Tesla T4** — GPU slot was granted
- fail-closed holdout loading worked (error came after holdout validation, at source download)

## Fix (v2) — commit `749da9bb`, kernel version 2 pushed 2026-12-27T22:35:30Z (UTC)

1. Repo script: `DENTALAI_KAGGLE31_INPUT_DIR` env override in `prepare_31` — kernels attach
   the dataset at push time and point the env var at the mounted `/kaggle/input` path;
   missing/non-directory value is fail-closed `RuntimeError`. Local/Colab behavior unchanged
   (falls back to kagglehub download). Regression test:
   `tests/test_vision48_specialists_leakage.py::test_prepare_31_env_override_fails_closed_on_missing_dir`
   (suite: **80/80 green** at `749da9bb`).
2. Kernel v2: `dataset_sources: ["lokisilvres/dental-disease-panoramic-detection-dataset"]`
   attached at push; wrapper scans `/kaggle/input` (exact slug name, then standard-root
   detection) and sets the env var; refuses to train if the attached input is not found.
   Embedded script SHA-256 `65857f99…` (branch `749da9bb` birebir) + holdout `6eec3372…`.

## Honesty notes

- v1 trained NOTHING; no metrics exist from v1. The 2 output files of the failed run are the
  two embedded payloads (script + holdout), not results.
- UNKNOWN_NO_TRAIN_MANIFEST remains OPEN. No model claim.
