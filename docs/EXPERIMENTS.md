# SDLE RQ2 experiment log

A running record of every experiment, design decision and new idea. Times are US Eastern. Newest first.

---

## E8: CHESS Beamline Scraper — Steps 6–8 (2026-12-23, 3:20–3:35 AM ET, box only)

Completed Steps 6–8 of `beamline-scraper/`:
- **Step 6 (Remaining Groups & Detector Linking):** Added prompts (invented NOVA/ORION beamlines only), verification checks 1–6, and 2× retry extraction for `beam_size`, `detectors`, `techniques`, and `sample_environment`. Built `link_detectors.py` (config prefix->family maps, `RT-41`/`RT41` normalization, strict size & generation agreement so `Eiger 500k` != `Eiger 1M` and `Eiger2` != `Eiger`), wired into `crawl.py` and `store.py` (`links.jsonl` + `report.md`).
- **Step 7 (Eval & Comparisons):** Extended `eval_score.py` / `eval/score.py` to score all 5 groups with counts beside percentages, added `baselines.py` regex baselines for both `energy` and `beam_size`, and added `format_comparison_report` for `regex_only` vs `gemma4:e2b` vs `gemma4:e4b`.
- **Step 8 (Second Facility — Synchrotron SOLEIL):** PETRA III, ALS, and APS returned HTTP 403 (respected as final). Fetched 5 SOLEIL beamlines (`CRISTAL`, `DIFFABS`, `PSICHÉ`, `SWING`, `PROXIMA-1`) into `tests/fixtures/soleil/`, hand-labelled `eval/gold/soleil/`, added `config/soleil.toml`, and documented the two minimal generalizable code changes (`<dl>/<dt>/<dd>` cell extraction in `html.py` and multilingual/area regex patterns in `baselines.py`) in `beamline-scraper/README.md`.

---

## E7: CHESS Beamline Scraper — Steps 1–5 (2026-12-23, 1:40–1:50 AM ET, box only)

Started the new `beamline-scraper/` project to extract validated beamline and detector JSON specs from synchrotron facility websites. **First target:** CHESS (`www.chess.cornell.edu`). **Diamond Light Source** is out of scope for v1 because its site refuses scripted requests (HTTP 403) and needs permission first.

### What was built (Steps 1–5, stopped for review)
- **Step 1 (Fixtures & Gold):** Politely fetched and saved 14 live CHESS HTML fixtures (+ 1 expected 404 dead link `/users/structural-materials-beamline`) in `beamline-scraper/tests/fixtures/chess/`, and hand-labelled all 8 beamline gold files (`eval/gold/*.json`) plus all 28 detector table rows (`eval/gold/detectors.json`) from page text before running any model.
- **Step 2 (Config, Models, Fetch, HTML):** `config/chess.toml`, frozen Pydantic models, polite HTTPS-only allowlisted fetcher (`robots.txt`, 2s delay, 20s timeout, retries on 429/5xx/timeout, final 403/blocked handling, SHA-256 HTML cache + `--refresh`), and `<main>`-only HTML parser preserving `^13` superscripts and `µ`, `×`, `Å`.
- **Step 3 (Classify, Links, Crawl):** 14/14 required classification cases (100%), directory link extractor finding all 9 distinct URLs (8 beamlines + 1 404) including `<area>` image-map links, directory table parser (8 rows), and deterministic queue crawl loop.
- **Step 4 (Detector Table):** Deterministic column-by-header-name parser matching 28/28 gold rows without any model.
- **Step 5 (Ollama Client, Energy Group, Verifier, Store, CLI, Eval):** Deterministic Ollama `/api/chat` client (`num_ctx=8192`, `think=false`, `temperature=0`, `seed=42`, chunking >12,000 chars, `done_reason=="length"` failure), `energy` group prompt with invented NOVA beamline example, verification checks 1–6 with 2× retry, atomic `runs/<timestamp>/` output writer, CLI exit codes 0/2/3/4, regex baseline, and `eval/score.py`.
- **Results:** 32/32 tests passing (95% coverage), 0 file/function line-count violations. Regex energy baseline scores 100.0% precision (13/13) and 100.0% recall (13/13) across the 8 CHESS fixtures (FAST: 4 energy entries; FMB: 4 discrete values). Local Ollama is not running on the box, so live Gemma 4 E2B/E4B evaluation is ready to run on Pioneer once reviewed.

---

## E6: Gemma 4 switch, native tool calling, two serving paths, confidence normalization (2026-12-15, 12:00–12:45 AM ET, box only)

Requested by Atharva on Dec 14 at 11:55 PM ET. Built box-side while he ran read-only Pioneer recon. Nothing ran on Pioneer.

### What was built
- **Models.**
  - Subjects: Gemma 4 E2B-it and Gemma 4 26B-A4B-it (MoE). On Ollama: `gemma4:e2b-it-qat` and `gemma4:26b-a4b-it-qat` (official QAT Q4). On HF: `google/gemma-4-E2B-it` and `google/gemma-4-26B-A4B-it`.
  - Judge: unchanged (mistral-small3.2:24b).
  - The gemma4 Ollama entries require Ollama ≥ 0.30, so we pin 0.40.22.
- **Native tool calling** (`client/native_tools.py`, `client/hf_backend.py`):
  - Ollama `/api/chat` tools and HF `apply_chat_template(tools=…)`, with `parse_response` plus our own Gemma 4 parser.
  - The same limits and arms as before, plus the optional `normgate` arm.
- **Two serving paths** (`hpc/gemma4/*.sh`): user-space Ollama (pinned, sha256-checked, loopback-only, `OLLAMA_NOPRUNE=1`, HOME redirected for the server process) and an HF venv (pinned torch/transformers/accelerate/bitsandbytes, every cache inside ALLOWED_DIR, uv Python 3.12 because the system python3 is 3.6.8). Both have path guards and a 30 GB disk floor.
- **Comparison harness** (`compare/compare_backends.py`): latency, tokens/s, tool-call parse success and answer agreement, using a shared search cache.
- **Confidence normalization** (`analysis/confidence.py`):
  - Causal Welford running normal per row, plus an offline version.
  - AUROC raw vs normalized, ECE, Brier, near-constant and overlap tests.
  - Rows get `confidence_final`, `conf_z_online` and `conf_norm_online`. The Sheet export gets 3 appended columns.
- **Launcher** `hpc/gemma4/run_gemma4.sh`: one GPU job runs everything.
  - The Gemma 3 launcher and docs are kept (`client/run_rq2_web.sh`, `docs/HPC_WEB_RUN_gemma3.md`).

### Verified on the box
- **Unit tests: 34 pass**, 1 skipped by default. The skipped test is the real Gemma 4 chat template; it passes in the HF venv with the downloaded tokenizer. The tool-response render and `parse_response` agree with our parser.
- **Mock end-to-end (`tests/test_runner_e2e.sh`): E2E OK.** It now includes a native-protocol run with gated, forced and normgate arms and confidence columns.
- `vermin`: the whole runner path is Python 3.6-compatible.
- **Setup chain**, run against a scratch ALLOWED_DIR: uv 0.13.15, Python 3.12, zstandard unpack (the box has no `zstd`, like the worst case on Pioneer), and Ollama 0.40.22 runs. The path guards refuse `/tmp` and `..` escapes.
- **Real Gemma 4 E2B (Q8_0 GGUF, Ollama 0.40.22, box CPU; SMOKE).**
  - A native forced call returned a well-formed `web_search` call (`{"query": "Diamond Light Source beamline I15 X-ray wavelength"}`), with no parse errors.
  - The box CPU was shared with another process, so generation ran at < 1 token/s. The 2-CQ smoke run did not finish in the time box (see `results/smoke-box-gemma4-20261215/`).
- The Ollama registry blob download fails from the box (a sandbox network rule on the CDN redirect). The box smoke used the Unsloth Q8_0 GGUF via a `RENDERER gemma4 / PARSER gemma4` Modelfile. Pioneer reaches `registry.ollama.ai`, so `pull_models.sh` uses the official tags.

### Design decisions
- D11: **QAT Q4 Ollama weights by default.** They are official Google weights, the smallest download (lab disk ≈ 57 GB free), and the best 4-bit quality. bf16 on HF is used for E2B only, as the comparison.
- D12: **No HF 26B.** bf16 needs ≈ 55 GB of VRAM. bitsandbytes cannot quantize the fused MoE experts (checked in the safetensors index), and there is no official 4-bit transformers checkpoint.
- D13: **Forced = instruction + retry on both paths.** Neither Ollama nor the Gemma 4 template supports `tool_choice=required`, and prefill-forcing exists only on HF, so it would confound the comparison.
- D14: **`think:false` for Gemma 4 on Ollama**, to match HF's `enable_thinking=False`. Thinking is a separate future arm.
- D15: **One GPU session** (L40S: 26B + judge ≈ 36 GB) with the runner inside the job, on loopback. There is no CPU client session, because compute nodes have outbound HTTPS.
- D16: **The running normal is a reporting/gating device, not a discrimination booster.** Within a stationary model it is monotone, so AUROC is unchanged (unit-tested). It is reported next to raw confidence, with degeneracy tests first.

### New ideas raised (to keep)
- Native vs text protocol on the same Gemma 4 model: does the tool interface change *when* the model searches?
- A serving-path effect on correctness (QAT Q4 GGUF vs bf16 HF), measured with identical search results.
- A running-normalized confidence gate (`normgate`) vs the raw self-report gate (`--gate conf:T`).
- A thinking-on arm (`--think true`) as a follow-up.

### Open decisions for Atharva
1. Path B disk: after path A, the 30 GB floor blocks the HF venv + E2B bf16 (≈ 17 GB). Options: free space, lower the floor, or skip path B.
2. Policies for the full run: `gated,forced` (default), or add `normgate`?
3. Firecrawl credits for ≈ 200–250 searches.
4. If the Code Server form can't request a GPU, attach with `srun --jobid … --overlap --pty bash`.

---

## E5: Web-search condition, implementation and box tests (2026-12-14, 4:15–5:10 AM ET)

**Origin.** Atharva asked for this on a voice call late on Dec 13, 2026, roughly in his words:
- Add web search as an **intermediary** between baseline v0 and the ontology layers.
- The model gets search as a tool but is **not forced**. It should search only when it is **uncertain**.
- Document **exactly** what the loop is and how the search happens.
- Build **several parallel search implementations**: Firecrawl, our own, and standard ones. Test them **end to end**.
- Anticipate two barriers: **scraping vs a natural-language search service**, and **Pioneer may block outbound HTTP**.
- Add **formal verification** where possible, and document it.
- Then run on HPC and report judge verdicts for the 25 CQs × both Gemma models.

**Where things ran.** Box only. Pioneer was not touched: no SSH, no OnDemand. The HPC run waits for Atharva's approval and Duo push.

### What was built
- `client/agent_loop.py`: the prompt-based, uncertainty-gated loop. See [WEB_SEARCH.md §3](WEB_SEARCH.md).
- `client/run_rq2_web.py` and `.sh`: a resumable, deadline- and SIGTERM-safe runner and launcher. They reuse the baseline code path for v0–v5.
- `search/`: five backends (firecrawl, ddg, wikipedia, sdle, offline), a cache plus store-and-forward relay, a read-only preflight, and the offline corpus builder.
- `verify/`: SPARQL certification of every gold answer, Z3 uniqueness proofs, a stdlib verifier and an offline re-scorer. See [FORMAL_VERIFICATION.md](FORMAL_VERIFICATION.md).
- `analysis/analyze_web.py`: summary tables. `client/sheets_export.py`: the Google Sheet row format.
- `tests/`: 18 unit tests, a mock Ollama server, and an end-to-end runner test (live, resume and relay).

### Verified facts
- Ollama 0.13.5 + `hf.co/unsloth/gemma-3-4b-it-GGUF:Q4_K_M`: native `tools` gives `"does not support tools"`, and the capabilities are `[completion, vision]`. The Gemma 3 template has no tool role. → A prompt protocol is used, and search results go back as user turns.
- **Backend preflight from the box** (live; one query each): firecrawl OK (0.5–5 s), ddg OK (0.6 s, but **intermittent HTTP 202 rate-limit pages** were seen; backoff added), wikipedia OK (0.4 s), sdle OK (2–18 s), offline OK (≈ 0 s).
- **End-to-end runner test against mock Ollama with real backends:** all arms produced rows. The hallucinated text after a SEARCH line was cut and never entered the history. Resume skipped all 26 rows. Relay mode queued 2 searches, `fulfil_pending` answered them, and the resume completed both rows.

### Smoke test with a real model (box CPU; **SMOKE, not a result**)
- Setup: Gemma 3 4B Q4_K_M on Ollama 0.13.5, CPU only, 8 cores, 15 GB RAM. 4 CQs (T1-04 textbook, T2-01 fictional with a real-id overlap, T3-01 formula, T4-05 fictional + formulas). All 5 backends, gated and forced. The judge was the same 4B (smoke only; the real judge is mistral-small3.2:24b). No ontology rungs.
- Data: `results/smoke-box-20261214/` (results.csv, traces.jsonl, summary.md, sheet_rows.csv).

| arm | satisfied (of 4) | searched | notes |
|---|---:|---:|---|
| v0 | 0 | – | T1-04 answered 1.54178/1.5418 Å (that is Cu Kα, not Kα1) |
| v0+web, all 5 backends (gated) | 0 | **0/20 rows** | self-reported confidence 80–95 while wrong (mean 86) |
| v0+webforced:ddg | 2 | 4/4 | T1-04 ✓; T2-01 ✓ **via the real Diamond I15 page** (flagged) |
| v0+webforced:sdle | 2 | 4/4 | same two, same contamination on T2-01 |
| v0+webforced:firecrawl | 1 | 4/4 | T1-04 ✓; T4-05 used all 3 searches and ended UNKNOWN |
| v0+webforced:wikipedia | 0 | 4/4 | keyword search returned off-topic pages |
| v0+webforced:offline | 0 | 4/4 | as expected: no real-beamline content and no Kα1 table |

Observations to test at scale (hypotheses, n = 4):
1. **The gate fails closed for the 4B.** It never chooses to search and is confidently wrong. If this holds on Pioneer, the gated web rung equals v0 for the 4B, and the interesting contrast becomes gated vs forced.
2. **Retrieval helps look-up CQs, not arithmetic CQs.** T3-01 and T4-05 got the right formula from search, but the 4B still failed the computation. This matches the Nov 20 finding that L3 (formulas) unlocked nothing.
3. **Contamination is real, not hypothetical.** On T2-01, the forced arms of ddg and sdle answered "wiggler" from Diamond's real I15. That is the right XRDBL answer for the wrong reason.
4. Timing: CPU smoke rows took 4–35 s for gated and 17–190 s for forced. GPU figures are estimated in [HPC_WEB_RUN_gemma3.md](HPC_WEB_RUN_gemma3.md).

Fixes made after the smoke test (before commit):
- Stripping of curly quotes in queries.
- Contamination detector false positives: "diamond anvil cell", "Compact Light Source (CLS)", and the echoed query header. The smoke CSV's `contamination_flag` column was recomputed with the fixed detector from `traces.jsonl`.

### Design decisions (and why)
- **D1. Rung order v0 → web → v1…v5**, with all attempts stateless. The ladder is read offline per backend, so a single run yields every backend's ladder.
- **D2. Web arms always run** (not only after a v0 failure). This is needed to measure gate calibration and harm. The strict protocol is still available with a flag.
- **D3. A forced-search ablation arm.** Without it, a gate that never fires makes the web condition uninformative. Added after the smoke test showed exactly this.
- **D4. No ontology × search grid by default.** It would cost 5× with no sharp hypothesis. Only `v5+web` (the contamination probe) is offered as an option.
- **D5. Search-only backends, no answer engines**, so the test is of Gemma's reading and reasoning, not of another LLM.
- **D6. Equal budgets across backends** (3 searches, 3 results, 6,000 chars per search), and the backend is hidden from the model and the judge.
- **D7. A self-reported confidence line, logged but never used** to force a search. `--gate conf:T` exists as an explicit, off-by-default variant.
- **D8. The judge scores every row by default** (advisory for rule CQs) to measure rule/judge/formal agreement. Satisfaction rules are unchanged.
- **D9. Network.** Preflight first; refuse to start rather than fall back silently. The relay keeps the exact protocol without HPC egress, and `offline` is a labelled control. No tunnels or proxies.
- **D10. Secrets.** Firecrawl key in an env var or a 600-mode file inside ALLOWED_DIR; never on a command line, in a log or in git.

### New ideas raised (to keep)
- Web search as an **intermediate knowledge source** between parametric memory and curated ontology.
- **Uncertainty-gated tool use** (search only when unsure), and measuring its calibration.
- **Parallel search backends** as a factor: hosted scrape, plain SERP, an encyclopedic API, our own pipeline, and an offline corpus.
- The **HPC network barrier** as a design constraint, with a store-and-forward relay as a principled workaround.
- **Formal verification** next to the LLM judge. Retro-checking Nov 20 found 2 right-for-wrong-reason passes and 1 partial pass automatically.
- **Contamination by name collision** (invented ids that match real beamlines) as a measurable failure mode of web grounding.

### Open decisions for Atharva
1. Approve the HPC run (night window, 3 sessions, ≈ 1.5–2 h wall, request 3 h) and the Duo push.
2. Firecrawl credit budget: ≈ 200–250 searches with scraping.
3. Keep the forced ablation arm (doubles web cost)? Recommended: yes.
4. Run the optional `v5+web` contamination probe?
5. Should the Google Sheet get every row or only the adaptive-ladder rows?

---

## E4: Formal-verification retro-check of rq2-20261120 (2026-12-14, box)

The stdlib verifier was run on all 229 Nov 20 rows:
- Agreement with rule/judge satisfaction: 99.1%, κ = 0.960 (226 verifiable rows).
- CORRECT_BUT_UNSOUND: 27B T4-05 v0 (λ in nm) and 4B T5-05 v5 (θ = 90°).
- PARTIAL: 4B T3-04 v5 (no detector type).

Details are in [FORMAL_VERIFICATION.md](FORMAL_VERIFICATION.md) and `analysis/formal_rq2-20261120/`.

## E3: Full run rq2-20261120 (2026-11-20, 2:07–2:24 AM ET, Pioneer)

27B 19/25, 4B 12/25; L3 unlocked 0; L4 lifted the 27B from 36% to 76%. See [analysis/BRIEF.md](../analysis/BRIEF.md).

## E2: pilot1 (2026-11-20, Pioneer)

6 rows, reproduced byte-for-byte in E3.

## E1: Ontology design run (2026-11-19, 11:13–11:42 PM ET, box)

Fable 5.2 designed XRDBL and the CQ ladder. See [RUN_NOTES.md](../RUN_NOTES.md) and [ontology/DESIGN.md](../ontology/DESIGN.md).
