# Formal verification of RQ2 answers

Goal (Atharva, Dec 14, 2026): check some outputs **mechanically**, with deterministic computation and ontology queries rather than another LLM. Run it next to the LLM judge and record how often they agree.

## What is verified, and how

Two stages:

1. **Certify the reference answers from the ontology itself.** `verify/build_facts.py` (box side; rdflib 7.6 + SPARQL 1.1 property paths + exact float arithmetic) re-derives every CQ's answer **from the XRDBL graph**, not from the gold text, and writes `inputs/formal_facts.json`. It then cross-checks each one against `ontology/cqs.yaml`: **25/25 agree**.
   `verify/certify_smt.py` (Z3 4.x / z3-solver 5.5.0) then proves:
   - **Uniqueness** of the planning and constraint answers. It enumerates *all* satisfying assignments with blocking clauses: T5-04 → {I09}, T4-04 → {I09, I15, P02}, T5-01 → {P02}, T5-02 → {B04_Blower}, each the unique model.
   - The universal claim behind T2-05: for every d > 0, sin θ(Cu Kα1) > sin θ(Mo Kα1). The negation is **unsat**.
2. **Verify each model answer** with `verify/formal.py` (stdlib only, so it also runs on Pioneer inside the runner):

| Kind | CQs | Mechanical check |
|---|---|---|
| numeric + dimension | T1-04, T1-05, T3-01, T3-02, T3-03, T4-01, T4-02, T4-05, T5-03, T5-05 | Parse every number on the FINAL ANSWER line with its unit. Convert within the right physical dimension (Å/nm/pm/m; deg/rad; keV/eV/MeV; GeV; mm/cm/µm; 1/Å or 1/nm). Require a match within tolerance. A number followed by a unit of the **wrong dimension** does not count. A bare number is accepted but logged (`unit missing`). |
| derivation audit (physics) | all numeric, choice and composite CQs | Extract the intermediate values the response states (λ, E, d, θ, 2θ; HTML `<sup>`, LaTeX and "x 10^-11 m" handled). Check **λ·E = 12.398 keV·Å** (1%), **2 d sin θ = nλ** (2%), **2θ = 2·θ**, and that any stated λ, d, θ or 2θ matches the **certified derivation chain**. |
| entity set (exact) | T1-03, T2-01, T2-02, T2-03, T2-04, T3-04, T3-05, T4-03, T4-04, T5-01, T5-04 | Extract every ontology name (classes, beamlines, devices, mnemonics, properties; CamelCase, spaced and aliased forms such as DCM) from the FINAL ANSWER line, longest name first. Require **set equality** with the SPARQL-derived answer; extra items are errors. T3-04 also needs the detector type; T5-01 also needs the furnace. |
| lexical | T1-01 | The SKOS `prefLabel` of the concept whose `altLabel` is "CRL". |
| choice | T2-05 | The first of {Cu, Mo} named on the FINAL ANSWER line must be Cu (Z3-certified). |
| composite | T5-02 | "yes" AND blower/hot-air AND 7.5 min (or 7 min 30 s), all certified by Z3 + arithmetic. |
| **not verifiable** | T1-02 | A free-text definition (d-spacing). Equivalence of meaning is not mechanically decidable, so it is judge only. |

**Coverage: 24 of 25 CQs have a mechanical outcome check; 1 (T1-02) does not.**

## Verdicts

`VERIFIED` · `CORRECT_BUT_UNSOUND` (right final answer, contradicted derivation = "right for the wrong reason") · `PARTIAL` · `REFUTED` · `NO_ANSWER` (no FINAL line / UNKNOWN) · `NOT_VERIFIABLE`. `formal_pass` = VERIFIED or CORRECT_BUT_UNSOUND.

## What it is NOT

- **Not a proof that the reasoning is correct.** The audit catches *stated* contradictions only. A response that states no intermediates passes the audit vacuously.
- **For set CQs, it is verification against XRDBL**, a fictional world. At v0 and in the web arms, a REFUTED answer means "disagrees with XRDBL", not "false about reality". That is exactly the contamination issue for I09, I15, P02 and P07.
- It does not check the qualitative "meets / does not meet" clause of T5-03, or the "why" of T2-05; those stay with the judge.
- The extraction regexes are deliberately conservative. Every disagreement with the judge goes to Atharva's audit queue, the same way rule/judge disagreements do.

## Retro-check on the real run rq2-20261120 (229 rows)

`python3 verify/run_verify.py results/rq2-20261120/results.csv --out-dir analysis/formal_rq2-20261120`

| | formal pass | formal fail |
|---|---:|---:|
| satisfied (rule/judge) | 28 | 1 |
| not satisfied | 1 | 196 |

Agreement **99.1%**, Cohen's κ **0.960** over the 226 verifiable rows. Verdicts: 27 VERIFIED, 2 CORRECT_BUT_UNSOUND, 1 PARTIAL, 114 REFUTED, 82 NO_ANSWER, 3 NOT_VERIFIABLE.

The interesting rows, all listed in `analysis/formal_rq2-20261120/agreement.md`:
- **27B, T4-05, v0 (counted as a pass): CORRECT_BUT_UNSOUND.** It wrote λ = 1.24 **nm** (the true value is 1.24 Å) and called Si(111) "the 400 reflection". The units cancel by luck.
- **4B, T5-05, v5 (counted as a pass): CORRECT_BUT_UNSOUND.** It computed sin θ = 4.0 and θ = 90°, then used max2Theta = 140°. Its 179.4 (no unit) lands inside the 2% tolerance of 176.9 mm by accident. This is one of the "right for wrong reasons" passes the Nov 20 brief found by hand; the verifier finds it automatically.
- **4B, T3-04, v5 (counted as a pass): PARTIAL.** It gave P02_FP but not its type, which the question asks for. The regex rule did not require the type.
- **4B, T2-05, v0 (judge 0 or 1, not satisfied): formal VERIFIED** on the choice (Cu). The judge penalised the explanation, which formal verification does not check.

## Running it

- Inline: `client/run_rq2_web.py` writes `formal_verdict / formal_pass / formal_detail / judge_formal_agree` on every row.
- Offline, for any results.csv: `python3 verify/run_verify.py <results.csv>`.
- After any ontology or CQ change, re-certify: `venv/bin/python verify/build_facts.py && venv/bin/python verify/certify_smt.py`.
