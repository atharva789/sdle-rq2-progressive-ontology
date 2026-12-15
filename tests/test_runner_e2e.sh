#!/usr/bin/env bash
# End-to-end test of client/run_rq2_web.py against tests/mock_ollama.py (no model; REAL search backends).
# Checks: rows for v0 + every web arm + ontology ladder; the hallucinated tail after SEARCH is cut; resume
# skips everything; relay mode queues pending searches and fulfil_pending + resume completes them.
# Writes only under a temp dir.
set -euo pipefail
cd "$(dirname "$0")/.."
PORT=${PORT:-11599}; OUT=$(mktemp -d); export TZ=America/New_York
python3 tests/mock_ollama.py $PORT & MP=$!; trap 'kill $MP 2>/dev/null; rm -rf "$OUT"' EXIT; sleep 1
U=http://127.0.0.1:$PORT; T="hf.co/unsloth/gemma-3-4b-it-GGUF:Q4_K_M"
BK=${BACKENDS:-firecrawl,ddg,wikipedia,sdle,offline}
run() { python3 client/run_rq2_web.py --url $U --model-tag $T --model-name mock --judge-url $U --out-dir "$1" \
          --run-id e2e --cqs CQ-T1-04,CQ-T2-01 --max-version v2 "${@:2}" 2>&1; }
echo "== live run"; run "$OUT/live" --backends $BK | grep -E "preflight|summary" | sed 's/^/   /'
rows=$(( $(python3 -c "import csv;print(sum(1 for _ in csv.reader(open('$OUT/live/results.csv',newline=''))))") - 1 ))
n_bk=$(echo $BK | tr ',' '\n' | wc -l); exp=$(( 2 * (1 + 2 * n_bk + 2) ))   # v0 + gated + forced arms + v1,v2
echo "   rows=$rows expected=$exp"; [ "$rows" -eq "$exp" ] || { echo FAIL rows; exit 1; }
python3 - "$OUT/live" <<'PY'
import csv, json, sys
d = sys.argv[1]
rows = list(csv.DictReader(open(d + "/results.csv", newline="")))
web = [r for r in rows if "+web:" in r["condition"]]
assert all(int(r["tool_calls"]) == 1 for r in web), [r["tool_calls"] for r in web]
assert all(json.loads(r["search_queries"]) for r in web)
tr = [json.loads(l) for l in open(d + "/traces.jsonl")]
t = [x for x in tr if "+web:" in x["condition"]][0]
assert t["trace"]["turns"][0]["discarded_tail_chars"] > 0          # hallucinated tail removed
assert not any("hallucinated" in m["content"] for m in t["messages"])
for r in web:
    print("   %-9s %-22s urls=%d errors=%s flag=%s" % (r["cq_id"], r["condition"], len(json.loads(r["search_urls"])), r["search_errors"], r["contamination_flag"]))
print("   web rows OK; formal verdicts:", sorted({r["formal_verdict"] for r in rows}))
PY
echo "== resume (must skip everything)"; run "$OUT/live" --backends $BK --no-preflight | grep summary | sed 's/^/   /'
echo "== relay mode (simulates a node without outbound HTTP)"
run "$OUT/relay" --backends wikipedia --search-mode relay --skip-ontology --policies gated | grep summary | sed 's/^/   /'
test -s "$OUT/relay/pending_queries.jsonl" && echo "   pending queries: $(wc -l < "$OUT/relay/pending_queries.jsonl")"
python3 -m search.fulfil_pending --pending "$OUT/relay/pending_queries.jsonl" --cache "$OUT/relay/search_cache.jsonl" | sed 's/^/   /'
run "$OUT/relay" --backends wikipedia --search-mode relay --skip-ontology --policies gated | grep summary | sed 's/^/   /'
python3 -c "import csv;r=[x for x in csv.DictReader(open('$OUT/relay/results.csv',newline='')) if '+web' in x['condition']];assert len(r)==2,len(r);print('   relay rows completed:',len(r))"
echo "== native tool calling (gated, forced, normgate; offline corpus; confidence normalization)"
run "$OUT/native" --backends offline --protocol native --policies gated,forced,normgate --skip-ontology --confidence-all \
    --normgate-min-n 2 --cqs CQ-T1-04,CQ-T2-01,CQ-T3-01 | grep summary | sed 's/^/   /'
python3 - "$OUT/native" <<'PY'
import csv, json, sys
d = sys.argv[1]
rows = list(csv.DictReader(open(d + "/results.csv", newline="")))
assert len(rows) == 3 * 4, len(rows)                          # v0 + gated + forced + normgate per CQ
web = [r for r in rows if "+web" in r["condition"]]
assert all(r["protocol"] == "native" and int(r["tool_calls"]) == 1 for r in web), [(r["protocol"], r["tool_calls"]) for r in web]
assert all(r["confidence_final"] for r in rows), [r["confidence_final"] for r in rows]
assert sum(1 for r in rows if r["conf_norm_online"]) >= 8, [r["conf_norm_online"] for r in rows]
assert all(r["tool_parse_errors"] == "0" for r in web)
tr = [json.loads(l) for l in open(d + "/traces.jsonl")]
t = [x for x in tr if "+web:" in x["condition"]][0]
assert t["messages"][2]["tool_calls"][0]["function"]["name"] == "web_search" and t["messages"][3]["role"] == "tool"
print("   native rows OK:", sorted({r["condition"] for r in rows}))
PY
python3 analysis/confidence.py "$OUT/native/results.csv" --label satisfied | head -8 | sed 's/^/   /'
echo "E2E OK"
