# Pioneer bookkeeping

This folder is a log of every action taken on CWRU's Pioneer HPC that leaves something behind in Atharva Gupta's folder
(`/home/axg1395/CSE_MSE_RXF131/cradle-members/mds3/axg1395`, the allowed folder). It records what was downloaded, what was written
and where, what was started, what was *not* changed, and how to undo it.

Settings, packages and shared resources on Pioneer are normally reviewed by a supervisor or admin before they change.
This log exists so that Atharva can check, after the fact, that nothing of that kind happened, and so that anything left
behind can be removed cleanly.

Each entry should give:

- the exact commands, environment variables and scripts that ran, quoted from the scripts in this repository;
- every file and directory created, with sizes where known;
- what was not done (no `sudo`, no modules, no dotfiles, no `PATH`, nothing outside the allowed folder);
- who is affected;
- a timeline with times in Eastern Time;
- where the approval came from, and any gap between what was approved and what was explained beforehand;
- the downsides and risks;
- a rollback procedure.

## Index

| Entry | Date (ET) | Summary | Rollback |
|---|---|---|---|
| [OLLAMA_USERSPACE_SETUP.md](OLLAMA_USERSPACE_SETUP.md) | Dec 15, 2026, from 00:33 | Ollama 0.40.22 downloaded from the official GitHub release and unpacked into `sdle-rq2/ollama-bin`, a server started on `127.0.0.1:11530` inside Code Server job 4424188, and the two Gemma 4 models pulled into the existing `ollama-models` store | [ROLLBACK.md](ROLLBACK.md) |

| [GEMMA3_MODEL_REMOVAL.md](GEMMA3_MODEL_REMOVAL.md) | Dec 23, 2026, ~01:41 | Removed Gemma 3 4B and 27B Ollama manifests and 8 exclusive blobs (~20.75 GB freed); verified Gemma 4 and Mistral judge intact | n/a (re-pull from HF if needed) |

New entries go in this table as they happen.
- [BEAMLINE_SCRAPER_STEP5_E2E.md](BEAMLINE_SCRAPER_STEP5_E2E.md) — 2026-12-23 live Pioneer L40S E2E test of `gemma4:e2b-it-qat` on CHESS Step 5 energy extraction (job `4461893`, ~2–3 min, zero installs).
