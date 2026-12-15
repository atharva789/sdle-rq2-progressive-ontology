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

New entries go in this table as they happen.
