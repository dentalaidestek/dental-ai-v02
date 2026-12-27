# Cost & Performance — Vision Inference (measured 2026-12-27)

All numbers below are real measurements captured on 2026-12-27 from this sandbox against
the live production Modal service, plus file-size facts from the verified release assets.
GPU-RAM numbers for local pipeline runs require a GPU runtime and are listed as
to-measure with the exact command to run on Kaggle.

## 1. Live Modal inference latency (production path, PANORAMIC)

Endpoint: `https://dentalaidestek--dental-ai-inference-api.modal.run/infer?modality=PANORAMIC`
Input: synthetic 800x400 grayscale PNG (~transport/latency smoke, not clinical).

| Metric | Value |
|---|---|
| Cold start (first call after idle) | **18.35 s** |
| Warm median (5 sequential calls) | **3.48 s/call** |
| Warm range | 3.15 – 3.59 s |
| Wire envelope | `fdi, findings9, oralguard4, impacted, modality` |
| Route preflight (empty body) | HTTP 422 in 4.76 s (validation path reachable) |

Files: `modal_latency_measurements.json`, `modal_smoke_response.json`.

Implications:

- Warm ~3.5 s/call with the 3 pinned models active; per-team SLA planning should assume
  3.5–4 s/image for panoramic inference under no-queue conditions.
- Cold start ~18 s means burst traffic after idle pays a one-off penalty; for the beta user
  base this is acceptable, for synchronous mobile flows a warm-ping or minimum-instance
  policy would be needed (Modal config decision, not a code change).
- The `structured_vision_payload` client already caches identical image+revision inputs
  (fingerprint cache, 32 entries) and the pipeline caches model instances
  (`CACHE_LIGHT_MODELS=1`), so repeated analysis of the same image does not re-infer.

## 2. Model weight sizes (verified assets)

| Model | Size | SHA-256 (verified) |
|---|---|---|
| YOLOv11x-seg.pt (motor1_fdi) | 124,978,401 B (~119.2 MiB) | 2d0c07b8…ac8af |
| YOLO26_Dental_Findings_9.pt (findings9) | 44,110,553 B (~42.1 MiB) | 80705058…92849 |
| OralGuard_Impacted.pt (impacted_tooth) | 52,062,546 B (~49.6 MiB) | c3303656…723a |
| **Total pinned production weights** | **~210.9 MiB** | all 3 match manifest |

## 3. Smaller-model comparison status

Per the cost brief: a smaller model may replace the current one only if quality holds.

- The only compact panoramic control currently wired is `liodon3` (ONNX, 3 classes) —
  **CC BY-NC 4.0**: it is permanently barred from commercial production, so it can never
  "replace" the pinned models; it stays a research control.
- No quantized/ONNX export of the three pinned first-party models exists yet. Quantization
  or ONNX export is only acceptable **after measuring accuracy loss on the locked pool**
  (same hashes, `compare_reports`). That artifact does not exist, so no optimization is
  claimed or applied.
- The optional helper motors (yolo31, insmile12, tvem*, panoreader_*) are downloaded
  lazily and run only when needed (`weak_control`/`helper` roles); on the live service the
  warm 3.5 s measurement indicates they were not loaded — optional-weight download adds
  first-use latency and must be pre-warmed deliberately.

## 4. Duplication / waste guards already in place (verified in code)

- Model instances cached per process (`pipeline._MODEL_CACHE`, `engine._MODEL`), one model
  load per worker, not per request.
- `structured_vision_payload` fingerprint cache (path+mtime+revision) prevents repeat
  inference of the same image within a session.
- TVEM (paid/remote pass) is started once per panorama and reused for helper extraction
  (ThreadPool future), never called twice.
- Weak/control motors run **only** when a matching weak candidate exists
  (`skipped_no_matching_weak_candidate`) — no unconditional multi-model fan-out.
- Upload limits: 25 MiB / image, 40 Mpixels, 210 MiB request cap — bounded network cost.

## 5. Concurrency

- Modal worker: `WorkGate(1)` — one in-flight vision inference per process; concurrent
  requests beyond 1 get HTTP 503 + Retry-After 2 s (measured behavior of the FastAPI app
  contract; horizontal scaling is a Modal deployment setting, unchanged by this branch).
- The production line therefore sustains ~1 image / 3.5 s per warm worker
  (~17 images/min/worker theoretical peak; real clinical images with full detections may
  run slower and should be re-measured on a GPU runtime).

## 6. To-measure on the Kaggle GPU runtime (commands provided, not yet run)

```bash
# on Kaggle T4, inside the repo:
python - <<'PY'
import torch, time, ultralytics
from vision_service.engine import analyze
t0=time.perf_counter(); out=analyze(sample_panorama_path); t1=time.perf_counter()
print('infer_s', round(t1-t0,2), 'teeth', out['tooth_count'])
print('gpu_mem_allocated_mb', round(torch.cuda.max_memory_allocated()/1e9*1024,1))
PY
```

Report `infer_s` and `gpu_mem_allocated_mb` per modality; keep a fixed sample set pinned by
SHA-256 so numbers stay comparable across runs.
