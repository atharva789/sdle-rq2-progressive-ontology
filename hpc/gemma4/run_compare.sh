#!/usr/bin/env bash
# hpc/gemma4/run_compare.sh -- serving-path comparison (Ollama path A vs HF path B) for Gemma 4 E2B, inside a GPU job.
# Prereqs: setup_hf_venv.sh done; user-space Ollama running (env sourced) with $TAG_SMALL pulled.
source "$(dirname "$0")/common.sh"
in_job
[ -n "${OLLAMA_URL:-}" ] || die "source $BASE/run/ollama-$SLURM_JOB_ID.env first"
cd "$(dirname "$0")/../.."
export TZ=America/New_York HF_HUB_OFFLINE=1
OUT="results/compare-e2b-$(date +%Y%m%dT%H%M)"; mkdir -p "$OUT"
"$BASE/venv-hf/bin/python" compare/compare_backends.py --ollama-url "$OLLAMA_URL" --ollama-tag "$TAG_SMALL" \
  --hf-model "$HF_SMALL" --hf-quant none --backend "${BACKEND:-offline}" --policies "${POLICIES:-gated,forced}" \
  --cqs "${CQS:-CQ-T1-01,CQ-T1-04,CQ-T2-01,CQ-T3-01,CQ-T3-04,CQ-T4-01,CQ-T5-01,CQ-T5-03}" --out "$OUT" 2>&1 | tee "$OUT/run.log"
