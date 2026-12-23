# Pioneer Session Record: Beamline Scraper Step 5 E2E (`gemma4:e2b-it-qat`)

- **Date / Time (ET):** 2026-12-23, 03:21:44 – ~03:24 EST (~2–3 min wall time)
- **SLURM Job ID:** `4461893`
- **Host / GPU:** `gput064` — 1× NVIDIA L40S (`gpul40s`, 46068 MiB VRAM), 4 cores, 32 GB RAM, 1 hour requested
- **Account / Partition:** `rxf131` / `pioneer-gpu`
- **Status:** Completed (exit code 0), user-space Ollama `0.40.22` stopped (`pid 3053324`), OnDemand Code Server session deleted/cancelled immediately after completion.
- **Software Installed:** None (zero-install stdlib-only Python 3 script using existing user-space Ollama `0.40.22` binary at `$ALLOWED_DIR/sdle-rq2/ollama-bin/bin/ollama`).

## Files Left on Pioneer (`$ALLOWED_DIR/sdle-rq2/`)
- `tmp/pioneer_step5_e2e.py` (6.3 KB stdlib runner)
- `tmp/pioneer_step5_payload.json` (25 KB CHESS Step 5 energy cells + schema)
- `results/beamline-scraper-step5/gemma4_e2b.json` (11.2 KB raw output, copied into `beamline-scraper/eval/pioneer_step5_gemma4_e2b.json`)
- `logs/ollama-serve-4461893.log`

## Summary of Results (8 CHESS Beamlines, `energy` group)
- **Plain-text regex baseline:** Precision 100.0% (13/13), Recall 100.0% (13/13), Invented 0, False blanks 0.
- **`gemma4:e2b-it-qat` (live on L40S):** Precision 84.6% (11/13), Recall 84.6% (11/13), Invented 0, False blanks 0.
  - Exact match on attempt 1 for 6/8 beamlines (`fast` 4/4, `pipoxs` 2/2, `smb` 2/2, `flexx` 1/1, `hmf` 1/1, `qm2` 1/1).
  - The 2 misses (`biosaxs` retry and `fmb`) returned the exact right evidence quotes and `kind` but omitted numeric fields (`min`/`max` or `values`), which `beamline_scraper/verify.py` already rejects via `if not nums` (omitted in the lightweight standalone runner).
