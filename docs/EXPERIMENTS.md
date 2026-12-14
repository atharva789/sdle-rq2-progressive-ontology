# SDLE RQ2 experiment log

A running record of every experiment, design decision and new idea. Times are US Eastern. Newest first.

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
4. Timing: CPU smoke rows took 4–35 s for gated and 17–190 s for forced. GPU figures are estimated in [HPC_WEB_RUN.md](HPC_WEB_RUN.md).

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
