# Pioneer plan for RQ2: one-page summary (2026-11-19, 11 PM ET)

Everything below comes from public CWRU, Slurm, OnDemand, and Ollama docs plus tonight's **read-only** recon (raw recon output is omitted from this public repo to avoid publishing other users' job details). Nothing was launched or changed on the cluster. Full details and sources: [research.md](./research.md).

## The rules the agent will follow
- **When:** sessions only 6:30 PM–6:30 AM ET. Every job must end by 6:00 AM. Anything with ≥ 2 GPUs or ≥ 64 GB only 9 PM–3 AM. Stop sessions as soon as the work is done.
- **Where:** it reads and writes only in `…/cradle-members/mds3/axg1395`, which is really `/mnt/vstor/CSE_MSE_RXF131/cradle-members/mds3/axg1395` ([recon §8](./research.md)). The one exception is the files OnDemand itself writes under `~/ondemand` ([CWRU OnDemand](https://sites.google.com/a/case.edu/hpcc/hpc-cluster/hpc-visual-access/hpc-ondemand)).
- **What:** no module, config, or dotfile changes, and no `sudo`. Installs go in a venv inside your folder only. No work on the login node `hpc7` ([CWRU job rules](https://sites.google.com/a/case.edu/hpcc/hpc-cluster/important-notes-for-new-users)). `scancel` only for our own job IDs. Check the queue at most once a minute.
- **Courtesy:** check GPU load first. If no gpu2v100 GPU is free and more than 100 jobs are waiting, it doesn't launch and asks you instead.

## Proposed form fills (why: one 32 GB V100 holds either model)
The V100s are **32 GB** (`Tesla V100-PCIE-32GB`, [recon §12](./research.md)). Gemma 4 E4B q4 is 6.6 GB and 31B q4 is 20 GB ([ollama.com](https://ollama.com/library/gemma4/tags)). So **1 GPU is enough**. Your Nov 13 session asked for 2 GPUs / 18 cores / 128 GB, used 0.84 GB of RAM, and timed out after 4 h with nothing loaded ([recon §12](./research.md)). On Pioneer, memory per core is capped at 10 GB on gpu and 6 GB on batch ([recon §2](./research.md)); go over that and Slurm silently adds cores ([sbatch](https://slurm.schedmd.com/sbatch.html)).
- **Ollama server:** Account rxf131 · Partition pioneer-gpu · Feature **gpu2v100** · **3 h** · **4 cores** · **32 GB** · **1 GPU** · Torch · email off.
  - **Fallback** (needs your OK): **gpu4v100** · 3 h · 3 cores · 24 GB · 1 GPU. Only one gpu4v100 node is up, and its GPU size isn't confirmed.
- **Client (system Code Server):** Account rxf131 · Working dir = your folder · Node Type **batch** · **1 core** · **6 GB** (never 0, which means the whole node; never blank, because blank cores = 28) · 0 GPU · same hours as the server.

## Risks found tonight
1. **Blocker:** the shared Ollama app runs **Ollama 0.13.5**, but Gemma 4 needs **0.20.0 or newer** ([release](https://traceary.com/ollama/v0-20-0), [issue](https://github.com/ollama/ollama/issues/15236)). As-is it cannot run Gemma 4.
2. **Models would land in your home directory:** the app uses `OLLAMA_MODELS=/home/axg1395/.ollama/models` ([recon §12](./research.md)). The group's /home is at **1.137 of 1.2 TB (6% free)**. A full /home blocks writes and OnDemand launches for the whole lab ([CWRU storage](https://sites.google.com/a/case.edu/hpcc/storage-1)).
3. **The lab's vstor is at 79.5 of 80 TB**, and `/mnt/vstor` shows 100% used (467 GB left) ([recon §8](./research.md)). About 27 GB of models still fits, but space is tight.
4. **Open to the cluster:** the Ollama server listens on the node's cluster IP with no password, and **both Code Server apps run with `--auth=none`** ([recon §10/§12](./research.md)). Anyone on the cluster who finds the port gets your VS Code, so sessions must stay short.
5. **gpu2v100 is fully booked:** all 12 GPUs are held by jobs lasting 2.5–10 days, 126 jobs are waiting, and rxf131 is ~8× over its fair share. Expect long waits ([recon §1b/§5/§6](./research.md)).
6. **Limits:** there's no per-user GPU cap; the lab shares **36 GPUs / 768 CPUs** (5 / 441 in use) ([recon §4](./research.md)).
7. **Unknown:** your lab has a year-long reservation, `rxf131_a100` (1 DGX GPU), but whether it's free and how big its GPU is aren't known yet ([recon §6](./research.md)).

## Decisions I need from you
1. **Ollama version.** Pick one: **(A)** ask the app's maintainer (the SDLE OnDemand setup in `CSE_MSE_RXF131/sdle-ondemand`) to upgrade to ≥ 0.20; **(B)** let me put a standalone Ollama ≥ 0.20 binary in your folder (about 2–3 GB, my estimate) and run it inside a 1-GPU job, loopback-only, with the client in the same job; or **(C)** switch to a model 0.13.5 supports.
2. **Model storage.** Is `…/axg1395/sdle-rq2/ollama-models` OK for about 27 GB, given the lab's vstor is 99% full? If you choose (A), how should the models folder be set: a new app field, or one symlink `~/.ollama/models` → your folder?
3. **Home exceptions.** Approve OnDemand and Code Server writing their own state in `$HOME` (`~/ondemand`, `~/.local/pioneer/share/code-server`)? I never touch these myself.
4. **Model tags.** `gemma4:e4b-it-q4_K_M` and `gemma4:31b-it-q4_K_M`?
5. **Fallback GPUs.** If gpu2v100 stays full, may I use gpu4v100, gpul40s, or the `rxf131_a100` reservation, or should I just wait?
6. **Client.** Code Server on batch (VS Code with no password), or run the client inside the GPU job (no second session)?
7. **First run.** Approve the 3-hour, 1-GPU sizing above for the first night?
