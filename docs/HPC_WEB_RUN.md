# HPC run instructions: RQ2 web-search run (Pioneer)

**Requires Atharva's explicit approval and his Duo push.** Run only between **6:30 PM and 6:30 AM ET**, preferring 9 PM–5 AM. Read `hpc/skills/*` first; everything there still applies. Nothing here installs anything, changes settings, or writes outside `ALLOWED_DIR=/home/axg1395/CSE_MSE_RXF131/cradle-members/mds3/axg1395`.

## Sessions (same recipe as Nov 20)

| Session | OnDemand app | Account / partition / feature | Cores / RAM / GPU | Wall time |
|---|---|---|---|---|
| A: 4B subject | Ollama Server | rxf131 / pioneer-gpu / `gpup100` (Torch/Darknet ML library) | 2 / 16 GB / 1× P100 16 GB | 3 h |
| B: 27B subject + judge | Ollama Server | rxf131 / pioneer-gpu / `gpul40s` | 4 / 32 GB / 1× L40S 48 GB | 3 h |
| C: client | Code Server | rxf131 / pioneer-cpu | 2 / 8 GB | 3 h |

- VRAM on B: 27B Q4_K_M (~17 GB) + mistral-small3.2:24b judge (~15 GB) + KV caches ≈ 38–40 GB < 48 GB. This was proven on Nov 20.
- Search runs on **C only**; the GPU nodes need no internet.
- Before starting: run `squeue -p pioneer-gpu` and `sinfo -p pioneer-gpu` (read-only) to check for large jobs, and be considerate.
- Cancel all three sessions as soon as the launcher prints `== done`. On Nov 20 they sat idle for 40 min.

## Steps (in the Code Server terminal, session C)

```bash
ALLOWED_DIR=/home/axg1395/CSE_MSE_RXF131/cradle-members/mds3/axg1395
cd "$ALLOWED_DIR/sdle-rq2" && git pull --ff-only          # gets this commit; models are already in the store
readlink -f ~/.ollama/models                                # must print a path under $ALLOWED_DIR (read-only check)

# Firecrawl key, once (never on the command line, never committed). Paste it with: read -s K
mkdir -p "$ALLOWED_DIR/secrets" && chmod 700 "$ALLOWED_DIR/secrets"
read -s K && printf '%s' "$K" > "$ALLOWED_DIR/secrets/firecrawl_api_key" && unset K && chmod 600 "$ALLOWED_DIR/secrets/firecrawl_api_key"

python3 -m search.preflight            # READ-ONLY: DNS/HTTPS per backend + 1 test query each; exit 3 = no internet
python3 -m unittest discover -s tests  # 18 tests, no network, ~1 s

export OLLAMA_URL_4B=http://<A-host>:<A-port>  OLLAMA_URL_27B=http://<B-host>:<B-port>   # from each connection.yml
curl -s --max-time 5 $OLLAMA_URL_4B/api/version; curl -s --max-time 5 $OLLAMA_URL_27B/api/tags | head -c 300
export HPC_JOB_ID_4B=<A jobid> HPC_JOB_ID_27B=<B jobid>

# pilot: 2 CQs, both models, about 5 minutes
RUN_ID=rq2web-pilot CQS=CQ-T1-04,CQ-T2-01 ./client/run_rq2_web.sh
# full run (resumable: rerun the same line after any interruption)
RUN_ID=rq2web-$(date +%Y%m%d) ./client/run_rq2_web.sh
# optional, only if time is left: L4 contamination probe
RUN_ID=rq2web-$(date +%Y%m%d) WEB_VERSIONS=v0,v5 POLICIES=gated ./client/run_rq2_web.sh
```

Outputs are in `results/<RUN_ID>/`: `results.csv`, `traces.jsonl`, `search_cache.jsonl`, `preflight.json`, `summary.md`, `runner_*.log` and `meta_*.json`. Copy them back to the box with OnDemand Files → Download, or `git` from the box side. Do not commit from Pioneer.

## If the preflight fails (no outbound HTTP from the client node)

The launcher refuses to start. Choose one of these:
- **Relay:** `SEARCH_MODE=relay ./client/run_rq2_web.sh` → download `pending_queries.jsonl` → on the box run `python3 -m search.fulfil_pending --pending … --cache …` → upload `search_cache.jsonl` into the same run folder → rerun with the same RUN_ID. That is 3–4 rounds, each needing the browser (Duo).
- **Offline control only:** `BACKENDS=offline`. This is not web search; report it as such.
- **Never** use SSH tunnels or proxies to get around the cluster's network policy.

## Time and resource estimate (25 CQs × 2 models × all default conditions)

Per model there are 25 × (1 v0 + 4 gated + 4 forced) = **225 web/baseline rows**, plus the ontology ladder for v0-failures (≈ 95 rows for the 4B, ≈ 85 for the 27B, as on Nov 20).

Model turns:
- Gated arms: ≈ 1.0–1.3 turns each. The box smoke test shows Gemma 3 4B almost never chooses to search.
- Forced arms: ≈ 2.2 turns each.
- Total ≈ **460 subject calls per model**, plus ≈ **320 judge calls per model**, because by default the judge scores every row for agreement.

| | Basis (Nov 20 measured) | Estimate |
|---|---|---|
| 4B on P100 | 8.3 s per attempt (1001 s / 120) | 460 × 8–10 s ≈ 65–75 min, + ≈ 100 forced searches (Firecrawl ~1–5 s, sdle up to 15 s) ≈ 8 min |
| 27B on L40S | 5.9 s per attempt (641 s / 109) | 460 × 6–8 s ≈ 45–60 min, + searches ≈ 8 min |
| Judge (on B, shared) | ~2–3 s per call | 640 × 2.5 s ≈ 27 min, interleaved with the 27B |
| **Wall clock** | both models run in parallel | **≈ 1.5–2 h** for the full default run; request **3 h** (+ ≈ 40 min for the optional v5+web probe) |

Search volume: ≈ 100 Firecrawl searches per model for the forced arms plus a few gated ones, so ≈ **200–250 Firecrawl search requests** in total, each scraping ≤ 3 pages. Check the Firecrawl credit balance first; this decision needs Atharva. DuckDuckGo is rate-limited to ≥ 2 s per call per process.

If time is short: `POLICIES=gated` halves the web cost. Running `BACKENDS=firecrawl,sdle` keeps one hosted backend and our own.
