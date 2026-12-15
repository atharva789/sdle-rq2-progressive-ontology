---
name: hpc-ollama-client
description: Connect to an Ollama server on CWRU Pioneer, pull the approved Unsloth Gemma 3 GGUF models (stored via the approved ~/.ollama/models -> project-folder symlink), run the RQ2 CQ batch with timeouts, resumable output and guaranteed cleanup. Covers the shared rxf131 Ollama app (Ollama 0.13.5, too old for Gemma 4) and the user-space Ollama ≥ 0.20 path. Use after hpc-ondemand-sessions has a Running session for axg1395.
---

# Ollama client on Pioneer (Unsloth Gemma 3 4B / 27B Q4_K_M)

> [!IMPORTANT]
> ## ⚠️ MODEL STORAGE RULE — READ BEFORE ANY `ollama pull` (approved by Atharva, 2026-11-20)
> - The shared rxf131 OnDemand **Ollama Server** app (Ollama 0.13.5) always stores models at `~/.ollama/models`.
> - The rxf131 group `/home` is **~95% full (1.137T / 1.2T, shared by the whole lab)**. Models must **NEVER** live in `$HOME`.
> - Therefore `~/.ollama/models` is a **symlink** to
>   `/home/axg1395/CSE_MSE_RXF131/cradle-members/mds3/axg1395/ollama-models` (lab vstor storage, ~467 GB free).
> - This symlink is the **ONE approved exception** to the "write only inside the project folder" rule.
> - **Before every pull**, run `readlink -f ~/.ollama/models` and confirm it prints a path under
>   `/home/axg1395/CSE_MSE_RXF131/cradle-members/mds3/axg1395/` (it may resolve to the `/mnt/vstor/CSE_MSE_RXF131/...` mount).
> - **If the link is missing or points anywhere else: STOP and ask Atharva.** Do not recreate, repair, or `mkdir` anything yourself.
> - **Never** delete, move, or replace the link. **Never** `ollama pull` into `$HOME`. Never `ollama rm` outside this store without approval.

> [!NOTE]
> ## Current decisions (2026-11-20) — these supersede any older Gemma 4 / gpu2v100 / num_ctx 4096 text below
> - **Models (Ollama 0.13.5, shared rxf131 app):** `hf.co/unsloth/gemma-3-4b-it-GGUF:Q4_K_M` and `hf.co/unsloth/gemma-3-27b-it-GGUF:Q4_K_M`.
>   Ollama library `gemma3:*` / `gemma4:*` tags return **HTTP 412** ("requires a newer version") on 0.13.5, so do not pull them.
> - **Judge:** `mistral-small3.2:24b`, served alongside the 27B. Model policy: American or Mistral models only, **never Chinese models** (Qwen, DeepSeek, …).
> - **Approved node features for 2026-11-20:** `gpup100` (P100 16 GB) for the 4B; `gpul40s` (L40S 48 GB) for the 27B (+ judge). All gpu2v100 GPUs were busy. 1 GPU per session.
> - **`num_ctx` = 16384** on every request (v5 ≈ 11.6k proxy tokens + question + answer; the 0.13.5 default of 4096 silently truncates).
> - Runner: `client/run_rq2.py` via `client/run_rq2.sh` (see README "How to run").

Prerequisites: `hpc-safety-rules` read. A **Running** session from `hpc-ondemand-sessions`. Atharva has chosen a path for the version blocker (research.md §9.4).
`ALLOWED_DIR=/home/axg1395/CSE_MSE_RXF131/cradle-members/mds3/axg1395` (→ `/mnt/vstor/CSE_MSE_RXF131/cradle-members/mds3/axg1395`)

## Facts from the 2026-11-19 recon
- The shared app runs `ollama serve` in Apptainer (`…/sdle-ondemand/build_link/apt_gpu-pt.sif`), with `OLLAMA_HOST="${host}:${port}"` from `find_port`. It is bound to the node IP (`Listening on <internal IP>:48813`) with no auth.
- Its `OLLAMA_MODELS:/home/axg1395/.ollama/models` is in **/home**, where rxf131 has ~63 GB free for the whole group. **Don't pull there.**
- Its version is `0.13.5`. **Gemma 4 needs ≥ 0.20.0**, so `ollama pull gemma4:*` returns `412 … requires a newer version`.
- GPU: `Tesla V100-PCIE-32GB`, 32 GiB, compute 7.0, CUDA driver 12.8. Defaults: `OLLAMA_CONTEXT_LENGTH:4096`, `OLLAMA_KEEP_ALIVE:5m0s`, `OLLAMA_NUM_PARALLEL:1`.
- The login node reaches registry.ollama.ai (`HTTP/2 404` on `/v2/`). Compute-node internet is **STILL UNVERIFIED**.

## 0. Layout (all under ALLOWED_DIR; `mkdir -p` only here)
```
$ALLOWED_DIR/sdle-rq2/
  ollama-models/    # OLLAMA_MODELS (≈ 27 GB for e4b + 31b q4)
  ollama-bin/       # path B only: user-space Ollama ≥ 0.20 (needs approval)
  cache/{pip,xdg}/  # PIP_CACHE_DIR, XDG_CACHE_HOME
  inputs/cqs.jsonl
  results/<run_id>/ # answers.jsonl, run.log, meta.json
  client/run_cqs.py # stdlib-only client
```
Disk check first: `q rxf131` shows CSE_MSE_RXF131 free ≥ 32 GB, and `df -h $ALLOWED_DIR` shows avail ≥ 32 GB (11/19: lease ~0.5 TB free; the `/mnt/vstor` filesystem `467G` avail).

## A. Using the shared app (only after the maintainer upgrades it to ≥ 0.20)
1. Read `output.log` in the session dir: the `version` must be ≥ 0.20, and `OLLAMA_MODELS:` must resolve inside ALLOWED_DIR_REAL. If either check fails, **STOP**. Overriding OLLAMA_MODELS (an app field, or a `~/.ollama/models` symlink) needs Atharva's approval. First inspect `ls -la ~/.ollama` (the Nov 13 log shows 6 blobs there already, but `du` = 1.1 kB, so the target is unknown).
2. `OLLAMA_URL=http://<host>:<port>` from `connection.yml`. The client runs in Session B (Code Server on batch). Check `curl -s --max-time 5 $OLLAMA_URL/api/version`.

## B. User-space Ollama ≥ 0.20 (only if Atharva approves the binary in ALLOWED_DIR)
Inside the 1-GPU job (system Code Server on gpu, `hpc-ondemand-sessions` §A′):
```
cd "$ALLOWED_DIR/sdle-rq2"
# one-time, approved: unpack the official Linux tarball into ollama-bin/ (no sudo, not /usr); pin a version ≥ 0.20
export OLLAMA_MODELS=$PWD/ollama-models
PORT=$(python3 -c 'import socket;s=socket.socket();s.bind(("127.0.0.1",0));print(s.getsockname()[1])')
export OLLAMA_HOST=127.0.0.1:$PORT OLLAMA_URL=http://127.0.0.1:$PORT OLLAMA_MAX_LOADED_MODELS=1
nohup ./ollama-bin/bin/ollama serve > results/ollama_serve_$SLURM_JOB_ID.log 2>&1 &
echo $! > results/ollama_serve_$SLURM_JOB_ID.pid
timeout 120 bash -c 'until curl -s $OLLAMA_URL/api/version; do sleep 2; done'
```
The process lives inside the Slurm job and dies with it. It is loopback-only, so it isn't exposed to the cluster.

## 1. Pull (idempotent; approved tags only)
Approved tags (2026-11-20): `hf.co/unsloth/gemma-3-4b-it-GGUF:Q4_K_M` (~3.3 GB) and `hf.co/unsloth/gemma-3-27b-it-GGUF:Q4_K_M` (~17 GB); judge `mistral-small3.2:24b`. (Old Gemma 4 tags 412 on 0.13.5.)
```
readlink -f ~/.ollama/models   # MUST be under .../cradle-members/mds3/axg1395/ollama-models, else STOP and ask
M=hf.co/unsloth/gemma-3-4b-it-GGUF:Q4_K_M
ollama list | grep -qF "$M" || timeout 45m ollama pull "$M"
```
Pull from inside the job, never on the login node. If compute nodes have no internet, stop and ask. One model at a time. Never `push` or `signin`.

## 2. Warm-up and GPU check
```
curl -s --max-time 600 $OLLAMA_URL/api/generate -d '{"model":"hf.co/unsloth/gemma-3-4b-it-GGUF:Q4_K_M","prompt":"ok","stream":false,"options":{"num_ctx":16384}}'
ollama ps        # PROCESSOR must be 100% GPU
nvidia-smi --query-gpu=name,memory.used,memory.total --format=csv
```
Keep `num_ctx` explicit (**16384**; the full v5 ontology needs it). Keep 1 request in flight.

## 3. Run the CQs (stdlib client; nothing to install)
`client/run_cqs.py` contract:
- Arguments: `--url --model --cqs --out --num-ctx 4096 --timeout 300 --deadline <unix ts = session end − 15 min>`.
- Resumable: skip CQ ids already in the output. Append and flush per answer. `meta.json` records the model digest (`/api/show`), Ollama version, host, `SLURM_JOB_ID`, and options.
- Sequential. On a 503, back off and retry up to 3 times. Exit cleanly on the deadline or SIGTERM. In `finally`, POST `{"model":M,"keep_alive":0}`.
```
cd "$ALLOWED_DIR/sdle-rq2"; export XDG_CACHE_HOME=$PWD/cache/xdg PIP_CACHE_DIR=$PWD/cache/pip
trap 'curl -s $OLLAMA_URL/api/generate -d "{\"model\":\"$M\",\"keep_alive\":0}" >/dev/null' EXIT INT TERM
timeout $(( DEADLINE - $(date +%s) ))s python3 client/run_cqs.py --url $OLLAMA_URL --model $M \
  --cqs inputs/cqs.jsonl --out results/$RUN_ID/answers.jsonl --deadline $DEADLINE 2>&1 | tee -a results/$RUN_ID/run.log
```
If a package is truly needed: `python3 -m venv $ALLOWED_DIR/sdle-rq2/venv` and `pip install` inside it only.

## 4. Model switch (only if one server hosts both; 2026-11-20 plan uses separate sessions)
`ollama stop hf.co/unsloth/gemma-3-4b-it-GGUF:Q4_K_M`, then pull and warm up the 27B. `ollama ps` must show one model at 100% GPU. 20 GB on a 32 GB V100 leaves room for the 4096-ctx KV cache, so 1 GPU is enough. If it shows CPU offload, stop and report. Don't relaunch with 2 GPUs without OK.

## 5. Cleanup (always)
1. `ollama stop <model>`; `ollama ps` is empty. For path B: `kill $(cat results/ollama_serve_$SLURM_JOB_ID.pid)`. That is the only process we may kill.
2. Download results via the OOD file browser (read-only on the cluster side) into the repo on the agent box.
3. `hpc-ondemand-sessions` › Stop. `squeue --me` is empty.
4. Keep the models in `ollama-models/` unless Atharva says otherwise. Delete only there (`ollama rm` with OLLAMA_MODELS set).
5. Report: tags and digests, Ollama version, CQs ok/failed, job IDs, elapsed, MaxRSS, VRAM used.


## Web-search runs (added 2026-12-14)
- Search happens ONLY in the client session (Code Server, pioneer-cpu). GPU Ollama nodes never need internet.
- First run `python3 -m search.preflight` (read-only: DNS + HTTPS HEAD + one query per backend; writes nothing without `--out`). Exit 3 means no outbound HTTP. Then use `SEARCH_MODE=relay` (store-and-forward through the box) or report the web arms as blocked. **Never** use tunnels, SOCKS or proxies to get around cluster network policy.
- The Firecrawl key lives only in `$ALLOWED_DIR/secrets/firecrawl_api_key` (dir 700, file 600). Write it with `read -s` and never put it on a command line (`ps` is visible to other users) or in git.
- Launcher: `client/run_rq2_web.sh` (same envelope as `run_rq2.sh`: ALLOWED_DIR-only writes, deadline, SIGTERM-safe, unloads models). Full steps (Gemma 3): `docs/HPC_WEB_RUN_gemma3.md`.
- DuckDuckGo rate-limits (HTTP 202). The backend waits ≥ 2 s between calls and backs off; do not raise the request rate.


## Gemma 4 runs (Dec 2026): user-space Ollama inside the GPU job

- Gemma 4 needs Ollama ≥ 0.30, and the OnDemand Ollama Server app is likely older. Use the pinned user-space binary instead: `hpc/gemma4/setup_ollama_userspace.sh` (once), then in the GPU job `hpc/gemma4/serve_ollama_userspace.sh` → `source sdle-rq2/run/ollama-$SLURM_JOB_ID.env`.
- The server listens on 127.0.0.1 only, uses `OLLAMA_NOPRUNE=1` (never touches others' blobs in `ollama-models`), and gets a process-only `HOME=sdle-rq2/ollama-home` (no `~/.ollama` writes).
- Stop it with `hpc/gemma4/stop_ollama_userspace.sh` before cancelling the session.
- `pull_models.sh` and `setup_hf_venv.sh` refuse to download if fewer than `MIN_FREE_GB` (30) would be left. The lab disk is shared and nearly full.
- System `python3` (3.6.8) is enough for the runner. HF needs the uv Python 3.12 or a `module load` in that shell only (never `module save`).
- Full steps: `docs/HPC_WEB_RUN.md`. Design: `docs/GEMMA4.md`.
