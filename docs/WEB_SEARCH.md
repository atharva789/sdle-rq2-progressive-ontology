# RQ2 web-search condition: design and exact protocol

Status: implemented and tested on the box (2026-12-14). Not yet run on Pioneer. The HPC run needs Atharva's Duo approval.
Code: [client/agent_loop.py](../client/agent_loop.py) (the loop), [client/run_rq2_web.py](../client/run_rq2_web.py) (runner), [client/run_rq2_web.sh](../client/run_rq2_web.sh) (launcher), [search/](../search/) (backends, cache/relay, preflight), [verify/](../verify/) (formal verification, see [FORMAL_VERIFICATION.md](FORMAL_VERIFICATION.md)).

## 1. Research question and where search sits in the ladder

Atharva's idea (Dec 13–14, 2026): put **web search as an intermediary rung** between the bare model and the ontology layers. The question is how far a model gets if it may *look things up itself*, compared with being *handed* curated, layered knowledge (XRDBL v1–v5).

    v0 (no tools)  ->  v0+web (model MAY search; uncertainty-gated)  ->  v1 L0  ->  v2 +L1  ->  v3 +L2  ->  v4 +L3  ->  v5 +L4

What is run for each model and CQ (all attempts are fresh, stateless chats; one CSV row each):

| Condition id | What the model gets | Why |
|---|---|---|
| `v0` | question only (identical prompt to run rq2-20261120) | baseline; also a reproducibility check against Nov 20 |
| `v0+web:<backend>` | question + search tool, **model decides** whether to search (primary web condition) | Atharva's spec: search only when uncertain |
| `v0+webforced:<backend>` | question + search tool, **must search at least once** (ablation) | separates *gate failure* (the model never asks) from *retrieval failure* (it asks, but the web does not help) |
| `v1`…`v5` | cumulative ontology slices, no tools (unchanged protocol) | the ontology ladder; run only while v0 fails, stops at the first pass |
| `v5+web:<backend>` (optional, `WEB_VERSIONS=v0,v5`) | full ontology + search | L4 contamination probe: does web text about *real* I09/I15/P02/P07 override the authoritative (fictional) ontology? |

**Why the web arms are always run (even when v0 already passes):** this is the only way to measure whether the gate is calibrated. A good gate searches rarely on CQs the model already gets right and often on the ones it gets wrong. It also catches *harm*, where searching turns a right answer into a wrong one. `--web-only-if-v0-fails` restores the strict adaptive protocol.

**Why ontology+search combos are not run by default:** the ontology rows do not depend on search, so v1–v5 stay comparable with the Nov 20 run. Crossing every vK with search would multiply cost by 5 without a sharp hypothesis. Only v5+web has one (contamination), so it is the single optional combo.

**Adaptive readout.** Because every attempt is stateless, the ladder `v0 → web(b) → v1 … v5` is read off the rows offline for each backend b (`analysis/analyze_web.py`). This is the same "grid first, adaptive read-out" principle as LOADER_SPEC §4.3b.

## 2. Why a prompt-based tool protocol (verified, not assumed)

- On the box, Ollama **0.13.5** with `hf.co/unsloth/gemma-3-4b-it-GGUF:Q4_K_M`: `/api/chat` with `tools=[...]` returns `{"error":"... does not support tools"}`. `/api/show` reports capabilities `['completion','vision']`. The 27B Unsloth build uses the same Gemma 3 template, so it has the same limitation.
- The Gemma 3 chat template has only `user` and `model` turns. The system prompt is folded into the first user turn, and a `tool` role message would be **silently dropped**. Search results are therefore sent back as `user` messages.

## 3. The loop, exactly

System prompt (gated; the forced variant replaces the first two sentences with *"You must search at least once before you answer: your first reply must contain a SEARCH line. After that, search again only if you still need to."*):

    You answer questions about X-ray diffraction and synchrotron beamlines.
    [vK+web only: the SYS_ONTO sentence from the baseline]
    You can use a web search tool, but only when you need it. Search only if you are not confident that you can
    answer correctly from what you already know; if you are confident, answer directly without searching.
    Begin every reply with one line:
    CONFIDENCE: <a whole number from 0 to 100: the probability that you can answer correctly without (further) searching>
    Then do exactly one of the following.
    (a) To search, write one line
    SEARCH: <a short web search query>
    and stop. Write nothing after the SEARCH line; the results will be sent to you.
    (b) To answer, be concise. For calculations, show the steps briefly.
    End your reply with exactly one line of the form
    FINAL ANSWER: <the answer only: a value with its unit, or the names asked for>
    If you cannot determine the answer, end with
    FINAL ANSWER: UNKNOWN
    You can search at most 3 times for this question. Web results may be incomplete or wrong.

User turn 0: `QUESTION: <cq text>` (for vK+web, the ontology slice comes first, exactly as in the baseline).

Each turn is one `/api/chat` call over the whole message list. The options match the baseline (`num_ctx 16384, temperature 0, seed 20261119, top_k 1, top_p 1, repeat_penalty 1, num_predict 1024`), plus `stop: ["SEARCH RESULTS for"]` so the model cannot invent a results block.

Parsing (`agent_loop.parse_reply`):
1. **Confidence**: first `CONFIDENCE: <int>`. This is a logprob-free self-report. It is **logged only** and never forces a search.
2. **Search**: first line matching `^(action:)? SEARCH: <query>` (markdown bold, bullets and quotes tolerated; `SEARCH RESULTS` excluded). The query is cleaned and truncated to 200 chars.
3. If a SEARCH line exists **and comes before any FINAL ANSWER line**, the turn is a tool call. Everything after the SEARCH line is cut (logged as `discarded_tail_chars`), and the kept assistant turn ends with the SEARCH line. Otherwise the whole reply is the answer.

Control:
- Tool call with calls_used < 3: run the backend (through the cache). The model gets a `user` message:

      SEARCH RESULTS for "<query>":
      [1] <title>
      URL: <url>
      <text>
      ...
      END OF SEARCH RESULTS. Searches left: n. Reply in the required format (...)

  It never sees which backend answered.
- **Budgets:** at most **3 searches** per question, **3 results** per search, **≤ 2,200 chars per result** and **≤ 6,000 chars (~1.5k Gemma tokens) per search**. Worst case is ~4.5k tokens of retrieved text, which fits `num_ctx` 16384 with the question and answers. Repeating a query still counts as a call.
- 4th SEARCH: the harness sends `SEARCH LIMIT REACHED ... Answer now` once, and the next reply is the answer whatever it contains.
- Forced policy only: if the first reply answers without searching, the harness sends one reminder ("You must search at least once…"), logged as `force_reminders`.
- Optional `--gate conf:T` (off by default): one neutral nudge if the model answers unsearched with confidence < T.
- Max turns = 3 + 2 (+1 per optional reminder). If they run out, the last reply is the answer.
- **Scoring is identical to the baseline:** the rule check on the FINAL ANSWER line, the judge on the final reply only (blind to condition, search results and model), and the formal verifier. By default the judge also scores rule-only CQs (`--no-judge-all` to disable) so rule, judge and formal agreement can be measured on every row. **Satisfaction is still decided as in cqs.yaml.**

Logged per row (CSV): condition, backend, tool_calls, queries, URLs, search errors, per-turn confidences, turns, retrieved chars, contamination flag, rule/judge/formal verdicts, total and max prompt tokens. `traces.jsonl` holds the full message list, including the exact search text the model saw, per-turn latency and token counts, and the raw text of every turn (including discarded tails).

## 4. Search backends (parallel implementations)

All five use only the Python stdlib and share one interface and the same budget. Each backend is a separate arm, so they can be compared head-to-head on identical questions.

| id | Type | How the search happens | Key |
|---|---|---|---|
| `firecrawl` | hosted search + scrape service | POST `https://api.firecrawl.dev/v2/search` with `{query, limit:3, sources:[web], scrapeOptions:{formats:[markdown], onlyMainContent:true}}`; each result = Firecrawl description + the 2 best BM25 passages of the scraped markdown | `FIRECRAWL_API_KEY` env, or `FIRECRAWL_API_KEY_FILE`, or `$ALLOWED_DIR/secrets/firecrawl_api_key` |
| `ddg` | standard SERP, snippets only | GET `https://lite.duckduckgo.com/lite/?q=`, parse `result-link` / `result-snippet`; ≥ 2 s between calls; HTTP 202 (rate limit) → back off 4 s, 8 s | none |
| `wikipedia` | standard API | MediaWiki `list=search` (3 titles) → `prop=extracts&explaintext` → 2 best BM25 passages per page. CirrusSearch ANDs all words, so if there are no hits it retries with content words OR-ed, takes 6 titles and keeps the 3 pages with the best passage | none |
| `sdle` | **our own pipeline** | DDG Lite top 5 + Wikipedia top 2 → dedupe → fetch ≤ 6 pages in parallel (8 s timeout, PDFs skipped) → stdlib HTML-to-text (drops script/style/nav/header/footer) → 700-char passages → BM25 over **all** passages → top 5 passages, ≤ 2 per page, ≤ 3 pages. If a fetch fails, the SERP snippet is used instead | none |
| `offline` | **not web**: a local control | BM25 over a frozen, CQ-agnostic snapshot of 42 general Wikipedia articles (`search/offline_corpus.py`; topic list from XRDBL L0/L1, **no article about any real beamline**) | none |

**Scraping vs a service that answers natural-language queries (barrier 1).** The model writes natural-language queries, often whole questions.
- Firecrawl handles them well.
- DDG returns SERP snippets only. It is cheap but shallow, and it rate-limits: an HTTP 202 empty page was seen on the box.
- Wikipedia's API is keyword-AND and needs the OR fallback. It often returns off-topic pages for formula questions.
- `sdle` fixes the shallowness by fetching pages and ranking passages itself. It is slower (2–18 s per call) and depends on DDG.

No backend is an "answer engine": none returns a synthesized answer, so the model always has to read and reason. **This is deliberate.** A Perplexity-style answer API would test that engine, not Gemma.

## 5. Contamination risk (must be read with every web result)

- XRDBL **L4 is invented**. No web search can legitimately find P02's 90 keV, FNS's 3.0 GeV ring, M001, DS001_pdf and so on. For the 16 "fictional" CQs, the honest best outcome of a search is **FINAL ANSWER: UNKNOWN**, or an answer that needs the textbook part only.
- The invented ids **I09, I15, P02, P07 are real beamline names**:
  - Diamond Light Source has I09 and I15.
  - PETRA III/DESY has P02.1 (powder) and P07 (high energy).
  - Searches for them return real facts that conflict with XRDBL.
  - The overlap list is the four ids flagged in the Nov 20 brief; others (for example B04) are not flagged.
- Every web row gets `contamination_flag`:
  - `real_beamline_overlap:<ids>` when the retrieved text mentions one of the question's overlapping ids **and** a real facility (Diamond, PETRA/DESY, ESRF, APS, …).
  - `fictional_target_searched` when the question names any XRDBL instance and the model searched.
- A "pass" on a flagged row may be **luck through a real beamline's matching property**, such as a real I15 using a wiggler. The analysis lists these separately, and they must not be counted as evidence that search "knows" XRDBL.
- `v5+web` measures the opposite failure: web text overriding the authoritative ontology.

## 6. Barrier 2: Pioneer may block outbound HTTP

What we know:
- The login node reached `registry.ollama.ai` on Nov 19.
- Compute-node outbound access is **unverified**. Model pulls on Nov 20 ran inside jobs, which suggests GPU nodes have outbound access, but that is unconfirmed.

Only the **client** (Code Server CPU session) needs internet. The agent loop and the search run there; the GPU Ollama servers never talk to the web.

1. **Preflight (read-only, fail-fast):** `python3 -m search.preflight` runs on the client.
   - It does DNS + HTTPS HEAD per backend host (6 s timeout), then one live query each (`--no-query` skips that).
   - It writes nothing unless `--out`.
   - It reports proxy env vars (set/unset only).
   - Exit code 3 means no live backend works. `run_rq2_web.sh` runs it first and **refuses to start** if nothing works (no silent fallback).
2. **Fallback A: store-and-forward relay (`SEARCH_MODE=relay`).** Same protocol, no outbound access needed on Pioneer.
   - The runner answers searches only from `search_cache.jsonl`. On a miss it appends the query to `pending_queries.jsonl` and skips that attempt, without writing a row.
   - On the box: `python3 -m search.fulfil_pending --pending … --cache …`. Then upload `search_cache.jsonl` back with OnDemand **Files → Upload** into the run folder (inside ALLOWED_DIR) and resume with the same RUN_ID.
   - At temperature 0 and a fixed seed, the model reissues the same query, so each round advances every pending question by one search. That means ≤ 3 rounds, plus one more for the forced arm's reminder path.
   - Caveat: GPU non-determinism under concurrent load can change a later turn. The row then simply goes pending again (logged).
   - Tested end-to-end on the box (`tests/test_runner_e2e.sh`).
3. **Fallback B: `BACKENDS=offline`.** A local-corpus BM25 control that needs no network. It is **not** web search and must be reported as a separate "static corpus RAG" condition.
4. **Not used:** SSH tunnels, SOCKS proxies, port forwards or any other way around a network policy. If the cluster blocks egress, that is the cluster's decision. If relay is impractical, we document the web arms as blocked.

## 7. Secrets

- The Firecrawl key is read from env or a file and is never printed, logged, cached or committed. `.gitignore` covers `secrets/`, `*.key` and `.env`.
- On Pioneer, put it in `$ALLOWED_DIR/secrets/firecrawl_api_key` with `chmod 700 secrets; chmod 600 secrets/firecrawl_api_key`. ALLOWED_DIR is lab-shared storage, so the file mode matters.
- Do not put the key on the command line, where it would be visible in `ps` to other users of the node.
- Search queries are sent to third parties (Firecrawl, DuckDuckGo, Wikimedia). The CQs are public in this repo, so nothing private leaves.

## 8. Tests performed (box, 2026-12-14)

See [EXPERIMENTS.md](EXPERIMENTS.md) entry E5 for the results table. In short:
- 18 unit tests (`python3 -m unittest discover -s tests`).
- End-to-end runner test against a mock Ollama with **real** backends (`tests/test_runner_e2e.sh`): live, resume and relay.
- Live preflight of all five backends.
- A real-model smoke test with Gemma 3 4B Q4_K_M on the box CPU, labelled SMOKE and not a result (`results/smoke-box-20261214/`).


## 9. Native tool calling (Gemma 4, Dec 15)

- Gemma 4 has real tool calling. In Ollama ≥ 0.30 the gemma4 renderer/parser reports the capabilities `tools` and `thinking`. Gemma 3 in Ollama 0.13.5 had no tools capability (`2).
- So `--protocol native` (`client/native_tools.py`) runs the same experiment through the model's own function calling: tool `web_search(query)`, results as role=tool messages, and the same limits, backends, cache, arms (gated, forced = instruction + one retry, optional normgate) and logging.
- The final answer still carries `CONFIDENCE:` and `FINAL ANSWER:`.
- The text protocol stays available, and stays the comparable one for Gemma 3 vs Gemma 4.
- Serving: user-space Ollama (path A) or HF transformers (path B). Full details, parsing, resources and the comparison harness are in [GEMMA4.md](GEMMA4.md).

## 10. Confidence normalization

- Every row can carry the model's final self-reported confidence (`--confidence-all` adds the line to the v0 and ontology prompts too).
- Each row also gets a causal running-normal score (`conf_z_online`, `conf_norm_online` = Φ(z) against that model's earlier answers).
- `analysis/confidence.py` compares raw, offline-normalized and online-normalized confidence:
  - AUROC for judge correctness
  - ECE and Brier
  - near-constant and overlap tests
- Normalization is monotonic within a stationary key, so it cannot add discrimination there. It can only re-align scales that drift across models, conditions or ontology versions. See [GEMMA4.md `6](GEMMA4.md).
