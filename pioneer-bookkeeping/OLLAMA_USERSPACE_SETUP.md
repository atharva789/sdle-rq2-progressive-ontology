# Ollama 0.40.22 in user space on Pioneer: exact record

Status: written Dec 15, 2026, about 1:05 AM ET. The Gemma 4 model pull was still in progress at that time
(see [Timeline](#timeline)). The final state will be appended.

All paths below are inside the allowed folder:

```
ALLOWED_DIR = /home/axg1395/CSE_MSE_RXF131/cradle-members/mds3/axg1395
              (a symlink to /mnt/vstor/CSE_MSE_RXF131/cradle-members/mds3/axg1395 on Pioneer)
BASE        = $ALLOWED_DIR/sdle-rq2      (the checkout of this repository)
```

## 1. Summary

Ollama 0.40.22 was needed because the shared rxf131 OnDemand Ollama Server app runs Ollama 0.13.5, which is too old
for Gemma 4 (the scripts require 0.30 or newer). Instead of the shared app, the official Ollama 0.40.22 Linux release
archive was downloaded and unpacked into `sdle-rq2/ollama-bin/`. It is a ready-made program in a folder. It was not
installed with a package manager, was not compiled, and was not registered anywhere. It was then started as a normal
process under the user `axg1395` inside an existing OnDemand Code Server job, listening only on `127.0.0.1`, and used
to pull the two Gemma 4 models into the existing `ollama-models` store.

## 2. Where the approval came from

On Dec 14, 2026 at 11:55 PM ET, Atharva was asked how to serve Gemma 4 and answered:
"Try both the HF venv and the user-space Ollama binary".

That choice was treated as approval to put the Ollama binary in his folder. The exact steps were not described to him
before they ran: what would be downloaded, from where, where it would be unpacked, what would be started, and on which
port. That should have been done first. On Dec 15, at about 1:00 AM ET, Atharva asked how it had been installed and
whether the change affected only him or everyone on the HPC. He then said it was OK to continue and asked for this record.

## 3. Scripts involved

The scripts are in [`hpc/gemma4/`](../hpc/gemma4/) at commit `f69538f`. Line numbers below refer to that commit.

### 3.1 `common.sh` (sourced by every script)

Paths and guards:

```bash
ALLOWED_DIR=/home/axg1395/CSE_MSE_RXF131/cradle-members/mds3/axg1395
BASE="${SDLE_BASE:-$ALLOWED_DIR/sdle-rq2}"
MIN_FREE_GB="${MIN_FREE_GB:-30}"          # refuse any download that would leave less than this free (lab disk is shared)
```

```bash
[ "$(id -u)" != 0 ] || die "never run as root"
inside_allowed "$BASE"
mkdir -p "$BASE"/{tmp,cache,logs,run,downloads}
```

The path guard resolves the path and refuses anything outside the allowed folder. Because the allowed folder is a
symlink, it accepts the resolved `/mnt/vstor` target too (this is the `f69538f` fix, see timeline):

```bash
inside_allowed() {   # inside_allowed PATH -> exit 2 unless PATH resolves inside ALLOWED_DIR
  local p; p=$(readlink -m -- "$1")
  # ALLOWED_DIR is itself a symlink into /mnt/vstor on Pioneer; accept the resolved target too (same folder).
  local real; real=$(readlink -m -- "$ALLOWED_DIR")
  case "$p/" in "$ALLOWED_DIR"/*|"$real"/*) return 0 ;; *) die "$p is outside $ALLOWED_DIR ($real)" ;; esac
}
```

Environment variables exported for the script's own process and its children only. Nothing is written to any
dotfile or profile:

```bash
export TMPDIR="$BASE/tmp" XDG_CACHE_HOME="$BASE/cache" PIP_CACHE_DIR="$BASE/cache/pip" UV_CACHE_DIR="$BASE/cache/uv"
export UV_PYTHON_INSTALL_DIR="$BASE/uv-python" UV_NO_MODIFY_PATH=1 UV_TOOL_DIR="$BASE/uv-tools"
export PYTHONNOUSERSITE=1 PIP_DISABLE_PIP_VERSION_CHECK=1 PIP_NO_INPUT=1 PIP_CONFIG_FILE=/dev/null
export HF_HOME="$BASE/hf-home" TORCH_HOME="$BASE/cache/torch" TRITON_CACHE_DIR="$BASE/cache/triton" MPLCONFIGDIR="$BASE/cache/mpl"
```

Disk guard and job guard:

```bash
need_space() {  # need_space GB_TO_DOWNLOAD
  local f; f=$(free_gb "$BASE")
  echo "disk: $f GB free on $(df -P "$BASE" | awk 'NR==2{print $6}'); download ~$1 GB; floor $MIN_FREE_GB GB"
  [ $(( f - $1 )) -ge "$MIN_FREE_GB" ] || die "only $f GB free; downloading $1 GB would leave < $MIN_FREE_GB GB (shared lab disk). Ask Atharva."
}
in_job() { [ -n "${SLURM_JOB_ID:-}" ] || die "run this inside a SLURM job (OnDemand session shell), not on a login node"; }
```

Pinned version, size and checksum, and the folders used:

```bash
OLLAMA_VERSION=0.40.22
OLLAMA_ASSET=ollama-linux-amd64.tar.zst
OLLAMA_SIZE=1681162041
OLLAMA_SHA256=6145ff43ff5238ad5ff4ddec271f45ab87e6f068dd6be8c288b95417e78c4bc2
...
OLLAMA_BIN_DIR="$BASE/ollama-bin"
OLLAMA_MODELS_DIR="${SDLE_OLLAMA_MODELS:-$ALLOWED_DIR/ollama-models}"   # existing store (has mistral-small3.2:24b)
OLLAMA_HOME_DIR="$BASE/ollama-home"    # HOME for the server process only: its key pair goes here, not ~/.ollama
```

```bash
TAG_SMALL="${TAG_SMALL:-gemma4:e2b-it-qat}"          # ~4.3 GB  Gemma 4 E2B instruct
TAG_LARGE="${TAG_LARGE:-gemma4:26b-a4b-it-qat}"      # ~16 GB   Gemma 4 26B A4B (MoE) instruct
TAG_JUDGE="${TAG_JUDGE:-mistral-small3.2:24b}"       # already in ollama-models
```

### 3.2 `setup_ollama_userspace.sh` (download and unpack)

```bash
f="$BASE/downloads/ollama-$OLLAMA_VERSION-$OLLAMA_ASSET"
if [ ! -f "$f" ]; then
  need_space 5     # 1.7 GB archive + 2.6 GB unpacked; the archive is deleted afterwards (KEEP_ARCHIVE=1 keeps it)
  curl -fL --proto '=https' --retry 3 -o "$f.part" "https://github.com/ollama/ollama/releases/download/v$OLLAMA_VERSION/$OLLAMA_ASSET"
  [ "$(stat -c %s "$f.part")" = "$OLLAMA_SIZE" ] || die "size mismatch"
  echo "$OLLAMA_SHA256  $f.part" | sha256sum -c - || die "sha256 mismatch"
  mv "$f.part" "$f"
fi
stage="$BASE/tmp/ollama-unpack.$$"; rm -rf "$stage"; mkdir -p "$stage"
if command -v zstd >/dev/null 2>&1; then
  zstd -dc "$f" | tar -x -C "$stage" --no-same-owner
else
  ...   # fallback: Python 'zstandard' in a tools venv built by setup_uv_python.sh
fi
rm -rf "$OLLAMA_BIN_DIR"; mv "$stage" "$OLLAMA_BIN_DIR"
[ "${KEEP_ARCHIVE:-0}" = 1 ] || rm -f "$f"
"$OLLAMA_BIN_DIR/bin/ollama" --version 2>&1 | tail -1
du -sh "$OLLAMA_BIN_DIR"
```

On Pioneer, `zstd` was already present at `/usr/bin/zstd`, so the `if` branch ran. The `else` branch
(a `venv-tools` virtualenv with `pip install zstandard==0.26.0`) did **not** run, and `setup_uv_python.sh` did **not** run.

The archive unpacks to `bin/ollama` plus `lib/ollama/` (CPU and GPU backend libraries and license files),
so the program ends up at `sdle-rq2/ollama-bin/bin/ollama`.

### 3.3 `serve_ollama_userspace.sh` (start the server inside a job)

```bash
in_job
[ -x "$OLLAMA_BIN_DIR/bin/ollama" ] || die "run setup_ollama_userspace.sh first"
mkdir -p "$OLLAMA_HOME_DIR"
PORT=""
for p in $(seq 11530 11599); do
  if ! (exec 3<>/dev/tcp/127.0.0.1/$p) 2>/dev/null; then PORT=$p; break; fi
done
...
LOG="$BASE/logs/ollama-serve-$SLURM_JOB_ID.log"
env HOME="$OLLAMA_HOME_DIR" OLLAMA_HOST="127.0.0.1:$PORT" OLLAMA_MODELS="$OLLAMA_MODELS_DIR" OLLAMA_NOPRUNE=1 \
    OLLAMA_NUM_PARALLEL=1 OLLAMA_MAX_LOADED_MODELS=2 OLLAMA_KEEP_ALIVE=30m OLLAMA_CONTEXT_LENGTH=16384 \
    OLLAMA_ORIGINS="http://127.0.0.1" TMPDIR="$TMPDIR" \
    nohup "$OLLAMA_BIN_DIR/bin/ollama" serve >"$LOG" 2>&1 &
PID=$!
echo "$PID" > "$BASE/run/ollama-$SLURM_JOB_ID.pid"
...
printf 'export OLLAMA_HOST=%s\nexport OLLAMA_URL=%s\n' "$OLLAMA_HOST" "$OLLAMA_URL" > "$BASE/run/ollama-$SLURM_JOB_ID.env"
```

What these settings mean:

| Variable | Value | Effect |
|---|---|---|
| `HOME` | `$BASE/ollama-home` | Only for the server process. Ollama keeps its identity key pair under `$HOME/.ollama`, so it goes to `sdle-rq2/ollama-home/.ollama/` instead of `~/.ollama`. |
| `OLLAMA_HOST` | `127.0.0.1:<port>` | Listens on loopback only, first free port from 11530 to 11599. |
| `OLLAMA_MODELS` | `$ALLOWED_DIR/ollama-models` | Uses the existing model store (Gemma 3 models and the Mistral judge). |
| `OLLAMA_NOPRUNE` | `1` | Never deletes unused blobs in the store. |
| `OLLAMA_NUM_PARALLEL` | `1` | One request at a time. |
| `OLLAMA_MAX_LOADED_MODELS` | `2` | At most two models loaded at once. |
| `OLLAMA_KEEP_ALIVE` | `30m` | Keeps a model loaded for 30 minutes after use. |
| `OLLAMA_CONTEXT_LENGTH` | `16384` | Default context length for requests. |
| `OLLAMA_ORIGINS` | `http://127.0.0.1` | Allowed browser origins. |

### 3.4 `pull_models.sh` (download the models through our server)

```bash
in_job
[ -n "${OLLAMA_HOST:-}" ] || die "source serve_ollama_userspace.sh first"
O="$OLLAMA_BIN_DIR/bin/ollama"
declare -A GB=(["gemma4:e2b-it-qat"]=5 ["gemma4:26b-a4b-it-qat"]=17 ["gemma4:e2b-it-q4_K_M"]=8 ["gemma4:26b-a4b-it-q4_K_M"]=19)
for t in ${MODELS:-$TAG_SMALL $TAG_LARGE}; do
  if "$O" show "$t" >/dev/null 2>&1; then echo "$t present"; continue; fi
  need_space "${GB[$t]:-20}"
  "$O" pull "$t"
done
"$O" show "$TAG_JUDGE" >/dev/null 2>&1 || die "judge $TAG_JUDGE not in $OLLAMA_MODELS_DIR (not pulling it automatically: 15 GB)"
"$O" list
```

`ollama pull` is a client command: it asks the running server (at `OLLAMA_HOST`) to download the model, and the
server writes it into `OLLAMA_MODELS`.

### 3.5 `stop_ollama_userspace.sh` (stop only our server)

```bash
in_job
pf="$BASE/run/ollama-$SLURM_JOB_ID.pid"; [ -f "$pf" ] || die "no pid file $pf"
PID=$(cat "$pf")
if tr '\0' ' ' < "/proc/$PID/cmdline" 2>/dev/null | grep -q "^$OLLAMA_BIN_DIR/bin/ollama serve"; then
  kill "$PID"; sleep 3; kill -0 "$PID" 2>/dev/null && kill -9 "$PID" || true; echo "stopped $PID"
else echo "pid $PID is not our ollama serve (already gone?)"; fi
rm -f "$pf" "$BASE/run/ollama-$SLURM_JOB_ID.env"
```

## 4. Timeline (Dec 15, 2026, ET)

| Time | What happened |
|---|---|
| 00:33 | First attempt, inside the existing OnDemand Code Server job 4424188 (node `compt303`, account `rxf131`, partition `batch`, 2 cores, 8 GB, 2 h). The path guard in `common.sh` refused: `/home/axg1395/CSE_MSE_RXF131/cradle-members/mds3/axg1395` is a symlink to `/mnt/vstor/CSE_MSE_RXF131/cradle-members/mds3/axg1395`, and the guard compared the resolved path only with the unresolved name. The refusal happens before `common.sh` creates any directory, so the setup wrote nothing. |
| 00:34 | Commit `f69538f` changed `inside_allowed` in `hpc/gemma4/common.sh` to also accept the resolved target (same folder). It was pushed to `origin/main`. |
| ~00:35 | `git pull --ff-only` in the Pioneer checkout moved it from `da5ebd7` to `f69538f`. The checkout had untracked files (`interpretability.ipynb`, `results/pilot1/*`), which a fast-forward pull leaves alone. The 34 tests and the DuckDuckGo, Wikipedia and in-house search checks passed on Pioneer. |
| ~00:35–00:36 | `setup_ollama_userspace.sh` ran. The disk showed 57 GB free on `/mnt/vstor`. It downloaded `https://github.com/ollama/ollama/releases/download/v0.40.22/ollama-linux-amd64.tar.zst` (1,681,162,041 bytes). The size check and the sha256 check (`6145ff43ff5238ad5ff4ddec271f45ab87e6f068dd6be8c288b95417e78c4bc2`) both passed ("OK"). It unpacked the archive with `/usr/bin/zstd` into `sdle-rq2/ollama-bin` (2.6G), deleted the archive, and `ollama --version` reported 0.40.22. |
| 00:36:54 | `serve_ollama_userspace.sh` started the server, pid 2404546, on `http://127.0.0.1:11530` (loopback), logging to `sdle-rq2/logs/ollama-serve-4424188.log`. The log showed `inference compute` = cpu (175 GiB available) and `default_num_ctx` 4096. |
| after 00:36:54 | `pull_models.sh` started pulling `gemma4:e2b-it-qat` (~4.3 GB) and `gemma4:26b-a4b-it-qat` (~16 GB) into the existing `ollama-models` folder, with `OLLAMA_NOPRUNE=1`. **In progress at time of writing; final state to be appended.** |

About `default_num_ctx` 4096: this is the value Ollama logs at startup. The server was started with
`OLLAMA_CONTEXT_LENGTH=16384`, and the runner can also set `num_ctx` per request. Which context length is actually used
for the experiment requests should be checked in the run logs.

## 5. Everything created on Pioneer

All inside the allowed folder. Sizes are as observed where given.

| Path | Created by | Contents | Size |
|---|---|---|---|
| `sdle-rq2/ollama-bin/` | setup | Unpacked Ollama 0.40.22: `bin/ollama`, `lib/ollama/` | 2.6G |
| `sdle-rq2/downloads/` | `common.sh` (`mkdir -p`) | Held `ollama-0.40.22-ollama-linux-amd64.tar.zst` (1,681,162,041 bytes) during setup; the archive was deleted afterwards, so the folder should be empty | ~0 |
| `sdle-rq2/tmp/` | `common.sh` | Scratch (`TMPDIR`); the unpack staging folder `tmp/ollama-unpack.<pid>` was moved to `ollama-bin` | small |
| `sdle-rq2/cache/` | `common.sh` | `XDG_CACHE_HOME` | small |
| `sdle-rq2/logs/` | `common.sh`; serve writes the log | `ollama-serve-4424188.log` | small |
| `sdle-rq2/run/` | `common.sh`; serve writes pid and env | `ollama-4424188.pid` (2404546), `ollama-4424188.env` | tiny |
| `sdle-rq2/ollama-home/` | serve (`mkdir -p`) | `HOME` for the server process; holds its identity key pair under `.ollama/` | small |
| `ollama-models/blobs/`, `ollama-models/manifests*/` | the server during `ollama pull` | New Gemma 4 blobs and manifests, next to the existing Gemma 3 and `mistral-small3.2:24b` files in the same store | up to ~20 GB when both pulls finish |

The Pioneer checkout itself was also updated by `git pull --ff-only` (repository files only).

Ollama 0.40 keeps model manifests in a `manifests-v2/` folder when it creates a new store; a store first written by an
older Ollama keeps `manifests/`. Both should be listed when checking what is in `ollama-models`.

## 6. What was NOT done

- No `sudo` and nothing run as root. `common.sh` refuses to run as root.
- No `module load`, no `module save`, no change to any module.
- No edits to `.bashrc`, `.bash_profile`, `.profile` or any other dotfile.
- No `PATH` change. The binary is called by its full path, `"$OLLAMA_BIN_DIR/bin/ollama"`.
- No writes outside the allowed folder.
- Nothing written to `/usr`, `/opt`, `/usr/local` or any other system or shared location.
- Nothing written to `~/.ollama`. The server's `HOME` was set to `sdle-rq2/ollama-home` for that process only. The
  existing `~/.ollama/models` symlink (the one approved exception to the allowed-folder rule) was not touched.
- No `pip` installs and no virtualenv. `zstd` already existed at `/usr/bin/zstd`, so the `venv-tools`/`zstandard`
  branch did not run, and `setup_uv_python.sh` did not run.
- No compilation.
- No systemd service, cron job or other auto-start. The server is a background process inside job 4424188 and ends
  when that job ends.
- The Hugging Face path (path B: `setup_hf_venv.sh`, E2B weights) was **not** set up on Pioneer.

## 7. Who is affected

Only the user `axg1395`. The binary, its settings folder, its logs and the models are plain files in his folder.
Nothing is registered system-wide, nothing is on any other user's `PATH`, and other users do not see it unless they
go into his folder and run the file themselves. The exception is the network port while the server runs, described below.

## 8. Network

- **Download of Ollama:** one HTTPS download from GitHub releases,
  `https://github.com/ollama/ollama/releases/download/v0.40.22/ollama-linux-amd64.tar.zst`, checked by size and sha256.
- **Model pulls:** `ollama pull` downloads from the Ollama registry (`registry.ollama.ai`).
- **Listening port:** the server listens on `127.0.0.1:11530` on node `compt303`, not on an external interface.
  **Caveat:** loopback is shared by every process on the node. Other users with jobs on `compt303` can connect to
  `127.0.0.1:11530` while the server runs, and Ollama has no authentication. They could send requests, load models,
  or pull or delete models in this store. The exposure lasts only while the server runs.
  `OLLAMA_ORIGINS="http://127.0.0.1"` limits browser origins; it does not add authentication.

## 9. Other downsides

- **Shared lab disk.** The binary takes 2.6 GB and the two models about 20 GB, on a lab disk that had 57 GB free.
  The expected remainder after both pulls is about 34 GB, above the 30 GB floor in the scripts.
- **Shared model store.** The Gemma 4 models are written into the same `ollama-models` store as the Gemma 3 models and
  the Mistral judge. `OLLAMA_NOPRUNE=1` stops the server from deleting unused blobs there.
- **Third-party binary.** The program comes from Ollama's GitHub release. Its integrity was checked against a pinned
  size and sha256, but it has not been through any supervisor or admin review.
- **Disk quota and inodes.** Small extra files (logs, pid, key) are negligible, but they are still files left behind.

## 10. Rollback

See [ROLLBACK.md](ROLLBACK.md).

## 11. Final state of the model pull (to be appended)

Pending.
