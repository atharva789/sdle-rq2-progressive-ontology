#!/usr/bin/env bash
# hpc/gemma4/stop_ollama_userspace.sh -- stop ONLY the server this job started (pid file + binary path verified).
source "$(dirname "$0")/common.sh"
in_job
pf="$BASE/run/ollama-$SLURM_JOB_ID.pid"; [ -f "$pf" ] || die "no pid file $pf"
PID=$(cat "$pf")
if tr '\0' ' ' < "/proc/$PID/cmdline" 2>/dev/null | grep -q "^$OLLAMA_BIN_DIR/bin/ollama serve"; then
  kill "$PID"; sleep 3; kill -0 "$PID" 2>/dev/null && kill -9 "$PID" || true; echo "stopped $PID"
else echo "pid $PID is not our ollama serve (already gone?)"; fi
rm -f "$pf" "$BASE/run/ollama-$SLURM_JOB_ID.env"
