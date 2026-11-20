---
name: hpc-ollama-client
description: Connect to an Ollama server on CWRU Pioneer, pull Gemma 4 models only into the allowed project directory, run the RQ2 CQ batch with timeouts, resumable output and guaranteed cleanup. Covers the shared rxf131 Ollama app (Ollama 0.13.5, too old for Gemma 4) and the user-space Ollama ≥ 0.20 path. Use after hpc-ondemand-sessions has a Running session for axg1395.
---

# Ollama client on Pioneer (Gemma 4 E4B / 31B)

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
Approved tags (CONFIRM with Atharva): `gemma4:e4b-it-q4_K_M` (6.6 GB) and `gemma4:31b-it-q4_K_M` (20 GB) ([ollama.com/library/gemma4/tags](https://ollama.com/library/gemma4/tags)).
```
ollama list | grep -q '^gemma4:e4b-it-q4_K_M' || timeout 45m ollama pull gemma4:e4b-it-q4_K_M
```
Pull from inside the job, never on the login node. If compute nodes have no internet, stop and ask. One model at a time. Never `push` or `signin`.

## 2. Warm-up and GPU check
```
curl -s --max-time 600 $OLLAMA_URL/api/generate -d '{"model":"gemma4:e4b-it-q4_K_M","prompt":"ok","stream":false,"options":{"num_ctx":4096}}'
ollama ps        # PROCESSOR must be 100% GPU
nvidia-smi --query-gpu=name,memory.used,memory.total --format=csv
```
Keep `num_ctx` explicit (4096). Keep 1 request in flight.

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

## 4. Model switch (E4B → 31B)
`ollama stop gemma4:e4b-it-q4_K_M`, then pull and warm up 31B. `ollama ps` must show one model at 100% GPU. 20 GB on a 32 GB V100 leaves room for the 4096-ctx KV cache, so 1 GPU is enough. If it shows CPU offload, stop and report. Don't relaunch with 2 GPUs without OK.

## 5. Cleanup (always)
1. `ollama stop <model>`; `ollama ps` is empty. For path B: `kill $(cat results/ollama_serve_$SLURM_JOB_ID.pid)`. That is the only process we may kill.
2. Download results via the OOD file browser (read-only on the cluster side) into the repo on the agent box.
3. `hpc-ondemand-sessions` › Stop. `squeue --me` is empty.
4. Keep the models in `ollama-models/` unless Atharva says otherwise. Delete only there (`ollama rm` with OLLAMA_MODELS set).
5. Report: tags and digests, Ollama version, CQs ok/failed, job IDs, elapsed, MaxRSS, VRAM used.
