#!/usr/bin/env bash
# RQ2 WEB-SEARCH launcher for the Pioneer Code Server (CPU) client session.  Same safety envelope as run_rq2.sh:
# writes ONLY under $ALLOWED_DIR/sdle-rq2/results/<RUN_ID>/, never pulls models, never installs anything,
# changes no settings, stops at DEADLINE / SIGTERM, unloads models at the end.
#
#   OLLAMA_URL_4B=http://<host>:<port>    OLLAMA_URL_27B=http://<host>:<port>   (from each session's connection.yml)
#   JUDGE_URL        default $OLLAMA_URL_27B        JUDGE_MODEL default mistral-small3.2:24b
#   MODELS           default "4b 27b"               RUN_ID default rq2web-<YYYYmmddTHHMM> (reuse to RESUME)
#   BACKENDS         default firecrawl,ddg,wikipedia,sdle   (add ,offline for the no-internet control arm)
#   POLICIES         default gated,forced           WEB_VERSIONS default v0   (e.g. v0,v5 adds the L4 contamination probe)
#   SEARCH_MODE      live (default) | relay  (store-and-forward when the client node has no outbound HTTP)
#   SEARCH_CACHE     default $OUT/search_cache.jsonl (shared by both model processes)
#   FIRECRAWL_API_KEY or FIRECRAWL_API_KEY_FILE (default $ALLOWED_DIR/secrets/firecrawl_api_key, chmod 600; never printed)
#   DEADLINE (unix ts; default next 06:00 ET - 15 min)  NUM_CTX 16384  CQS  MAX_VERSION v5  EXTRA_ARGS
set -uo pipefail
export TZ=America/New_York
ALLOWED_DIR="${ALLOWED_DIR:-/home/axg1395/CSE_MSE_RXF131/cradle-members/mds3/axg1395}"; export ALLOWED_DIR
REPO="${REPO:-$ALLOWED_DIR/sdle-rq2}"
cd "$REPO" || { echo "repo not found at $REPO"; exit 2; }
ALLOWED_REAL=$(readlink -f "$ALLOWED_DIR")
RUN_ID="${RUN_ID:-rq2web-$(date +%Y%m%dT%H%M)}"
OUT="$REPO/results/$RUN_ID"
mkdir -p "$OUT"
case "$(readlink -f "$OUT")" in "$ALLOWED_REAL"/*) ;; *) echo "REFUSING: $OUT is outside $ALLOWED_DIR"; exit 3;; esac
exec > >(tee -a "$OUT/run.log") 2>&1

: "${OLLAMA_URL_27B:=}"; : "${OLLAMA_URL_4B:=}"
JUDGE_URL="${JUDGE_URL:-$OLLAMA_URL_27B}"; JUDGE_MODEL="${JUDGE_MODEL:-mistral-small3.2:24b}"
MODELS="${MODELS:-4b 27b}"; NUM_CTX="${NUM_CTX:-16384}"; MAX_VERSION="${MAX_VERSION:-v5}"; CQS="${CQS:-}"
BACKENDS="${BACKENDS:-firecrawl,ddg,wikipedia,sdle}"; POLICIES="${POLICIES:-gated,forced}"; WEB_VERSIONS="${WEB_VERSIONS:-v0}"
SEARCH_MODE="${SEARCH_MODE:-live}"; SEARCH_CACHE="${SEARCH_CACHE:-$OUT/search_cache.jsonl}"; EXTRA_ARGS="${EXTRA_ARGS:-}"
if [ -z "${FIRECRAWL_API_KEY:-}" ] && [ -z "${FIRECRAWL_API_KEY_FILE:-}" ] && [ -f "$ALLOWED_DIR/secrets/firecrawl_api_key" ]; then
  export FIRECRAWL_API_KEY_FILE="$ALLOWED_DIR/secrets/firecrawl_api_key"
fi
TAG_4B="hf.co/unsloth/gemma-3-4b-it-GGUF:Q4_K_M"; TAG_27B="hf.co/unsloth/gemma-3-27b-it-GGUF:Q4_K_M"
if [ -z "${DEADLINE:-}" ]; then
  d=$(date -d "today 06:00" +%s); [ "$(date +%s)" -ge "$d" ] && d=$(date -d "tomorrow 06:00" +%s); DEADLINE=$(( d - 900 ))
fi
BUDGET=$(( DEADLINE - $(date +%s) )); [ "$BUDGET" -gt 300 ] || { echo "deadline too close ($BUDGET s)"; exit 4; }
echo "== RQ2-web run $RUN_ID start $(date '+%F %T %Z') deadline $(date -d @$DEADLINE '+%F %T %Z') out=$OUT"
echo "   models: $MODELS  judge: $JUDGE_MODEL  backends: $BACKENDS  policies: $POLICIES  web_versions: $WEB_VERSIONS  mode: $SEARCH_MODE"
echo "   firecrawl key: $([ -n "${FIRECRAWL_API_KEY:-}" ] && echo env || ([ -n "${FIRECRAWL_API_KEY_FILE:-}" ] && echo file || echo MISSING))"
echo "   model store link (read-only check): $(readlink -f ~/.ollama/models 2>/dev/null || echo MISSING)"
[ -n "$JUDGE_URL" ] || { echo "JUDGE_URL/OLLAMA_URL_27B not set"; exit 5; }
git rev-parse --short HEAD > "$OUT/git_commit.txt" 2>/dev/null || true

if [ "$SEARCH_MODE" = live ]; then
  echo "== connectivity preflight (read-only)"
  python3 -m search.preflight --backends "$BACKENDS" --out "$OUT/preflight.json"; pf=$?
  if [ $pf -ne 0 ] && [ "$BACKENDS" != offline ]; then
    echo "No live web backend works from $(hostname). Not starting. Options (docs/WEB_SEARCH.md section 6):"
    echo "  SEARCH_MODE=relay (store-and-forward via the box)  or  BACKENDS=offline (local corpus control only)"
    exit 7
  fi
fi

pids=(); cleanup() { for p in "${pids[@]}"; do kill -TERM "$p" 2>/dev/null; done; wait; }
trap cleanup INT TERM HUP
for m in $MODELS; do
  case "$m" in
    4b)  URL="$OLLAMA_URL_4B";  TAG="$TAG_4B";  NAME="gemma3-4b";  JOB="${HPC_JOB_ID_4B:-}";;
    27b) URL="$OLLAMA_URL_27B"; TAG="$TAG_27B"; NAME="gemma3-27b"; JOB="${HPC_JOB_ID_27B:-}";;
    *) echo "unknown model key $m"; continue;;
  esac
  [ -n "$URL" ] || { echo "skip $m: OLLAMA_URL_${m^^} not set"; continue; }
  timeout -s TERM -k 60 "$BUDGET" python3 client/run_rq2_web.py --url "$URL" --model-tag "$TAG" --model-name "$NAME" \
    --judge-url "$JUDGE_URL" --judge-model "$JUDGE_MODEL" --inputs inputs/run_inputs.json --out-dir "$OUT" \
    --run-id "$RUN_ID" --num-ctx "$NUM_CTX" --max-version "$MAX_VERSION" --deadline "$DEADLINE" \
    --backends "$BACKENDS" --policies "$POLICIES" --web-versions "$WEB_VERSIONS" --search-mode "$SEARCH_MODE" \
    --search-cache "$SEARCH_CACHE" --no-preflight ${CQS:+--cqs "$CQS"} ${JOB:+--hpc-job-id "$JOB"} $EXTRA_ARGS \
    > >(sed -u "s/^/[$m] /" >> "$OUT/runner_$m.log") 2>&1 &
  pids+=($!); echo "   started $m (pid $!) -> $OUT/runner_$m.log"
done
[ ${#pids[@]} -gt 0 ] || { echo "nothing started"; exit 6; }
rc=0; for p in "${pids[@]}"; do wait "$p" || rc=$?; done
curl -s --max-time 30 "$JUDGE_URL/api/generate" -d "{\"model\":\"$JUDGE_MODEL\",\"keep_alive\":0}" >/dev/null && echo "   judge unloaded"
[ -s "$OUT/pending_queries.jsonl" ] && echo "   RELAY: $(wc -l < "$OUT/pending_queries.jsonl") pending searches -> run search/fulfil_pending.py on the box, upload search_cache.jsonl, rerun with RUN_ID=$RUN_ID"
echo "== done $(date '+%F %T %Z') rc=$rc"; grep -h "summary" "$OUT"/runner_*.log || true
python3 analysis/analyze_web.py "$OUT" > "$OUT/summary.md" 2>&1 && echo "   summary -> $OUT/summary.md"
exit $rc
