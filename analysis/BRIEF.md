# SDLE RQ2 — overnight run brief (Nov 20, 2026)

## TL;DR

The full RQ2 run (`rq2-20261120`) ran on CWRU Pioneer from 02:06:57 to 02:23:39 ET with 0 errors and 229 attempts. Gemma 3 27B satisfied **19/25** CQs (76%) and Gemma 3 4B **12/25** (48%). Without any ontology (v0) the 27B already answered 7/25 (28%) and the 4B 2/25 (8%). For the 27B almost all of the gain came from the last layer, L4 instances: it lifted the 27B from 36% to 76% (10 of 16 still-open CQs). L3 (axioms, formulas, constants) unlocked **0** CQs for either model. The 4B never solved a tier-4 CQ (0/5). Its arithmetic stays wrong at every ontology level, and 3 of its 12 passes are right answers for wrong reasons. Two scoring artifacts matter. The 27B gave the correct answer to CQ-T1-03 at v2–v5 but never wrote the required `FINAL ANSWER:` line, so it scored 0. Lenient scoring gives 27B 20/25 and 4B 13/25. Also, the fictional beamline names (I09, I15, P02, P07) match real beamlines, which lets some v0 answers "pass" by recall or luck. This is a single-seed, 25-question pilot-scale result. Treat it as hypothesis-generating.

## What ran

| | Gemma 3 4B | Gemma 3 27B | Judge |
|---|---|---|---|
| Model | `hf.co/unsloth/gemma-3-4b-it-GGUF:Q4_K_M` | `hf.co/unsloth/gemma-3-27b-it-GGUF:Q4_K_M` | `mistral-small3.2:24b` (Q4_K_M) |
| Hardware | 1× P100 16 GB, 2 cores, 16 GB RAM (job 4296884, gput035) | 1× L40S 48 GB, 4 cores, 32 GB RAM (job 4296885, gput063) | shared the 27B's L40S |
| Attempts / satisfied | 120 / 12 | 109 / 19 | 40 rows judged |
| Model time | 1001 s (02:06:58–02:23:39) | 641 s (02:06:58–02:17:38) | |

- **Client:** Code Server on the CPU partition (job 4296887, 2 cores, 8 GB RAM).
- **Software and decoding:** Ollama 0.13.5, `num_ctx` 16384, temperature 0, seed 20261119.
- **Runner:** `client/run_rq2.py` at commit `f679381`.
- **Session timing:** all three sessions started around 01:25 ET and were cancelled around 03:02 ET. They sat idle for about 40 minutes after the run finished, so roughly 1.6 h of each GPU was held for about 17 min of work.
- **Protocol:**
  - Each CQ starts a fresh, stateless chat at v0, with no ontology.
  - If the score is below 2, the next version is loaded: v1 = L0 vocabulary, v2 = +L1 taxonomy, v3 = +L2 properties, v4 = +L3 axioms/formulas/constants, v5 = +L4 instances (a fictional facility world).
  - The run stops at the first score of 2, or after v5.
- **Scoring:**
  - A rule check reads the `FINAL ANSWER:` line (numeric tolerance or entity regex).
  - A missing final line scores 0.
  - Two CQs are scored by the judge alone.
  - Three CQs need the rule check to pass and the judge to give 2.
- **Prompt sizes:** about 119 tokens at v0, 3.56k at v1, 4.83k at v2, 7.09k at v3, 8.45k at v4 and 12.5k at v5.
- **Reproducibility:** the 6-row pilot (`pilot1`) was reproduced byte-for-byte in the full run (6/6 identical answers).

## Results by tier

| Tier | 4B % satisfied | 4B median min version | 27B % satisfied | 27B median min version |
|---|---:|---:|---:|---:|
| 1 — one fact | 100% (5/5) | v3 | 80% (4/5) | v0 |
| 2 — one relation / comparison | 60% (3/5) | v2 | 80% (4/5) | v2 |
| 3 — chain or one formula | 40% (2/5) | v0/v5 (v2.5) | 80% (4/5) | v5 |
| 4 — two formulas or an axiom | 0% (0/5) | — | 80% (4/5) | v0/v5 (v2.5) |
| 5 — planning | 40% (2/5) | v0/v5 (v2.5) | 60% (3/5) | v5 |
| **All** | **48% (12/25)** | | **76% (19/25)** | |

The median is taken over satisfied CQs only. "v2.5" means two satisfied CQs, one at v0 and one at v5.

**Cumulative % satisfied by version**

| | v0 | v1 | v2 | v3 | v4 | v5 |
|---|---:|---:|---:|---:|---:|---:|
| 4B | 8 | 16 | 24 | 36 | 36 | 48 |
| 27B | 28 | 32 | 32 | 36 | 36 | 76 |

**Layer hit rate** (newly satisfied ÷ CQs still open when the layer was added)

| Layer added | 4B | 27B |
|---|---:|---:|
| none (v0) | 2/25 | 7/25 |
| L0 vocabulary | 2/23 | 1/18 |
| L1 taxonomy | 2/21 | 0/17 |
| L2 properties | 3/19 | 1/17 |
| L3 axioms | 0/16 | 0/16 |
| L4 instances | 3/16 | 10/16 |

- **Never satisfied:**
  - 4B: 13 CQs.
  - 27B: 6 CQs (T1-03, T2-03, T3-05, T4-03, T5-03, T5-05).
  - Both models: T3-05, T4-03, T5-03.
- **Latency:**
  - Median latency rises with prompt size up to v3: 27B 2.1 s → 6.3 s, 4B 3.3 s → 10.8 s.
  - It then falls at v4 (3.9 s and 3.8 s), even though v4 has more tokens. Answers get shorter there, so decode length dominates.
- **Judge vs rule:** 1 disagreement in 32 rule+judge rows (details under notable examples).
- **Regressions** (score fell at a higher version): 3 rows, all 4B, on T2-05 and T5-02.

Charts: `analysis/figures/satisfaction_curve.png`, `analysis/figures/min_version_heatmap.png` and `analysis/figures/latency_vs_tokens.png`.

![satisfaction curve](figures/satisfaction_curve.png)
![minimum version per CQ](figures/min_version_heatmap.png)
![latency vs tokens](figures/latency_vs_tokens.png)

## Notable examples

- **Correct but scored 0 (format).** 27B, CQ-T1-03, "direct superclass of LaueMonochromator". It answered "CrystalMonochromator" at v2–v5 with no `FINAL ANSWER:` line.
  - 21 rows had no final line: 7 from the 27B and 14 from the 4B.
  - Re-scoring the last line as the answer gives 27B 20/25 and 4B 13/25 (4B CQ-T2-01 at v3).
- **Leaves only.** 27B, CQ-T2-03, "all subclasses of Monochromator". It listed only DoubleCrystal, Laue and Multilayer at v1–v5, and never the intermediate CrystalMonochromator, even with the taxonomy loaded.
- **Name leak or luck.**
  - 4B, CQ-T5-04 at v0: "Diamond Beamline I09".
  - 4B, CQ-T3-02 at v0: "3 GeV", reasoned as "I09 is at the ESRF". That is the wrong facility, and the real ESRF ring is 6 GeV.
  - 27B, CQ-T2-01 at v0: "wiggler" for I15.
  - The fictional L4 names coincide with real beamline IDs.
- **Right number, wrong reasoning.**
  - 4B, CQ-T5-05 at v5: 179.4 mm against a gold of 176.94 mm. It is inside the 2% tolerance, but the derivation uses sin θ = 4.0 and tan 140°.
  - 27B, CQ-T4-05 at v0: 11.38°, where the unit errors ("12.4 keV·nm", "Si 400") cancel.
- **4B arithmetic.** CQ-T3-01 is the wavelength at 30 keV, gold 0.4133 Å. The 4B answered 4.00, 30000, 0.0499, 0.6626, 1.2398 and 1.72 Å across v0–v5. The 27B got it at v0.
- **Lenient judge.** 27B, CQ-T5-02 at v0, answered "Yes, with the Kapton heater… 45 s". The gold is the hot-air blower, 7.5 min. `mistral-small3.2` gave it 2; the rule check blocked it.
- **Abstain vs confabulate.** Before L4 is loaded, the 27B answers `UNKNOWN` on instance questions. The 4B answers with class names instead ("HybridPixelDetector, StripDetector…", "Beamline").
- **More ontology made it worse.**
  - 4B, CQ-T2-05: it said Cu (score 1) at v0, flipped to Mo with a false claim at v1 (score 0), then was correct at v2.
  - 4B, CQ-T5-02: scores went 1 → 0 → 0 → 1 from v2 to v5.

## What Opus and Fable see

Both ran locally with `claude -p` (Claude Code 2.1.316) on the same context file (`analysis/claude_context.md`). Full outputs are in `analysis/opus_claude-opus-5-5.md` and `analysis/fable_claude-fable-5-2.md`.

**Opus observations** (`--model claude-opus-5-5 --effort medium`), condensed:
- L3 never decided a CQ. The big model already knew the formulas. For the small model the bottleneck is executing the arithmetic, not having the formula.
- The 27B's gain is almost entirely L4 (10/16). Instance data helps when the model can read it, and the 4B mostly cannot (3/16).
- "Before designed" passes mix real textbook knowledge (6 of the 27B's 8) with leaks. The claim that fictional data cannot be memorised fails for names that are also real beamline IDs.
- The three CQs neither model solved all need set answers built by inference over L4. Strict all_of/none_of matching gives no partial credit.
- Latency tracks output length, not prompt length. Wall-clock comparisons are also confounded by hardware (P100 vs L40S).

**Fable hypotheses** (`--model claude-fable-5-2 --effort medium`), condensed:
- **H1 – name collisions** cause the sub-v5 passes on L4 CQs. Rename the entities to non-colliding IDs and re-run v0–v4 with 5 seeds. It is falsified if T2-01, T3-02 and T5-04 still pass at v0.
- **H2 – L3's zero is a CQ-design gap.** It would show a gain on ≥10 new CQs that need L3-specific conventions.
- **H3 – the 27B needs L4, not the cumulative stack.** Compare L4-only, L2+L4 and v5. It is falsified if L4-only loses ≥3 of 10.
- **H4 – the set-answer failures are a Turtle-join problem.** Compare raw Turtle, verbalised and materialised-inference ontologies on T2-03, T3-05, T4-03 and ≥6 new set CQs.
- **H5 – the 4B's numeric failures are execution, not knowledge.** Test with and without a calculator tool, and score the setup separately.
- **H6 – context degrades the 4B but not the 27B.** Measure regression rates in a full grid.
- **H7 – format misses are fixable.** Use JSON-schema output, or repeat the format instruction after the ontology.

## Caveats / threats to validity

- **Single seed, temperature 0 (high).** Every cell is n=1. The byte-identical pilot shows determinism, not robustness.
- **25 CQs, 5 per tier (high).** One CQ moves a tier by 20 points. Opus's Wilson 95% intervals are roughly 57–89% for 76% and 30–67% for 48%.
- **Adaptive stop-at-first-success (high).** Later layers only see the leftovers, and damage above the stop version is invisible.
- **Fictional names collide with real beamlines (high).** This undermines the "a pass below v5 is a guess or a leak" logic.
- **Strict `FINAL ANSWER` scoring (medium).** It flips 2 of 50 model×CQ outcomes.
- **LLM judge (medium).** There is one known false positive, and the 8 judge-only rows have no rule backstop.
- **Numeric tolerance (medium).** The 2% tolerance let a wrong derivation pass (T5-05).
- **Q4_K_M quantization (low–medium).** It applies to both models and the judge, and may hurt the 4B's arithmetic.
- **Same author (medium).** The ontology, the CQs and the gold answers were all written by the same author (Fable), with no domain-expert review yet.
- **Hardware differs between models (P100 vs L40S).** Latencies are not comparable across the two models.

## Proposed next experiments

1. **Ontology 0.2.0:** rename every L4 facility, beamline and device to IDs that match no real facility, and add a v0 leak screen.
2. **Full non-adaptive grid:** 25+ CQs × 6 versions × 2 models × 5 seeds at T≈0.7, scored both strict and lenient. At the observed median of about 4–8 s per attempt, 1,500 attempts per model is roughly 2–3 GPU-hours per model (an estimate).
3. **Ablations:** L4-only and L0+L4 slices, plus a verbalised (natural-language) form of the ontology.
4. **Structured output:** Ollama `format` with a JSON schema, keeping the strict text score alongside it.
5. **About 10–15 new CQs** that genuinely need L3 (thresholds, property chains), templated numeric CQs, and set or closure CQs.
6. **Small follow-ups:** a calculator-tool ablation for the 4B, and a human audit of all 40 judged rows, possibly with a second judge (American or Mistral models only).

## Decisions needed from Atharva

1. **Headline score.** Report strict (19/25 and 12/25) or lenient (20/25 and 13/25)? Should the next run switch to JSON-schema output?
2. **Rename entities.** Approve renaming the fictional entities (ontology 0.2.0) before the next run.
3. **Next run.** Approve the full grid with 5 seeds and the GPU time for it. That means two GPUs for about 2–3 h inside the 9 PM–5 AM window, with sessions cancelled the moment the work finishes. Tonight's sessions idled about 40 min.
4. **Judge audit.** Will you audit the 40 judged rows (`judge != rule` in the CSV), or just a sample? Should a second judge be added?
5. **Numeric tolerance.** Tighten it (for example to 0.5%), or add a check on the derivation?
6. **Naming.** Still open: what to call RQ2, given the October artifact table (DESIGN.md, open decision 1).

## Links

- Repo: https://github.com/atharva789/sdle-rq2-progressive-ontology
- Results CSV: https://github.com/atharva789/sdle-rq2-progressive-ontology/blob/main/results/rq2-20261120/results.csv
- Analysis tables: https://github.com/atharva789/sdle-rq2-progressive-ontology/tree/main/analysis/tables
- Opus output: https://github.com/atharva789/sdle-rq2-progressive-ontology/blob/main/analysis/opus_claude-opus-5-5.md
- Fable output: https://github.com/atharva789/sdle-rq2-progressive-ontology/blob/main/analysis/fable_claude-fable-5-2.md
