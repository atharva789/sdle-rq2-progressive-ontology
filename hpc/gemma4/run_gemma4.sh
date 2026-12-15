#!/usr/bin/env bash
# hpc/gemma4/run_gemma4.sh -- RQ2 web + ontology run for Gemma 4 on the user-space Ollama (path A), inside the GPU job.
# Prereq in the same job shell:  bash hpc/gemma4/serve_ollama_userspace.sh && source $BASE/run/ollama-$SLURM_JOB_ID.env
# Env knobs: MODELS="e2b 26b"  RUN_ID (reuse to resume)  POLICIES=gated,forced[,normgate]  PROTOCOL=native|text
#            BACKENDS=firecrawl,ddg,wikipedia,sdle  CQS=  BUDGET_S=10800 (wall-clock cap)  EXTRA_ARGS=
# System python3 (3.6.8) is enough: the runner is stdlib-only and checked with vermin for 3.6.
# FIRECRAWL key: FIRECRAWL_API_KEY_FILE or $ALLOWED_DIR/secrets/firecrawl_api_key (chmod 600); never echoed.
source "$(dirname "$0")/common.sh"
in_job
[ -n "${OLLAMA_URL:-}" ] || die "source $BASE/run/ollama-$SLURM_JOB_ID.env first"
cd "$(dirname "$0")/../.."
REPO=$(pwd); inside_allowed "$REPO"
export TZ=America/New_York
MODELS="${MODELS:-e2b 26b}"; RUN_ID="${RUN_ID:-rq2g4-$(date +%Y%m%dT%H%M)}"; POLICIES="${POLICIES:-gated,forced}"
PROTOCOL="${PROTOCOL:-native}"; BACKENDS="${BACKENDS:-firecrawl,ddg,wikipedia,sdle}"; BUDGET_S="${BUDGET_S:-10800}"
[ -z "${FIRECRAWL_API_KEY_FILE:-}" ] && [ -f "$ALLOWED_DIR/secrets/firecrawl_api_key" ] && export FIRECRAWL_API_KEY_FILE="$ALLOWED_DIR/secrets/firecrawl_api_key"
OUT="$REPO/results/$RUN_ID"; mkdir -p "$OUT"; inside_allowed "$OUT"
git rev-parse --short HEAD > "$OUT/git_commit.txt" 2>/dev/null || true
"$OLLAMA_BIN_DIR/bin/ollama" --version > "$OUT/ollama_version.txt" 2>&1 || true
nvidia-smi --query-gpu=name,memory.total,driver_version --format=csv > "$OUT/gpu.txt" 2>&1 || true
set +e; python3 -m search.preflight --backends "$BACKENDS" --out "$OUT/preflight.json"; pf=$?; set -e
[ $pf -eq 3 ] && die "no search backend works from this node (see $OUT/preflight.json)"
DEADLINE=$(( $(date +%s) + BUDGET_S ))
for m in $MODELS; do
  case $m in
    e2b) TAG="$TAG_SMALL"; NAME="gemma4-e2b-it";;
    26b) TAG="$TAG_LARGE"; NAME="gemma4-26b-a4b-it";;
    *) die "unknown model $m";;
  esac
  echo "== $NAME ($TAG) run $RUN_ID protocol=$PROTOCOL policies=$POLICIES"
  timeout -s TERM -k 60 $(( DEADLINE - $(date +%s) )) python3 client/run_rq2_web.py --url "$OLLAMA_URL" --model-tag "$TAG" \
    --model-name "$NAME" --judge-url "$OLLAMA_URL" --judge-model "$TAG_JUDGE" --inputs inputs/run_inputs.json \
    --out-dir "$OUT" --run-id "$RUN_ID" --num-ctx 16384 --deadline "$DEADLINE" --backends "$BACKENDS" \
    --policies "$POLICIES" --protocol "$PROTOCOL" --confidence-all --think false --no-preflight \
    ${CQS:+--cqs "$CQS"} --hpc-job-id "$SLURM_JOB_ID" ${EXTRA_ARGS:-} 2>&1 | tee -a "$OUT/run.log" || true
done
curl -s --max-time 30 "$OLLAMA_URL/api/generate" -d "{\"model\":\"$TAG_JUDGE\",\"keep_alive\":0}" >/dev/null || true
python3 analysis/analyze_web.py "$OUT" > "$OUT/summary.md" 2>&1 || true
python3 analysis/confidence.py "$OUT/results.csv" --out "$OUT/confidence" > /dev/null 2>&1 || true
python3 analysis/confidence.py "$OUT/results.csv" --key model,condition --out "$OUT/confidence_by_condition" > /dev/null 2>&1 || true
python3 client/sheets_export.py "$OUT/results.csv" --out "$OUT/sheet_rows.csv" || true
echo "done -> $OUT  (stop the server: bash hpc/gemma4/stop_ollama_userspace.sh; then cancel the session)"
