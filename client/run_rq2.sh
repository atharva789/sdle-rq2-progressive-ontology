#!/usr/bin/env bash
# RQ2 launcher for the Pioneer Code Server (CPU) client session.
# Reads Ollama endpoints from env, writes ONLY under $ALLOWED_DIR/sdle-rq2/results/<RUN_ID>/, never pulls.
#
#   OLLAMA_URL_4B=http://<host>:<port>    (P100 session, serves the 4B)
#   OLLAMA_URL_27B=http://<host>:<port>   (L40S session, serves the 27B and the judge)
#   JUDGE_URL      default: $OLLAMA_URL_27B
#   JUDGE_MODEL    default: mistral-small3.2:24b
#   MODELS         default: "4b 27b"  (run each model as its own process, concurrently)
#   RUN_ID         default: rq2-<YYYYmmddTHHMM>; reuse an existing RUN_ID to RESUME
#   DEADLINE       unix ts; default: next 06:00 ET minus 15 min
#   NUM_CTX        default 16384      CQS  optional comma list of CQ ids    MAX_VERSION default v5
set -uo pipefail
export TZ=America/New_York
ALLOWED_DIR="${ALLOWED_DIR:-/home/axg1395/CSE_MSE_RXF131/cradle-members/mds3/axg1395}"
REPO="${REPO:-$ALLOWED_DIR/sdle-rq2}"
cd "$REPO" || { echo "repo not found at $REPO"; exit 2; }
ALLOWED_REAL=$(readlink -f "$ALLOWED_DIR")
RUN_ID="${RUN_ID:-rq2-$(date +%Y%m%dT%H%M)}"
OUT="$REPO/results/$RUN_ID"
mkdir -p "$OUT"
case "$(readlink -f "$OUT")" in "$ALLOWED_REAL"/*) ;; *) echo "REFUSING: $OUT is outside $ALLOWED_DIR"; exit 3;; esac
LOG="$OUT/run.log"
exec > >(tee -a "$LOG") 2>&1

: "${OLLAMA_URL_27B:=}"; : "${OLLAMA_URL_4B:=}"
JUDGE_URL="${JUDGE_URL:-$OLLAMA_URL_27B}"
JUDGE_MODEL="${JUDGE_MODEL:-mistral-small3.2:24b}"
MODELS="${MODELS:-4b 27b}"
NUM_CTX="${NUM_CTX:-16384}"; MAX_VERSION="${MAX_VERSION:-v5}"; CQS="${CQS:-}"
TAG_4B="hf.co/unsloth/gemma-3-4b-it-GGUF:Q4_K_M"
TAG_27B="hf.co/unsloth/gemma-3-27b-it-GGUF:Q4_K_M"
if [ -z "${DEADLINE:-}" ]; then
  d=$(date -d "today 06:00" +%s); [ "$(date +%s)" -ge "$d" ] && d=$(date -d "tomorrow 06:00" +%s)
  DEADLINE=$(( d - 900 ))
fi
NOW=$(date +%s); BUDGET=$(( DEADLINE - NOW ))
[ "$BUDGET" -gt 300 ] || { echo "deadline too close ($BUDGET s)"; exit 4; }
echo "== RQ2 run $RUN_ID  start $(date '+%F %T %Z')  deadline $(date -d @$DEADLINE '+%F %T %Z')  out=$OUT"
echo "   models: $MODELS  judge: $JUDGE_MODEL @ ${JUDGE_URL:-<unset>}  num_ctx=$NUM_CTX  max_version=$MAX_VERSION"
echo "   model store link (read-only check): $(readlink -f ~/.ollama/models 2>/dev/null || echo MISSING)"
[ -n "$JUDGE_URL" ] || { echo "JUDGE_URL/OLLAMA_URL_27B not set"; exit 5; }
git rev-parse --short HEAD > "$OUT/git_commit.txt" 2>/dev/null || true

pids=()
cleanup() { for p in "${pids[@]}"; do kill -TERM "$p" 2>/dev/null; done; wait; }
trap cleanup INT TERM HUP
for m in $MODELS; do
  case "$m" in
    4b)  URL="$OLLAMA_URL_4B";  TAG="$TAG_4B";  NAME="gemma3-4b"; JOB="${HPC_JOB_ID_4B:-}";;
    27b) URL="$OLLAMA_URL_27B"; TAG="$TAG_27B"; NAME="gemma3-27b"; JOB="${HPC_JOB_ID_27B:-}";;
    *) echo "unknown model key $m"; continue;;
  esac
  [ -n "$URL" ] || { echo "skip $m: OLLAMA_URL_${m^^} not set"; continue; }
  timeout -s TERM -k 60 "$BUDGET" python3 client/run_rq2.py --url "$URL" --model-tag "$TAG" --model-name "$NAME" \
    --judge-url "$JUDGE_URL" --judge-model "$JUDGE_MODEL" --inputs inputs/run_inputs.json \
    --out-dir "$OUT" --run-id "$RUN_ID" --num-ctx "$NUM_CTX" --max-version "$MAX_VERSION" \
    --deadline "$DEADLINE" ${CQS:+--cqs "$CQS"} ${JOB:+--hpc-job-id "$JOB"} \
    > >(sed -u "s/^/[$m] /" >> "$OUT/runner_$m.log") 2>&1 &
  pids+=($!); echo "   started $m (pid $!) -> $OUT/runner_$m.log"
done
[ ${#pids[@]} -gt 0 ] || { echo "nothing started"; exit 6; }
rc=0; for p in "${pids[@]}"; do wait "$p" || rc=$?; done
# unload the judge too (subject models are unloaded by each runner's finally block)
curl -s --max-time 30 "$JUDGE_URL/api/generate" -d "{\"model\":\"$JUDGE_MODEL\",\"keep_alive\":0}" >/dev/null && echo "   judge unloaded"
echo "== done $(date '+%F %T %Z') rc=$rc; rows: $(( $(python3 -c "import csv,sys;print(sum(1 for _ in csv.reader(open('$OUT/results.csv',newline=''))))" 2>/dev/null || echo 1) - 1 ))"
echo "   summary lines:"; grep -h "summary" "$OUT"/runner_*.log || true
exit $rc
