# Ultra-comprehensive literature reviews: process and tools

Scope: what review methodologists and medical/health-science librarians actually do for exhaustive reviews (systematic, scoping, bibliometric). LLM "deep research" tools are excluded.

Evidence labels: **[searched]** = confirmed in this session's web searches. **[background]** = my prior knowledge, not re-verified now, so check before relying on it. Prices change often and the price sources I found are secondary, so confirm on vendor sites.

---

## 1. The process (the gold-standard pipeline)

The standards bodies are Cochrane (Handbook and MECIR conduct standards), Campbell, JBI, the Collaboration for Environmental Evidence, and the Institute of Medicine's 2011 standards. They all describe about the same pipeline.

1. **Frame the question formally.** Use PICO, or PICOS/SPIDER/PCC (PCC is JBI's scoping-review frame). Decide the review type up front, because it determines how exhaustive the search must be: systematic, scoping, rapid, umbrella, realist, or meta-narrative. [background]
2. **Register a protocol before searching.** PROSPERO for health, OSF for everything else, INPLASY, or Campbell/Cochrane title registration. This is what stops post-hoc inclusion criteria. [background]
3. **Involve an information specialist or librarian.** Cochrane treats this as a standard. Librarian-led searches are measurably more complete than author-run ones. [background]
4. **Build the search from a "seed set" and a concept grid.** Collect 10–30 known-relevant papers. Mine their titles, abstracts, MeSH/Emtree headings and author keywords for terms. Tools used:
   - Yale MeSH Analyzer, which tabulates the MeSH terms across your seed PMIDs. [searched, listed in results; function from background]
   - PubReMiner (word-frequency of terms in PubMed hits), MeSH on Demand. [background]
   - Then write Boolean blocks per concept, with controlled vocabulary plus free-text synonyms, truncation and proximity operators. [background]
5. **Validate the search.** Check that it retrieves your seed set (a "gold standard" test). Then have a second librarian review it with **PRESS** (Peer Review of Electronic Search Strategies). [background; PRISMA-S page confirmed in search]
6. **Search multiple sources, not one.** Embase, MEDLINE and CENTRAL (core medical set), plus Scopus/Web of Science, subject databases (PsycINFO, CINAHL, EconLit, ERIC, IEEE Xplore/ACM, etc.), trial registries, preprint servers, and grey literature. [searched for the databases/grey-lit; the Embase+MEDLINE core is from background]
   - Evidence: Bramer et al. (2017, *Syst Rev*) tested optimal database combinations. Gusenbauer & Haddaway (2020, *Res Synth Methods*) rated 28 search systems. Google Scholar and similar systems fail the reproducibility tests as a *principal* system, but they are fine as a *supplement*. [searched]
7. **Translate the search across databases.** Syntax differs by platform. Tools:
   - Polyglot Search Translator, now succeeded by **TERA** inside SR-Accelerator. [searched: the site says Polyglot remains available but TERA is recommended]
   - MEDLINE Transpose, 2Dsearch. [background]
8. **Supplement database searching.** Cochrane expects all of these:
   - Backward and forward **citation chasing** of included studies (see tools below).
   - Hand-searching key journals and conference proceedings.
   - Contacting experts and authors.
   - Searching trial registries (ClinicalTrials.gov, WHO ICTRP) and regulatory documents. [mostly background; grey-literature practice confirmed in search: CADTH Grey Matters, trial registries, regulatory info, conference abstracts]
9. **Deduplicate carefully.** This step is surprisingly error-prone. See Tools.
10. **Dual independent screening.** Two reviewers screen titles/abstracts and then full texts, with a pilot round to calibrate, kappa agreement reported, and a third reviewer for conflicts. [background]
11. **Dual data extraction and risk-of-bias assessment** with standard instruments (RoB 2, ROBINS-I, Newcastle–Ottawa, QUADAS-2, JBI checklists, etc.). [background]
12. **Synthesis.** Meta-analysis with R (`metafor`, `meta`), Stata, RevMan, or CMA, plus GRADE for certainty of evidence. Otherwise narrative synthesis (SWiM) or thematic synthesis. [background]
13. **Report with PRISMA 2020 and PRISMA-S.** PRISMA-S is the 16-item extension that requires you to report every search: database, platform, date, full strategy, limits. Include a PRISMA flow diagram. [searched]
14. **Update the search before publication** (re-run the searches; this is why you save strategies verbatim) and consider a living review if the field moves fast. [background]

### Process insights that distinguish "ultra-comprehensive" from ordinary

- **Recall over precision.** Searches are deliberately noisy; a typical systematic review screens thousands to tens of thousands of records to include dozens. [background]
- **Document everything for reproducibility.** The test is whether another team could re-run the strategy.
- **Test sensitivity with the seed set**, not by feel.
- **Don't trust a single source.** Single-database searches miss a large share of eligible studies. [background; quantified in the Bramer and Gusenbauer papers above]
- **Run the search twice in time** (at start and before submission).

---

## 2. Tools by pipeline stage

### 2a. Search, term-mining and translation
| Tool | Use | Cost |
|---|---|---|
| Yale MeSH Analyzer | Term extraction from seed PMIDs | Free [searched/background] |
| SR-Accelerator (Polyglot/TERA, Deduplicator, etc.) | Translate searches, dedupe, other helpers (Bond University) | Free [searched] |
| PRISMA-S checklist | Reporting standard for searches | Free [searched] |
| Embase (Elsevier), Ovid MEDLINE, CINAHL (EBSCO), PsycINFO (APA), Scopus, Web of Science | Core databases | Paid; mostly via university libraries [background] |
| CADTH Grey Matters | Structured checklist for grey literature | Free [searched] |

### 2b. Citation chasing / snowballing
- **citationchaser** (R package and Shiny app; backward and forward chasing with transparent reporting, built on Lens.org data). [searched: PubMed 35472127]
- **Connected Papers, Litmaps, Inciteful.** Graph-based discovery. ResearchRabbit was acquired by Litmaps. Treat these as exploration aids, not as documented search methods. [searched; librarians distinguish citation-network tools from "AI" tools]
- **Scopus/Web of Science "cited by"** as the traditional documented route. [background]
- **OpenAlex, Lens.org, Dimensions** as open or semi-open citation indexes. [background]

### 2c. Deduplication
Evidence is that the tool matters. [searched]
- A 2024 *Syst Rev* study found Deduplicator (SR-Accelerator) averaged 1.8 errors per 1,000 records versus 3.1 for EndNote.
- A comparative study of eight tools found SR-Accelerator's Deduplicator had the highest accuracy and sensitivity, and it is free.
- A *Res Synth Methods* follow-up found systematic review software or Ovid multifile search deduplicated at 96–99% accuracy, better than reference managers.
- Practical rule: do not rely on EndNote or Zotero defaults alone.

### 2d. Screening and review management
Lists below combine my searches (a vendor-comparison blog, a journal comparison paper in *JMLA*, and a CASRAI guide) with background knowledge.

| Tool | Notes | Price signal (verify) |
|---|---|---|
| **Covidence** | Cochrane-recommended; screening, extraction, risk of bias; exports to RevMan. | Per-review fee; one source cites about $339/yr per review. Often free via institution. |
| **Rayyan** | Fast screening, ML ranking, free tier; no real extraction. | Free tier; paid from about $5/mo per one source. |
| **DistillerSR** | Enterprise and regulatory use; audit trails; handles very large reference counts. | Quote-based. |
| **EPPI-Reviewer** (UCL) | Supports qualitative and mixed-methods synthesis; has text-mining. | Subscription. |
| **Nested Knowledge** | Screening, extraction, and meta-analysis in one tool. | Free tier plus paid. |
| **RevMan** (Cochrane) | Meta-analysis and review authoring. | Free for Cochrane authors; paid otherwise. |
| **ASReview** | Open-source active learning (Utrecht). Reorders records so likely-relevant ones come first. Free. |
| **Abstrackr** | Free ML-assisted screening; check maintenance status. |

Caveat: the price table in the Paperguide blog is a competitor's marketing page, so treat it as a rough signal only.

### 2e. Active-learning screening and stopping rules (the non-LLM "AI")
This is the one place where machine learning is accepted in serious methodology, because it is auditable.
- ASReview retrains after every screening decision. [searched]
- The core risk is knowing when to stop. Published approaches include the **SAFE procedure** (a heuristic with phases, stopping after no new relevant records in a run of N consecutive screens), capture-mark-recapture estimates, and a 2026 validation of stop criteria in ASReview. [searched]
- Report the stopping rule in the protocol and the paper.

### 2f. Reference management
Zotero (free, open source), EndNote, Mendeley, Sciwheel/F1000 Workspace. [background]

### 2g. Bibliometric and mapping reviews
- VOSviewer, CiteSpace, and the R package Bibliometrix are the three most-used free tools. They ingest Web of Science, Scopus, Dimensions and similar exports. [searched]
- Use these for "science mapping" reviews (co-citation, co-authorship, keyword networks), not for clinical effect estimation. [background]

### 2h. Scoping reviews
Arksey & O'Malley framework, extended by Levac et al. and the JBI methodology; reporting via PRISMA-ScR. Same tools as systematic reviews, but with no critical appraisal required and a charting form instead of formal extraction. [background]

---

## 3. A realistic "maximum rigor" stack

1. Seed set in Zotero.
2. Yale MeSH Analyzer + PubReMiner → build the strategy → PRESS-review by a second librarian.
3. Run in Embase, MEDLINE (Ovid), CENTRAL, Scopus, Web of Science plus 1–3 subject databases; registries; preprint servers; CADTH Grey Matters-style grey lit.
4. Translate with TERA/Polyglot; save exact strategies for PRISMA-S.
5. Deduplicate with SR-Accelerator Deduplicator.
6. Citation chase with citationchaser (and Scopus/WoS cited-by); explore with Litmaps.
7. Screen in Covidence/Rayyan, or ASReview with a pre-declared stopping rule.
8. Dual extraction and risk of bias in Covidence/EPPI-Reviewer/DistillerSR.
9. Synthesize in R (`metafor`) or RevMan; GRADE.
10. Report with PRISMA 2020 + PRISMA-S; register the protocol first (PROSPERO/OSF).

## 3b. Tailored: LLMs + neurosymbolic AI + ontologies (CS/AI, not biomedical)

Process differences [background unless marked]:
- Method standards: Kitchenham & Charters SLR guidelines (software engineering) and Wohlin's snowballing guidelines (2014). Snowballing is a *primary* method in CS, not a supplement, because database coverage is poor and venue-fragmented.
- No MeSH/Embase. Controlled vocabulary is replaced by synonym grids; you must enumerate variants yourself: neurosymbolic / neuro-symbolic / neural-symbolic; "knowledge graph" / KG / "semantic web" / OWL / RDF; "large language model" / LLM / "foundation model" / "pre-trained language model".
- Sources: Semantic Scholar, OpenAlex, DBLP, arXiv, ACL Anthology, OpenReview, ACM DL, IEEE Xplore, Scopus. Hand-search venues via DBLP: ISWC, ESWC, K-CAP, NeSy, AAAI, IJCAI, ACL/EMNLP/NAACL, WWW, KR, TGDK, Semantic Web Journal, Applied Ontology, J. Web Semantics.
- Preprints are not grey literature here; they are the main literature. Fast-moving field: re-run searches monthly and fix a cutoff date.
- Publish or Perish (Harzing) exports Google Scholar results reproducibly; Parsifal supports SLR protocols in SE.

Sizing run in OpenAlex this session [searched]: (LLM terms) AND (ontolog* OR "knowledge graph*") AND (neurosymbolic OR neuro-symbolic OR symbolic), since 2020 → 944 works.
- By year (834 after tightening LLM terms): 2023: 20, 2024: 54, 2025: 233, 2026: 524, so growth is steep and the field is mostly new.
- Top "sources" are Zenodo (154), arXiv (108), SSRN (41): heavy preprint and repository noise. Expect low precision; dedupe across arXiv/DOI versions.
- Seed surveys surfaced via paper search (verified by abstract only, not read): arXiv 2302.07200 (neurosymbolic reasoning over KGs), 2506.09566 (KG–LLM synergies), 2508.13678 (NeSy for LLM reasoning), 2412.10390 (query perspective), 2405.03524; IEEE Access 2026 SLR on LLM+NeSy KG construction in manufacturing (a close methodological template); PMC12935018 (clinical neuro-symbolic LLM systematic review).

## 4. Open questions / next steps worth verifying
- Current exact prices (Covidence, Rayyan, EPPI, Nested Knowledge). Vendor pages only.
- Whether your university library already licenses Covidence, Embase and Scopus (usually yes).
- If your field is not biomedical (CS/ML, humanities, social science), the database list changes substantially; tell me the field and I'll tailor it.

## Sources actually retrieved this session
- Gusenbauer & Haddaway 2020: https://pmc.ncbi.nlm.nih.gov/articles/PMC7079055/
- Software comparison (JMLA 2026): https://pmc.ncbi.nlm.nih.gov/articles/PMC12947929/
- CASRAI SR tools guide: https://casrai.org/guides/systematic-literature-review-tools
- Paperguide comparison (vendor blog, biased): https://paperguide.ai/blog/systematic-review-software/
- citationchaser: https://pubmed.ncbi.nlm.nih.gov/35472127/
- Citation chasing tools overview: http://musingsaboutlibrarianship.blogspot.com/2024/06/all-about-citation-chasing-and-tools.html
- PRISMA-S: https://www.prisma-statement.org/prisma-search
- SR-Accelerator: https://sr-accelerator.com/
- Dedup study: https://link.springer.com/article/10.1186/s13643-024-02619-9
- Dedup follow-up: https://onlinelibrary.wiley.com/doi/full/10.1002/jrsm.1736
- SAFE procedure: https://pmc.ncbi.nlm.nih.gov/articles/PMC10908130/
- ASReview stop criteria: https://link.springer.com/article/10.1186/s12874-026-02866-5
- Grey literature methods: https://pmc.ncbi.nlm.nih.gov/articles/PMC4619264/
- Bibliometric tools: https://casrai.org/compare/vosviewer-vs-citespace-vs-bibliometrix
