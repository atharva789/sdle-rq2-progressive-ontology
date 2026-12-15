# Gemma 4 switch: native tool calling, two serving paths, confidence normalization

Box-side design and code, written Dec 15, 2026 (12:00–12:40 AM ET). Nothing here has run on Pioneer yet.

## 1. Models (verified Dec 14–15, 2026)

| Role | Ollama tag (path A, default) | Size | HF repo (path B) | Notes |
|---|---|---|---|---|
| small subject | `gemma4:e2b-it-qat` (digest 07ea59a47401) | 4.3 GB | `google/gemma-4-E2B-it` (5.12 B params, bf16 ≈ 10.2 GB) | Google's official QAT Q4_0 weights |
| large subject | `gemma4:26b-a4b-it-qat` (digest 2dd70431afed) | 16 GB | `google/gemma-4-26B-A4B-it` (25.8 B params, bf16 ≈ 51.6 GB) | MoE: 128 experts, top-8, ~4 B active |
| judge | `mistral-small3.2:24b` (already in `ollama-models`) | 15 GB | n/a | Mistral; unchanged |

- Both HF repos are Apache-2.0 and not gated.
- Alternatives in the Ollama library: `gemma4:e2b-it-q8_0` (6.0 GB), `gemma4:e2b-it-bf16` (10 GB), `gemma4:26b-a4b-it-q4_K_M` (18 GB), `gemma4:26b-a4b-it-q8_0` (28 GB).
- Unsloth GGUFs: `unsloth/gemma-4-E2B-it-GGUF` and `unsloth/gemma-4-26B-A4B-it-GGUF`. Google's QAT GGUFs: `google/gemma-4-E2B-it-qat-q4_0-gguf` and `google/gemma-4-26B-A4B-it-qat-q4_0-gguf`.
- **QAT Q4 is the default** for three reasons: the lab disk has only about 57 GB free, the weights are official Google ones, and QAT is the most accurate 4-bit variant.
- The Ollama gemma4 library entries declare `"renderer":"gemma4","parser":"gemma4","requires":"0.30.0"`. **Ollama ≥ 0.30 is required, not 0.20.** We pin **v0.40.22** (latest stable, Dec 5, 2026; sha256 `6145ff43…4bc2`).
- A local GGUF works too, with a Modelfile of `FROM x.gguf`, `RENDERER gemma4` and `PARSER gemma4`. Tested on the box, where `ollama show` reports the capabilities `completion, tools, thinking`.
- In Ollama, **Gemma 4 thinks by default.** The runner sends `"think": false` for gemma4 tags (`--think auto`), so the subject answers without a thought channel, the same as the HF path (`enable_thinking=False`).

## 2. Native tool calling (`client/native_tools.py`)

- **Tool.** One function, `web_search(query: string)`, returns the same block as the text protocol: up to 3 results, ≤ 6000 characters, from the same backends and cache. At most 3 calls. A fourth call gets a role=tool message saying "SEARCH LIMIT REACHED…". Unknown tools or bad arguments get an error tool message and are counted.
- **Ollama.** `/api/chat` with `tools=[WEB_SEARCH_TOOL]` and `think:false`. The reply's `message.tool_calls` is used. Results go back as `{"role":"tool","tool_call_id","tool_name":"web_search","content"}` after the assistant message that carries `tool_calls`.
- **HF.** `tokenizer.apply_chat_template(messages, tools=[...], enable_thinking=False)`, greedy `generate`, decoded with special tokens.
  - The block `<|tool_call>call:web_search{query:<|"|>…<|"|>}<tool_call|>` is parsed by `tokenizer.parse_response(raw, prefix=prompt)`, which uses the response_schema the Gemma 4 tokenizer ships.
  - Our own regex parser (`parse_gemma4_output`) runs as a cross-check and fallback. Disagreements are logged.
  - Results go back as `{"role":"tool","tool_call_id","name","content"}`. The template renders them as `<|tool_response>response:web_search{value:…}<tool_response|>`; verified with the real tokenizer in `tests/test_native.py`.
- **Arms.** All are recorded as conditions `v0+web:<b>`, `v0+webforced:<b>` and `v0+webnormgate:<b>`, with `protocol=native`.
  - **gated** (primary): the model decides.
  - **forced**: neither Ollama nor the Gemma 4 template has `tool_choice="required"`. So forced = a system instruction plus one reminder and retry if the first reply has no call. This is identical on both paths. (HF could force by prefilling `<|tool_call>call:web_search{query:<|"|>`, but that would differ from Ollama, so it is not used.)
  - **normgate** (optional): gated, but if the model answers without searching and its running-normalized confidence Φ(z) < `--normgate-threshold` (default 0.25), it is told once to search first.
- **Final format** (unchanged idea): the answer ends with `CONFIDENCE: <0-100>` then `FINAL ANSWER: …`.
  - With `--confidence-all`, the v0 and ontology prompts also ask for the CONFIDENCE line, so every row has a confidence.
  - The original v0/ontology prompts are otherwise byte-identical.
- **Logged per row:** `protocol`, `serving`, `confidence_final`, `conf_z_online`, `conf_norm_online`, `normgate_triggered` and `tool_parse_errors` (parse errors + turns with call markers but no parsed call). Full message lists, including tool calls and tool results, go to `traces.jsonl`.
- The text protocol (`--protocol text`) still works for every model.

## 3. Two serving paths (scripts in `hpc/gemma4/`; all refuse paths outside ALLOWED_DIR)

| | Path A: user-space Ollama (primary) | Path B: HF transformers (comparison) |
|---|---|---|
| Setup | `setup_ollama_userspace.sh`: pinned v0.40.22, size + sha256 check, unpacked to `sdle-rq2/ollama-bin`; `.tar.zst` via `zstd` or Python `zstandard` (tools venv on the uv Python), with path-traversal checks; archive deleted after | `setup_uv_python.sh` (uv 0.13.15, sha256-checked → Python 3.12 in `sdle-rq2/uv-python`) or a `module load Python/3.1x` in that shell only; `setup_hf_venv.sh`: torch 2.15.0 (`TORCH_CUDA=cu126` default), transformers 5.27.1, accelerate 1.16.0, bitsandbytes 0.51.0, `pip freeze` lock file, E2B weights |
| Serve | `serve_ollama_userspace.sh` inside the GPU job: first free port 11530–11599 on **127.0.0.1**; `OLLAMA_MODELS=$ALLOWED_DIR/ollama-models` (existing store, judge reused); **`OLLAMA_NOPRUNE=1`** (never deletes blobs in the shared store); `HOME` overridden for that process only so its key pair goes to `sdle-rq2/ollama-home`, not `~/.ollama`; pid + env file in `sdle-rq2/run/` | in-process (`client/hf_backend.py`), `device_map=auto`, bf16 |
| Stop | `stop_ollama_userspace.sh` (kills only our pid after checking its cmdline) | process exit |
| Caches | — | `HF_HOME`, `PIP_CACHE_DIR`, `TMPDIR`, `XDG_CACHE_HOME`, `TORCH_HOME`, `TRITON_CACHE_DIR` all in `sdle-rq2/`; `PYTHONNOUSERSITE=1`, `PIP_CONFIG_FILE=/dev/null` |
| Disk guard | every download refuses if it would leave < `MIN_FREE_GB` (30) free | same |

- Nothing is installed system-wide. No `sudo`, no dotfile edits, no `module save`, no `~/.bashrc` changes.
- The guard (`common.sh` `inside_allowed`) resolves every path with `readlink -m` and exits 2 outside `/home/axg1395/CSE_MSE_RXF131/cradle-members/mds3/axg1395`. Tested: `/tmp/evil` and `…/axg1395/../../x` are refused.
- Loopback caveat: other users' jobs on the same node can reach 127.0.0.1 ports, and Ollama has no authentication. The exposure lasts only the length of the job. The server holds only public models.
- The setup chain was tested end to end on the box, with ALLOWED_DIR pointed at a scratch folder: uv download, sha256 check, Python 3.12 install, zstandard venv, unpack of the 1.68 GB archive, and `ollama version is 0.40.22` (2.6 GB unpacked).
- **Python on Pioneer.** System `python3` is 3.6.8. The runner, agent loops, native loop, search, verifier and confidence analysis are stdlib-only and pass `vermin -t=3.6-`. Only `hf_backend.py` and `compare/compare_backends.py` need the ≥ 3.10 venv.

## 4. GPU memory and resources (reasoned)

| Load | Weights | KV @16k ctx + buffers | Total |
|---|---|---|---|
| E2B QAT Q4 (Ollama) | 4.3 GB (incl. vision projector) | < 1 GB (35 layers, 20 KV-shared, 1 KV head, 512-token sliding window on local layers) | ≈ 5–6 GB |
| 26B A4B QAT Q4 (Ollama) | 16 GB | ≈ 0.5 GB KV (25 sliding layers × 1024 window; 5 global layers × 2 KV heads × 512 dim) + 1–2 GB compute | ≈ 18–19 GB |
| judge mistral-small3.2:24b Q4_K_M | 15 GB | ≈ 1.3 GB KV @8k + projector | ≈ 17 GB |
| E2B bf16 (HF) | 10.2 GB | 1–2 GB | ≈ 12–13 GB |
| 26B A4B bf16 (HF) | 51.6 GB | 2–4 GB | ≈ 55 GB, **does not fit a 48 GB L40S** |

- 26B A4B with bitsandbytes 8-bit/4-bit **does not solve it.** In transformers' Gemma 4 the MoE experts are fused 3-D parameters (`layers.N.experts.gate_up_proj`, `experts.down_proj`; checked in the safetensors index). bitsandbytes only replaces `nn.Linear`, so the experts, which are most of the 25.8 B parameters, stay bf16 and the model stays ≈ 45+ GB.
- HF 26B therefore needs an 80 GB A100 or H100 (none free; no `gpua100` feature, `gpu2h100` full), or 2× L40S with `device_map=auto`, plus 52 GB of disk, which breaches the 30 GB floor. **26B on HF is not planned.** The 26B is served only by Ollama (GGUF Q4).
- There is no official 4-bit transformers-format 26B repo (Google publishes QAT only as GGUF).
- torch 2.15 CUDA-12 wheels do not support the P100 (sm_60). Use L40S (sm_89) or V100 (sm_70, `cu126`) for path B.

**Recommendation: one GPU session for everything.**
- Partition `gpu`, feature **`gpul40s`** (7 of 36 free at 12:04 AM).
- 1× L40S 48 GB, 4 cores, 48 GB RAM (32 GB minimum; Ollama mmaps 16 + 15 GB of weights), wall time 4 h.
- The 26B (19 GB) and the judge (17 GB) are co-resident at ≈ 36 GB. E2B and the judge take ≈ 23 GB. Path B's comparison (E2B HF 13 GB + E2B Ollama 6 GB) fits after the main run.
- Fallback: `gpu4v100` (8 of 16 free), requesting 2 GPUs if they are V100-32GB; Ollama splits the 26B and the judge across them. Never `gpup100` for path B.
- No CPU client session is needed. The runner runs in the GPU job's shell (loopback), and compute nodes have outbound HTTPS (recon: HF, Firecrawl, PyPI, Ollama registry; DDG answers 202, which the backend handles).

**Disk.**
- Path A: ollama-bin 2.6 GB + 4.3 GB + 16 GB ≈ **23 GB** (57 GB free → ≈ 34 GB left; passes the 30 GB floor).
- Path B adds venv-hf (≈ 5–7 GB with CUDA wheels) + E2B bf16 10.2 GB ≈ **17 GB**. Together with path A that would leave ≈ 17 GB, under the floor, so `setup_hf_venv.sh` will refuse. **Decision for Atharva:** free space, lower `MIN_FREE_GB`, or skip path B.

## 5. Comparison harness (`compare/compare_backends.py`, `hpc/gemma4/run_compare.sh`)

- Runs the same CQs on both paths, plain v0 and native gated/forced, with greedy decoding, the same search backend (default `offline`, deterministic) and a **shared search cache**, so identical queries return byte-identical results.
- Reports latency, prompt and generated tokens, **generation tokens/s**, tool calls emitted/parsed/malformed (**parse success**), and **agreement**: normalized FINAL ANSWER line, rule check, formal verdict, and whether each path searched.
- Expect small answer differences from the weights alone: path A is QAT Q4, path B is bf16. For a weights-matched comparison, set `TAG_SMALL=gemma4:e2b-it-bf16` (10 GB more disk).

## 6. Confidence normalization (`analysis/confidence.py`)

- **Online (causal).** A Welford running mean and variance per key (default `model`; `--conf-key model,condition` is configurable), using only earlier answers.
  - z = (c − mean)/max(sd, 2 points), p = Φ(z). Undefined for the first `min_n` = 5 answers.
  - Written to every row (`conf_z_online`, `conf_norm_online`) and replayed from `results.csv` on resume. This drives the optional normgate arm.
- **Offline (post hoc).** The same transform with whole-run statistics per key.
- **Analysis**, per model, per model × condition and pooled:
  - AUROC of raw vs offline-normalized vs online-normalized confidence for predicting judge correctness (`judge_score == 2`, else `satisfied`), with a normal-approximation p-value against 0.5.
  - ECE (10 bins) and Brier for raw c/100.
  - **Degeneracy tests:** near-constant (sd < 5 points or one value in ≥ 80% of answers), plus overlap of the correct and incorrect distributions (histogram overlap coefficient, Cohen's d).
- **What it can't do.** Within one key with a stationary confidence distribution, offline Φ(z) is a strictly increasing map of c, so AUROC is unchanged exactly (unit-tested). Normalization adds no discrimination there.
  - It helps only under **drift**, when pooled keys use different scales (models, conditions, ontology versions). Per-key z re-aligns them; unit-tested on a toy case where pooled AUROC goes from < 1 to 1.
  - The online version is not a fixed map, so small AUROC changes within a key are tracking noise, not information.
  - Φ(z) is not a calibrated probability, so ECE is reported only for raw confidence.
  - If confidences are near-constant (Gemma 3 4B said 90–95 almost always in the Dec 14 smoke test), no transform can help. The degeneracy test reports this first.
