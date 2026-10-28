# program.md: the human's steering file (read at the start of every step)

## Goal
TODO(Atharva): one sentence, e.g. "A workshop-quality result on ontology-guided KG extraction for beamline / instrument metadata" or "find out whether OWL reasoning beats Python validation for catching extraction errors".

## Constraints
- Compute: Apple M3 laptop, 8 CPU cores, 24 GB RAM, no CUDA GPU (MPS only). No local model training beyond small models; prefer API LLM calls or small local models.
- Each run must finish in under 15 minutes (`timeout_s` 900 is a placeholder until an eval exists).
- LLM API spend: TODO(Atharva): set a per-campaign budget in USD before any campaign that calls a paid API.
- **No eval exists yet.** This folder holds only the ArticleMiner paper (`Jahin et al. - 2026 - ArticleMiner ...pdf`, text in `tmp/pdfs/paper.txt`) and the OG-KG meeting notes (`OG-KG-10:09:2026.rtf`). The setup phase must:
  1. build a small labelled benchmark (papers or beamline pages → expected triples/fields) and carve **dev** and **held-out test** splits from it;
  2. write `research/exp/run.py` (prints `RESULT <metric>=<value>`, takes `--split` and `--seed`) and put the scoring code in a separate frozen file, e.g. `research/exp/eval.py`;
  3. fill `cmd`, `test_cmd`, `direction`, `timeout_s` and `frozen` in `config.json`.
- No new heavy dependencies without a journal justification.
- Never push. Only touch `research/*` branches. Don't commit the PDF, the RTF or `tmp/`.

## Preferences
- Area: TODO(Atharva): e.g. ontology-guided information extraction / knowledge graphs for scientific facilities.
- Area tie-breaker: TODO(Atharva): e.g. correctness of extracted facts > coverage > cost.
- Target venue: TODO(Atharva): workshop name.

## Notes for the next campaign
<!-- Edit freely between campaigns: "try X", "stop doing Y", "I believe Z, test it". -->

Candidate goals (suggested from the OG-KG 10/09 meeting and the ArticleMiner paper, pick or replace):
1. **LLM ablation under a fixed ontology:** with the ontology and evidence held fixed, how much does triple/field F1 change across LLMs (size, tokenizer, open vs closed)? This is the ablation discussed in the meeting.
2. **OWL reasoning vs Python validation:** ArticleMiner validates with Python rules, not OWL. Does adding OWL/SHACL reasoning catch more invalid extractions (precision gain) at an acceptable recall cost?
3. **Given ontology vs induced ontology:** give the LLM the evidence plus the target ontology vs ask it to devise the schema. How close does the induced schema get, and what does each cost in extraction F1?
4. **Temporal versioning of instrument configs:** the same beamline changes setup over the years. Can the KG keep versioned records, so a query returns the configuration valid at the experiment date rather than the latest one?
5. **Beamline matching:** given a sample/material description, retrieve suitable beamlines from the harvested KG (top-k accuracy against expert labels).
