# Web-search run summary: smoke-box-20261214

## gemma3-4b-SMOKE-cpu

Baseline v0 satisfied: 0/4 (0%)

| arm | satisfied | searched (rows with >=1 call) | mean calls | rescued (v0 fail -> pass) | harmed (v0 pass -> fail) | contamination-flagged | formal VERIFIED / UNSOUND / REFUTED / NO_ANSWER |
|---|---:|---:|---:|---:|---:|---:|---|
| v0+web:ddg | 0/4 (0%) | 0/4 (0%) | 0.00 | 0 | 0 | 0 | 0 / 0 / 4 / 0 |
| v0+web:firecrawl | 0/4 (0%) | 0/4 (0%) | 0.00 | 0 | 0 | 0 | 0 / 0 / 4 / 0 |
| v0+web:offline | 0/4 (0%) | 0/4 (0%) | 0.00 | 0 | 0 | 0 | 0 / 0 / 4 / 0 |
| v0+web:sdle | 0/4 (0%) | 0/4 (0%) | 0.00 | 0 | 0 | 0 | 0 / 0 / 4 / 0 |
| v0+web:wikipedia | 0/4 (0%) | 0/4 (0%) | 0.00 | 0 | 0 | 0 | 0 / 0 / 4 / 0 |
| v0+webforced:ddg | 2/4 (50%) | 4/4 (100%) | 1.00 | 2 | 0 | 1 | 2 / 0 / 2 / 0 |
| v0+webforced:firecrawl | 1/4 (25%) | 4/4 (100%) | 1.75 | 1 | 0 | 0 | 1 / 0 / 2 / 1 |
| v0+webforced:offline | 0/4 (0%) | 4/4 (100%) | 1.00 | 0 | 0 | 0 | 0 / 0 / 4 / 0 |
| v0+webforced:sdle | 2/4 (50%) | 4/4 (100%) | 1.00 | 2 | 0 | 1 | 2 / 0 / 2 / 0 |
| v0+webforced:wikipedia | 0/4 (0%) | 4/4 (100%) | 1.00 | 0 | 0 | 0 | 0 / 0 / 4 / 0 |

**Adaptive ladder** (minimum rung that satisfies; stateless rows => offline read-out). Columns: cumulative satisfied after each rung.

| ladder | v0 | +web | v1 | v2 | v3 | v4 | v5 | exhausted |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| v0 -> (no web) -> v1..v5 | 0 | - | 0 | 0 | 0 | 0 | 0 | 4 |
| v0 -> ddg -> v1..v5 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 4 |
| v0 -> firecrawl -> v1..v5 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 4 |
| v0 -> offline -> v1..v5 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 4 |
| v0 -> sdle -> v1..v5 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 4 |
| v0 -> wikipedia -> v1..v5 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 4 |

**Gate calibration (gated arms)**: first-turn self-reported confidence: mean nan on CQs the model gets right at v0 vs 86.2 on CQs it gets wrong. Search rate: nan% on v0-correct CQs vs 0% on v0-wrong CQs (a well-calibrated gate searches much more on the second).

**Agreement** (counts): sat=FALSE & formal=FALSE: 39, sat=TRUE & formal=TRUE: 5

| CQ | v0 | v0+w:ddg | v0+w:firecrawl | v0+w:offline | v0+w:sdle | v0+w:wikipedia | v0+wF:ddg | v0+wF:firecrawl | v0+wF:offline | v0+wF:sdle | v0+wF:wikipedia | v1 | v2 | v3 | v4 | v5 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| CQ-T1-04 | ✗ | ✗ | ✗ | ✗ | ✗ | ✗ | ✓1s | ✓1s | ✗1s | ✓1s | ✗1s |  |  |  |  |  |
| CQ-T2-01 | ✗ | ✗ | ✗ | ✗ | ✗ | ✗ | ✓1s! | ✗1s | ✗1s | ✓1s! | ✗1s |  |  |  |  |  |
| CQ-T3-01 | ✗ | ✗ | ✗ | ✗ | ✗ | ✗ | ✗1s | ✗2s | ✗1s | ✗1s | ✗1s |  |  |  |  |  |
| CQ-T4-05 | ✗ | ✗ | ✗ | ✗ | ✗ | ✗ | ✗1s | ✗3s | ✗1s | ✗1s | ✗1s |  |  |  |  |  |

Legend: ✓ satisfied, ✗ not, u = formally correct-but-unsound, Ns = N searches, ! = retrieved text about a REAL beamline with the same id.

