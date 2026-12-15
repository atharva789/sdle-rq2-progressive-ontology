#!/usr/bin/env bash
# hpc/gemma4/pull_models.sh -- pull the Gemma 4 Q4 tags into the shared ollama-models store via OUR running server,
# with the disk guard; check the existing judge loads.  Run after 'source serve_ollama_userspace.sh'.
source "$(dirname "$0")/common.sh"
in_job
[ -n "${OLLAMA_HOST:-}" ] || die "source serve_ollama_userspace.sh first"
O="$OLLAMA_BIN_DIR/bin/ollama"
declare -A GB=(["gemma4:e2b-it-qat"]=5 ["gemma4:26b-a4b-it-qat"]=17 ["gemma4:e2b-it-q4_K_M"]=8 ["gemma4:26b-a4b-it-q4_K_M"]=19)
for t in ${MODELS:-$TAG_SMALL $TAG_LARGE}; do
  if "$O" show "$t" >/dev/null 2>&1; then echo "$t present"; continue; fi
  need_space "${GB[$t]:-20}"
  "$O" pull "$t"
done
"$O" show "$TAG_JUDGE" >/dev/null 2>&1 || die "judge $TAG_JUDGE not in $OLLAMA_MODELS_DIR (not pulling it automatically: 15 GB)"
"$O" list
for t in $TAG_SMALL $TAG_JUDGE; do
  echo "--- load check $t"; curl -sf "$OLLAMA_URL/api/generate" -d "{\"model\":\"$t\",\"prompt\":\"Say OK.\",\"stream\":false,\"think\":false,\"options\":{\"num_predict\":5}}" | head -c 300; echo
done
"$O" ps
