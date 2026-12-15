#!/usr/bin/env bash
# hpc/gemma4/serve_ollama_userspace.sh -- start the user-space Ollama INSIDE the current GPU job, loopback only.
# Usage (in the GPU OnDemand session shell):  bash hpc/gemma4/serve_ollama_userspace.sh && source $BASE/run/ollama-$SLURM_JOB_ID.env
# Writes OLLAMA_HOST/OLLAMA_URL to $BASE/run/ollama-$SLURM_JOB_ID.env.
# OLLAMA_NOPRUNE=1: never delete blobs in the shared ollama-models store.  HOME is overridden for the server process
# only, so its identity key goes to $BASE/ollama-home instead of ~/.ollama.  Stop: hpc/gemma4/stop_ollama_userspace.sh
source "$(dirname "${BASH_SOURCE[0]}")/common.sh"
in_job
[ -x "$OLLAMA_BIN_DIR/bin/ollama" ] || die "run setup_ollama_userspace.sh first"
mkdir -p "$OLLAMA_HOME_DIR"
PORT=""
for p in $(seq 11530 11599); do
  if ! (exec 3<>/dev/tcp/127.0.0.1/$p) 2>/dev/null; then PORT=$p; break; fi
done
[ -n "$PORT" ] || die "no free loopback port in 11530-11599"
LOG="$BASE/logs/ollama-serve-$SLURM_JOB_ID.log"
env HOME="$OLLAMA_HOME_DIR" OLLAMA_HOST="127.0.0.1:$PORT" OLLAMA_MODELS="$OLLAMA_MODELS_DIR" OLLAMA_NOPRUNE=1 \
    OLLAMA_NUM_PARALLEL=1 OLLAMA_MAX_LOADED_MODELS=2 OLLAMA_KEEP_ALIVE=30m OLLAMA_CONTEXT_LENGTH=16384 \
    OLLAMA_ORIGINS="http://127.0.0.1" TMPDIR="$TMPDIR" \
    nohup "$OLLAMA_BIN_DIR/bin/ollama" serve >"$LOG" 2>&1 &
PID=$!
echo "$PID" > "$BASE/run/ollama-$SLURM_JOB_ID.pid"
for i in $(seq 1 60); do curl -sf "http://127.0.0.1:$PORT/api/version" >/dev/null && break; sleep 1; done
curl -sf "http://127.0.0.1:$PORT/api/version" || die "server did not start; see $LOG"
echo
export OLLAMA_HOST="127.0.0.1:$PORT" OLLAMA_URL="http://127.0.0.1:$PORT"
printf 'export OLLAMA_HOST=%s\nexport OLLAMA_URL=%s\n' "$OLLAMA_HOST" "$OLLAMA_URL" > "$BASE/run/ollama-$SLURM_JOB_ID.env"
echo "server pid $PID on $OLLAMA_URL (loopback only); log $LOG"
grep -iE "inference compute|library=cuda|total_vram|offload" "$LOG" | tail -3 || true
