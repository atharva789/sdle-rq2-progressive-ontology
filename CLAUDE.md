# CLAUDE.md — agent instructions (SDLE RQ2; identical to AGENTS.md) — read fully before doing anything

This file applies to every agent (Claude Code, Cursor, bots) and every new human contributor. `CLAUDE.md` mirrors it.

## 1. Read the HPC skills first
Before any action on CWRU Pioneer, read all four skills in [`hpc/skills/`](hpc/skills/):
`hpc-safety-rules` → `hpc-readonly-recon` → `hpc-ondemand-sessions` → `hpc-ollama-client`. Always follow them.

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

## 2. Safety rules (summary — the skills are authoritative)
- **Safety beats success.** Failing a session is better than changing anything on the cluster.
- **No systemic changes:** no settings, modules, config, or shared resources; no installs outside a user virtualenv inside the project folder.
- **Read and write ONLY inside** `/home/axg1395/CSE_MSE_RXF131/cradle-members/mds3/axg1395` (`$ALLOWED_DIR`). The `~/.ollama/models` symlink above is the one approved exception.
- Sessions only **18:30–06:30 ET**; prefer 21:00–05:00 for large requests. Check cluster load first; be considerate (rxf131 is far over its fair share).
- Request slightly more than the minimum resources, 1 GPU per session, and **cancel sessions as soon as work ends**.
- Duo/SSO prompts are for Atharva only. Never bypass authentication.
- Never post session host:port URLs anywhere (Ollama and Code Server run without auth).

## 3. Commit identity
- Every commit must be authored **and** committed as `atharva789 <62479753+atharva789@users.noreply.github.com>`.
- **No** `Co-authored-by` trailers; never list Claude, Cursor, or any bot as author or committer. Verify with `git log --format='%an <%ae> | %cn <%ce>'`.
- Never print or commit tokens (`GH_TOKEN` etc.).

## 4. Model policy
- Subject models: `hf.co/unsloth/gemma-3-4b-it-GGUF:Q4_K_M` and `hf.co/unsloth/gemma-3-27b-it-GGUF:Q4_K_M` on Ollama 0.13.5. Judge: `mistral-small3.2:24b`.
- **American or Mistral models only. Never Chinese models** (Qwen, DeepSeek, Yi, GLM, Kimi, etc.).
