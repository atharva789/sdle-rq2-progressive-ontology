# SDLE RQ2: Progressive Ontology Loading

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

> New here (human or agent)? Read [`AGENTS.md`](AGENTS.md) and [`hpc/skills/`](hpc/skills/) before touching Pioneer.

This repository holds the design, reference ontology, competency-question (CQ) ladder, and HPC safety material for **RQ2** in the SDLE (Case Western Reserve University) line of work: does **progressive loading of a reference ontology** change how well a small versus a large Gemma 3 model answers questions about X-ray diffraction and synchrotron beamlines?

The first full run (`rq2-20261120`, Nov 20, 2026) is in `results/` and summarized in [`analysis/BRIEF.md`](analysis/BRIEF.md): Gemma 3 27B satisfied 19/25 CQs, the 4B 12/25, and L3 unlocked nothing.

**New (Dec 14, 2026): web-search condition and formal verification.** A model-gated web-search rung now sits between the bare model (v0) and the ontology layers. Five parallel search backends are implemented and tested, and every answer is also checked mechanically against the ontology and physics. The HPC run is pending Atharva's approval. Jump to [Web search as an intermediate rung](#web-search-as-an-intermediate-rung-dec-2026).

The research question name **RQ2** is Atharva Gupta's current label for this progressive-loading study. It is not the “form of the ontology versus its content” row from the October artifact table. That naming difference is recorded in `ontology/DESIGN.md`.

## Project goal

Two subject models — a 4B and a 27B Gemma 3 instruction-tuned Q4_K_M build — answer the same 25 competency questions. Each question starts in a **fresh chat at version v0** (no ontology). If the answer is not satisfactory, the next cumulative ontology layer is added and the question is asked again, until the answer is satisfactory or the layers run out. Every attempt is logged.

Satisfactory means a **final score of 2** on a 0–2 rubric (see `ontology/cqs.yaml` and `ontology/LOADER_SPEC.md`).

## The XRDBL reference ontology

**XRDBL** (X-ray Diffraction / BeamLine) is a layered reference ontology written from scratch for this experiment. No seed ontology was available; it makes no claim of alignment with any existing beamline ontology.

- **Namespace (placeholder, not registered):** `https://w3id.org/sdle/xrdbl#`
- **Ontology version:** 0.1.0
- **Serialization:** RDF Turtle. The prompt receives the hand-authored body text of the layer files, concatenated in layer order under one prefix block.
- **Authoritative sizes and hashes:** `ontology/slices/manifest.json`

A layer is a **kind of knowledge**, not a slice of topics. Layers are **cumulative**: L(*k*) only adds triples. The same IRI can gain statements as layers are added. Derived values (wavelengths of measurements, Bragg angles, class memberships that follow from axioms) are never stored, so those CQs cannot be answered by copying.

### Layers L0–L4

| Layer | What it holds | Triples | Tokens (est.) |
|---|---|---:|---:|
| **L0** vocabulary | Glossary of ~68 SKOS concepts: preferred labels, abbreviations, one-sentence definitions | 241 | 3,321 |
| **L1** taxonomy | ~54 OWL classes covering facilities, beamlines, sources, optics, detectors, sample environments, motors, samples, techniques, measurements and datasets | 115 | 1,155 |
| **L2** properties | Object and datatype properties with domains, ranges, and units | 228 | 2,112 |
| **L3** axioms | Disjointness, inverses, functional properties, restrictions, property chains, a defined class, and formulas such as Bragg's law and energy–wavelength (as string literals, because OWL cannot express the arithmetic) | 179 | 1,312 |
| **L4** instances | Invented facilities, beamlines, devices, samples, measurements and worked examples, so no model could have memorized the facts | 342 | 3,509 |

L0–L3 are general (true at any facility). L4 is particular and fictional. Textbook constants such as Cu Kα1 stay in L3 so that L4 remains the invented world.

Body token estimates in the layer table are for each layer file body, from `ontology/slices/manifest.json`. They use `tiktoken` `cl100k_base` as a **proxy**, not Gemma's tokenizer.

### Cumulative versions v0–v5

These are the texts actually placed in the prompt:

| Version | Layers loaded | Triples | Tokens (est.) | Slice SHA-256 (first 16 hex) |
|---|---|---:|---:|---|
| v0 | none | 0 | 0 | `e3b0c44298fc1c14` |
| v1 | L0 | 241 | 3,379 | `df32670b27f92c70` |
| v2 | L0–L1 | 356 | 4,607 | `f6d0bda41e0b1443` |
| v3 | L0–L2 | 584 | 6,783 | `1dad7993fd494034` |
| v4 | L0–L3 | 763 | 8,112 | `5cae885d90ddbcd2` |
| v5 | L0–L4 | 1,105 | 11,639 | `c06478ff8108a620` |

The full id of a version is `xrdbl-<semver>/v<K>/<format>/<first 12 hex of SHA-256>`, for example `xrdbl-0.1.0/v4/ttl/5cae885d90dd`. The SHA-256 is over the UTF-8 bytes of the exact slice text. Full hashes are in `ontology/slices/manifest.json`.

v5 is about 11.6k proxy tokens. The default Ollama 0.13.5 context length is 4096, so every request must set `num_ctx` high enough. The loader spec proposed 32768 until calibrated; the 2026-11-20 run uses **16384** (`client/run_rq2.py` flags rows whose prompt looks truncated with `TRUNCATION_SUSPECT` in `notes`).

### Design principles

1. A layer is a kind of knowledge, not a topical slice, so “more ontology” has a definite meaning and each CQ can name the layers it needs.
2. L0–L3 are general; L4 is particular and invented, so success with general knowledge can be separated from success that needed the instance data.
3. Layers are cumulative; `ontology/build_slices.py` rejects forward references.
4. Derived values are never stored in the ontology.
5. The L0 glossary does not give away the L1 hierarchy where a CQ tests the taxonomy.
6. L3 axioms are OWL only (no plain-language paraphrase), so a later verbalised ablation stays clean. Formulas are the exception.
7. Compact Turtle: default prefix `:`, short definitions, no language tags.

Full rationale, threats to validity, and open decisions are in `ontology/DESIGN.md`.

## Progressive loading

Specified in `ontology/LOADER_SPEC.md`. In short:

- **Cumulative Turtle slices.** Version v*K* contains L0 through L(*K*−1). There is no retrieval and no per-question subset in the primary protocol.
- **Fresh chat every attempt.** Each attempt is one stateless `/api/chat` call with a system message and a user message. A retry at v*K* does not see the failed answer at v(*K*−1). The question text is identical at every version. For v1–v5 the slice is inserted in the user message before the question and is treated as authoritative.
- **Escalation.** For one model and one CQ: start at **v0**; if the score is **2**, stop and record the minimum sufficient version; otherwise step up one level. At most six attempts (v0…v5). If v5 fails, the outcome is `exhausted`. The next CQ starts again at v0.
- **Preferred execution.** Because attempts are stateless, the adaptive path is a subset of a full grid (every CQ × every version). The loader spec recommends running the grid first, judging offline, and reading the adaptive result off it.

## How to run (Pioneer, 2026-11-20 plan)

Prerequisites: read [`AGENTS.md`](AGENTS.md) and [`hpc/skills/`](hpc/skills/); Atharva has approved the night's plan; two **Ollama Server** sessions are Running (4B on `gpup100`, 27B + judge on `gpul40s`) with the models already pulled into the symlinked store (`readlink -f ~/.ollama/models` checked first); one **Code Server** CPU session is the client.

```bash
ALLOWED_DIR=/home/axg1395/CSE_MSE_RXF131/cradle-members/mds3/axg1395
cd "$ALLOWED_DIR" && git clone https://github.com/atharva789/sdle-rq2-progressive-ontology.git sdle-rq2   # first time only
cd sdle-rq2 && git pull --ff-only
export OLLAMA_URL_4B=http://<4B-host>:<port>  OLLAMA_URL_27B=http://<27B-host>:<port>   # from each session's connection.yml
./client/run_rq2.sh            # both models concurrently; judge = mistral-small3.2:24b on the 27B endpoint
```

- Output: `results/<RUN_ID>/results.csv` (primary; the 22 run-log columns, one row per attempt, header once, every field quoted so multi-line answers are safe), plus `results.jsonl`, `run.log`, `runner_<model>.log`, `meta_<model>.json`.
- **Resume:** re-run with the same `RUN_ID=<id> ./client/run_rq2.sh`; finished attempts and already-satisfied CQs are skipped.
- Stops cleanly at `DEADLINE` (default 05:45 ET), on SIGTERM/Ctrl-C, and always unloads models (`keep_alive: 0`). It never pulls models and writes only under `$ALLOWED_DIR/sdle-rq2/results/`.
- Options (env): `MODELS="4b"` or `"27b"`, `CQS=CQ-T1-01,CQ-T1-02`, `MAX_VERSION=v5`, `NUM_CTX=16384`, `JUDGE_URL`, `HPC_JOB_ID_4B` / `HPC_JOB_ID_27B` (fills `hpc_job_id`).
- Pure stdlib Python 3; `inputs/run_inputs.json` is precompiled from `ontology/cqs.yaml` + `ontology/slices/` by `client/build_inputs.py` (box side, needs pyyaml). Re-run it whenever the CQs or slices change.

## Competency-question ladder

25 questions in 5 tiers of 5, in `ontology/cqs.yaml`. Difficulty is defined by the operations needed once the facts are known, not by ontology layer:

| Tier | Definition |
|---|---|
| 1 | One fact, no composition |
| 2 | One relational step, one closure, or one qualitative comparison; no arithmetic |
| 3 | Three or more facts chained without arithmetic, or one formula applied once |
| 4 | Two or more formulas chained, or a conclusion reachable only through an axiom |
| 5 | Planning: several candidates against several requirements, usually with arithmetic |

Of the 25 CQs, 20 can be scored by a rule (`ontology/validate_cqs.py`); 5 also need a model judge. Knowledge source: 6 textbook, 3 XRDBL conventions, 16 fictional. Higher tiers lean on v5; all planning questions need L4. That imbalance is documented in `ontology/DESIGN.md`.

## Models and judging

**Subject models** (decision of 2026-11-19): Unsloth Gemma 3 instruction-tuned **Q4_K_M** GGUF builds, pulled on **Ollama 0.13.5** through the Hugging Face registry:

- `hf.co/unsloth/gemma-3-4b-it-GGUF:Q4_K_M`
- `hf.co/unsloth/gemma-3-27b-it-GGUF:Q4_K_M`

**Why these, and why not the Ollama library tags.** CWRU Pioneer’s shared Ollama Server app runs Ollama **0.13.5**. Official `gemma3:*` library tags no longer pull on 0.13.5 (registry HTTP 412: a newer Ollama is required). The Unsloth 4B Q4_K_M build was pulled and smoke-tested on 0.13.5; the 27B manifest was accepted on 0.13.5 (download not completed on the CPU-only test machine). Verification notes are in `MODEL_VERIFICATION.md`. These are third-party re-quantizations of Google’s Gemma 3 weights under the Gemma license, not the Ollama library builds.

**Judge:** `mistral-small3.2:24b`, with Atharva auditing a sample of judgments (`ontology/LOADER_SPEC.md` §3.3 and §4.4).

**Model policy:** only American or Mistral models. Chinese models (Qwen, DeepSeek, and similar) are not used.

## Web search as an intermediate rung (Dec 2026)

```
v0 (no tools) -> v0+web (model MAY search, only when uncertain) -> v1 L0 -> v2 +L1 -> v3 +L2 -> v4 +L3 -> v5 +L4
```

- **Loop** ([`client/agent_loop.py`](client/agent_loop.py)). Ollama 0.13.5 rejects native tools for these Gemma 3 GGUFs (verified), so the loop uses a strict prompt protocol.
  - Every reply starts with `CONFIDENCE: <0-100>` (a logged self-report).
  - The model then writes either one `SEARCH: <query>` line, after which the harness cuts any trailing text, runs the search and returns the results as a user turn, or an answer ending in `FINAL ANSWER:`.
  - Limits: at most 3 searches, 3 results and 6,000 characters per search. Temperature is 0 with the baseline's seed. The model never sees which backend answered.
- **Arms.**
  - `v0+web:<backend>`: the model decides whether to search. This is the primary arm.
  - `v0+webforced:<backend>`: the model must search once. This ablation separates a gate that never asks from retrieval that does not help.
  - Optional `v5+web`: the L4 contamination probe.
- **Backends** ([`search/`](search/)):
  - `firecrawl`: hosted search and scrape.
  - `ddg`: DuckDuckGo Lite results page (snippets).
  - `wikipedia`: MediaWiki API.
  - `sdle`: our own pipeline (DDG and Wikipedia candidates, page fetch, HTML-to-text, BM25 passages).
  - `offline`: a frozen local Wikipedia corpus. This is a no-internet control, not web search.
- **HPC network barrier.** A read-only preflight (`python3 -m search.preflight`) runs before anything else. If outbound HTTP is blocked, a store-and-forward relay (`SEARCH_MODE=relay`) answers searches on the box and ships them back as a cache file. No tunnels or proxies are used.
- **Contamination.** L4 is invented, but I09, I15, P02 and P07 are also real beamline names. Every web row carries a `contamination_flag`, and flagged passes are not evidence that search "knows" XRDBL.
- **Formal verification** ([`verify/`](verify/), [docs](docs/FORMAL_VERIFICATION.md)).
  - Reference answers are re-derived from the ontology graph with SPARQL and exact arithmetic (25/25 agree with `cqs.yaml`).
  - Z3 proves that the planning answers are unique.
  - A stdlib verifier checks values with units and dimensions, exact entity sets, and the stated derivation (λ·E = 12.398, 2d sin θ = λ, 2θ = 2θ) on 24 of 25 CQs.
  - On the Nov 20 run it agrees with the rule/judge verdict on 99.1% of rows (κ = 0.96). It also flags 2 "passes" as right answers reached through wrong steps and 1 as partial.

| Doc | Contents |
|---|---|
| [`docs/WEB_SEARCH.md`](docs/WEB_SEARCH.md) | Exact loop and prompts, backends, budgets, contamination, network fallback, secrets |
| [`docs/FORMAL_VERIFICATION.md`](docs/FORMAL_VERIFICATION.md) | What is and is not verifiable; verdicts; retro-check on rq2-20261120 |
| [`docs/HPC_WEB_RUN_gemma3.md`](docs/HPC_WEB_RUN_gemma3.md) | Step-by-step Pioneer run for Gemma 3 (Gemma 4: see below) |
| [`docs/EXPERIMENTS.md`](docs/EXPERIMENTS.md) | Experiment log: every run, design decision and new idea |

## Gemma 4 switch (Dec 15, 2026)

- **Models.** Subjects are Gemma 4 E2B-it and Gemma 4 26B-A4B-it (MoE), served as `gemma4:e2b-it-qat` and `gemma4:26b-a4b-it-qat` on a user-space Ollama 0.40.22. The judge is still mistral-small3.2:24b.
- **Native tool calling.** The model calls a real `web_search` function ([`client/native_tools.py`](client/native_tools.py)), through Ollama tools or HF `apply_chat_template(tools=…)`. Limits, arms and logging are the same as the text protocol, and the confidence self-report stays in the final answer.
- **Two serving paths** ([`hpc/gemma4/`](hpc/gemma4/)): (A) user-space Ollama and (B) HF transformers. Both have pinned, guarded setup scripts that write only inside the allowed directory and stop before the lab disk drops under 30 GB free. A comparison harness ([`compare/`](compare/)) runs the two side by side.
- **Confidence normalization** ([`analysis/confidence.py`](analysis/confidence.py)):
  - A causal running normal Φ(z) per model, plus a post-hoc version.
  - AUROC, ECE, and near-constant and overlap tests.
  - Normalization is monotone within a stationary model, so it can only help across drift.

| Doc | Contents |
|---|---|
| [`docs/GEMMA4.md`](docs/GEMMA4.md) | Models and tags, native tool calling, serving paths, GPU memory reasoning, confidence normalization |
| [`docs/HPC_WEB_RUN.md`](docs/HPC_WEB_RUN.md) | Gemma 4 Pioneer run steps (path A and path B), resources, time |

## HPC safety skills

Work on CWRU Pioneer is constrained by the skills and notes in [`hpc/`](hpc/):

- [`hpc/SUMMARY.md`](hpc/SUMMARY.md) — one-page plan and risks from the 2026-11-19 read-only recon
- [`hpc/research.md`](hpc/research.md) — cited research (Slurm, Open OnDemand, Pioneer docs, agent practice) with Pioneer-specific values
- [`hpc/recon_commands.sh`](hpc/recon_commands.sh) — the read-only recon command block
- [`hpc/skills/`](hpc/skills/) — four skills: `hpc-safety-rules`, `hpc-readonly-recon`, `hpc-ondemand-sessions`, `hpc-ollama-client`

- [`pioneer-bookkeeping/`](pioneer-bookkeeping/) — log of every action on Pioneer that leaves something behind, with rollback steps

Raw recon transcripts and OnDemand observation dumps are **not** in this repository (other users’ job details). Quoted, scrubbed evidence remains in `hpc/research.md`. Nothing in this repository launches a cluster session by itself; sessions wait on an approved plan.

## Repository layout

```
.
├── README.md
├── MODEL_VERIFICATION.md      # Ollama 0.13.5 pull tests (box only, no HPC)
├── RUN_NOTES.md               # design-run notes and token-count cross-check
├── FABLE_PROMPT.md            # prompt used to design the ontology
├── fable_run.json / .err      # metadata from that design run
├── AGENTS.md / CLAUDE.md      # agent + contributor instructions (read first)
├── client/                    # run_rq2.py (runner), run_rq2.sh (launcher), build_inputs.py,
│                              # agent_loop.py + run_rq2_web.py/.sh (web condition), sheets_export.py
├── search/                    # backends.py (firecrawl, ddg, wikipedia, sdle, offline), cache.py (relay),
│                              # preflight.py, fulfil_pending.py, offline_corpus.py(+.jsonl), textproc.py
├── verify/                    # build_facts.py (SPARQL certification), certify_smt.py (Z3), formal.py, run_verify.py
├── tests/                     # unit tests, mock Ollama, end-to-end runner test
├── docs/                      # WEB_SEARCH.md, FORMAL_VERIFICATION.md, HPC_WEB_RUN.md, EXPERIMENTS.md
├── inputs/formal_facts.json   # certified answers for the stdlib verifier
├── inputs/run_inputs.json     # precompiled CQs + slices for the stdlib runner
├── ontology/
│   ├── DESIGN.md              # full design (layers, protocol, threats, open decisions)
│   ├── LOADER_SPEC.md         # experiment loop, Ollama calls, log schema
│   ├── L0_vocabulary.ttl … L4_instances.ttl
│   ├── xrdbl_full.ttl / xrdbl_full.trig
│   ├── slices/                # v0–v5 prompt texts + manifest.json
│   ├── cqs.yaml
│   ├── build_slices.py
│   └── validate_cqs.py
└── hpc/
    ├── SUMMARY.md
    ├── research.md
    ├── recon_commands.sh
    └── skills/
```

Regenerate slices with `python ontology/build_slices.py`. Re-derive and check gold answers with `python ontology/validate_cqs.py`. Do not edit `ontology/slices/` by hand.

## License and data

XRDBL 0.1.0 contains no real facility facts. The only real-world numbers are textbook constants in L3 (see `ontology/DESIGN.md`). The `https://w3id.org/sdle/xrdbl#` namespace is a placeholder and does not resolve.
