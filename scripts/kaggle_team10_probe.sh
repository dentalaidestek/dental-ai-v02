#!/usr/bin/env bash
# Team 10 — authenticated Kaggle kernel probe (V4.3 baseline + vision48 specialists).
# Continuation protocol tool — see evaluation/vision/kaggle_v43_launch.json.
# Token is read from ~/.dentalai_env (sandbox-only, never printed, never committed).
set -u
source "${HOME}/.dentalai_env" 2>/dev/null \
  || source /home/z/my-project/.dentalai_env 2>/dev/null \
  || true
TOK="${KAGGLE_KGAT:-${KAGGLE_API_TOKEN:-}}"
if [ -z "$TOK" ]; then echo "no kaggle token in environment"; exit 2; fi
for SLUG in dentalai-80x80-v4-3-continue dentalai-vision48-specialists-v1; do
  R=$(curl -s --max-time 30 -H "Authorization: Bearer $TOK" \
    "https://www.kaggle.com/api/v1/kernels/status?user_name=cihanakak47&kernel_slug=$SLUG")
  NF=$(curl -s --max-time 30 -H "Authorization: Bearer $TOK" \
    "https://www.kaggle.com/api/v1/kernels/output?user_name=cihanakak47&kernel_slug=$SLUG" \
    | python3 -c "import json,sys; d=json.load(sys.stdin); print(len(d.get('files',[])))" 2>/dev/null || echo "?")
  echo "[$(date -u +%Y-%m-%dT%H:%M:%SZ)] $SLUG -> $R | output_files=$NF"
done
