# HPC run instructions: RQ2 on Gemma 4 (Pioneer)

**Requires Atharva's explicit approval and his Duo push.** Run sessions only between **6:30 PM and 6:30 AM ET**, preferring 9 PM–5 AM.
- Read `hpc/skills/*` first; everything there still applies.
- All scripts write only inside `ALLOWED_DIR=/home/axg1395/CSE_MSE_RXF131/cradle-members/mds3/axg1395` and refuse anything else.
- No sudo, no system installs, no dotfile edits, no `module save`.
- Design and reasoning: [GEMMA4.md](GEMMA4.md). The Gemma 3 instructions are in [HPC_WEB_RUN_gemma3.md](HPC_WEB_RUN_gemma3.md).

## Session (one GPU job does everything)

| OnDemand app | Account / partition / feature | Cores / RAM / GPU | Wall time |
|---|---|---|---|
| Code Server (or any app that gives a shell **inside** the job) | rxf131 / `gpu` / **`gpul40s`** | 4 / 48 GB / 1× L40S 48 GB | 4 h |

- If the Code Server form cannot request a GPU, start any GPU job and attach a shell to **your own** job with `srun --jobid=<id> --overlap --pty bash`.
- The Ollama Server app is not used: its Ollama is likely too old for Gemma 4 (≥ 0.30 required).
- Check first, read-only: `squeue -p gpu` and `sinfo -p gpu -o "%f %a %D %t"`. Be considerate.
- Fallback: `gpu4v100` with 2 GPUs. Never `gpup100` for the HF path.
- Compute nodes have outbound HTTPS (recon Dec 15), so search runs in this job. Relay mode is not needed.

## Path A: user-space Ollama 0.40.22 (primary)

Once, from any shell (downloads only; starts nothing):

```bash
ALLOWED_DIR=/home/axg1395/CSE_MSE_RXF131/cradle-members/mds3/axg1395
cd "$ALLOWED_DIR/sdle-rq2" && git pull --ff-only
df -h "$ALLOWED_DIR"                              # read-only; scripts refuse to leave < 30 GB free (MIN_FREE_GB)
command -v zstd || bash hpc/gemma4/setup_uv_python.sh   # no zstd -> Python 3.12 via pinned uv, inside sdle-rq2/
bash hpc/gemma4/setup_ollama_userspace.sh         # 1.7 GB download, sha256 + size check -> sdle-rq2/ollama-bin (2.6 GB)
```

In the GPU job shell:

```bash
cd /home/axg1395/CSE_MSE_RXF131/cradle-members/mds3/axg1395/sdle-rq2
nvidia-smi --query-gpu=name,memory.total,memory.used,driver_version --format=csv
bash hpc/gemma4/serve_ollama_userspace.sh && source run/ollama-$SLURM_JOB_ID.env   # loopback port, NOPRUNE, logs/ollama-serve-<job>.log
grep -iE "inference compute|library=" logs/ollama-serve-$SLURM_JOB_ID.log | tail -2      # must show CUDA, not cpu
bash hpc/gemma4/pull_models.sh       # gemma4:e2b-it-qat (4.3 GB) + gemma4:26b-a4b-it-qat (16 GB), disk-guarded; load-checks e2b + judge
python3 -m unittest discover -s tests                 # 34 tests (1 skipped without the HF tokenizer)
python3 -m search.preflight                           # live backends from this node

# pilot: 2 CQs, both models, ~10 min
RUN_ID=rq2g4-pilot CQS=CQ-T1-04,CQ-T2-01 bash hpc/gemma4/run_gemma4.sh
# full run (resumable: rerun the same line after any interruption)
RUN_ID=rq2g4-$(date +%Y%m%d) bash hpc/gemma4/run_gemma4.sh
# optional arms (same RUN_ID adds rows): normalized-confidence gate; text protocol for comparability with Gemma 3
RUN_ID=rq2g4-$(date +%Y%m%d) POLICIES=normgate BACKENDS=firecrawl,sdle bash hpc/gemma4/run_gemma4.sh

bash hpc/gemma4/stop_ollama_userspace.sh   # then cancel the session immediately
```

- The Firecrawl key lives in `$ALLOWED_DIR/secrets/firecrawl_api_key` (chmod 600), as for the Gemma 3 run. The launcher passes only the file path.
- Outputs go to `results/<RUN_ID>/`:
  - `results.csv`, `traces.jsonl`, `search_cache.jsonl`, `preflight.json`, `meta_*.json`
  - `summary.md`, `confidence/`, `confidence_by_condition/`, `sheet_rows.csv`
- Copy them to the box. Do not commit from Pioneer.

## Path B: HF transformers (comparison, E2B only)

```bash
cd /home/axg1395/CSE_MSE_RXF131/cradle-members/mds3/axg1395/sdle-rq2
bash hpc/gemma4/setup_uv_python.sh            # or: module spider Python (read-only) ; module load Python/3.11.x (this shell only)
bash hpc/gemma4/setup_hf_venv.sh   # finds the uv Python (or PYTHON=...); torch 2.15.0 cu126, transformers 5.27.1 ... + E2B bf16 (~17 GB total)
# inside the GPU job, with the user-space Ollama running and env sourced (path A):
bash hpc/gemma4/run_compare.sh                # 8 CQs x {v0, native gated, native forced} x {Ollama QAT, HF bf16}, offline corpus
```

- **Disk:** path A ≈ 23 GB and path B ≈ 17 GB. With 57 GB free, path B trips the 30 GB floor after path A. Atharva decides: free space, `MIN_FREE_GB=20`, or skip path B.
- `TORCH_CUDA=cu128` needs driver ≥ 570 and drops V100. The default `cu126` covers V100 and L40S.
- 26B A4B on HF is not planned. It needs ≥ 55 GB of VRAM, and bitsandbytes cannot quantize its fused experts (see GEMMA4.md `4).

## Time and volume estimate (25 CQs × 2 models, gated + forced × 4 backends)

- **Rows per model:** 25 × (1 v0 + 8 web) = 225, plus the ontology ladder for v0 failures (≈ 60–100).
- **Turns and judge calls per model:** ≈ 450 subject turns, plus ≈ 300 judge calls (`--no-judge-all` cuts these).
- **Speed:**
  - E2B on L40S: ≈ 1–3 s per turn.
  - 26B A4B: ≈ 4 B parameters active, ≈ 2–5 s per turn.
  - Judge: ≈ 2–3 s per call.
- **Wall clock:** ≈ **1.5–2.5 h** sequentially (E2B, then 26B), so request 4 h. The default `BUDGET_S` is 3 h, and the runner stops cleanly at the deadline.
- **Firecrawl:** ≈ 200–250 searches (≤ 3 scrapes each). Check the credit balance first.
- **If time is short:** use `POLICIES=gated`, or `BACKENDS=firecrawl,sdle`.
