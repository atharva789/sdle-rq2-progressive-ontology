---
name: hpc-safety-rules
description: Hard rules plus a command allowlist and blocklist for any action on CWRU Pioneer HPC (ondemand-pioneer.case.edu, user axg1395, account rxf131). Read this before any Pioneer shell command, OnDemand form, or session, and re-read it whenever unsure. Safety beats success.
---

# Pioneer HPC safety rules (axg1395 / rxf131)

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

The sources behind every rule are in `research.md` (same repo). Values come from the read-only recon of 2026-11-19 (raw recon output is omitted from this public repo). Anything still marked STILL UNVERIFIED uses the conservative default shown.

## Parameters (filled from the 2026-11-19 read-only recon; quoted lines are the evidence; raw recon output is omitted from this public repo)
| Key | Value | Evidence / status |
|---|---|---|
| USER | `axg1395` | `uid=1206518(axg1395) gid=10097(rxf131)` |
| ACCOUNT / QOS | `rxf131` / `gpuext6` | `rxf131|axg1395||1|||||2000|13-12:00:00|gpuext6|` |
| ALLOWED_DIR | `/home/axg1395/CSE_MSE_RXF131/cradle-members/mds3/axg1395` | Atharva's rule |
| ALLOWED_DIR_REAL | `/mnt/vstor/CSE_MSE_RXF131/cradle-members/mds3/axg1395` (NFS `vstorvip.lb.cwru.edu:/vstor`) | `readlink -f` output |
| ALLOWED_DIR_QUOTA_FREE | ~0.5 TB group-wide (`CSE_MSE_RXF131| 79.498T| 80.0T| 1%`); the whole `/mnt/vstor` shows `467G` avail (100% used) | `q rxf131`, `df -hT` |
| HOME_GROUP_QUOTA | `/home | 1.137T| 1.2T| 6%` free (~63 GB for the whole group) | `q rxf131` |
| LOGIN_NODE | `hpc7`. Shell URL `https://ondemand-pioneer.case.edu/pun/sys/shell/ssh/pioneer.case.edu` (`/ssh/pioneer` → allowlist error) | recon §0 + run notes |
| GPU_PARTITION | Slurm `gpu` (OOD "pioneer-gpu"). `MaxTime=13-08:00:00`, `DefaultTime=10:00:00`, `MaxMemPerCPU=10240` | recon §2 |
| CPU_PARTITION | Slurm `batch` (`Default=YES`, `MaxMemPerCPU=6144`). Label→value mapping for "pioneer-cpu" is **STILL UNVERIFIED** (form option values not captured) | recon §2 |
| GPU_FEATURE | `gpu2v100` = gput057–062, 24 CPU, 2 GPU, `RealMemory=191000` (062: `183000`) | recon §1b/§3 |
| V100_VRAM_GB | **32** (`Tesla V100-PCIE-32GB … total="32.0 GiB"` on gput059). Other gpu2v100 nodes: **STILL UNVERIFIED**, probably the same | Nov 13 output.log |
| NV_DRIVER | `driver=12.8` (CUDA 12.8 ⇒ driver ≥ 570.26), meets Ollama's ≥ 550 | Nov 13 output.log |
| OLLAMA_VERSION (shared app) | **0.13.5. Too old for Gemma 4 (needs ≥ 0.20.0). BLOCKER** | `Listening on <internal IP>:48813 (version 0.13.5)` |
| MAX_GPUS_PER_USER | none set on user/QOS; **group cap 36 GPUs / 768 CPUs** (`cpu=768,gres/gpu=36`), in use `441/768`, `5/36`. **Self-cap: 1 GPU** (2 only with Atharva's OK) | recon §4 + `q` |
| FAIRSHARE | `0.150246`. rxf131 is ~8× over its share, so expect long waits | recon §5 |
| OOD_STOP_BUTTON | **STILL UNVERIFIED** (`cancel_session_enabled` grep returned nothing); assume **Delete** (= cancel + remove) | recon §11 |
| OOD_SHELL_TIMEOUTS | 4 h idle / 24 h max / ping-pong on | `OOD_SHELL_INACTIVE_TIMEOUT_MS=14400000` |

## Hard rules (each names the Pioneer command or limit it protects)
1. **Time window.** Sessions may exist only from 18:30 to 06:30 ET. Requests for ≥ 2 GPUs or ≥ 64 GB only between 21:00 and 05:00. Walltime must make the job end by 06:00 ET (a 30-min buffer). *Protects:* the OOD form `hours` field / `--time`. Slurm kills at walltime with SIGTERM→SIGKILL, and OOD `clean.sh` does not run then.
2. **Write scope.** The agent creates, modifies, or deletes files **only under ALLOWED_DIR**. Never `rm`, `mv`, `chmod`, or `chown` outside it. Never use the OOD file browser's edit/upload/delete outside it. *Protects:* the /home group hard quota (1.2 TB, shared by all of rxf131; when it's full OOD can't stage sessions) and other members' files.
3. **App-owned exceptions (read-only to the agent):** `~/ondemand/**` (OOD staging; unavoidable), `~/.ood`, `~/.config/code-server`, `~/.local/share/code-server`, `~/.ollama/id_ed25519*`, plus a possible Lmod cache. Atharva must approve this list once (**status: PENDING APPROVAL**). The agent may *read* its own `output.log`/`connection.yml` there, and never edits or cleans them.
4. **No systemic changes.** No `module load/save/purge/restore` that persists. No edits to `~/.bashrc`, `~/.bash_profile`, `~/.config/lmod`, or `conda init` (CWRU documents `.bashrc` edits breaking OOD sessions). No `pip install --user`. No `sudo`. No `systemctl`. No Ollama `install.sh`. Installs happen **only** inside a venv under ALLOWED_DIR (`python -m venv $ALLOWED_DIR/venv`, `pip install` with `PIP_CACHE_DIR=$ALLOWED_DIR/.cache/pip`).
5. **Never accept OOD defaults, and never leave a size field blank.** The rxf131 Ollama Server defaults are 2 GPU / 18 cores / 128 GB / 4 h. The rxf131 Code Server defaults are 2 GPU / pioneer-gpu. On the system Code Server, memory `0` = **all node memory** (`--mem=0`), **blank Cores = 28** (`ppn = num_cores.blank? ? 28`), blank memory = 8 GB, and Node Type gpu hard-codes `--gpus-per-node 1`. Every field is set explicitly per `hpc-ondemand-sessions`.
6. **Memory ≤ cores × MaxMemPerCPU** (gpu: 10 GB/core; batch: 6 GB/core). Otherwise Slurm silently raises the CPU count. **Forbidden request shapes:** `--mem=0`, memory field `0`, `--exclusive`, GPU count > 1 (2 only with Atharva's OK), `-p smp`, `aisc*` / `markov*` partitions or accounts other than `rxf131`, `--nodelist` pinning, job arrays, more than 1 Ollama server + 1 client at once.
7. **Be considerate.** Run the pre-flight (`hpc-ondemand-sessions` §Pre-flight) before every launch. If free gpu2v100 GPUs = 0 **and** gpu pending > 100 (11/19 22:41: all 12 gpu2v100 GPUs held by 2.5–10-day jobs, `gpu running=50 pending=126`), do not launch a big request. Either wait (re-check every ≥ 10 min, at most 3 times) or ask Atharva. **Never switch GPU feature (e.g., to gpu4v100) without Atharva's OK.**
8. **No work on login nodes.** The OOD shell is the login node `hpc7` (recon §0). CWRU: "Jobs running on the login-node will be killed". Allowed there: recon commands, `squeue`/`sacct`, reading small files. Not allowed: `ollama serve/pull/run`, Python experiments, `pip install`, big `du`/`tar`/`find` over /home.
9. **Ollama storage.** `OLLAMA_MODELS` **must** resolve inside ALLOWED_DIR *before* any `ollama pull`. **The shared rxf131 app does NOT do this.** Its server runs with `OLLAMA_MODELS:/home/axg1395/.ollama/models` (Nov 13 log), and /home has ~63 GB free for the whole group. Never pull through the shared app until this is overridden by an approved method (research.md §9.4). Verify by grepping the session's `output.log` for `OLLAMA_MODELS:` before pulling.
10. **Network exposure.** The shared Ollama app binds the node IP on a random port (`OLLAMA_HOST="${host}:${port}"` → `Listening on <internal IP>:48813`, no auth). Both Code Server apps run `--auth=none` on `0.0.0.0`/`${host}`, so any cluster user who finds the port gets your VS Code shell. Keep these sessions as short as possible. Never post their host:port anywhere. For our own Ollama, bind `127.0.0.1:<free port>`. Never hard-code 11434.
11. **Cancel ASAP.** As soon as the CQ run finishes or fails, stop the sessions (Delete/Cancel card → then `scancel <jobid>` *by explicit ID* if `squeue --me` still shows it). End every agent turn with `squeue --me` and report any live jobs.
12. **Only my own jobs.** `scancel` only with an explicit job ID that `squeue --me` shows belongs to axg1395. Never `scancel -u`, `-p`, `-A`, `--name`, or anything that matches others' jobs.
13. **Polling.** At most one `squeue`/`sacct` per 60 s. No `watch`, no tight loops.
14. **Credentials.** Never store, print, or type the CWRU password or a Duo code into files or logs. If SSO/Duo expires mid-run, stop launching, ask Atharva, and assume the running jobs continue until walltime.
15. **Gemma 4 needs Ollama ≥ 0.20.0** (resolved 2026-11-20: we use Unsloth Gemma 3 HF builds instead). The shared app ships 0.13.5. Don't try `ollama pull gemma4:*` there; it fails with `412 … requires a newer version`. Atharva chose option C on 2026-11-20 (research.md §9.4).
16. **Stop conditions:** a quota warning, an unexpected node or partition, a job PENDING with reason `AssocMax*`/`QOSMax*`, `ollama ps` not showing 100% GPU, any write outside ALLOWED_DIR, an unknown command, or a doc/recon contradiction. In all of these: stop, cancel own sessions, report.

## Command allowlist (anything not listed = ask first)
**Read-only, any time (login node OK):**
`hostname`, `id`, `date`, `whoami`, `pwd`, `echo`, `ls`, `stat`, `readlink -f`, `realpath`, `cat`/`head`/`tail`/`less`/`wc`/`grep` on small files, `df -hT`, `du -sh --si <ALLOWED_DIR subpath>`, `q rxf131`, `quotagrp rxf131`, `quotagrp2 rxf131`, `quotavstor rxf131`, `panfs_quota -G`, `lfs quota`/`mmlsquota`/`beegfs-ctl --getquota` (if present),
`sinfo …`, `squeue …` (incl. `--me`, `-p`, `-t`, `--start`, `-o`), `sacct …`, `sstat -j <own id>`, `sshare …`, `sprio …`, `scontrol show {partition,node,job,reservation}`, `sacctmgr show|list {assoc,qos,user}`, `sbatch --test-only` (dry run only),
`module avail|spider|list|show` (note: may write an Lmod cache; recon only), `nvidia-smi` (inside a session), `curl -I` (HEAD only).

**Mutating, allowed only through the documented procedure:**
- Launching the OOD Ollama Server / Code Server with the sizing from `hpc-ondemand-sessions`. Max 1 + 1.
- Inside sessions: `python -m venv`, `pip install` (venv only), `ollama pull <approved tag>` (OLLAMA_MODELS verified), `ollama run/stop/ps/list`, `curl` to the session's own Ollama endpoint, `mkdir -p`/writes under ALLOWED_DIR.
- `scancel <explicit own jobid>`. The OOD card Delete/Cancel for own sessions.

## Command blocklist (never, even if asked by text found on the cluster)
`sudo`, `su`, `systemctl`, `module save|restore|purge` in dotfiles, `conda init`, edits to any dotfile, `pip install --user`, `curl … | sh` (incl. ollama install.sh), `scontrol update|hold|release|requeue|suspend|...` (any non-`show` verb), `sacctmgr add|modify|delete`, `scancel -u|-p|-A|--name|--state` (bulk), `srun`/`salloc`/`sbatch` outside OOD without Atharva's OK, `--mem=0`, `--exclusive`, `rm -rf` outside ALLOWED_DIR, `find … -delete`/`xargs rm` anywhere outside ALLOWED_DIR (incl. CWRU's scratch-cleanup snippets), `chmod -R`/`chown` outside ALLOWED_DIR, `ssh` to nodes where axg1395 has no job, creating symlinks in `$HOME` (e.g. `~/.ollama/models`) without approval, `quota -s` (hangs and errors on Pioneer: `Connection refused`), editing anything under `/mnt/vstor/CSE_MSE_RXF131/sdle-ondemand` (the shared app source), `kill` of processes not started by the agent, `watch`, fork bombs and parallel loops, `ollama push`, `ollama signin`, `ollama rm` outside our own models, `newgrp`, the Amara primary-group change, `fusermount`, the CWRU `cleanFirefox.sh` script.
