# Search strategy: LLMs x neurosymbolic AI x ontologies

Built and tested 2026-11-03 against OpenAlex (via the OpenAlex MCP). PRISMA-S-style record. The test counts are real tool output. The design choices are mine, and the seed-recall test is small (8 seeds), so treat recall as indicative only.

## 1. Concept blocks (title/abstract/keyword search, 2020 onward, non-retracted)

**A. LLM**
`"large language model" OR LLM OR "language model" OR "foundation model" OR ChatGPT OR "generative AI"`

**B. Ontology / knowledge graph**
`ontology OR ontologies OR "knowledge graph" OR "knowledge base" OR OWL OR RDF OR SPARQL OR "description logic" OR "semantic web"`

**C. Neurosymbolic / symbolic reasoning**
`neurosymbolic OR "neuro-symbolic" OR "neural-symbolic" OR "neural symbolic" OR "symbolic reasoning" OR "symbolic AI" OR "logical reasoning" OR "formal reasoning"`

Syntax notes from testing: OpenAlex rejects wildcards inside quoted phrases (`"large language model*"` errors), so plurals rely on its stemming. Queries over 5 boolean operators are rate-limited to 5 requests/second; space them out.

## 2. Three-tier design (decide which tier is "the review")

| Tier | Query | Hits (2020+) | Use |
|---|---|---|---|
| Core | A AND B AND C | **892** | Primary screening set |
| Pair: NeSy x Ontology | B AND C (no LLM term) | **1,574** | Catches pre-LLM and non-LLM neurosymbolic-KG work; needed for background/related work |
| Pair: LLM x NeSy | A AND C (no ontology term; drops "logical/formal reasoning" and "generative AI") | **3,502** | Reasoning-focused LLM work with no KG/ontology |
| Pair: LLM x Ontology | A AND B | **24,750** | Too broad to screen; use only with extra filters (survey terms, venues) or as a citation-chasing pool |

Recommendation: screen **Core (892)** fully, then handle the pairs by (a) restricting to surveys/reviews, (b) forward/backward citation chasing from included core papers, (c) venue hand-search. Do not screen 24,750.

Core by year: 2023: 20, 2024: 54, 2025: 233, 2026: 524 (from the earlier tighter variant of 834). Core by type: article 285, conference-paper 255, preprint 220, book-chapter 26, dissertation 25, review 9, other 22, software 12, dataset 10.

## 3. Seed validation (8 seeds)

Result: **4 of 8 retrieved** by DOI match in the core query. Misses, and why:

| Seed | Retrieved? | Reason |
|---|---|---|
| arXiv 2412.10390 (NeSy reasoning over KGs, query perspective) | Yes (via ACM SIGKDD Explorations version) | n/a |
| arXiv 2506.09566 (KG-LLM synergies) | Yes (via LNCS version) | n/a |
| arXiv 2605.29168 (ontology-grounded KG construction) | Yes (EMNLP Findings version) | n/a |
| arXiv 2602.17826 (ontology-guided NeSy inference) | Yes | n/a |
| arXiv 2302.07200 (NeSy reasoning over KGs, survey) | No | No LLM term in abstract. Correctly outside the Core tier; caught by the NeSy x Ontology pair |
| arXiv 2405.03524 (KG neural-symbolic short survey) | No | Same: no LLM term. Caught by the NeSy x Ontology pair |
| arXiv 2508.13678 (NeSy to improve LLM reasoning) | No in Core | No ontology/KG term in abstract. Exists in OpenAlex as IJCAI 2025 papers. Caught by the LLM x NeSy pair |
| arXiv 2504.07640 (LLMs + OWL ontologies + HermiT) | No | A title search found **0 records** in OpenAlex. This is a coverage gap, not a query miss. Needs a second source (Semantic Scholar, arXiv) |

Lessons:
1. Every miss was either an intentional scope boundary or an OpenAlex coverage gap. None was a synonym failure, so the term lists look adequate for this seed set.
2. The coverage gap is the real risk: a single index missed an on-topic arXiv paper. Run the same strategy in at least one more source.
3. OpenAlex splits one paper across several records (arXiv preprint, conference, journal), and some records carry odd DOIs (two IJCAI entries for the same paper dated 2024 and 2025). Deduplicate on title plus first author, not DOI alone.
4. The seed set is small and was found by an overlapping method (a paper search on a similar query), so recall is probably overstated. Add seeds from sources independent of this search (a known survey's reference list).

## 4. Known noise

- Zenodo (154 hits), arXiv (108) and SSRN (41) dominate sources; many Zenodo/SSRN items are low-quality or self-published. Decide an inclusion rule now (peer-reviewed or arXiv only?) and record it in the protocol.
- "symbolic reasoning" and "logical reasoning" in Block C pull in LLM math/logic benchmark papers with no ontology link. Block B in the Core tier mostly filters these, but sample 50 random Core hits to measure precision before committing.
- Not yet done: a random-sample precision check, and a review/survey-restricted run (the combined query exceeded the operator limit and failed; split it into two requests or drop terms).

### Precision sample (added 2026-11-03)

Method: two random draws of 25 from the 892 Core hits (OpenAlex sample seeds 385262814 and 732904493; no overlap seen), n = 50. Judged by me from **title, venue and type only** (preview results carry no abstracts), single reviewer. Criterion: Y = LLMs combined with ontologies/KGs and symbolic or neurosymbolic reasoning as a substantive theme. Maybe = plausibly in scope, needs the abstract. N = clearly out of scope.

| Judgment | Count | Share |
|---|---|---|
| Y | 16 | 32% |
| Maybe | 22 | 44% |
| N | 12 | 24% |

- Strict precision about 32% (rough 95% interval 21–46%); lenient (Y + Maybe) about 76%. Extrapolated to 892: roughly 285 strict-relevant (190–410) and about 680 lenient. Screening all 892 is feasible.
- The 12 N records were: Zenodo self-published items with vague titles (4), a paratext journal-front-matter record (1), software/book-chapter items of unclear scope, non-LLM KG-embedding or graph-theory papers (2), and unrelated applications that matched the terms incidentally (a medical-exam LLM evaluation, a menu-search paper, a logic-proof tutoring study).
- Record types "other", software, dataset, paratext, erratum and supplementary-materials total about 48 of the 892 (5%). Excluding them is low-risk and low-gain.
- The Maybe group is large because many hits are applied "neurosymbolic X for domain Y" papers. Decide in the protocol whether domain-application papers count, since that choice moves precision from 32% toward 76%.
- Limits: titles only, one judge, 50 records. Replace with abstract-level dual screening of a fresh sample before quoting the numbers anywhere.

## 5. Sources to run next

| Source | How | Status |
|---|---|---|
| OpenAlex | Queries above | Done (Core + pairs) |
| Semantic Scholar | API/bulk search, same blocks | Not run |
| arXiv (cs.AI, cs.CL, cs.LO, cs.DB) | Keyword search | Not run; one paper-search pass was done earlier, only for seeds |
| ACL Anthology, DBLP | Venue hand-search: ISWC, ESWC, K-CAP, NeSy, AAAI, IJCAI, ACL/EMNLP/NAACL, WWW, KR, TGDK, Semantic Web Journal, Applied Ontology | Not run |
| Scopus / IEEE Xplore / ACM DL | Institutional access, translate syntax | Not run |
| Citation chasing | citationchaser or OpenAlex citation links, from included Core papers | Not run |

## 6. Next steps
1. Fix the inclusion rules (venue types, language, date cutoff, preprint policy).
2. Pull 50 random Core records and mark relevant/irrelevant to estimate precision.
3. Export Core from OpenAlex, deduplicate (SR-Accelerator Deduplicator or title+author matching).
4. Screen in Rayyan or ASReview with a declared stopping rule.
5. Re-run before writing up, with a recorded search date.
