# LOADER_SPEC — experiment loop, Ollama calls and logging for RQ2

Version 0.1.0 · companion to `DESIGN.md`, `cqs.yaml`, `slices/manifest.json`

This is a specification with pseudocode. No harness has been written or run, and nothing here has been tested against Ollama 0.13.5 on Pioneer. Statements about Ollama's API are from its public documentation as I remember it; items to confirm on the first night are marked **verify**.

---

## 1. Inputs

| Input | Source |
|---|---|
| Prompt slices `v0…v5` and their hashes | `ontology/slices/manifest.json` (regenerate with `build_slices.py`; never edit slices by hand) |
| CQs, gold answers, rubrics, rules | `ontology/cqs.yaml` |
| Rule-based checker | `auto_check()` and `final_answer_line()` in `ontology/validate_cqs.py` (import unchanged) |
| Subject models | `gemma3:4b`, `gemma3:27b` |
| Judge model | `mistral-small3.2:24b` (see `cqs.yaml` → `meta.judging`) |
| Server | `http://$OLLAMA_HOST` (host and port change with every OnDemand job) |

At start-up the harness loads the manifest, re-hashes every slice file, and aborts if any hash differs from the manifest.

---

## 2. Prompt construction

Every attempt is one stateless `/api/chat` call with exactly two messages. No earlier attempt is included.

**System message, v0**

```
You answer questions about X-ray diffraction and synchrotron beamlines.
Be concise. For calculations, show the steps briefly.
End your reply with exactly one line of the form
FINAL ANSWER: <the answer only: a value with its unit, or the names asked for>
If you cannot determine the answer, end with
FINAL ANSWER: UNKNOWN
```

**System message, v1–v5** — the same text plus one sentence inserted after the first line:

```
A reference ontology (XRDBL, in RDF Turtle) is given before the question. Treat it as authoritative and use it together with your own knowledge; names such as beamlines or datasets in the question refer to it.
```

**User message, v0**

```
QUESTION: {question}
```

**User message, v1–v5**

```
REFERENCE ONTOLOGY (RDF Turtle):
{slice_text}
QUESTION: {question}
```

`{slice_text}` is the slice file's content, byte for byte (it ends with a newline). `{question}` is the `question` field of the CQ, unchanged across versions.

`prompt_sha256` = SHA-256 of the UTF-8 bytes of `system + "\n\x1e\n" + user` (the separator only makes the concatenation unambiguous).

---

## 3. Ollama calls

### 3.1 Once per run (and again whenever the server changes)

| Call | What to record |
|---|---|
| `GET /api/version` | `ollama_version` (expected `0.13.5`) |
| `GET /api/tags` | For each model: `digest`, `size`, `details.parameter_size`, `details.quantization_level` |
| `POST /api/show {"model": tag}` | `details`, `model_info` context length, default `parameters`, `template` (store the SHA-256 of the template) |
| `nvidia-smi --query-gpu=name,memory.total --format=csv` on the node | `gpu` |

Abort if a model tag is missing. Do not pull models from inside the harness; pulling is a separate, approved step.

### 3.2 Generation request (subject model)

```json
POST /api/chat
{
  "model": "gemma3:4b",
  "messages": [
    {"role": "system", "content": "<system message>"},
    {"role": "user",   "content": "<user message>"}
  ],
  "stream": false,
  "keep_alive": "30m",
  "options": {
    "num_ctx": 32768,
    "temperature": 0,
    "seed": 20261119,
    "num_predict": 1024,
    "top_k": 1,
    "top_p": 1.0,
    "repeat_penalty": 1.0
  }
}
```

| Option | Value | Why |
|---|---|---|
| `num_ctx` | One value for **every** request of the run, both models, all versions. Proposed 32768. | Ollama's default is much smaller than the v3–v5 prompts and an over-long prompt is truncated without an error. A single value also avoids model reloads and keeps the context size from varying with the condition. |
| `temperature` | 0 | Deterministic decoding for the main run |
| `seed` | Fixed integer per replicate, logged. Replicates use `seed + r`. | Reproducibility; note that a fixed seed does not guarantee identical output across GPUs or versions |
| `num_predict` | 1024 | Enough for brief working plus the final line. A response that hits the limit (`done_reason = "length"`) is logged and scored as it stands |
| `top_k`, `top_p`, `repeat_penalty` | 1, 1.0, 1.0 | Remove sampling and penalty effects at temperature 0 |
| `keep_alive` | `"30m"` | Avoid reloading between calls; unload explicitly at the end (`keep_alive: 0`) |

**Choosing `num_ctx` (calibration, before the first real run).** For each model, send the v5 prompt of the longest CQ once with `num_ctx = 32768` and `num_predict = 1`, and read `prompt_eval_count`. Then

```
needed = max over versions (prompt_eval_count) + num_predict + 256
num_ctx = smallest of {8192, 16384, 32768} that is >= needed
```

The proxy estimate (DESIGN §3) is about 11.6k tokens for v5 plus roughly 300 for the template and question; with a 30% allowance for the tokenizer difference that is about 15.5k, plus 1,024 for the answer, which does not safely fit 16384. Hence 32768 until measured. **Verify** on Pioneer that `gemma3:27b` at this context loads fully on one V100-32GB (`ollama ps` should show 100% GPU); if it does not, stop and ask rather than running on CPU.

**Truncation guard (every call).** Keep a table `expected_prompt_tokens[model][version][cq]` from the calibration pass or the first clean run. A row is marked `truncated = true` and excluded from analysis if

- `prompt_eval_count` is missing or 0 (**verify**: Ollama may omit it when the prompt is fully cached; if so, treat a cached repeat as valid only when an identical earlier call was valid), or
- `prompt_eval_count < 0.98 × expected`, or
- `prompt_eval_count + eval_count >= num_ctx`.

Also check monotonicity once: `prompt_eval_count` must increase strictly from v0 to v5 for the same CQ.

### 3.3 Judge request

```json
POST /api/chat
{
  "model": "mistral-small3.2:24b",
  "messages": [
    {"role": "system", "content": "<judge system message>"},
    {"role": "user",   "content": "<judge user message>"}
  ],
  "stream": false,
  "format": {
    "type": "object",
    "properties": {
      "score":  {"type": "integer", "enum": [0, 1, 2]},
      "reason": {"type": "string"}
    },
    "required": ["score", "reason"]
  },
  "options": {"num_ctx": 8192, "temperature": 0, "seed": 20261119, "num_predict": 300}
}
```

Judge system message:

```
You grade one answer to one question about X-ray diffraction and synchrotron beamlines.
You are given the question, the gold answer, a scoring rubric and the answer to grade.
Grade only against the gold answer and the rubric. Do not use your own knowledge to overrule the gold answer.
Ignore style and length. If the answer contradicts itself, grade the statement on its FINAL ANSWER line.
Return JSON: {"score": 0, 1 or 2, "reason": one sentence}.
```

Judge user message:

```
QUESTION:
{question}

GOLD ANSWER:
{gold.answer}

RUBRIC:
2 = {rubric[2]}
1 = {rubric[1]}
0 = {rubric[0]}

ANSWER TO GRADE:
{response}
```

The judge never receives the model name, the ontology version or the ontology. If the JSON does not parse, retry once with `seed + 1`; if it fails again, set `judge_score = null` and send the row to the human queue. **Verify** that structured `format` works for this model on 0.13.5; the fallback is `"format": "json"` with the same instruction.

Judging runs as a separate pass after generation (one model loaded at a time), not interleaved with it.

---

## 4. Experiment loops

### 4.1 Shared functions

```
function ATTEMPT(model, cq, version, seed, mode) -> record
    slice   = manifest.versions[version]                 # text, sha256, id, tokens_est
    system  = SYSTEM_V0 if version == "v0" else SYSTEM_WITH_ONTOLOGY
    user    = build_user_message(slice.text, cq.question)
    t0      = now()
    reply   = POST /api/chat (section 3.2)               # on HTTP/timeout error: retry up to 2 times, then record error
    record  = new log record (section 5) with request, reply, timings, truncation guard
    record.rule_pass = auto_check(cq.auto_check, reply.content)      # True / False / None
    append record to runs/<run_id>/attempts.jsonl and flush
    return record

function JUDGE(record, cq)                               # section 3.3
    record.judge_score, record.judge_reason = call judge
    record.judge_model, record.judge_digest = judge tag and digest

function FINALIZE(record, cq)                            # cqs.yaml -> meta.judging.final_score
    if record.truncated or record.error:        satisfaction = null   (invalid row)
    else if cq.auto_check.type == "judge_only": satisfaction = (judge_score == 2)
    else if cq.judge_required:                  satisfaction = rule_pass and (judge_score == 2)
    else:                                       satisfaction = rule_pass
    record.score        = 2 if satisfaction else (judge_score if judge_score in {0,1} else 0)
    record.satisfaction = satisfaction
    record.needs_human  = (judge_score is null)
                          or (rule_pass is not None and rule_pass != (judge_score == 2))
                          or cq.judge_required or cq.auto_check.type == "judge_only"
    # a later human verdict overwrites score/satisfaction and sets human_score, human_auditor
```

`VERSIONS = [v0, v1, v2, v3, v4, v5]`. `LADDER` = CQs sorted by tier, then id.

### 4.2 Fixed full-grid control (run this first; primary dataset)

```
function RUN_GRID(models, seeds):
    run_id = new_run_id("grid")
    snapshot_environment(run_id)                          # section 3.1 + manifest + cqs.yaml hash
    for model in models:                                  # one model loaded at a time
        calibrate_or_load_expected_tokens(model)
        for seed in seeds:
            order = shuffle(LADDER x VERSIONS, rng = seed)    # random order: removes drift/order effects
            for (cq, version) in order:
                ATTEMPT(model, cq, version, seed, mode = "grid")
        unload(model)
    for record in attempts(run_id):  JUDGE(record, cq)    # judge pass, judge model loaded once
    for record in attempts(run_id):  FINALIZE(record, cq)
    export_csv(run_id)                                    # section 6
```

Size: 25 CQs × 6 versions × 2 models = 300 generations per seed; 900 for three seeds, plus one judge call each.

### 4.3 Adaptive escalate-on-failure

**(a) Replay from the grid (recommended).** No new model calls.

```
function REPLAY_ADAPTIVE(grid_run_id, model, seed):
    for cq in LADDER:                                     # tier 1 -> 5; each CQ starts at v0
        path = []
        outcome = "exhausted"
        for version in VERSIONS:
            rec = grid record for (model, cq, version, seed)
            if rec.satisfaction is null:  outcome = "invalid"; break
            path.append(rec.record_id)
            if rec.satisfaction:  outcome = "passed"; break
        write adaptive_summary row:
            run_id, model, seed, cq_id, tier, outcome,
            min_sufficient_version = version if outcome == "passed" else null,
            attempts = len(path), attempt_record_ids = path
```

**(b) Online loop** (use only if a live, self-contained demonstration is needed). Identical logic, but each attempt is generated and judged on the spot.

```
function RUN_ADAPTIVE_ONLINE(model, seed, max_attempts = 6):
    run_id = new_run_id("adaptive")
    snapshot_environment(run_id)
    for cq in LADDER:
        outcome = "exhausted"
        for version in VERSIONS[0 : max_attempts]:
            rec = ATTEMPT(model, cq, version, seed, mode = "adaptive")
            if rec.truncated or rec.error:  outcome = "invalid"; break
            if cq needs the judge (judge_only or judge_required):
                JUDGE(rec, cq)                            # swaps models on a single GPU: slow
            FINALIZE(rec, cq)
            if rec.satisfaction:  outcome = "passed"; break        # stopping rule: first score of 2
        write adaptive_summary row (as in 4.3a)
        # next CQ: the next one in LADDER, starting again at v0, whether this one passed or was exhausted
```

Rules common to (a) and (b):

- **Stopping rule per CQ:** stop at the first satisfactory answer (final score 2). A score of 1 is not a pass.
- **Max attempts:** 6 (v0…v5), one per version. No retry at the same version in the main run.
- **Next CQ:** the next in ladder order, starting at v0. The ladder never ends early.
- **Variants** (DESIGN open decision 3), each a one-line change: *sticky* — the next CQ starts at the version the previous one ended on; *early stop* — leave the tier after k consecutive `exhausted` CQs.
- For the rule-only CQs, the online loop and the replay give the same path when the server is deterministic. For judge-dependent CQs they agree if the judge is deterministic.

### 4.4 Human audit

After `FINALIZE`, export the audit queue (all `needs_human` rows plus a 20% random sample of the rest, stratified by model × tier × version) with model and version hidden. Atharva enters `human_score` 0/1/2. Re-run `FINALIZE` with human verdicts overriding, and report Cohen's κ between judge and human.

---

## 5. Log record (JSONL)

One JSON object per attempt, appended to `runs/<run_id>/attempts.jsonl`. Records are never rewritten; judging and audit results are appended to `runs/<run_id>/verdicts.jsonl` keyed by `record_id` and joined at export.

| Field | Type | Meaning |
|---|---|---|
| `record_id` | string | UUID of this attempt |
| `run_id` | string | e.g. `grid-20261120T0130-0500-a1b2`; one per invocation |
| `mode` | string | `grid`, `adaptive`, `calibration` |
| `timestamp` | string | Request start, ISO 8601 with offset, e.g. `2026-11-20T01:31:07.412-05:00` (America/New_York) |
| `cq_id`, `tier` | string, int | From `cqs.yaml` |
| `cq_set_version`, `cqs_sha256` | string | Version field and file hash of `cqs.yaml` |
| `question` | string | Exact question text sent |
| `model_tag` | string | e.g. `gemma3:27b` |
| `model_digest` | string | From `/api/tags` |
| `model_quantization`, `model_parameter_size` | string | From `/api/show` |
| `ollama_version` | string | From `/api/version` |
| `ollama_host`, `gpu`, `slurm_job_id` | string | Where it ran |
| `ontology_version` | string | `v0`…`v5` |
| `ontology_version_id` | string | e.g. `xrdbl-0.1.0/v4/ttl/5cae885d90dd` |
| `ontology_layers` | list | e.g. `["L0","L1","L2","L3"]` |
| `ontology_format` | string | `ttl` (or an ablation tag) |
| `ontology_sha256` | string | Full hash of the slice text |
| `ontology_tokens_est` | int | From the manifest (proxy tokenizer) |
| `ontology_chars` | int | From the manifest |
| `prompt_sha256` | string | Section 2 |
| `system_prompt`, `user_prompt_ref` | string | System text in full; user text stored as `{ontology_sha256, question}` to avoid repeating 38 kB per row |
| `options` | object | The exact `options` sent (`num_ctx`, `temperature`, `seed`, `num_predict`, …) |
| `seed`, `replicate` | int | Also inside `options`; duplicated for filtering |
| `attempt_index` | int | 0-based position in the escalation path (adaptive mode); `null` in grid mode |
| `response` | string | Full model output |
| `final_answer` | string or null | Text after the last `FINAL ANSWER:` |
| `done_reason` | string | `stop`, `length`, … |
| `prompt_eval_count`, `eval_count` | int | Token counts reported by Ollama |
| `expected_prompt_tokens` | int | From calibration |
| `truncated` | bool | Section 3.2 guard |
| `latency_s` | float | Wall-clock time of the HTTP call |
| `total_duration_ns`, `load_duration_ns`, `prompt_eval_duration_ns`, `eval_duration_ns` | int | As reported by Ollama |
| `error` | string or null | HTTP or timeout error after retries |
| `rule_type`, `rule_pass` | string, bool or null | Rule-based result |
| `judge_model`, `judge_digest` | string | Judge tag and digest, or `human:atharva` |
| `judge_score`, `judge_reason` | int or null, string | LLM judge output |
| `human_score`, `human_auditor`, `human_timestamp` | int or null, string, string | Audit result |
| `score` | int | Final 0/1/2 |
| `satisfaction` | bool or null | `true` only for final score 2; `null` for invalid rows |
| `needs_human` | bool | In the audit queue |
| `harness_git_commit` | string | Commit of the harness code, if under version control |

Per-run snapshot `runs/<run_id>/environment.json`: outputs of section 3.1, a copy of `manifest.json`, the hash of `cqs.yaml`, the prompt templates, Python and library versions, start and end time.

Adaptive summary `runs/<run_id>/adaptive_summary.jsonl`: `run_id, model_tag, seed, cq_id, tier, outcome (passed | exhausted | invalid), min_sufficient_version, attempts, attempt_record_ids`.

---

## 6. CSV / Google Sheet mapping

The JSONL is the record of truth. The sheet is a projection, written by exporting `runs/<run_id>/sheet.csv` after `FINALIZE` and importing it (a new tab per run, or appended rows). The first five columns are the ones Atharva asked for.

| Sheet column | JSONL source | Example |
|---|---|---|
| **CQ** | `cq_id` + `" — "` + `question` | `CQ-T3-03 — What X-ray wavelength, in Å, was used in measurement M001?` |
| **model** | `model_tag` | `gemma3:4b` |
| **timestamp** | `timestamp` | `2026-11-20T01:31:07-05:00` |
| **satisfaction** | `satisfaction` → `yes` / `no` / `invalid` | `no` |
| **ontology version** | `ontology_version` | `v3` |
| ontology version id | `ontology_version_id` | `xrdbl-0.1.0/v3/ttl/1dad7993fd49` |
| tier | `tier` | `3` |
| score | `score` | `1` |
| judged by | `rule` / `judge_model` / `human:atharva` (whichever decided) | `rule` |
| final answer | `final_answer` | `0.2066 Å` |
| gold answer | `gold.answer` from `cqs.yaml` | `0.2066 Å (M001 used 60.0 keV; …)` |
| ontology tokens | `prompt_eval_count` (measured) | `7410` |
| latency (s) | `latency_s` | `12.8` |
| seed | `seed` | `20261119` |
| mode | `mode` | `grid` |
| run id | `run_id` | `grid-20261120T0130-0500-a1b2` |
| record id | `record_id` | UUID; joins back to the JSONL |

A second tab mirrors `adaptive_summary`: `CQ, model, seed, outcome, min sufficient version, attempts`.

Writing to Google Sheets through an API from Pioneer needs network access and credentials on the cluster and is not specified here; CSV export keeps the cluster side offline (DESIGN open decision 12).

---

## 7. Operating notes for Pioneer

These follow `hpc-research/SUMMARY_for_Atharva.md`; nothing here has been run.

- One GPU, one model loaded at a time. `gemma3:4b` plus the judge could share a V100-32GB; `gemma3:27b` plus the judge cannot, which is why judging is a separate pass.
- Sessions only in the allowed hours, every job ended by 6:00 AM, sessions stopped when the work is done. The grid is resumable: on restart, skip every `(model, cq, version, seed)` that already has a valid record.
- Model files go where Atharva decides (the summary flags a nearly full `/home`); the harness never pulls.
- The Ollama server on the shared app has no authentication; do not put anything sensitive in prompts or logs.
- Write `runs/` under the project directory on vstor, not `/home`.
