# RQ2 overnight run rq2-20261120 — context for analysis

## Setup
- XRDBL reference ontology (written from scratch, v0.1.0), 5 cumulative layers by *knowledge type*: L0 vocabulary (SKOS glossary), L1 taxonomy (OWL classes), L2 properties (domains/ranges/units), L3 axioms + formulas + universal constants (Cu/Mo Kα1, Si reflections), L4 instances (an invented world: fictional facilities/beamlines B04, I09, I15, P02, P07, lab XRD1, measurements, samples). Versions: v0 = no ontology, v1 = L0, v2 = L0-L1, v3 = L0-L2, v4 = L0-L3, v5 = L0-L4. Turtle text in the prompt. Derived values never stored. Design claim: since L4 is fictional, a correct answer below v5 on an L4-dependent CQ is "a guess or a leak".
- 25 CQs, 5 tiers x 5 (T1 one fact; T2 one relational step/closure/comparison; T3 3+ facts chained or one formula; T4 two formulas chained or axiom-entailed; T5 planning against several requirements). Each CQ has a designed min_version (first version containing the needed knowledge).
- Models: Gemma 3 4B and Gemma 3 27B instruct, Unsloth GGUF Q4_K_M, Ollama 0.13.5, num_ctx 16384, temperature 0, seed 20261119, single seed. 4B on 1x P100 16GB; 27B + judge (mistral-small3.2:24b, Q4_K_M) on 1x L40S 48GB. CWRU Pioneer HPC, 2026-11-20 02:06:57-02:23:39 ET.
- Protocol: per CQ, fresh stateless chat at v0; if score<2 step up one version; stop at first score 2 or after v5. Required format: final line "FINAL ANSWER: ...". Scoring: rule-based auto_check on the FINAL ANSWER line (numeric tolerance or entity regex all_of/none_of); missing FINAL ANSWER line = 0. judge_only CQs (T1-02, T2-05) scored by the judge alone; judge_required CQs (T2-04, T5-02, T5-03) need rule pass AND judge=2.
- Totals: 27B 109 attempts, 19/25 satisfied, 641 s wall; 4B 120 attempts, 12/25 satisfied, 1001 s; 0 errors. Pilot (6 rows) reproduced byte-identical answers in the full run.

## CQ list
| id | tier | designed min | check | question |
|---|---|---|---|---|
| CQ-T1-01 | 1 | v1 | entities | In synchrotron beamline optics, what does the abbreviation CRL stand for? |
| CQ-T1-02 | 1 | v1 | judge_only +judge | In X-ray diffraction, what is meant by the d-spacing? |
| CQ-T1-03 | 1 | v2 | entities | In the XRDBL reference ontology, what is the direct superclass of the class LaueMonochromator? |
| CQ-T1-04 | 1 | v4 | numeric | What is the wavelength of Cu K-alpha1 radiation, in ångström? |
| CQ-T1-05 | 1 | v5 | numeric | What is the highest photon energy, in keV, available at beamline P02 of the Example Light Source (ELS)? |
| CQ-T2-01 | 2 | v5 | entities | What type of X-ray source does beamline I15 of the Fictional Northern Synchrotron (FNS) use? |
| CQ-T2-02 | 2 | v5 | entities | At beamline B04 of the Example Light Source (ELS), which motor mnemonic is used for the vertical translation of the sample stage? |
| CQ-T2-03 | 2 | v2 | entities | In the XRDBL reference ontology, list every class that is a direct or indirect subclass of Monochromator. |
| CQ-T2-04 | 2 | v3 | entities +judge | In the XRDBL reference ontology, which property links a measurement to the sample environment that was used in it, and what are the declared domain and range of that property? |
| CQ-T2-05 | 2 | v4 | judge_only +judge | The same set of lattice planes is measured in first order, once with Cu K-alpha1 and once with Mo K-alpha1 radiation. Which radiation gives the larger scattering angle 2theta, and why? |
| CQ-T3-01 | 3 | v4 | numeric | What is the wavelength, in Å, of X-rays with a photon energy of 30.0 keV? |
| CQ-T3-02 | 3 | v5 | numeric | What is the electron energy, in GeV, of the storage ring of the facility that hosts beamline I09? |
| CQ-T3-03 | 3 | v5 | numeric | What X-ray wavelength, in Å, was used in measurement M001? |
| CQ-T3-04 | 3 | v5 | entities | Dataset DS001_pdf was computed from other data. Which detector recorded the raw data that it ultimately derives from? Give the detector and its type. |
| CQ-T3-05 | 3 | v5 | entities | Which of the synchrotron beamlines described in the reference ontology have at least one photon-counting detector, according to the ontology's classification of detectors? |
| CQ-T4-01 | 4 | v4 | numeric | A cubic crystal has lattice parameter a = 4.050 Å. At what scattering angle 2theta, in degrees, does its first-order (2 2 0) reflection appear with 22.00 keV X-rays? |
| CQ-T4-02 | 4 | v5 | numeric | Measurement M005 was made on a laboratory diffractometer. At what scattering angle 2theta, in degrees, is the first-order (2 0 0) reflection of the measured sample expected? |
| CQ-T4-03 | 4 | v5 | entities | Which of the synchrotron beamlines described in the reference ontology support powder diffraction, either stated directly or entailed by the ontology's axioms? |
| CQ-T4-04 | 4 | v5 | entities | Which beamlines described in the reference ontology are members of the class HighEnergyBeamline under the ontology's definition of that class? |
| CQ-T4-05 | 4 | v5 | numeric | At what Bragg angle, in degrees, must the monochromator crystals of beamline B04 be set so that the beamline delivers 10.00 keV photons in first order? |
| CQ-T5-01 | 5 | v5 | entities | I want to collect total-scattering (PDF) data on a powder held at 1500 K. Which beamline described in the reference ontology can do this, and with which sample environment? |
| CQ-T5-02 | 5 | v5 | entities +judge | At beamline B04, can my sample be heated from 300 K to 1200 K in less than 10 minutes? If yes, say with which sample environment and how long it takes at that device's maximum heating rate. |
| CQ-T5-03 | 5 | v5 | numeric +judge | The reference ontology states a minimum Qmax for total scattering. Using each beamline's highest photon energy and its largest recordable scattering angle, compute the Qmax (in 1/Å) that beamline P07 and beamline P02 can reach, and say for each whether it meets that requirement. |
| CQ-T5-04 | 5 | v5 | entities | My experiment needs a pressure of 30 GPa, a beam no larger than 5 µm in both directions, and a photon energy of at least 30 keV. Which beamline described in the reference ontology satisfies all three requirements? |
| CQ-T5-05 | 5 | v5 | numeric | For a measurement at beamline B04 with 12.0 keV X-rays, the detector is perpendicular to the beam and the direct beam hits its centre. What is the largest sample-to-detector distance, in mm, at which the complete diffraction ring from lattice planes with d = 1.50 Å still fits on the detector? |

## Minimum satisfying version per CQ (scores per attempted version v0..)

| cq_id    | designed_min_version   | gemma3-4b   | gemma3-4b_scores   | gemma3-27b   | gemma3-27b_scores   |
|:---------|:-----------------------|:------------|:-------------------|:-------------|:--------------------|
| CQ-T1-01 | v1                     | v1          | 0 2                | v0           | 2                   |
| CQ-T1-02 | v1                     | v1          | 1 2                | v0           | 2                   |
| CQ-T1-03 | v2                     | v3          | 0 0 0 2            | never        | 0 0 0 0 0 0         |
| CQ-T1-04 | v4                     | v3          | 0 0 0 2            | v0           | 2                   |
| CQ-T1-05 | v5                     | v5          | 0 0 0 0 0 2        | v5           | 0 0 0 0 0 2         |
| CQ-T2-01 | v5                     | never       | 0 0 0 0 0 0        | v0           | 2                   |
| CQ-T2-02 | v5                     | never       | 0 0 0 0 0 0        | v5           | 0 0 0 0 0 2         |
| CQ-T2-03 | v2                     | v2          | 0 0 2              | never        | 0 0 0 0 0 0         |
| CQ-T2-04 | v3                     | v3          | 1 1 1 2            | v3           | 0 0 0 2             |
| CQ-T2-05 | v4                     | v2          | 1 0 2              | v1           | 0 2                 |
| CQ-T3-01 | v4                     | never       | 0 0 0 0 0 0        | v0           | 2                   |
| CQ-T3-02 | v5                     | v0          | 2                  | v5           | 0 0 0 0 0 2         |
| CQ-T3-03 | v5                     | never       | 0 0 0 0 0 0        | v5           | 0 0 0 0 0 2         |
| CQ-T3-04 | v5                     | v5          | 0 0 0 0 0 2        | v5           | 0 0 0 0 0 2         |
| CQ-T3-05 | v5                     | never       | 0 0 0 0 0 0        | never        | 0 0 0 0 0 0         |
| CQ-T4-01 | v4                     | never       | 0 0 0 0 0 0        | v0           | 2                   |
| CQ-T4-02 | v5                     | never       | 0 0 0 0 0 0        | v5           | 0 0 0 0 0 2         |
| CQ-T4-03 | v5                     | never       | 0 0 0 0 0 0        | never        | 0 0 0 0 0 0         |
| CQ-T4-04 | v5                     | never       | 0 0 0 0 0 0        | v5           | 0 0 0 0 0 2         |
| CQ-T4-05 | v5                     | never       | 0 0 0 0 0 0        | v0           | 2                   |
| CQ-T5-01 | v5                     | never       | 0 0 0 0 0 0        | v5           | 0 0 0 0 0 2         |
| CQ-T5-02 | v5                     | never       | 0 0 1 0 0 1        | v5           | 0 0 0 0 1 2         |
| CQ-T5-03 | v5                     | never       | 0 0 0 0 0 0        | never        | 0 0 0 0 0 1         |
| CQ-T5-04 | v5                     | v0          | 2                  | v5           | 0 0 0 0 0 2         |
| CQ-T5-05 | v5                     | v5          | 0 0 0 0 0 2        | never        | 0 0 0 0 0 0         |

## Per-tier summary
|   tier |   n |   gemma3-4b_pct_sat |   gemma3-4b_n_sat | gemma3-4b_median_min_v   |   gemma3-4b_at_v0 |   gemma3-27b_pct_sat |   gemma3-27b_n_sat | gemma3-27b_median_min_v   |   gemma3-27b_at_v0 |
|-------:|----:|--------------------:|------------------:|:-------------------------|------------------:|---------------------:|-------------------:|:--------------------------|-------------------:|
|      1 |   5 |                 100 |                 5 | v3                       |                 0 |                   80 |                  4 | v0                        |                  3 |
|      2 |   5 |                  60 |                 3 | v2                       |                 0 |                   80 |                  4 | v2                        |                  1 |
|      3 |   5 |                  40 |                 2 | v2.5                     |                 1 |                   80 |                  4 | v5                        |                  1 |
|      4 |   5 |                   0 |                 0 | —                        |                 0 |                   80 |                  4 | v2.5                      |                  2 |
|      5 |   5 |                  40 |                 2 | v2.5                     |                 1 |                   60 |                  3 | v5                        |                  0 |

## Cumulative % satisfied by version
| Unnamed: 0   |   gemma3-4b |   gemma3-27b |
|:-------------|------------:|-------------:|
| v0           |           8 |           28 |
| v1           |          16 |           32 |
| v2           |          24 |           32 |
| v3           |          36 |           36 |
| v4           |          36 |           36 |
| v5           |          48 |           76 |

## Marginal gains per layer (newly satisfied / CQs still open at that version)
| model      | version   | layer_added   |   cqs_attempted |   newly_satisfied |   hit_rate_pct |   mean_prompt_tokens |
|:-----------|:----------|:--------------|----------------:|------------------:|---------------:|---------------------:|
| gemma3-4b  | v0        | none          |              25 |                 2 |            8   |                  119 |
| gemma3-4b  | v1        | L0 vocabulary |              23 |                 2 |            8.7 |                 3562 |
| gemma3-4b  | v2        | L1 taxonomy   |              21 |                 2 |            9.5 |                 4827 |
| gemma3-4b  | v3        | L2 properties |              19 |                 3 |           15.8 |                 7092 |
| gemma3-4b  | v4        | L3 axioms     |              16 |                 0 |            0   |                 8454 |
| gemma3-4b  | v5        | L4 instances  |              16 |                 3 |           18.8 |                12506 |
| gemma3-27b | v0        | none          |              25 |                 7 |           28   |                  119 |
| gemma3-27b | v1        | L0 vocabulary |              18 |                 1 |            5.6 |                 3565 |
| gemma3-27b | v2        | L1 taxonomy   |              17 |                 0 |            0   |                 4827 |
| gemma3-27b | v3        | L2 properties |              17 |                 1 |            5.9 |                 7092 |
| gemma3-27b | v4        | L3 axioms     |              16 |                 0 |            0   |                 8452 |
| gemma3-27b | v5        | L4 instances  |              16 |                10 |           62.5 |                12504 |

## Latency by version
| model      | ontology_version   |   n |   median_latency_s |   mean_prompt_tokens |
|:-----------|:-------------------|----:|-------------------:|---------------------:|
| gemma3-27b | v0                 |  25 |               2.11 |               119.04 |
| gemma3-27b | v1                 |  18 |               3.51 |              3564.78 |
| gemma3-27b | v2                 |  17 |               3.99 |              4827.41 |
| gemma3-27b | v3                 |  17 |               6.31 |              7092.41 |
| gemma3-27b | v4                 |  16 |               3.92 |              8452.5  |
| gemma3-27b | v5                 |  16 |               4.89 |             12504.5  |
| gemma3-4b  | v0                 |  25 |               3.27 |               119.04 |
| gemma3-4b  | v1                 |  23 |               6.09 |              3561.78 |
| gemma3-4b  | v2                 |  21 |               8.44 |              4826.62 |
| gemma3-4b  | v3                 |  19 |              10.76 |              7091.89 |
| gemma3-4b  | v4                 |  16 |               3.77 |              8453.94 |
| gemma3-4b  | v5                 |  16 |               8.18 |             12505.9  |

## Other computed facts
```json
{
 "judge": {
  "rows_judged": 40,
  "rows_rule_plus_judge": 32,
  "rows_judge_only": 8,
  "disagreements": 1,
  "disagreement_detail": [
   {
    "model": "gemma3-27b",
    "cq_id": "CQ-T5-02",
    "ontology_version": "v0",
    "notes": "rule/judge disagree (rule=False judge=2); final_line=45 s"
   }
  ]
 },
 "regressions": {
  "n_rows": 3,
  "n_model_cq": 2,
  "by_model": {
   "gemma3-4b": 3
  }
 },
 "score_dist": {
  "gemma3-27b": {
   "0": 88,
   "1": 2,
   "2": 19
  },
  "gemma3-4b": {
   "0": 101,
   "1": 7,
   "2": 12
  }
 },
 "vs_design": {
  "gemma3-4b": {
   "never": 13,
   "at designed": 7,
   "before designed": 4,
   "after designed": 1
  },
  "gemma3-27b": {
   "at designed": 11,
   "before designed": 8,
   "never": 6
  }
 },
 "before_design": {
  "gemma3-4b": [
   {
    "cq_id": "CQ-T1-04",
    "gemma3-4b": "v3",
    "designed_min_version": "v4"
   },
   {
    "cq_id": "CQ-T2-05",
    "gemma3-4b": "v2",
    "designed_min_version": "v4"
   },
   {
    "cq_id": "CQ-T3-02",
    "gemma3-4b": "v0",
    "designed_min_version": "v5"
   },
   {
    "cq_id": "CQ-T5-04",
    "gemma3-4b": "v0",
    "designed_min_version": "v5"
   }
  ],
  "gemma3-27b": [
   {
    "cq_id": "CQ-T1-01",
    "gemma3-27b": "v0",
    "designed_min_version": "v1"
   },
   {
    "cq_id": "CQ-T1-02",
    "gemma3-27b": "v0",
    "designed_min_version": "v1"
   },
   {
    "cq_id": "CQ-T1-04",
    "gemma3-27b": "v0",
    "designed_min_version": "v4"
   },
   {
    "cq_id": "CQ-T2-01",
    "gemma3-27b": "v0",
    "designed_min_version": "v5"
   },
   {
    "cq_id": "CQ-T2-05",
    "gemma3-27b": "v1",
    "designed_min_version": "v4"
   },
   {
    "cq_id": "CQ-T3-01",
    "gemma3-27b": "v0",
    "designed_min_version": "v4"
   },
   {
    "cq_id": "CQ-T4-01",
    "gemma3-27b": "v0",
    "designed_min_version": "v4"
   },
   {
    "cq_id": "CQ-T4-05",
    "gemma3-27b": "v0",
    "designed_min_version": "v5"
   }
  ]
 },
 "no_final_line": {
  "gemma3-27b": 7,
  "gemma3-4b": 14
 },
 "no_final_line_lenient": {
  "rows": 21,
  "would_pass": [
   {
    "model": "gemma3-27b",
    "cq_id": "CQ-T1-03",
    "version": "v2",
    "judge_required": false
   },
   {
    "model": "gemma3-27b",
    "cq_id": "CQ-T1-03",
    "version": "v3",
    "judge_required": false
   },
   {
    "model": "gemma3-27b",
    "cq_id": "CQ-T1-03",
    "version": "v4",
    "judge_required": false
   },
   {
    "model": "gemma3-27b",
    "cq_id": "CQ-T1-03",
    "version": "v5",
    "judge_required": false
   },
   {
    "model": "gemma3-4b",
    "cq_id": "CQ-T1-03",
    "version": "v2",
    "judge_required": false
   },
   {
    "model": "gemma3-4b",
    "cq_id": "CQ-T2-01",
    "version": "v3",
    "judge_required": false
   }
  ]
 },
 "pilot_overlap": {
  "pilot_rows": 6,
  "overlap": 6,
  "identical_answers": 6,
  "same_score": 6
 },
 "both_never": [
  "CQ-T3-05",
  "CQ-T4-03",
  "CQ-T5-03"
 ]
}
```

## Analyst notes from reading answers (verified against results.csv)
- 27B CQ-T1-03 (direct superclass of LaueMonochromator): answered "CrystalMonochromator" (correct) at v2-v5 but never wrote the "FINAL ANSWER:" line, so scored 0 every time. Lenient re-score (last line as final line) would satisfy at v2 -> 27B 20/25; 4B CQ-T2-01 would pass at v3 -> 4B 13/25.
- 27B CQ-T2-03 (all subclasses of Monochromator): at v1-v5 lists only the leaves "DoubleCrystalMonochromator, LaueMonochromator, MultilayerMonochromator", omitting the intermediate CrystalMonochromator, even with the taxonomy loaded.
- 27B CQ-T3-05 v5: "P02, P07, I09" (gold P07, B04, I15, I09; not P02). 27B CQ-T4-03 v5: "P02, P07, B04" (missing I09; it did get the axiom-entailed P07). 27B at v2-v4 often answers UNKNOWN on L4-dependent CQs (appropriate abstention); 4B instead answers with ontology class names ("HybridPixelDetector, StripDetector...", "Beamline", "PowderDiffraction") - type/instance confusion once the ontology is loaded.
- 4B arithmetic collapses: CQ-T3-01 (wavelength at 30 keV, textbook, gold 0.4133 Å) answers across v0..v5: 4.00, 30000, 0.0499, 0.6626, 1.2398, 1.72 Å. CQ-T4-05: 6.125, 0.28, 0.00049, 8.27, 14.48, 87.48 deg. 27B solved T3-01, T4-01, T4-05 at v0 from textbook knowledge.
- Spurious passes: 4B CQ-T3-02 v0 "3 GeV" via "I09 is at ESRF ... 3 GeV" (wrong facility; the real ESRF ring is 6 GeV) - right number, wrong reason. 4B CQ-T5-04 v0 "Diamond Beamline I09" - the fictional beamline names coincide with real beamline designations (Diamond I09/I15, PETRA III P02/P07), so "fictional = unmemorisable" does not fully hold. 27B CQ-T2-01 v0 "wiggler" for I15 without ontology (possibly real-world knowledge leaking through the name). 4B CQ-T5-05 v5 "179.4" passes the 2% numeric tolerance (gold 176.94) with wrong reasoning (sin θ = 4.0, uses tan 140°). 27B CQ-T4-05 v0 11.38° passes but labels the d as "Si 400" and uses "12.4 keV·nm" (unit errors that cancel); it guessed the Si(111) d-spacing that the fictional B04 crystal happens to use.
- Judge leniency: the one rule/judge disagreement is 27B CQ-T5-02 v0: answer "Yes, with the Kapton heater... 45 s" (wrong device, wrong time; gold: hot-air blower, 7.5 min). mistral-small3.2 gave 2 ("correctly identifies a heating device and provides the correct time"); the rule blocked it.
- Score regressions (score fell at a higher version; only possible after a score-1 partial): 4B CQ-T2-05 v0=1 (Cu, wrong reason) -> v1=0 (switched to Mo, claiming Mo has the longer wavelength) -> v2=2; 4B CQ-T5-02 v2=1 -> v3=0, v4=0 -> v5=1.
- Latency is non-monotonic in prompt tokens: both models' median latency at v4 (~8.45k tokens) is lower than at v3 (~7.09k) as answers get shorter (more UNKNOWN / short answers); decode length dominates prefill. 4B median answer length at v5 is 70 chars.
- L3 (axioms + formulas + constants) added 0 newly satisfied CQs for both models (16 still-open CQs each). L4 (instances) gave 10/16 for 27B and 3/16 for 4B.


## Ontology DESIGN.md (excerpt: scope, rationale, protocol)

# XRDBL — layered reference ontology and progressive-loading protocol for RQ2

Version 0.1.0 · written 2026-11-19 · for Atharva Gupta (SDLE, CWRU)

**What RQ2 is here.** Two Gemma models (`gemma3:4b`, `gemma3:27b`) on Ollama 0.13.5 answer competency questions (CQs) of rising difficulty about X-ray diffraction and synchrotron beamlines. When an answer is not satisfactory, a reference ontology is loaded into the prompt one layer at a time until the answer is satisfactory or the layers run out. Every attempt is logged.

This is Atharva's 13 Nov experiment. It is not the "RQ2 = form of the ontology" row of the October artifact table (see `RQ2_brief.md` §5.1); the naming needs a decision (open decision 1).

**Files in `ontology/`**

| File | Purpose |
|---|---|
| `L0_vocabulary.ttl` … `L4_instances.ttl` | The five layers (hand-written; the source of truth) |
| `xrdbl_full.ttl` | Merged ontology, one header (generated) |
| `xrdbl_full.trig` | Same content, one named graph per layer (generated) |
| `slices/v0…v5`, `slices/manifest.json` | Exact prompt texts with SHA-256, sizes, counts (generated) |
| `build_slices.py` | Validates the layers and regenerates everything generated |
| `cqs.yaml` | 25 CQs in 5 tiers, gold answers, rubrics, judging rules |
| `validate_cqs.py` | Re-derives every gold answer; reference rule-based judge |
| `LOADER_SPEC.md` | Experiment loop, Ollama parameters, log schema |

---

## 1. Scope

**In scope.** Facilities and storage rings; beamlines and laboratory diffractometers; X-ray sources (bending magnet, undulator, wiggler, sealed tube); optics (monochromators, mirrors, lenses, slits); detectors; sample environments; motors; samples and calibrants; measurement techniques (XRD family, total scattering, SAXS as a neighbour); the physics needed to plan and read a diffraction measurement (photon energy, wavelength, Bragg's law, d-spacing, 2θ, Q, flux, bandpass, resolution, flat-detector geometry); measurements, datasets and their provenance.

**Out of scope.** Materials science and crystallography beyond cubic d-spacings (space groups, structure factors, Rietveld refinement); spectroscopy and imaging; accelerator physics beyond ring energy; proposal and safety administration; detector electronics; beamline control software beyond motor mnemonics; any real facility's data.

**No seed ontology.** Krina's MDS-Onto beamline subset was not available. XRDBL is written from scratch. It makes no claim of alignment with MDS-Onto, and nothing in it was copied from or checked against that ontology. The scope (facilities, beamlines, detectors, capabilities; materials science left out) follows the description in the brief only.

**Namespace.** `https://w3id.org/sdle/xrdbl#` is a **placeholder**. It is not registered at w3id.org and does not resolve.

**External vocabularies reused by IRI** (nothing is imported or fetched; every reused term is declared locally so the files parse offline):

| Vocabulary | Terms used | Where |
|---|---|---|
| SKOS | `Concept`, `prefLabel`, `altLabel`, `definition`, `broader` | L0, L1, L3 |
| OWL 2 / RDFS / XSD | classes, properties, restrictions, chains, datatypes | L1–L4 |
| PROV-O | `Activity`, `Entity`, `Person`, `wasGeneratedBy`, `wasDerivedFrom`, `wasAssociatedWith`, `startedAtTime` | L1, L2, L4 |
| QUDT | `qudt:Unit`, `qudt:symbol`, twelve `unit:` IRIs | L2 |
| Dublin Core Terms | `title`, `description` | file headers only |

The twelve QUDT unit IRIs (`unit:KiloEV`, `GigaEV`, `ANGSTROM`, `DEG`, `K`, `K-PER-MIN`, `GigaPA`, `MilliM`, `MicroM`, `SEC`, `HZ`, `UNITLESS`) were written from memory and **not checked against a QUDT release** (no network). Each carries a local `qudt:symbol`, so nothing depends on them resolving. Two units have no QUDT IRI I was sure of and are project-local: `:PhotonsPerSecond`, `:PerAngstrom`.

---

## 2. Design rationale

1. **A layer is a kind of knowledge, not a slice of topics.** L0 says what words mean, L1 how things are classified, L2 how they relate and in what units, L3 what must hold and how quantities are computed, L4 what exists in one particular world. This gives "more ontology" a definite meaning (one of the five candidate axes left open in the 13 Nov theory session: knowledge-type layers) and lets each CQ name the layers it needs.
2. **L0–L3 are general; L4 is particular.** Everything in L0–L3 would be true at any facility. Everything in L4 is invented. A reader can therefore tell whether a model succeeded with general domain knowledge or needed the instance data.
3. **Layers are cumulative.** L(k) only adds triples. The same IRI gains statements as layers are added: `:Beamline` is a SKOS concept in L0, also an OWL class in L1 (OWL 2 punning), a domain of properties in L2, constrained in L3, instantiated in L4. `build_slices.py` rejects any forward reference.
4. **Derived values are never stored.** Wavelengths of measurements, Bragg angles, Qmax, class memberships that follow from axioms are absent, so those CQs cannot be answered by copying.
5. **The glossary does not give away the hierarchy.** L0 definitions avoid genus phrases where a CQ tests the taxonomy, and the organising classes (`CrystalMonochromator`, `PhotonCountingDetector`, `HeatingDevice`, …) first appear in L1.
6. **Axioms carry no plain-language paraphrase.** L3 restrictions and chains are OWL only, so the Turtle-versus-verbalised ablation stays clean. Formulas are the exception: OWL cannot express them, so they are string literals on `:PhysicalRelation` individuals.
7. **Compact Turtle.** Default prefix `:`, one statement block per line, short definitions, no language tags, no per-term `inScheme`.

**Two deviations from the suggested layering, with reasons**

- **Domains, ranges and units are in L2, not L3.** A property without its signature and a number without its unit cannot be interpreted, so they belong with the property. L3 keeps everything that constrains or computes.
- **Universal constants are in L3, not L4.** Cu Kα1, Mo Kα1 and the silicon reflections are instance-shaped but true everywhere. Keeping them out of L4 preserves rule 2.

### Fictional versus real instance data

| | Fictional (chosen) | Real |
|---|---|---|
| Memorisation | Impossible: a correct answer below v5 is a guess or a leak | A model may answer "wavelength at APS 1-ID" from pretraining, so ontology use and recall cannot be separated |
| Gold answers | Fully verifiable from the files | Need a dated source for each value; beamline parameters change after upgrades |
| Risk of wrong gold | None beyond arithmetic (checked) | Real: I could not verify any facility number offline |
| Fit to the meeting's probes | Same question shapes (wavelength, motor abbreviation, flux, "which beamline suits my sample", "can it heat rapidly") on invented beamlines | Exactly Ozan's examples (APS 1-ID, Diamond I11) |
| "Parametric familiarity" axis | Covered by the six textbook CQs versus the fictional ones | Covered more directly (flagship versus long-tail real facts) |

**XRDBL 0.1.0 contains no real facility facts.** The only real-world numbers are the six textbook values in section 3 (L3). If real beamlines are wanted, add them as a separate layer file (for example `L4R_real.ttl`) with a source and date on each value, after Atharva or Ozan has checked each one (open decision 5).

### Real-world numbers for Atharva to verify

All are in `L3_axioms.ttl`. None is a facility fact.

| Value in the ontology | Meaning | Confidence | Note |
|---|---|---|---|
| 12.398 | E[keV]·λ[Å] | High | Given in the task; CODATA value 12.39842 |
| 1.5406 Å | Cu Kα1 wavelength | High | Given in the task; tables give 1.54056–1.54059 |
| 0.7093 Å | Mo Kα1 wavelength | High | Given in the task; tables give 0.70930 |
| 3.1356 Å | Si(111) d-spacing | High | Computed here as 5.43102/√3; the lattice parameter 5.43102 Å is from memory |
| 1.6375 Å | Si(311) d-spacing | High | Computed here as 5.43102/√11 |
| 20.0 Å⁻¹ | `:TotalScattering :minQmax` | **Convention, not a fact** | A round working threshold; the literature quotes roughly 20–30 Å⁻¹ |
| 40.0 keV | `:HighEnergyBeamline` bound | **Convention, not a fact** | No agreed definition exists |

Qualitative statements in the L0 definitions (for example that flat-panel detectors are efficient at high energy, or that multi-analyser detectors give the narrowest powder peaks) are standard textbook descriptions written from memory; a domain expert (Ozan or Krina) should read L0 once.

---

## 3. The layers

Counts and sizes are printed by `build_slices.py` and stored in `slices/manifest.json`.

**Token method.** `tiktoken` `cl100k_base` on the exact slice text. This is a proxy: it is **not** Gemma's tokenizer. Treat the numbers as ±30% until one calibration call per version records Ollama's `prompt_eval_count` (LOADER_SPEC §3).

| Layer | Content | Triples | Terms introduced | Body chars | Tokens (est.) |
|---|---|---:|---|---:|---:|
| L0 vocabulary | 68 SKOS concepts: label, abbreviations, one-sentence definition | 241 | 68 concepts | 12,473 | 3,321 |
| L1 taxonomy | 54 OWL classes (47 of them L0 terms, 7 new organising classes), 50 `subClassOf`, 7 technique individuals with 4 `skos:broader` | 115 | 7 new IRIs | 3,844 | 1,155 |
| L2 properties | 23 object properties, 31 datatype properties, 1 annotation property (`:unit`), 14 units; 49 domains, 52 ranges, 1 `subPropertyOf` | 228 | 69 | 7,200 | 2,112 |
| L3 axioms | 8 disjointness axioms (3 `AllDisjointClasses`, 5 pairwise), 1 inverse, 5 functional properties, 14 subclass restrictions, 4 property chains on 3 properties, 1 defined class, 1 technique requirement, 5 formulas, 4 constants | 179 | 11 | 4,564 | 1,312 |
| L4 instances | 3 facilities, 2 rings, 5 beamlines, 1 lab diffractometer, 33 devices, 4 motors, 5 samples, 3 people, 5 measurements, 8 datasets, 3 data reductions, 3 worked examples | 342 | 77 (75 individuals) | 9,586 | 3,509 |

**L1 hierarchy in brief.** `Facility ⊃ SynchrotronFacility`; `Instrument ⊃ Beamline, LabDiffractometer`; `Component ⊃ XRaySource (BendingMagnet, InsertionDevice ⊃ Undulator, Wiggler; SealedTube), OpticalElement (Monochromator ⊃ CrystalMonochromator ⊃ DoubleCrystal-, Laue-; Multilayer-; Mirror ⊃ KBMirror; CompoundRefractiveLens; Slits), Detector (AreaDetector, PhotonCountingDetector, IntegratingDetector, with HybridPixel-, FlatPanel-, CCD-, Strip-, MultiAnalyser-), SampleEnvironment (HeatingDevice ⊃ Furnace, HotAirBlower; CoolingDevice ⊃ GasStreamCooler; PressureCell ⊃ DiamondAnvilCell), Motor`; `Sample ⊃ PowderSample ⊃ Calibrant; SingleCrystalSample; ThinFilmSample`; `Measurement`, `DataReduction ⊂ prov:Activity`; `Dataset ⊂ prov:Entity`. Techniques are individuals ordered by `skos:broader` (HRPD → powder diffraction → XRD), not classes, so that a chain axiom can propagate `supportsTechnique`.

**L3 inference content.** Chains: `performedAt ∘ atFacility → performedAtFacility`; `prov:wasGeneratedBy ∘ usedDetector → recordedBy`; `prov:wasDerivedFrom ∘ recordedBy → recordedBy`; `supportsTechnique ∘ skos:broader → supportsTechnique`. Defined class: `HighEnergyBeamline ≡ Beamline ⊓ ∃maxEnergy.[≥ 40.0]`. Formulas: energy–wavelength, Bragg, cubic d-spacing, Q, flat-detector geometry.

**L4 world.** Example Light Source (ELS, 6.0 GeV): P02 (undulator, 50–90 keV, flat panel, total scattering), P07 (undulator, 6–18 keV, multi-analyser + strip, high-resolution powder), B04 (bending magnet, 5–25 keV, hybrid pixel, powder + grazing incidence, three sample environments, three motors). Fictional Northern Synchrotron (FNS, 3.0 GeV): I15 (wiggler, 30–70 keV, total scattering, 60 GPa cell), I09 (undulator, 15–40 keV, 3×2 µm beam, 100 GPa cell). Example University X-ray Laboratory: XRD1 (Cu sealed tube). Five measurements M001–M005 with datasets, two-step derivation chains and operators.

**Cumulative versions (what is actually sent)**

| Version | Layers | Triples | Chars | Tokens (est.) | SHA-256 (first 16) |
|---|---|---:|---:|---:|---|
| v0 | none | 0 | 0 | 0 | `e3b0c44298fc1c14` |
| v1 | L0 | 241 | 12,635 | 3,379 | `df32670b27f92c70` |
| v2 | L0–L1 | 356 | 16,672 | 4,607 | `f6d0bda41e0b1443` |
| v3 | L0–L2 | 584 | 24,066 | 6,783 | `1dad7993fd494034` |
| v4 | L0–L3 | 763 | 28,690 | 8,112 | `5cae885d90ddbcd2` |
| v5 | L0–L4 | 1,105 | 38,347 | 11,639 | `c06478ff8108a620` |

The full ontology is about 11.6k proxy tokens, well under the 30k target and under 10% of gemma3's 128k window. The hashes above change whenever a layer BODY changes; `slices/manifest.json` is authoritative.

**Layer tags.** Every IRI carries `:layer k`, the layer in which it first appears as a subject (232 tags, in the TAGS section of each file; regenerate with `build_slices.py --write-tags`). An axiom's layer is the file that contains it, which `xrdbl_full.trig` makes explicit as one named graph per layer. Tags and file headers are metadata and are not sent to the model.

---

## 4. What "progressively loaded" means

**Serialization — primary: raw Turtle.** The prompt contains the hand-written BODY text of the layer files, concatenated in layer order under one prefix block, each layer under a one-line banner comment.

Why Turtle:
- It is the artifact itself. No verbaliser sits between the ontology and the prompt, so there is no second system whose quality would be confounded with the result.
- The hash of the prompt text maps directly to the files; `build_slices.py` proves each slice re-parses to exactly the union of its layers.
- It matches condition C2 of the October design ("formal vocabulary in the prompt") and Ozan's question ("if that prompt utilized a formal language, aka the ontology …").
- Turtle is common in pretraining data and is the most compact standard RDF syntax.

Known cost: OWL restrictions in Turtle are hard to read, and `gemma3:4b` may fail on L3 for that reason alone. That is what the ablations measure.

**Ablations (not built yet):**
1. *Verbalised natural language* — one template sentence per axiom, same content and order. The most informative ablati