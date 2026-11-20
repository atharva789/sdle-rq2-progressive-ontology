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
1. *Verbalised natural language* — one template sentence per axiom, same content and order. The most informative ablation for the small model.
2. *Manchester syntax* — more readable class axioms; the L4 facts gain little.
3. *Turtle with comments stripped* and *Turtle re-serialised by rdflib* — test sensitivity to layout.

**Cumulative, not retrieved (primary).** Version vK contains all of L0…L(K−1). No retrieval, no per-question selection. Reasons: it is what "layer by layer, more detailed each time" says; it needs no retriever (a retriever's errors would be confounded with the model's); and nesting makes versions comparable. Cost: context grows with K, so needed knowledge and context length rise together (section 6, confound 1). The control for that is the *oracle slice* ablation: send only the CQ's `required_layers`.

**Order within the prompt.** Layers ascend (L0 first). Within a layer, the order is the hand-written order of the file, grouped by topic in the same sequence in every layer (facilities, sources, optics, detectors, samples and environments, techniques, quantities, data). The order is fixed; shuffling within a layer is an ablation.

**Prompt template.** One system message and one user message per attempt. Every attempt is a fresh chat with no history, so an attempt at vK does not see the failed answer at v(K−1). Exact strings are in LOADER_SPEC §2. In outline:

```
[system]  role + answer format ("FINAL ANSWER: …" or "FINAL ANSWER: UNKNOWN")
          + (v1–v5 only) one sentence saying a reference ontology is supplied and is authoritative
[user]    (v1–v5 only) "REFERENCE ONTOLOGY (RDF Turtle):" + slice text
          "QUESTION: " + CQ text
```

The ontology comes before the question. The question text is identical at every version.

**Escalation rule.** For one model and one CQ: start at v0; if the answer is satisfactory (final score 2), stop and record `min_sufficient_version`; otherwise go to the next version. One attempt per version, six at most (v0…v5). If v5 fails, record `exhausted`.

**Next CQ.** CQs are asked in ladder order: tier 1 to tier 5, by id within a tier. After a pass *or* after exhaustion, the next CQ starts again at v0. The ladder never stops early, so every CQ gets a result. Two alternatives are open decision 3: a *sticky* level (the next CQ starts at the level the last one needed) and an *early stop* (leave a tier after k exhausted CQs).

**Recommended way to run it: grid first, then replay.** Because attempts are stateless and decoding is deterministic, the adaptive path is a subset of the full grid (every CQ × every version). Run the grid once, judge it offline, and read the adaptive result off it as "first version with score 2". This removes the need for a judge inside the loop and gives the control run for free. LOADER_SPEC §4 specifies both the online loop and the replay.

**Ontology version id.** `v0` = no ontology, `v1` = L0, … `v5` = L0–L4. The full id is

```
xrdbl-<ontology semver>/v<K>/<format>/<first 12 hex of SHA-256>
e.g.  xrdbl-0.1.0/v4/ttl/5cae885d90dd
```

The SHA-256 is over the UTF-8 bytes of the exact slice text placed in the prompt. Ablation formats get their own format tag (`nl`, `man`, `oracle-ttl`) and therefore their own hashes. The log stores the short version, the full id, the full hash and the measured token count.

---

## 5. The CQ ladder (summary; details in `cqs.yaml`)

Difficulty is defined by the operations needed once the facts are known, never by ontology layer:

| Tier | Definition | CQs |
|---|---|---:|
| 1 | One fact, no composition | 5 |
| 2 | One relational step, one closure, or one qualitative comparison; no arithmetic | 5 |
| 3 | Three or more facts chained without arithmetic, or one formula applied once | 5 |
| 4 | Two or more formulas chained, or a conclusion reachable only through an axiom | 5 |
| 5 | Planning: several candidates against several requirements, usually with arithmetic | 5 |

Tier against the first version that contains the needed knowledge:

| Tier | v1 | v2 | v3 | v4 | v5 |
|---|---:|---:|---:|---:|---:|
| 1 | 2 | 1 | – | 1 | 1 |
| 2 | – | 1 | 1 | 1 | 2 |
| 3 | – | – | – | 1 | 4 |
| 4 | – | – | – | 1 | 4 |
| 5 | – | – | – | – | 5 |

Knowledge source: 6 textbook (answerable with no ontology by a knowledgeable expert), 3 XRDBL conventions, 16 fictional. Judging: 10 numeric rules, 13 entity rules, 2 judge-only; 5 CQs additionally require the LLM judge.

**Limitation.** The two axes are separated by definition but not balanced: higher tiers lean on v5, and all planning questions need L4, because planning needs something to plan with. The six textbook CQs (one or two per tier 1–4) are the handle for separating difficulty from layer. A larger, balanced set is open decision 7.

---

## 6. Threats to validity and confounds

1. **Context length and position.** Under cumulative loading, later versions are longer (0 → ~11.6k tokens) and the relevant triples sit in different places. A change at v5 can come from L4's content or from length. Controls: the oracle-slice ablation; a padding control (v1 plus irrelevant Turtle up to v5's length); ontology-after-question as a position ablation. Note also the opposite effect: extra layers can *hurt* the small model, so success is not guaranteed to be monotone in K. Report the whole grid, not only the first passing version.
2. **Serialization format.** A failure at L3 may be a failure to read OWL Turtle, not a failure to reason. Run the verbalised ablation before concluding anything about axioms.
3. **Leakage of gold answers.** L4 necessarily contains the answers to look-up CQs; that is what a look-up is. For computed and inferred CQs the gold is absent from the text, and `validate_cqs.py` checks this and also that no *unrelated* number in the ontology falls inside a gold tolerance (that check caught four collisions, now fixed). The three worked examples use numbers that appear in no CQ, but they do demonstrate the method for CQ-T3-01, T4-01 and similar; an L4-without-worked-examples slice would separate "facts" from "demonstrations" (open decision 6).
4. **Memorisation.** Textbook CQs can pass at v0 from pretraining. They are labelled (`knowledge_source`, `answerable_without_ontology`) and must be analysed separately. Fictional CQs cannot be memorised; a "correct" answer below their `min_version` is a lucky guess and should be counted as such (it is possible for yes/no-like or small-set answers, for example CQ-T2-01).
5. **Judge bias.** Rule-based checks decide 20 of 25 CQs alone. The LLM judge is from another family (Mistral), blind to model and version, sees the gold answer and rubric, and is audited by Atharva with Cohen's κ. If `gemma3:27b` must be the judge, it judges its own answers; flag those rows.
6. **Selection bias from escalate-on-failure.** The adaptive run tests higher versions only on items that failed lower ones, and stops at the first pass, so it cannot show whether more ontology would have broken a passing answer. **Run the full grid (every CQ at every version, both models) as the primary dataset** and derive the adaptive path from it.
7. **Nondeterminism.** Use temperature 0 and a fixed seed, and log both. Ollama output can still vary across GPU types, batch settings and versions; identical seeds are not a guarantee. Repeat the grid with at least 3 seeds (and, as an ablation, at the model's default temperature) to get a pass *rate* per cell instead of one bit.
8. **Ollama context truncation.** Ollama's default `num_ctx` is far smaller than these prompts, and a prompt that does not fit is truncated **silently**. `num_ctx` **must be set explicitly on every request**, and the same value used for every version and both models. After each call compare `prompt_eval_count` with the expected count; a shortfall marks the row invalid (LOADER_SPEC §3).
9. **Circular difficulty.** If "harder" meant "needs a higher layer", the result would be true by construction. Tiers are defined by reasoning operations only (section 5), and `required_layers` is a separate field. The imbalance noted in section 5 is the residual risk.
10. **Abstention.** The prompt allows `FINAL ANSWER: UNKNOWN`. This makes v0 failures on fictional CQs clean, but a cautious model may abstain on textbook CQs it could answer. Compare abstention rates by model; a no-abstention prompt is an ablation.
11. **Rule-based parsing.** Rules read only the `FINAL ANSWER` line. A correct answer in the wrong format is scored as a failure by the rule; the judge reads the whole response, and every rule/judge disagreement goes to the human queue. Report format-failure rates per model: `gemma3:4b` may fail the format more often than the physics.
12. **Hints in names.** Device IRIs include the beamline name (`:B04_Pix`), which makes some joins readable from the name alone. Opaque IRIs are an ablation.
13. **Ontology written by an LLM.** XRDBL and the CQs were drafted by Claude in one session. The checks in section 9 are mechanical; no domain expert has reviewed the content. Wording and modelling choices may favour LLM readers in ways a human-built ontology would not.
14. **Small sample.** 25 CQs, 5 per tier. Differences of one or two CQs between cells are not evidence. Report counts with intervals, not percentages alone.
15. **Quantisation and tags.** `gemma3:4b` and `gemma3:27b` resolve to quantised builds. Log the digest and the quantisation level from `/api/show`; results are about those builds.

---

## 7. Alternatives considered

| Alternative | Why not primary |
|---|---|
| Layers by logic expressivity (RDFS → OWL EL → OWL DL) | Changes syntax more than usable knowledge; instance facts, which most CQs need, fit no rung |
| Layers by topic or class count (10 → 20 → 30 classes, the October RQ1) | Which topic arrives first is arbitrary; a CQ's needs do not map to a level |
| Layers chosen per CQ (justification-based) | Layer and CQ become circular by construction |
| Retrieval of relevant triples | Adds a retriever to the system under test; kept as the oracle-slice ablation |
| Instances before axioms (facts at L3) | Viable; most fictional CQs would pass one version earlier. Chosen order keeps general before particular. Reordering needs no ontology change, only a different `LAYERS` list |
| A sixth layer for worked examples | Cleaner attribution, one more version to run; left as open decision 6 |
| Real facility data | Unverifiable offline and memorisable (section 2) |
| Techniques as OWL classes | Would need punning in `supportsTechnique` and lose the chain inference |
| Units in property names (`maxEnergy_keV`) | Most robust for a weak model, but makes L2 redundant; chosen design keeps the unit as layered knowledge |
| JSON-LD or RDF/XML in the prompt | Longer for the same content |
| An online LLM judge inside the adaptive loop | Needs two large models on one GPU at once; grid-then-replay avoids it |

---

## 8. Open decisions for Atharva

1. **Name of this experiment.** The October table's RQ2 is "form of the ontology". Rename this one, or rewrite the table?
2. **Models.** Confirm `gemma3:4b` and `gemma3:27b`. Is a third, non-Gemma model wanted, as in the 13 Nov request ("3 models, 2 of them Gemma")? `mistral-small3.2:24b` is the proposed judge, so it should not also be a subject.
3. **Adaptive policy.** Restart every CQ at v0 (proposed), or keep the level reached (sticky)? Never stop early (proposed), or leave a tier after k exhausted CQs?
4. **Judge.** `mistral-small3.2:24b` on one V100 (proposed, pending a check that 0.13.5 can pull it), `llama3.3:70b` on two V100s in the 9 PM–3 AM window, or human-only? How much auditing can you do: the proposed sample is roughly 100–150 responses for one full grid.
5. **Real facility facts.** Add a verified `L4R_real.ttl` for Ozan's original probes (APS 1-ID, Diamond I11)? If yes, who supplies and dates the values?
6. **Worked examples.** Keep them in L4 (current), move them to their own layer L5, or drop them?
7. **CQ set size.** 25 CQs is a pilot. Grow to about 50 with tier × layer balanced, or run the pilot first?
8. **Layer order.** Keep axioms before instances, or swap so that facts arrive at v4?
9. **Replicates.** Seeds per cell (proposed 3 at temperature 0, plus one run at default temperature)?
10. **`num_ctx`.** 32768 is proposed until calibration shows the v5 prompt fits 16384 with room for the answer. Whether `gemma3:27b` with a 32k context fits a V100-32GB is **not verified**; check `ollama ps` on the first night.
11. **Expert review.** Will Ozan or Krina read L0–L3 for domain errors before the run? Should XRDBL later be mapped to Krina's MDS-Onto subset?
12. **Sheet.** JSONL is the record of truth; the Google Sheet is a projection (LOADER_SPEC §6). Write it by CSV export after each run (proposed), or live through the Sheets API?
13. **First ablation.** Verbalised natural language is proposed as the first ablation to build. Agree?

---

## 9. Validation log

Everything below was run on 2026-11-19 in `/workspace/sdle/rq2` with `.venv/bin/python` (rdflib 7.6.0, PyYAML 6.0.3, tiktoken 0.14.0, owlrl 7.6.2). `owlrl` was added to the venv from PyPI for check 9. Nothing was run on Pioneer and no model was called.

**`build_slices.py` (exit 0)**

| # | Check | Result |
|---|---|---|
| 1 | Each of the five `.ttl` files parses as Turtle, whole and section by section | Pass; 241 + 115 + 228 + 179 + 342 body triples |
| 2 | No layer refers to a project term introduced in a later layer | Pass |
| 3 | Every IRI carries the correct `:layer` tag; each header carries its layer index | Pass; 232 tags |
| 4 | Asserted triples respect `rdfs:domain`, `rdfs:range` and literal datatypes (asserted types plus subclass closure; not a reasoner) | Pass; 0 problems |
| 5 | `xrdbl_full.ttl` re-parses to exactly the union of the layers (graph isomorphism) | Pass; 1,343 triples |
| 6 | `xrdbl_full.trig` re-parses; each named graph is isomorphic to its layer file | Pass |
| 7 | Each slice v0–v5 re-parses to exactly the union of its layers' bodies; hashes written | Pass |

**`validate_cqs.py` (exit 0, "ALL CHECKS PASSED")**

| # | Check | Result |
|---|---|---|
| 8a | `cqs.yaml` loads with `yaml.safe_load`; 25 CQs, 5 per tier, all required fields, rubric keys 0/1/2, `min_version` consistent | Pass |
| 8b | **Sufficiency:** each gold answer is re-derived by code from a graph holding only the CQ's `required_layers` | Pass, 25/25 |
| 8c | **Minimality:** with any one required layer removed, the derivation fails | Pass, 25/25 |
| 8d | Derived value equals the stored gold (numbers recomputed in Python; sets and names compared exactly) | Pass, 25/25 |
| 8e | Rule-based checker accepts each `final_answer_example`, rejects every `wrong_example`, rejects an answer without the `FINAL ANSWER` marker | Pass, 23/23 rule-checked CQs |
| 8f | For the computed numeric golds, no number in the ontology text lies within the gold's tolerance | Pass after fixes (below) |
| 9 | OWL 2 RL closure of the full ontology: no inconsistency; expected entailments present (P07 supports powder diffraction and XRD; DS001_pdf recorded by P02_FP; M004 performed at FNS; FNS has instrument I09; detector class memberships); non-entailments absent (I15 does not support powder diffraction; XRD1 is not a Beamline) | Pass; 0 inconsistency messages, 9/9 |

**Problems found by these checks and fixed**

- CQ-T1-04: the tolerance ±0.0006 Å accepted "1.54 Å". Tightened to ±0.0003 Å.
- CQ-T4-01: gold 19.94° was within tolerance of the unrelated value 20.0 in the ontology, so a model copying "20.0" would have passed. Photon energy in the question changed from 25.00 to 22.00 keV; gold is now 22.70°.
- CQ-T5-03: gold 34.9 Å⁻¹ collided with 35.0 (M004's energy and pressure). M004 changed to 32.0 keV and 38.0 GPa; tolerance tightened to ±0.4.
- CQ-T5-05: gold 176.9 mm collided with M004's detector distance 180.0 mm (changed to 220.0 mm); the centimetre alternative collided with 18.0 and was removed.
- Design-time fix: `hasInstrument`/`atFacility` replaced an earlier `hasBeamline`, whose inverse would have made the lab diffractometer a Beamline; CQ-T4-03 was made non-trivial by removing powder diffraction from I15.

**Reasoned by hand, not by code**

- The wording of each gold answer and rubric against the derived value, for all 25 CQs.
- CQ-T1-02: the gold sentence and the L0 definition say the same thing (compared by eye).
- CQ-T2-05: the code confirms Cu gives the larger angle; the required "reason" is judged by the rubric.
- CQ-T4-03: the code requires the chain axiom to be present before using it, which is how L3 enters `required_layers`. Without L3 the conclusion for P07 is plausible common sense but not entailed.
- The arithmetic in the three worked examples and the two silicon d-spacings was recomputed (auxiliary numbers printed by `validate_cqs.py`) and compared by eye with the literals in L3 and L4.

**Not checked**

- No OWL 2 DL reasoner (HermiT, Pellet, ELK) was run. Consistency was tested under OWL 2 RL only, which does not evaluate the datatype restriction in `HighEnergyBeamline`; CQ-T4-04 rests on the Python derivation.
- OWL 2 DL profile conformance was not tested with a profile checker.
- QUDT unit IRIs were not checked against QUDT.
- Token counts are a `cl100k_base` proxy, not Gemma's tokenizer.
- No model has answered any CQ. Whether the questions discriminate between the two models, whether the format instruction works for `gemma3:4b`, and whether the judge prompt is reliable are all untested.
- Nothing about Pioneer (memory fit, Ollama behaviour at version 0.13.5, availability of the judge model) was tested.
- No domain expert has reviewed the ontology or the questions.
