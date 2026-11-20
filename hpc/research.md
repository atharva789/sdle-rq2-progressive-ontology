# Pioneer HPC research for the SDLE RQ2 agent (Ollama + Gemma on CWRU Pioneer)

Prepared 2026-11-19, ~10:30 PM ET. Web-only research. **The research itself did not log in to, or touch, the cluster.**
The OnDemand forms were also observed read-only; those facts are cited as [OBS]. The raw observation notes are omitted from this public repo.
Every claim has a link. Pioneer-specific facts observed read-only on 2026-11-19 ~22:41 ET are cited as [RECON], with the observed line quoted. The raw recon transcript is omitted from this public repo to avoid publishing other users' job details. Anything still not confirmed is marked **STILL UNVERIFIED** with the reason, and is listed in §7.

Owner: Atharva Gupta (CaseID `axg1395`), Slurm account `rxf131`.
Allowed read/write root (ALLOWED_DIR): `/home/axg1395/CSE_MSE_RXF131/cradle-members/mds3/axg1395`.

---

## 0. TL;DR: the 12 facts that shape every rule

1. **The Slurm partitions open to rxf131 are `batch` (the default), `gpu`, `smp`, and `amd`. GPU types are node *features* selected with `-C`.** `gpu2v100` = gput[057-062], each with 24 CPUs, 2 GPUs, and 183000–191000 MB RAM ([R-VIEW], [CWRU-INTERACTIVE], [RECON] `gpu up 13-08:00:00 4 mix 24 183000+ gpu2v100 gpu:2(S:0-1)`). There is also a partition named `sdle`, but rxf131 can't use it (`AllowAccounts=arc_staff,sdle-fac`). "pioneer-gpu" has the form value `gpu` ([OBS]). The script's `if [ "$ntype" = "gpu" ]` confirms the raw partition name is passed through ([RECON] §10). "pioneer-cpu" is **STILL UNVERIFIED** as `batch`: the form's option values weren't captured, but `batch` is the only default CPU partition (`batch* … Default=YES`).
2. **gpu2v100 is fully booked by long jobs.** At 22:41 ET, all 6 nodes had all GPUs allocated ([RECON] §1b: `gput057 … gpu:(null):2(IDX:0-1)` … `gput062 … gpu:(null):2(IDX:0-1)`). The holders include 2.5–10-day jobs and a 6-day array (usernames, job IDs, and node-to-job mappings omitted). The gpu queue had `running=50 pending=126`. Three of the four gpu4v100 nodes are drained (`gput053 drain-node-notresponding`, `gput054 maintenance`).
3. **The shared rxf131 apps default to large requests.** The Ollama Server form defaults are 2 GPUs, 18 cores, 128 GB, and 4 h. The last real run (Nov 13) used exactly that, idled for 4 h, and was killed at the time limit with **MaxRSS 0.84 GB** ([RECON] §12: `4241988 … billing=18,cpu=18,gres/gpu=2,mem=128G … TIMEOUT 04:00:02`, `4241988.bat+ … 844428K`). On the system Code Server, memory `0` means all node memory, and an empty Cores box means **28 cores** (`ppn = num_cores.blank? ? 28`) ([RECON] §10, [SLURM-SBATCH]).
4. **OnDemand always writes to `$HOME/ondemand/data/sys/dashboard/batch_connect/...`**, which is outside ALLOWED_DIR ([CWRU-OOD], [OOD-TEMPLATE]). This cannot be avoided when using OnDemand, so it needs Atharva's explicit exception (§2.6).
5. **Quota is nearly full in both places.** /home for rxf131 is at `/home | 1.137T| 1.2T| 6%` free (~63 GB left for the whole group). The vstor allocation is at `CSE_MSE_RXF131| 79.498T| 80.0T| 1%`, and the whole `/mnt/vstor` filesystem shows `73T 73T 467G 100%` ([RECON] §8). When the /home hard quota is hit, the whole group can't write and OnDemand can't stage sessions ([CWRU-STORAGE], [CWRU-OOD]).
6. **The shared Ollama app stores models in $HOME.** Its log shows `OLLAMA_MODELS:/home/axg1395/.ollama/models` ([RECON] §12). The app sets only `OLLAMA_HOST` (`run.sh --env OLLAMA_HOST=$OLLAMA_HOST`), so models land in /home unless overridden ([OLLAMA-FAQ]). That /home has ~63 GB free for the whole group. gemma4:31b q4_K_M is ~20 GB and e4b ~6.6–9.6 GB ([OLLAMA-GEMMA4]).
7. **The Ollama server is reachable cluster-wide with no auth.** The app sets `OLLAMA_HOST="${host}:${port}"` with `port=$(find_port ${host})`. The log shows `Listening on <internal IP>:48813 (version 0.13.5)` ([RECON] §10/§12). So it uses a random port (no 11434 collisions), but it is bound to the node's cluster IP. Both Code Server apps also run `--auth=none` on `0.0.0.0`/`${host}` ([RECON] §10). Anyone on the cluster network who finds the port gets an Ollama API or a VS Code shell running as axg1395 ([OLLAMA-FAQ], [OOD-TEMPLATE]).
8. **The GPU is fine, but the Ollama version is a blocker.** The log shows `description="Tesla V100-PCIE-32GB" … compute=7.0 … driver=12.8 … total="32.0 GiB"` on gput059 ([RECON] §12). CUDA 12.8 implies driver ≥ 570.26 ([NV-CUDA-RN]), which meets Ollama's ≥ 550 ([OLLAMA-GPU]). **But the container's Ollama is `version 0.13.5`, and Gemma 4 needs Ollama ≥ 0.20.0** ([OLLAMA-020], [OLLAMA-ISSUE-15236]). Older versions return `412: The model you are attempting to pull requires a newer version of Ollama`. **The shared app cannot run Gemma 4 as-is.**
9. **No jobs on login nodes; jobs found running there "will be killed"** ([CWRU-JOBSCHED], [CWRU-AUP]). The OOD shell is the login node `hpc7` ([RECON] §0). Use the shell URL `/pun/sys/shell/ssh/pioneer.case.edu`; `/ssh/pioneer` fails with an allowlist error (run notes).
10. **Walltime kill:** Slurm sends SIGTERM, then SIGKILL after `KillWait` ([SLURM-SBATCH]). OOD's `clean.sh` does **not** run when the walltime is hit ([OOD-TEMPLATE]). Cleanup has to happen before the deadline.
11. **Delete and Cancel in OnDemand:** if the site leaves `cancel_session_enabled` off (the default), the active card only shows **Delete**, which ends the job *and* removes the card ([OOD-DYML]). **STILL UNVERIFIED on Pioneer:** `grep cancel_session_enabled /etc/ood/config/ondemand.d/` returned nothing (unset or unreadable). Check the button on the first running card. Always confirm afterwards with `squeue --me`.
12. **Pioneer's OOD shell timeouts are long:** `OOD_SHELL_INACTIVE_TIMEOUT_MS=14400000` (4 h idle), `OOD_SHELL_MAX_DURATION_MS=86400000` (24 h), `OOD_SHELL_PING_PONG=true` ([RECON] §11, [OOD-CUSTOM]). A forgotten shell tab stays open. Long work still belongs in a Slurm job, not the login shell.

---

## 1. Slurm on Pioneer

### 1.1 Commands (generic semantics, Pioneer usage)
| Command | Class | Notes / Pioneer usage |
|---|---|---|
| `sinfo` (`-s`, `-N`, `-R`, `-o`, `-O`) | read-only | Shows partition and node state. `-R` lists why nodes are down or drained ([SLURM-SINFO]). CWRU suggests `sinfo -O nodehost,features \| grep <feature>` and its own `si` wrapper ([CWRU-RESVIEW]). |
| `squeue` (`--me`, `-u`, `-p`, `-t`, `--start`, `-o`) | read-only | CWRU shows `squeue -u <caseid> -o "%.9i %.9P %.8j %.8u %.2t %.10M %.6D %S %e"` for start and end times ([CWRU-MONITOR]). Poll gently; tight loops "hammer the scheduler" ([SBU-CONDUCT], [TACC-CONDUCT]). |
| `sacct` | read-only | Use `sacct -X -o JobID,JobName,State,ExitCode,Elapsed,MaxRSS,ReqMem -j <id>` ([CWRU-SACCT]). CWRU diagnoses OOD blank pages with sacct (TIMEOUT / OUT_OF_MEMORY) ([CWRU-OOD]). |
| `sstat -j <id>` | read-only | Live stats for your own running steps ([SLURM-SSTAT]). |
| `sshare -l -U` / `sshare -A rxf131` | read-only | Shows fair-share (`FairShare`, `LevelFS`) ([SLURM-SSHARE], [SLURM-FAIRTREE]). |
| `sprio -l -u axg1395` | read-only | Priority factors of pending jobs ([SLURM-SPRIO]). |
| `scontrol show partition|node|job` | read-only **only with `show`** | CWRU uses `scontrol show node \| egrep "(NodeName\|AvailableFeatures)"` and `scontrol show job <id>` for pending reasons ([CWRU-RESVIEW], [CWRU-MONITOR]). All other `scontrol` verbs are mutating and blacklisted. |
| `sacctmgr show assoc|qos` | read-only **only with `show`/`list`** | QOS and association limits live in the Slurm DB ([SLURM-QOS], [SLURM-SACCTMGR]). `add/modify/delete` are blacklisted. |
| `sbatch --test-only` | read-only dry run | "Validate the batch script and return an estimate of when a job would be scheduled… No job is actually submitted." ([SLURM-SBATCH]) |
| `sbatch`, `salloc`, `srun` | **mutating** (allocates shared resources) | CWRU examples: `srun -p gpu -C gpu2v100 --gres=gpu:1 -n 1 -c 2 --time=1:00:00 --mem=5gb --pty /bin/bash` ([CWRU-INTERACTIVE]); `salloc -c 10 --mem=50g srun --pty /bin/bash` ([CWRU-JOBSCHED]). For this project these are reached only through OnDemand. |
| `scancel <jobid>` | **mutating, own jobs only** | CWRU documents `scancel -i <jobid>` (confirm first) and `scancel -u <caseid>` (cancels ALL your jobs) ([CWRU-MONITOR]). Use `scancel --me <id>`, which restricts to your own jobs ([SLURM-SCANCEL]). Never use bulk `-u` without approval. |

### 1.2 Requests
- `--time`: if it exceeds the partition limit the job may pend indefinitely. At the limit, tasks get SIGTERM, then SIGKILL after KillWait ([SLURM-SBATCH]). CWRU's maximum walltime is **320 h** ([CWRU-RESVIEW]). OOD Desktop/RStudio forms allow up to 60 h ([CWRU-OOD]).
- `--mem`: `--mem=0` is "a special case that grants the job access to all of the memory on each node" ([SLURM-SBATCH]). It is forbidden here.
- `--gres=gpu:N` with `-C <feature>`: CWRU says to use features such as `-C gpu2v100` to get an exact card ([CWRU-CLUSTER], [CWRU-INTERACTIVE]). Slurm sets `CUDA_VISIBLE_DEVICES` to the allocated GPUs ([SLURM-GRES]).
- `--exclusive` reserves the whole node ([SLURM-SBATCH], [CWRU-RESVIEW]). It is forbidden here.
- `--nice` lowers your own priority, a courtesy option ([SLURM-SBATCH]).
- **Pending because of limits:** CWRU says pending jobs often mean "you have violated the maximum resources … available to you as a guest or member" ([CWRU-FAQ-RUN]). Example reason: `AssocMaxWallDurationPerJobLimit` ([CWRU-JOBCTL]).

### 1.3 QOS and fair share
- QOS limits (MaxWall, MaxTRESPerUser, GrpTRES…) override association limits and are defined with sacctmgr ([SLURM-QOS], [SLURM-RESLIMITS]).
- Fair Tree ranks accounts and users by Level FS. View it with `sshare -l` ([SLURM-FAIRTREE]). The multifactor priority plugin combines age, fair-share, size, QOS, and partition ([SLURM-PRIOMF]).
- **Pioneer limits for axg1395/rxf131 ([RECON] §4–5):**
  - User association: `smaster2|rxf131|axg1395||1|||||2000|13-12:00:00|gpuext6|` (MaxSubmit 2000, MaxWall 13-12:00:00, QOS gpuext6).
  - Account: `smaster2|rxf131|||3|cpu=768,gres/gpu=36|||13-12:00:00|gpuext6`, a **group cap of 768 CPUs and 36 GPUs shared by all rxf131 members**. Current usage is `rxf131 | 441/768| 5/36| 15/2000`.
  - QOS: `gpuext6|0|||||||DenyOnLimit,OverPartQOS`. No per-user MaxTRESPU is printed. The gpu partition's QoS is `gpudef`, overridden by `OverPartQOS`.
  - Partition: `gpu … DefaultTime=10:00:00 … MaxTime=13-08:00:00 … DefMemPerCPU=1024 MaxMemPerCPU=10240`; `batch … MaxMemPerCPU=6144`.
  - **Consequence:** if a request has memory > cores × MaxMemPerCPU, Slurm silently raises the CPU count ([SLURM-SBATCH]). On gpu, keep memory ≤ 10 GB per core; on batch, ≤ 6 GB per core.
  - **No per-user GPU cap was found**. Only the group's 36 applies, so the self-cap in the skills is what actually limits us.
  - Fair share: `rxf131 axg1395 … FairShare 0.150246`. The account's EffectvUsage (0.0447) is ~8× its NormShares (0.0054), so expect **low priority and long waits**.
  - Reservation: `ReservationName=rxf131_a100 … Nodes=dgxt001 … TRES=cpu=32,gres/gpu=1 … Accounts=rxf131 State=ACTIVE` until 2027-10-29. A reserved DGX GPU exists for rxf131. Its GPU model and memory are **STILL UNVERIFIED** (name says A100), and so is whether it is free: dgxt001 shows `gpu:(null):8(IDX:0-7)` in use.

### 1.4 Etiquette (CWRU + peer centers)
- CWRU AUP: use resources "efficiently and responsibly", "Do not run jobs on the login nodes", and "adhere to job scheduling policies… wall-time limits, and efficient resource allocation". Violations can lead to suspension ([CWRU-AUP]).
- CWRU prefers batch jobs over interactive ones; interactive use is "more geared towards debugging" ([CWRU-CLUSTER]).
- Request only what you need. Don't leave GPUs idle. Cancel when done. Peer centers explicitly say AI agents and IDEs must be pointed at compute nodes, and you are responsible for everything they launch ([SBU-CONDUCT], [TACC-CONDUCT]).
- Avoid email notifications for many small jobs, because they congest the mail server ([CWRU-MONITOR]). One email per session is fine.

### 1.5 Checking cluster load
- Public resource view, refreshed every ~20 min, no login needed: [R-VIEW] (per CWRU, [CWRU-RESVIEW]). The 22:25 ET snapshot:

| Partition / feature | Nodes | CPUs/node | GPUs/node | Mem/node (MB) | GPUs in use/total |
|---|---|---|---|---|---|
| gpu / gpu2v100 | gput[057-059,062] | 24 | 2 | 183000+ | 12/12 |
| gpu / gpu2v100,rds | gput[060-061] | 24 | 2 | 191000 | 12/12 |
| gpu / gpu4v100 | gput[053-056] | 24 | 4 | 191000 | 2/16 |
| gpu / gpul40s | gput[063-071] | 48 | 4 | 251000 | 27/36 |
| gpu / gpu2h100 | gput[072-073] | 48 | 2 | 514000 | 4/4 |
| gpu / gpup100 | gput[034-044] | 20 | 2 | 191000 | 4/18 |
| batch* / icosa192gb | compt[291-326] | 40 | – | 191000 | – |

  The anomaly is resolved: per-node `sinfo -N` shows 6 gpu2v100 nodes × 2 GPUs = 12, all allocated at 22:41 ([RECON] §1b). The public page aggregates per feature prefix.
- On-cluster: `squeue -p gpu -t PD -h | wc -l`, `squeue -p gpu -t R -h | wc -l`, and the OOD "System Status" / "Group Compute Status" menus ([OBS]).

## 2. Open OnDemand internals (Pioneer runs OOD 4.2.5 per [OBS])

### 2.1 Interactive app (batch connect) lifecycle
- An app has `form.yml`, `submit.yml.erb`, and `template/` (`before.sh`, `script.sh`, `after.sh`, `clean.sh`) ([OOD-INTERACTIVE]).
- **At launch, `template/` is copied to `${HOME}/ondemand/data/sys/dashboard/batch_connect/<sys|dev|usr/...>/<app>/output/<session_id>/`, and the ERB files are rendered there** ([OOD-TEMPLATE]). CWRU confirms the path and gives an example log: `ondemand/data/sys/dashboard/batch_connect/sys/Jupyter-Tensorflow/output/<uuid>/output.log` ([CWRU-OOD]).
- The job script sources `before.sh`, forks `script.sh` and waits for it, sources `after.sh`, writes the connection file, waits, then sources `clean.sh`. **`clean.sh` does not run if walltime is hit** ([OOD-TEMPLATE]).
- The connection file defaults to `connection.yml` (`host`, `port`, `password`). The `timeout` option (empty by default) wraps `script.sh` in `timeout` ([OOD-BCOPTS]). `find_port` picks a free port in 2000–65535 ([OOD-TEMPLATE]).
- Reverse proxy: `/node/<host>/<port>/…` and `/rnode/<host>/<port>/…` ([OOD-VIEW]). CWRU documents building an `/rnode/` URL from `connection.yml` by hand ([CWRU-OOD]).
- The session card stays in "My Interactive Sessions" for a week for debugging ([OOD-VIEW]).
- **Delete vs Cancel:** with `cancel_session_enabled: false` (the default), "Active interactive sessions can only be deleted". When true, Cancel stops the job and keeps the card ([OOD-DYML], [NJIT-OOD]). Pioneer's setting is **STILL UNVERIFIED**: the grep of `/etc/ood/config/ondemand.d/` printed nothing ([RECON] §11). Check which button appears on the first running card.
- Failure modes CWRU documents: "Requested node configuration is not available" when form fields are inconsistent (for example, gpu partition without GPU count or type). "Failed to Stage the template" when the group quota is exceeded. A broken `~/.bashrc` (e.g., `conda init`) breaks sessions. Fix proxy errors by restarting the webserver from the Help menu ([CWRU-OOD]).

### 2.2 Shared apps (the rxf131 Ollama Server / Code Server)
- Peer-shared apps are deployed at `/var/www/ood/apps/usr/$USER/gateway/$APPNAME` ([OOD-SHARE]). On Pioneer: `gateway -> /mnt/vstor/CSE_MSE_RXF131/sdle-ondemand/pioneer` ([RECON] §10). The rxf131 Ollama app runs `run.sh --env OLLAMA_HOST=$OLLAMA_HOST ${nv} …/build_link/apt_${imgtyp}${ml_lib}.sif ollama serve` through Apptainer (`CMD: apptainer exec`). The ML-library field picks the image (`apt_gpu-pt.sif` for Torch). Its form.yml/submit.yml were not printed, so the exact Slurm flags are **STILL UNVERIFIED**. sacct shows the form values map 1:1 to `cpu=18,gres/gpu=2,mem=128G`.
- For reference, OSC's Ollama app lets the user pick `OLLAMA_MODELS` in the form ([OSC-OLLAMA-APP]). **The CWRU rxf131 app does not.** It inherits the default `/home/axg1395/.ollama/models` ([RECON] §12). `run.sh` (in `…/sdle-ondemand/pioneer/config/`) was not read, so whether host env vars pass into the container (Apptainer's default) or are cleaned is **STILL UNVERIFIED**.

### 2.3 Observed forms ([OBS])
- **Ollama Server (usr/rxf131/ollama):** Account (rxf131 …), Partition (pioneer-gpu = `gpu`, pioneer-cpu, aisc_short, markov_gpu, markov_cpu), Node Features (gpu2v100 default; others listed), hours 4, cores 18, memory GB 128, GPUs 2, ML library Torch/Darknet, email-on-start checked.
- **Code Server (usr/rxf131/codeserver):** same fields. Defaults: any-GPU features, 2 h, 12 cores, 32 GB, **2 GPUs**, pioneer-gpu.
- **Code Server (sys/codeserver):** Account text box, Working Directory (default `$HOME`), version, Node Type batch|gpu, features icosa192gb|icosa256gb, Memory default 4 (**0 = all memory**), cores 1, GPU 0, Duration 2 h (max 60), free-text extra Slurm flags.

### 2.4 Shell app and file browser
- The OOD shell timeouts are site-configurable ([OOD-CUSTOM]). On Pioneer they are 4 h idle and 24 h max, with ping-pong on ([RECON] §11).
- CWRU: Shell Access doesn't support visual access. Commands with progress bars can run slower in the OOD terminal ([CWRU-OOD]).
- The file browser ("Files > Home Directory") can view, edit, and upload ([CWRU-OOD]), so it is a write path too. Use it read-only.

### 2.5 Other app-owned writes outside ALLOWED_DIR
| Writer | Path | Source |
|---|---|---|
| OOD batch connect | `~/ondemand/data/sys/dashboard/batch_connect/...` | [OOD-TEMPLATE], [CWRU-OOD] |
| OOD user settings | file `.ood` (default `user_settings_file`, likely in `$HOME`) | [OOD-DYML] |
| code-server | `~/.config/code-server/config.yaml`, `~/.local/share/code-server` (XDG-respecting) | [CS-FAQ] |
| Lmod | may write a spider cache "into the user's account" if building it takes longer than `LMOD_SHORT_TIME`; `module save` writes `~/.config/lmod/` | [LMOD-CONFIG], [LMOD-USER] |
| Ollama | `OLLAMA_MODELS:/home/axg1395/.ollama/models` in the shared app ([RECON] §12). `~/.ollama` already exists (`drwxr-xr-x … /home/axg1395/.ollama`, 1.1 kB per `du`; the log says `total blobs: 6`, so `~/.ollama/models` may be a symlink: **STILL UNVERIFIED**, needs `ls -la ~/.ollama`) | [OLLAMA-FAQ], [RECON] |
| Slurm (via OOD) | job stdout/stderr `output.log` in the staged dir | [CWRU-OOD] |
| bash | `~/.bash_history` | standard bash behavior (**STILL UNVERIFIED**, not listed in recon) |
| system Code Server | `CODE_SERVER_DATAROOT="$HOME/.local/pioneer/share/code-server"` (`mkdir -p`) | [RECON] §10 |
| existing | `~/.config/code-server` (2024), `~/.local/share/code-server` (2025), `~/.cache` = **4.2 GB** already in /home | [RECON] §8 |

### 2.6 Conflict with the "write only inside ALLOWED_DIR" rule (proposal for Atharva)
OnDemand cannot run an interactive app without writing its staging directory under `$HOME/ondemand/` ([OOD-TEMPLATE], [CWRU-OOD]). Proposed handling:
1. **Classify as app-owned state.** The agent never creates, edits, or deletes anything there itself. It only *reads* `output.log` / `connection.yml` for its own sessions.
2. **Ask Atharva to approve this explicit exception list:** `~/ondemand/**` (OOD), `~/.ood` (OOD settings), `~/.config/code-server`, `~/.local/share/code-server` (only if the Code Server app doesn't redirect XDG dirs), and `~/.ollama/id_ed25519*` (only if the Ollama app creates it).
3. **Redirect what can be redirected:** `OLLAMA_MODELS`, `XDG_CACHE_HOME`, `PIP_CACHE_DIR`, `HF_HOME`, `TMPDIR`-style paths, and the venv all go under ALLOWED_DIR. Set the Code Server "Working Directory" to ALLOWED_DIR.
4. Never run `module save`, `conda init`, or anything else that edits dotfiles (CWRU documents `.bashrc` edits breaking OOD sessions, [CWRU-OOD]).

## 3. CWRU Pioneer specifics

### 3.1 Cluster and nodes
- Pioneer is the research cluster (`pioneer.case.edu`), RHEL 8/9, Slurm, Lmod modules ([CWRU-HOME], [CWRU-HW]). It has 233 nodes, 42 of them GPU (as of March 2026) ([CWRU-HW]).
- Partitions are `batch`, `smp`, and `gpu` (plus `amd`, `aisc`, `aiscii`) ([CWRU-JOBSCHED], [R-VIEW]). GPU features: gpup100, gpu2080, gpu4v100, gpu2v100, gpul40s, gpu2h100, gpu4090, dgx ([R-VIEW]).
- GPU2080, GPU2V100, and GPU4V100 nodes have local SSDs. Use `/tmp` (`$TMPDIR`) as fast scratch ([CWRU-RESVIEW], [CWRU-JOBSCHED]).
- **The V100s are 32 GB:** `Tesla V100-PCIE-32GB … total="32.0 GiB"` ×2 on gput059 ([RECON] §12). The other gpu2v100 nodes (057, 058, 060–062) are **STILL UNVERIFIED** but are probably the same SKU (same feature, same Gres). gpu4v100 VRAM is **STILL UNVERIFIED** (no session there). Node RAM: `RealMemory=191000` (057–061), `183000` (062).

### 3.2 Storage and quotas
- `/home`: group hard quota, 1.2 TB for members and 300 GB for guests. At the hard quota the whole group can't write. Check with `quotagrp <PI>` / `quotagrp2 <PI>` ([CWRU-STORAGE]). The quick check is `q <PI's caseID>` ([CWRU-QUOTA]).
- The storage is decimal-based, so use `du -h --si`. Snapshots may delay freeing space. Daily /home snapshots are under `~/.snapshot` ([CWRU-QUOTA]).
- `/scratch`: job workspace. `$PFSDIR` is per-job, with a 2 TB group quota, and files are auto-deleted after 14 days ([CWRU-STORAGE], [CWRU-QUOTA]).
- `/mnt/vstor/<SCHOOL_DEPT_PI>`: leased project space ([CWRU-QUOTA]). **Confirmed:** ALLOWED_DIR → `/mnt/vstor/CSE_MSE_RXF131/cradle-members/mds3/axg1395` on `vstorvip.lb.cwru.edu:/vstor nfs4 73T 73T 467G 100% /mnt/vstor`. The rxf131 lease is `"hard_limit": 80000000000000, "used_capacity_tb": 79.499` (~0.5 TB free). The dir currently holds 45 kB ([RECON] §8). `quota -s` failed (`Connection refused`, `.snapshot … Permission denied`), and `panfs_quota` doesn't exist. Use `q rxf131` / `quotavstor rxf131`.
- RDS can't be used actively by jobs ([CWRU-STORAGE]).
- CWRU says to keep caches out of home ("redirect singularity cache… clear ~/.cache") ([CWRU-QUOTA]).

### 3.3 Policies
- AUP: research and instruction only. No jobs on login nodes. No excessive strain. Follow quota policy. Credentials must not be shared ([CWRU-AUP]).
- Login nodes: "Jobs running on the login-node will be killed" ([CWRU-JOBSCHED]).
- Run jobs from scratch, not home. Heavy I/O in home hurts everyone ([CWRU-JOBSCHED]).
- Support: hpc-support@case.edu ([CWRU-AUP]).

### 3.4 Modules
- Use `module avail` / `module spider` to discover software ([CWRU-CLUSTER]). The OOD menu has a "Module Browser" ([OBS]). `module spider` can write a user cache ([LMOD-CONFIG]). `module save` writes `~/.config/lmod` ([LMOD-USER]), so it is blacklisted.
- No official CWRU Ollama module or guidance page was found. Ollama ships inside the rxf131 Apptainer image ([RECON] §10). `module spider ollama` is **STILL UNVERIFIED** because section 9 was opt-in and skipped.

### 3.5 Ollama on Pioneer
- Env vars: `OLLAMA_HOST` (default bind `127.0.0.1:11434`), `OLLAMA_MODELS`, `OLLAMA_KEEP_ALIVE` (default 5 min), `OLLAMA_CONTEXT_LENGTH` (default 4096), `OLLAMA_NUM_PARALLEL` (default 1, RAM scales with parallel × context), `OLLAMA_MAX_LOADED_MODELS` (default 3 × GPUs), `OLLAMA_MAX_QUEUE` (512), `OLLAMA_FLASH_ATTENTION`, `OLLAMA_KV_CACHE_TYPE` ([OLLAMA-FAQ]).
- Unload a model with `ollama stop <model>` or `keep_alive: 0` ([OLLAMA-FAQ]). `ollama ps` shows GPU/CPU placement ([OLLAMA-FAQ]).
- GPU: the V100 is compute capability 7.0 and supported. Driver ≥ 550 is required. Select GPUs with `CUDA_VISIBLE_DEVICES` ([OLLAMA-GPU]).
- The stock Linux install uses `sudo` and systemd ([OLLAMA-LINUX]), which is **forbidden here**. Use only the app's container binary, or a user-space tarball inside ALLOWED_DIR if Atharva approves.

### 3.6 Model sizes (ollama.com/library/gemma4 tags, [OLLAMA-GEMMA4])
| Tag | Size | Context | Fit on V100-16GB | Fit on V100-32GB |
|---|---|---|---|---|
| gemma4:e4b (= latest; 9.6 GB download per [GEMMA-OLLAMA]) | 6.6–9.5 GB | 128K | 1 GPU | 1 GPU |
| gemma4:e4b-it-q4_K_M | 6.6 GB | 128K | 1 GPU | 1 GPU |
| gemma4:e4b-it-qat | 6.1 GB | 128K | 1 GPU | 1 GPU |
| gemma4:e4b-it-q8_0 | 9.0 GB | 128K | 1 GPU | 1 GPU |
| gemma4:e4b-it-bf16 | 16 GB | 128K | no (≥16 GB + KV) | 1 GPU |
| gemma4:31b (default) | 19–20 GB | 256K | 2 GPUs (split) | 1 GPU at small context |
| gemma4:31b-it-qat | 19 GB | 256K | 2 GPUs | 1 GPU |
| gemma4:31b-it-q4_K_M | 20 GB | 256K | 2 GPUs | 1 GPU |
| gemma4:31b-it-q8_0 | 34 GB | 256K | no (32 GB total) | 2 GPUs |
| gemma4:31b-it-bf16 | 63 GB | 256K | no | no (needs 4×V100-32) |

The fit columns are my reasoning, not measured. They add KV cache on top of the weights. With the default 4096 context ([OLLAMA-FAQ]) the overhead is small; at long contexts it grows linearly. Verify with `ollama ps` (look for 100% GPU) and `nvidia-smi`. Splitting across GPUs requires both GPUs to be visible via `CUDA_VISIBLE_DEVICES` ([OLLAMA-GPU], [SLURM-GRES]). **Note:** "Gemma 31B" is assumed to mean `gemma4:31b`. The disk footprint is the same as the sizes above, so a pull of e4b + 31b q4 is about 27 GB on ALLOWED_DIR's filesystem.

## 4. Best practices for AI agents in shared HPC
- **Least privilege and allowlists.** Minimize tools, functionality, permissions, and autonomy. Avoid open-ended shell access where possible. Require human approval for high-impact actions. Enforce authorization outside the LLM ("complete mediation"). Log activity and rate-limit actions ([OWASP-LLM06]).
- **Read-only first:** recon with `show`/`list` verbs and public pages before any allocation (§1.1).
- **Dry runs:** `sbatch --test-only` validates a request and estimates its start time without submitting ([SLURM-SBATCH]). For OOD forms there is no dry run, so render the planned field values to Atharva first.
- **Idempotency:** before launching, check `squeue --me` for an existing session with the same name, and never double-launch. Before pulling a model, check `ollama list` and skip if it's present. Make writes deterministic paths under ALLOWED_DIR.
- **Timeouts:** always set walltime to the minimum. Wrap client loops in `timeout`. OOD supports `timeout` for `script.sh` ([OOD-BCOPTS]). Remember `clean.sh` won't run at walltime ([OOD-TEMPLATE]).
- **Cleanup:** use `trap` in client scripts to unload models (`keep_alive:0`) and exit. Cancel the session as soon as the work is done ([SBU-CONDUCT]). Verify with `squeue --me` and `sacct`.
- **Polling:** every 60 s or slower. No tight loops ([SBU-CONDUCT], [TACC-CONDUCT]).
- **Brittle failure modes to anticipate:**
  - SSO/Duo expiry mid-run. CWRU sends Duo issues to the Help Desk ([CWRU-OOD]). Never store credentials ([CWRU-AUP]).
  - Orphaned jobs when the browser or agent dies. Sessions keep running until walltime, so keep walltime short and audit with `squeue --me` at the start and end of every turn.
  - Quota exhaustion from model pulls in `~/.ollama`, which blocks the *whole group* and OOD launches ([CWRU-STORAGE], [CWRU-OOD]).
  - Login-node abuse ([CWRU-JOBSCHED]).
  - Port collisions on port 11434 or other fixed ports on shared nodes ([OLLAMA-FAQ], [OOD-TEMPLATE] `find_port`).
  - An unauthenticated Ollama port exposed cluster-wide ([OLLAMA-FAQ], [OOD-TEMPLATE]).
  - Driver/CUDA mismatch leading to a silent CPU fallback (check `ollama ps`) ([OLLAMA-GPU], [OLLAMA-FAQ]).
  - OOD shell timeouts killing long commands ([OOD-CUSTOM]).
  - Pending forever because the request exceeds limits or features are mis-set ([SLURM-SBATCH], [CWRU-FAQ-RUN], [CWRU-OOD]).
  - `.bashrc` changes breaking sessions ([CWRU-OOD]).

## 5. Architecture recommendation (server + client), updated after recon
- **Blocker first:** the shared app's Ollama is `version 0.13.5` ([RECON] §12), and Gemma 4 needs ≥ 0.20.0 ([OLLAMA-020], [OLLAMA-ISSUE-15236]). Nothing below can serve Gemma 4 until Atharva picks one of the options in §9.4.
- **Exposure:** the shared Ollama app binds the node IP (`Listening on <internal IP>:48813`), and both Code Server apps run `--auth=none` ([RECON] §10/§12). Keep sessions short. Prefer a design where the client talks to Ollama on the same node over `127.0.0.1` (§9.4 option B).
- **Client:** the system Code Server on `batch`, sized in §9.3. Or, if Atharva allows it, `ssh` from the login shell to the node running our own job (CWRU documents `ssh -t <node> top` for nodes where your job runs, [CWRU-MONITOR]). Whether the ssh'd process is confined to our job's cgroup is **STILL UNVERIFIED**.

## 6. Session-window arithmetic
Allowed window is 18:30–06:30 ET; prefer 21:00–05:00 for big requests (Atharva's rule). Walltime must satisfy `now + walltime ≤ 06:00 ET` (a 30-min buffer). Big = ≥ 2 GPUs or ≥ 64 GB. Big requests launch only between 21:00 and ~03:00 so they end by 05:00. The OOD form passes `--time=0-<hours>`, i.e. whole hours ([RECON] §10). Partition `DefaultTime=10:00:00` and `MaxTime=13-08:00:00` are far above what we use ([RECON] §2).

## 7. Gaps: still unverified after the 2026-11-19 recon
1. The "pioneer-cpu" form value (presumably `batch`). Look at the form's `<option value>`.
2. VRAM on gpu2v100 nodes other than gput059, and on gpu4v100. Run `nvidia-smi` inside the first session.
3. `cancel_session_enabled` (Delete vs Cancel). Look at the first running card.
4. The rxf131 Ollama app's `form.yml`/`submit.yml.erb` (not printed) and `…/sdle-ondemand/pioneer/config/run.sh`: does it pass host env such as `OLLAMA_MODELS` into Apptainer, or use `--cleanenv`? Read-only `cat` needed.
5. `ls -la ~/.ollama` and `readlink -f ~/.ollama/models`. The log reports `total blobs: 6`, but `du ~/.ollama` = 1.1 kB, so models may be a symlink somewhere else.
6. Compute-node internet. The login node reached `registry.ollama.ai` (`HTTP/2 404` on `/v2/`, which proves connectivity) ([RECON] §13). Compute nodes are unknown.
7. `module spider ollama` (section 9 skipped).
8. The `rxf131_a100` reservation: the DGX GPU model and memory, whether it's free, and who in rxf131 uses it (`squeue -R rxf131_a100`).
9. Whether pam_slurm_adopt confines `ssh <node>` to the job.
10. The size of `~/.bash_history` and other dotfile writes. They are small and not checked.

## 8. Recon results (2026-11-19 22:41 ET, read-only, [RECON])
| Item | Observed (quoted) |
|---|---|
| Login node | `hpc7`; `uid=1206518(axg1395) gid=10097(rxf131) groups=10097(rxf131),10407(rxf131_software),12052(rxf131-mds3)` |
| Slurm | `Version=25.05.9`; nodes `OS=Linux 4.18.0-553.el8_10` (RHEL 8) |
| gpu partition | `QoS=gpudef DefaultTime=10:00:00 MaxTime=13-08:00:00 … DefMemPerCPU=1024 MaxMemPerCPU=10240 … gres/gpu=114` |
| batch partition | `Default=YES … DefaultTime=10:00:00 … MaxTime=13-08:00:00 … DefMemPerCPU=1024 MaxMemPerCPU=6144` |
| gpu2v100 nodes | gput057–061 `RealMemory=191000`; gput062 `RealMemory=183000`; all `CfgTRES=cpu=24,…,gres/gpu=2`; all GPUs allocated at 22:41 |
| GPU model | `Tesla V100-PCIE-32GB … compute=7.0 … driver=12.8 … total="32.0 GiB"` (gput059, 2 GPUs) |
| gpu4v100 | gput053/055 `drain-node-notresponding`, gput054 `maintenance`; only gput056 up (`17/7/0/24`, AllocMem 163840 of 191000, 2 of 4 GPUs used) |
| Association (user) | `rxf131|axg1395||1|||||2000|13-12:00:00|gpuext6` |
| Association (account) | `rxf131|||3|cpu=768,gres/gpu=36|||13-12:00:00|gpuext6`; usage `441/768 CPUs, 5/36 GPUs, 15/2000 jobs` |
| QOS gpuext6 | `gpuext6|0|||||||DenyOnLimit,OverPartQOS` (no per-user caps printed) |
| Fair share | axg1395 `FairShare 0.150246`; rxf131 EffectvUsage 0.044746 vs NormShares 0.005445 |
| Reservation | `rxf131_a100 … dgxt001 … TRES=cpu=32,gres/gpu=1 … Accounts=rxf131 State=ACTIVE` (to 2027-10-29) |
| Queue | `gpu running=50 pending=126`; `batch running=253 pending=278`; top gpu users <other user> (47), <other user> (39) |
| My jobs | none running; last `4241988 … gpu rxf131 billing=18,cpu=18,gres/gpu=2,mem=128G … TIMEOUT 04:00:02` (MaxRSS 844428K) |
| ALLOWED_DIR | → `/mnt/vstor/CSE_MSE_RXF131/cradle-members/mds3/axg1395` (owner axg1395:rxf131, 45 kB) |
| Storage | `/home 1.137T/1.2T 6% free`; `/scratch 33G/2.0T`; `CSE_MSE_RXF131 79.498T/80.0T 1% free`; `/mnt/vstor 73T 73T 467G 100%`; `/home` fs `110T 87T 23T 80%` |
| $HOME app state | `~/.cache` 4.2 GB; `~/.ollama` exists (Jan 2025); `~/.config/code-server`, `~/.local/share/code-server`, `~/ondemand/...` exist; `~/.ood`, `~/.config/lmod` absent |
| OOD shell | `OOD_SHELL_INACTIVE_TIMEOUT_MS=14400000`, `OOD_SHELL_MAX_DURATION_MS=86400000`, `OOD_SHELL_PING_PONG=true` |
| rxf131 Ollama app | `export OLLAMA_HOST="${host}:${port}"`; `port=$(find_port ${host})`; `run.sh --env OLLAMA_HOST=$OLLAMA_HOST ${nv} …/apt_${imgtyp}${ml_lib}.sif ollama serve`; Apptainer |
| Ollama runtime (Nov 13) | `OLLAMA_MODELS:/home/axg1395/.ollama/models`, `OLLAMA_CONTEXT_LENGTH:4096`, `OLLAMA_KEEP_ALIVE:5m0s`, `OLLAMA_NUM_PARALLEL:1`, `Listening on <internal IP>:48813 (version 0.13.5)`, `total blobs: 6`; only `GET "/"` requests (nobody used it), then `CANCELLED … DUE TO TIME LIMIT` |
| rxf131 Code Server | `code-server --auth=none --host="${host}" --port="${port}" … --extensions-dir /mnt/vstor/CSE_MSE_RXF131/sdle-ondemand/pioneer/config/code-server-extensions-new` |
| system Code Server | gpu ⇒ `"--gpus-per-node", "1"` hard-coded; `ppn = num_cores.blank? ? 28`; `--mem=<job_mem or 8>gb`; `--time=0-<hours or 1>`; `reservation_id` supported; `code-server --auth="none" --bind-addr="0.0.0.0:${port}" … --user-data-dir="$HOME/.local/pioneer/share/code-server"`; `module load code-server/<version>` (in-job only, not persistent) |
| Network (login) | `curl -I https://registry.ollama.ai/v2/` → `HTTP/2 404`, so outbound access works |

## 9. Re-derived sizing (from [RECON] values)
### 9.1 Constraints
- VRAM: 32 GiB per V100 (gput059). gemma4:e4b-it-q4_K_M is 6.6 GB; gemma4:31b-it-q4_K_M is 20 GB ([OLLAMA-GEMMA4]). The default ctx is 4096 (`OLLAMA_CONTEXT_LENGTH:4096`), with NUM_PARALLEL 1. **Either model fits on one GPU** with ≥ 10 GB headroom for the KV cache and runtime. 2 GPUs only add a second idle card (as on Nov 13).
- Host RAM: the idle server used 0.84 GB RSS. Weights are memory-mapped and copied to the GPU, so the host needs roughly the largest model file (20 GB) plus headroom. **32 GB** is enough; 128 GB was ~4× too much.
- CPU ↔ memory coupling: gpu `MaxMemPerCPU=10240`, so 32 GB needs ≥ 4 cores (32768/4 = 8192 ≤ 10240). Fewer cores would make Slurm silently raise the CPU count ([SLURM-SBATCH]). batch `MaxMemPerCPU=6144`, so 6 GB fits 1 core.
- Time: partition limits aren't binding. The window rule is: walltime ends ≤ 06:00 ET. The first run (pull e4b + 31b, warm-up, CQs) is estimated at ≤ 3 h (**estimate, not measured**).
- Load and fair share: gpu2v100 is fully booked by 2.5–10-day jobs, with 126 jobs pending on gpu, and rxf131 is far over its fair share. **Expect long PENDING times on gpu2v100.**
- Group cap 36 GPUs / 768 CPUs (5 / 441 in use). Our 1 GPU / 4 CPU is negligible.
- Disk: e4b + 31b q4 ≈ 27 GB. ALLOWED_DIR's lease has ~0.5 TB free (1%), and /home has ~63 GB free for the whole group. **Models must not go to /home.**

### 9.2 Ollama Server form fill
| Field | Recommended | Fallback (only if Atharva OKs the feature change) |
|---|---|---|
| Account | rxf131 | rxf131 |
| Partition | pioneer-gpu (`gpu`) | pioneer-gpu |
| Node Features | **gpu2v100** | **gpu4v100** (only gput056 is up, with 2 free GPUs, 7 free cores, ~26 GB free RAM at 22:41; VRAM STILL UNVERIFIED, so plan e4b only until `nvidia-smi` shows 32 GB) |
| Number of hours | **3** (and ≤ hours left until 06:00 ET) | 3 |
| Cores | **4** | **3** |
| Memory (GB) | **32** | **24** (fits gput056's free RAM; 24576/3 = 8192 ≤ 10240) |
| GPUs | **1** | **1** |
| ML library | Torch (`apt_gpu-pt.sif`, the image used on Nov 13) | same |
| Email on start | unchecked | unchecked |
Run models **one at a time** (`ollama stop` between them). Don't request 2 GPUs; there is no VRAM reason to. Other options not recommended without Atharva: `gpul40s` (48 GB, but CWRU says to avoid gput070–071 for an older driver, [CWRU-RESVIEW], and the form can't exclude nodes) and the `rxf131_a100` reservation (needs a reservation field the Ollama form lacks per [OBS]; GPU size STILL UNVERIFIED).

### 9.3 Code Server client form fill (system app `sys/codeserver`)
| Field | Value | Reason |
|---|---|---|
| Slurm Account | rxf131 | — |
| Working Directory | `/home/axg1395/CSE_MSE_RXF131/cradle-members/mds3/axg1395` | default is $HOME |
| Version | 4.22.1 | default |
| Node Type | **batch** | the CPU partition (`batch* … Default=YES`) |
| Node Features | icosa192gb\|icosa256gb (default) | 15 icosa192gb + 5 icosa256gb idle at 22:41 |
| Memory | **6** | 6144 MB = batch MaxMemPerCPU for 1 core; **never 0**; blank = 8 |
| Cores | **1** | **never blank** (blank = 28) |
| GPU | 0 | the gpu Node Type would hard-code 1 GPU |
| Duration | = the server's remaining hours | — |
| Extra Slurm flags | empty | — |
Note: this app writes `$HOME/.local/pioneer/share/code-server` and runs `--auth="none"` on `0.0.0.0`. That is app-owned state plus an exposure risk (§5).

### 9.4 Ways past the Ollama 0.13.5 blocker (Atharva decides)
A. **Ask the rxf131 app maintainer** to rebuild `apt_gpu-pt.sif` with Ollama ≥ 0.20, and ideally add form fields for `OLLAMA_MODELS` and a loopback bind. This is a change to a shared group resource, so we don't do it ourselves.
B. **User-space Ollama ≥ 0.20 inside ALLOWED_DIR.** Unpack the official Linux tarball without sudo; [OLLAMA-LINUX] documents the tarball, but its `sudo tar x -C /usr` must be replaced with a user path. Run it in a 1-GPU job (e.g. the system Code Server with Node Type gpu, which hard-codes 1 GPU) with `OLLAMA_MODELS=$ALLOWED_DIR/sdle-rq2/ollama-models` and `OLLAMA_HOST=127.0.0.1:<free port>`, with the client in the same job. This breaks the "installs only in a virtualenv" rule in letter, not in spirit, so it needs explicit approval. It uses ~2–3 GB of disk for the binary and CUDA libs (**estimate**).
C. Use a model that Ollama 0.13.5 supports (e.g. Gemma 3). That changes the research question.
And for **OLLAMA_MODELS** with the shared app (if A happens): either the app adds the field, or a single symlink `~/.ollama/models → $ALLOWED_DIR/sdle-rq2/ollama-models` (a write in $HOME, so it needs approval, and first check what `~/.ollama/models` is today, Gap 5).

## References
[R-VIEW]: https://ondemand-pioneer.case.edu/public/sinfo_pioneer.html
[CWRU-RESVIEW]: https://sites.google.com/a/case.edu/hpcc/hpc-cluster/hardware/cluster-resources
[CWRU-INTERACTIVE]: https://sites.google.com/a/case.edu/hpcc/hpc-cluster/quick-start/jobs/interactive-session
[CWRU-OOD]: https://sites.google.com/a/case.edu/hpcc/hpc-cluster/hpc-visual-access/hpc-ondemand
[CWRU-CLUSTER]: https://sites.google.com/a/case.edu/hpcc/hpc-cluster
[CWRU-HOME]: https://sites.google.com/a/case.edu/hpcc/
[CWRU-HW]: https://sites.google.com/a/case.edu/hpcc/hpc-cluster/hardware
[CWRU-STORAGE]: https://sites.google.com/a/case.edu/hpcc/storage-1
[CWRU-QUOTA]: https://sites.google.com/a/case.edu/hpcc/storage-1/storage
[CWRU-JOBSCHED]: https://sites.google.com/a/case.edu/hpcc/hpc-cluster/important-notes-for-new-users
[CWRU-MONITOR]: https://sites.google.com/a/case.edu/hpcc/hpc-cluster/important-notes-for-new-users/monitoring-jobs
[CWRU-JOBCTL]: https://sites.google.com/a/case.edu/hpcc/hpc-cluster/quick-start/jobs/job-control
[CWRU-SACCT]: https://sites.google.com/a/case.edu/hpcc/hpc-cluster/important-notes-for-new-users/slurm-command-overview/sacct
[CWRU-FAQ-RUN]: https://sites.google.com/a/case.edu/hpcc/guides-and-training/faqs/running-jobs
[CWRU-AUP]: https://case.edu/utech/departments/research-computing-and-infrastructure-services/resources/acceptable-use-policy-high-performance-computing-hpc-cluster
[OBS]: omitted raw file `ood_observed_2026-11-19.md` (quoted observations remain in the text above)
[OOD-INTERACTIVE]: https://osc.github.io/ood-documentation/latest/how-tos/app-development/interactive.html
[OOD-TEMPLATE]: https://osc.github.io/ood-documentation/latest/how-tos/app-development/interactive/template.html
[OOD-VIEW]: https://osc.github.io/ood-documentation/latest/how-tos/app-development/interactive/view.html
[OOD-BCOPTS]: https://osc.github.io/ood-documentation/latest/reference/files/submit-yml/basic-bc-options.html
[OOD-DYML]: https://osc.github.io/ood-documentation/latest/reference/files/ondemand-d-ymls.html
[OOD-CUSTOM]: https://osc.github.io/ood-documentation/latest/customizations.html
[OOD-SHARE]: https://osc.github.io/ood-documentation/latest/how-tos/app-development/app-sharing.html
[NJIT-OOD]: https://hpc.njit.edu/OnDemand/my_interactive_sessions/
[OSC-OLLAMA-APP]: https://github.com/OSC/bc_osc_ollama
[SLURM-SBATCH]: https://slurm.schedmd.com/sbatch.html
[SLURM-SCANCEL]: https://slurm.schedmd.com/scancel.html
[SLURM-SINFO]: https://slurm.schedmd.com/sinfo.html
[SLURM-SSTAT]: https://slurm.schedmd.com/sstat.html
[SLURM-SSHARE]: https://slurm.schedmd.com/sshare.html
[SLURM-SPRIO]: https://slurm.schedmd.com/sprio.html
[SLURM-SACCTMGR]: https://slurm.schedmd.com/sacctmgr.html
[SLURM-QOS]: https://slurm.schedmd.com/qos.html
[SLURM-RESLIMITS]: https://slurm.schedmd.com/resource_limits.html
[SLURM-FAIRTREE]: https://slurm.schedmd.com/fair_tree.html
[SLURM-PRIOMF]: https://slurm.schedmd.com/priority_multifactor.html
[SLURM-GRES]: https://slurm.schedmd.com/gres.html
[OLLAMA-FAQ]: https://docs.ollama.com/faq
[OLLAMA-GPU]: https://docs.ollama.com/gpu
[OLLAMA-LINUX]: https://github.com/ollama/ollama/blob/main/docs/linux.mdx
[OLLAMA-GEMMA4]: https://ollama.com/library/gemma4/tags
[CS-FAQ]: https://github.com/coder/code-server/blob/main/docs/FAQ.md
[LMOD-USER]: https://lmod.readthedocs.io/en/latest/010_user.html
[LMOD-CONFIG]: https://lmod.readthedocs.io/en/latest/090_configuring_lmod.html
[OWASP-LLM06]: https://genai.owasp.org/llmrisk/llm062025-excessive-agency/
[SBU-CONDUCT]: https://rci.stonybrook.edu/docs/hpc-good-conduct
[TACC-CONDUCT]: https://docs.tacc.utexas.edu/basics/conduct/
[RECON]: omitted raw file `recon_2026-11-19.txt` (quoted, scrubbed observations remain in the text above)
[NV-CUDA-RN]: https://docs.nvidia.com/cuda/cuda-toolkit-release-notes/index.html
[OLLAMA-020]: https://traceary.com/ollama/v0-20-0
[OLLAMA-ISSUE-15236]: https://github.com/ollama/ollama/issues/15236
[GEMMA-OLLAMA]: https://gemma.ai/deployment/ollama.md.txt
