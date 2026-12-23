# beamline-scraper

Structured beamline and detector specification scraper for synchrotron facility websites.
Code controls all navigation, fetching, HTML parsing, classification, verification, and detector linking;
Ollama models (Gemma 4) only turn short routed text cells into schema-validated JSON.

## Architecture

```text
start URL -> fetch -> classify -> DIRECTORY -> links -> queue --+
               ^         |                                      |
               |         +-> DETECTORS -> table parser -> store |
               |         +-> BEAMLINE  -> cells -> route        |
               |         |                          |           |
               |         |                    Gemma (1 group)   |
               |         |                          |           |
               |         |                verify -> retry/null -> store
               |         +-> OTHER -> log and skip              |
               +------------------------------------------------+
after the queue empties: link detectors -> write outputs + report
```

## Quick Start

```bash
cd beamline-scraper
uv sync

# Run deterministic detector table parser only (skips Ollama check)
uv run beamline-scraper run https://www.chess.cornell.edu/users/resources/detectors --single --out runs/

# Run full crawl against CHESS (requires Ollama with gemma4:e2b or gemma4:e4b)
uv run beamline-scraper run https://www.chess.cornell.edu/users/beamlines --follow --model gemma4:e2b --out runs/

# Evaluate a completed run against hand-labelled gold files
uv run beamline-scraper eval --run runs/<timestamp>

# Run automated test suite with coverage
uv run pytest --cov=beamline_scraper
```

## Evaluation & Comparisons

`eval/score.py` and `beamline-scraper eval` report per-group **Precision**, **Recall**,
**Invented values**, and **False blanks** with exact counts beside percentages for all five groups
(`energy`, `beam_size`, `detectors`, `techniques`, `sample_environment`), plus a comparison
table structure for `regex_only`, `gemma4:e2b`, and `gemma4:e4b`.

## Step 8: Second Facility Findings (Synchrotron SOLEIL)

We tested generalizability on **Synchrotron SOLEIL** (`https://www.synchrotron-soleil.fr`),
selecting 5 hard X-ray beamlines (`CRISTAL`, `DIFFABS`, `PSICHÉ`, `SWING`, `PROXIMA-1`)
kept strictly separate from CHESS prompt tuning (`tests/fixtures/soleil/` and `eval/gold/soleil/`).
(Diamond Light Source, PETRA III, ALS, and APS all return HTTP 403 to scripted requests and are respected as blocked.)

### What worked via config alone vs. minimal code changes
- **Config only (`config/soleil.toml`):** Host allowlist, `spec_labels`, `routing.labels`, and `routing.content_terms`. No changes were needed to `classify.py`, `route.py`, `verify.py`, `extract.py`, `crawl.py`, or `store.py`.
- **Minimal code changes required (2 small, generalizable additions):**
  1. `html.py:_extract_cells` (+7 lines): SOLEIL puts beamline specs in HTML definition lists (`<dl><dt>label</dt><dd>value</dd></dl>`) rather than 2-column `<table>` rows. Extracting `<dl>` pairs alongside 2-column `<table>` rows enabled 5/5 (100%) `BEAMLINE` classification and full cell routing on SOLEIL with zero impact on CHESS.
  2. `baselines.py` (+1 regex alternation): Added `and` / French `et` range connectors (`"Between ~5 and 16 keV"`, `"between 6.5 et 15.0 keV"`) and optional `^2`/`²` area suffixes (`"40 x 20 µm^2"`) to the regex baselines.
