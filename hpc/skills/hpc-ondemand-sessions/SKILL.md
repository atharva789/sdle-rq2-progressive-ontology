---
name: hpc-ondemand-sessions
description: Safely start, monitor, and stop the Ollama server GPU session and the Code Server CPU client session on CWRU Pioneer OnDemand for axg1395/rxf131, with time-window and load pre-flight checks, exact form values derived from the 2026-11-19 recon, and teardown. Use whenever a Pioneer OOD session is about to be launched, checked, or ended.
---

# Pioneer OnDemand sessions: Ollama server + Code Server client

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

Read `hpc-safety-rules` first. Values come from the 2026-11-19 read-only recon (quoted where it matters; raw output is omitted from this public repo). **Nothing launches until Atharva has approved the plan for that night.**

> **RESOLVED 2026-11-20 (Option C: Unsloth Gemma 3 HF builds on 0.13.5 + symlinked model store; see boxes above). Historical BLOCKER (2026-11-19):** the shared rxf131 Ollama Server app ships **Ollama 0.13.5** (`Listening on … (version 0.13.5)`). Gemma 4 needs **≥ 0.20.0**, and older versions return `412 … requires a newer version of Ollama`. It also stores models in **`/home/axg1395/.ollama/models`**. Do not use it for Gemma 4 until Atharva chooses a path (research.md §9.4: A = maintainer updates the image, B = user-space Ollama ≥ 0.20 in ALLOWED_DIR, C = a different model).

## Pre-flight (all must pass; log the results on the agent box)
1. **Clock:** now_et is within 18:30–06:30. A big request (≥ 2 GPU or ≥ 64 GB) needs 21:00 ≤ now ≤ 03:00. `HOURS = min(planned, floor(hours until 06:00 ET))`. If HOURS < 1, don't launch. The form sends `--time=0-<HOURS>` (whole hours).
2. **No duplicates:** `squeue --me` is empty, and there are no Running/Queued cards.
3. **Quota:** `q rxf131`. /home must be < 97% used (it was 1.137T/1.2T = 94.75% on 11/19, so **don't add anything to $HOME**). CSE_MSE_RXF131 free must be ≥ planned model bytes + 5 GB (11/19: ~0.5 TB). `quota -s` doesn't work on Pioneer.
4. **Load:** `sinfo -N -p gpu -O NodeHost:12,Features:22,Gres:22,GresUsed:28,CPUsState:16,Memory:10,AllocMem:10,StateLong:12`.
   free_gpu2v100 = Σ over gput057–062 of (2 − used). gpu_pending = `squeue -h -p gpu -t PD | wc -l`.
   - free ≥ 1 → go.
   - free = 0, pending ≤ 100 → you may submit, and cancel if still PENDING after 20 min.
   - free = 0, pending > 100 → don't launch. Re-check every ≥ 10 min (max 3 times), then report. On 11/19 all 12 GPUs were held by 2.5–10-day jobs (usernames, job IDs, and node-to-job mappings omitted), so expect this often.
   - Feature fallback (gpu4v100) only with Atharva's OK. Before choosing it, confirm the target node has free CPUs/RAM (11/19: only gput056 up, `17/7/0/24`, AllocMem 163840/191000).
5. **CPU/memory coupling:** memory ≤ cores × MaxMemPerCPU (gpu 10 GB, batch 6 GB). Otherwise Slurm silently adds CPUs.
6. **Dry run (if CLI use is approved):** `sbatch --test-only -A rxf131 -p gpu -C gpu2v100 --gres=gpu:1 -c 4 --mem=32G -t 3:00:00 --wrap=true` reports an estimated start and submits nothing.
7. **Approval:** show Atharva the exact form values below.

## Session A: Ollama server, recommended fill (rxf131 app `batch_connect/usr/rxf131/ollama`, once the blocker is resolved)
| Field | Default | **Set to** | Fallback (needs OK) | Why |
|---|---|---|---|---|
| Account | rxf131 | **rxf131** | rxf131 | — |
| Partition | pioneer-gpu | **pioneer-gpu** (`gpu`) | pioneer-gpu | — |
| Node Features | gpu2v100 | **gpup100 (4B) / gpul40s (27B + judge)** — approved 2026-11-20 | gpu4v100 | Atharva's rule; gpu4v100 VRAM STILL UNVERIFIED, so e4b only until `nvidia-smi` shows 32 GB |
| Number of hours | 4 | **3** (≤ hours to 06:00) | 3 | first run = pull + 2 models + CQs (estimate) |
| Cores | 18 | **4** | **3** | inference is GPU-bound; 4 × 10 GB ≥ 32 GB satisfies MaxMemPerCPU |
| Memory (GB) | 128 | **32** | **24** | ≥ the largest model file (31b q4 = 20 GB) + headroom; the Nov 13 idle server used 0.84 GB RSS; 24 GB fits gput056's free RAM |
| GPUs | 2 | **1** | **1** | one 32 GB V100 holds e4b (6.6 GB) or 31b q4 (20 GB) + 4096-ctx KV; Nov 13's 2 GPUs sat idle |
| ML library | Torch/Darknet | Torch (→ `apt_gpu-pt.sif`) | same | the image used Nov 13 |
| Email on start | checked | **unchecked** | unchecked | — |
Never: 2+ GPUs without OK, ≥ 64 GB outside 21:00–03:00, blank fields, hours past 06:00.

## Session A′: if Atharva picks option B (user-space Ollama ≥ 0.20)
Use the **system Code Server** with Node Type **gpu** (it hard-codes `--gpus-per-node 1`). Account rxf131, Working Directory ALLOWED_DIR, Cores **4**, Memory **32**, GPU 1, Duration **3**. The Node Features value for gpu2v100 in this form is **STILL UNVERIFIED** (its default is icosa192gb|icosa256gb, which would not match gpu nodes); look at the dropdown before launching. Then follow `hpc-ollama-client` §B (Ollama on 127.0.0.1, client in the same job). Session B is not needed.

## Session B: Code Server client (system app `batch_connect/sys/codeserver`)
| Field | Default | **Set to** | Why |
|---|---|---|---|
| Slurm Account | (empty) | **rxf131** | — |
| Working Directory | $HOME | **/home/axg1395/CSE_MSE_RXF131/cradle-members/mds3/axg1395** | keep work in ALLOWED_DIR |
| Version | 4.22.1 | 4.22.1 | — |
| Node Type | batch | **batch** | CPU partition (`batch* … Default=YES`) |
| Node Features | icosa192gb\|icosa256gb | leave | 20 such nodes idle on 11/19 |
| Memory | 4 | **6** | = 1 core × batch MaxMemPerCPU 6144; never 0 (all memory); blank = 8 |
| Cores | 1 | **1** | never blank (blank = 28) |
| GPU | 0 | **0** | — |
| Duration | 2 | **= Session A remaining hours** | — |
| Extra Slurm flags | — | empty | — |
If the **rxf131** Code Server must be used instead: Partition → **pioneer-cpu**, GPUs **2 → 0**, Features → a CPU feature, Cores 12 → **1**, Memory 32 → **6**, Hours ≤ Session A.
**Risk:** both Code Servers run `--auth=none` (system: `--bind-addr="0.0.0.0:${port}"`; rxf131: `--host="${host}"`). Any cluster user who finds the port gets a shell as axg1395. Keep the session short and never share the URL. The system app also writes `$HOME/.local/pioneer/share/code-server` (app-owned).

## Monitoring
- Cards go Queued → Starting → Running → Completed. Poll the card or `squeue --me -o "%.10i %.30j %.2t %.10M %.10l %R"` **no more than once every 60 s**.
- Queued > 20 min: run `scontrol show job <id>`. `AssocMax*`/`QOSMax*`/`ReqNodeNotAvail` → cancel and report. `Resources`/`Priority` → wait per the pre-flight, or cancel.
- Running: read (only) `~/ondemand/data/sys/dashboard/batch_connect/usr/rxf131/ollama/output/<sid>/output.log`. Check its `OLLAMA_MODELS:` and `Listening on <ip>:<port> (version …)` lines before anything else. **OLLAMA_MODELS will print `/home/axg1395/.ollama/models`; that is expected ONLY because it is the approved symlink. Run `readlink -f ~/.ollama/models` — if it does not resolve into `.../cradle-members/mds3/axg1395/ollama-models`, stop the session; don't pull.** Version 0.13.5 is expected (Unsloth Gemma 3 HF tags work on it).
- `connection.yml` holds host/port (mode 600).

## Stop / teardown (immediately when work ends or fails; never rely on the walltime)
1. Client finishes; unload models (`hpc-ollama-client` §7).
2. Stop Session B, then A, in My Interactive Sessions. The button is **Delete** unless Pioneer enabled Cancel (STILL UNVERIFIED). Either way the job must end. OOD's `clean.sh` doesn't run at walltime.
3. `squeue --me` must be empty. If not: `scancel <exact own jobid>`, wait 60 s, re-check, then `sacct -j <id> -o JobID,State,Elapsed,MaxRSS,AllocTRES%50`.
4. Log job IDs, start/end ET, AllocTRES, and MaxRSS (to right-size next time; Nov 13 = 0.84 GB of 128 GB).
5. Never delete OOD staging dirs (app-owned).

## Failure playbook
| Symptom | Likely cause | Action |
|---|---|---|
| "Failed to Stage the template" | rxf131 /home quota full (it was at 94.75% on 11/19) | stop; report; never delete others' files |
| Card Completed, no Connect | OOM/TIMEOUT | check State with `sacct -j`; read output.log; report |
| "Host … not specified in allowlist" | wrong shell URL | use `/pun/sys/shell/ssh/pioneer.case.edu` |
| Proxy error / blank page | OOD PUN | Help › Restart Web Server, then a private window (CWRU-documented) |
| SSO/Duo expired | auth timeout | stop acting; ask Atharva; jobs keep running until walltime |
| `pull … 412 requires a newer version` | Ollama < 0.20 | stop; this is the known blocker |
| `ollama ps` shows CPU | wrong GPU or driver | stop; report |
| Walltime approaching | — | stop at T-10 min |
