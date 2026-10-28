#!/usr/bin/env bash
# Run ONE bounded research campaign headlessly, then exit. Schedule it with cron/launchd/CI.
#   ./run_campaign.sh [n_experiments] [hours] [explore|exploit|consolidate]
# The /research skill's Stop hook keeps the session going until the campaign has been debriefed (phase IDLE).
# If the session exits early (crash, context limit, hook not loaded), this script resumes it up to 3 times.
set -uo pipefail
cd "$(git rev-parse --show-toplevel)"
mkdir -p research/logs
exec 9>research/.campaign.lock
flock -n 9 || { echo "another campaign is running"; exit 0; }
[ -f research/STOP ] && { echo "research/STOP present; skipping"; exit 0; }

state() { python3 -c "import json;s=json.load(open('research/state.json'));print($1)"; }
[ "$(state 's["phase"]')" = "IDLE" ] || { echo "phase=$(state 's["phase"]'), not IDLE; run setup or debrief interactively first"; exit 0; }

HOURS="${2:-4}"
# Headless permissions: by default rely on the project's permissions.allow list (set up by the installer).
# Only in a disposable container/VM:  CLAUDE_FLAGS=--dangerously-skip-permissions ./run_campaign.sh
FLAGS="${CLAUDE_FLAGS:---permission-mode acceptEdits}"
LIMIT=$(python3 -c "print(int(float('${HOURS}')*3600*1.5))")
ts=$(date +%Y%m%d-%H%M)

prompt="/research campaign ${1:-} ${2:-} ${3:-}"
for attempt in 1 2 3 4; do
  timeout "$LIMIT" claude -p "$prompt" $FLAGS --output-format stream-json --verbose \
    >> "research/logs/campaign-$ts.jsonl" 2>&1
  [ "$(state 's["phase"]')" = "IDLE" ] && break
  [ -f research/STOP ] && break
  [ "$(state 's["run"]["active"]')" = "True" ] || break
  echo "session exited at phase=$(state 's["phase"]'); resuming ($attempt)"
  prompt="/research resume"
done
echo "done: phase=$(state 's["phase"]'). See research/reports/ and research/logs/campaign-$ts.jsonl"
