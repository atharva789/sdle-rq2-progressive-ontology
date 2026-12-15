#!/usr/bin/env bash
# hpc/gemma4/common.sh -- sourced by every Gemma 4 setup/serve script.  Pure guards + paths; changes nothing.
# Rules enforced: read/write ONLY inside ALLOWED_DIR, no sudo, no dotfile edits, no module save, no system installs.
set -euo pipefail
ALLOWED_DIR=/home/axg1395/CSE_MSE_RXF131/cradle-members/mds3/axg1395
BASE="${SDLE_BASE:-$ALLOWED_DIR/sdle-rq2}"
MIN_FREE_GB="${MIN_FREE_GB:-30}"          # refuse any download that would leave less than this free (lab disk is shared)

die() { echo "REFUSING: $*" >&2; exit 2; }
inside_allowed() {   # inside_allowed PATH -> exit 2 unless PATH resolves inside ALLOWED_DIR
  local p; p=$(readlink -m -- "$1")
  # ALLOWED_DIR is itself a symlink into /mnt/vstor on Pioneer; accept the resolved target too (same folder).
  local real; real=$(readlink -m -- "$ALLOWED_DIR")
  case "$p/" in "$ALLOWED_DIR"/*|"$real"/*) return 0 ;; *) die "$p is outside $ALLOWED_DIR ($real)" ;; esac
}
[ "$(id -u)" != 0 ] || die "never run as root"
inside_allowed "$BASE"
mkdir -p "$BASE"/{tmp,cache,logs,run,downloads}
# Every tool's scratch/cache goes inside ALLOWED_DIR (process environment only; no dotfiles are written).
export TMPDIR="$BASE/tmp" XDG_CACHE_HOME="$BASE/cache" PIP_CACHE_DIR="$BASE/cache/pip" UV_CACHE_DIR="$BASE/cache/uv"
export UV_PYTHON_INSTALL_DIR="$BASE/uv-python" UV_NO_MODIFY_PATH=1 UV_TOOL_DIR="$BASE/uv-tools"
export PYTHONNOUSERSITE=1 PIP_DISABLE_PIP_VERSION_CHECK=1 PIP_NO_INPUT=1 PIP_CONFIG_FILE=/dev/null
export HF_HOME="$BASE/hf-home" TORCH_HOME="$BASE/cache/torch" TRITON_CACHE_DIR="$BASE/cache/triton" MPLCONFIGDIR="$BASE/cache/mpl"
for v in TMPDIR XDG_CACHE_HOME PIP_CACHE_DIR UV_CACHE_DIR UV_PYTHON_INSTALL_DIR HF_HOME TORCH_HOME; do inside_allowed "${!v}"; done

free_gb() { df -P -BG "$1" | awk 'NR==2 {gsub("G","",$4); print $4}'; }
need_space() {  # need_space GB_TO_DOWNLOAD
  local f; f=$(free_gb "$BASE")
  echo "disk: $f GB free on $(df -P "$BASE" | awk 'NR==2{print $6}'); download ~$1 GB; floor $MIN_FREE_GB GB"
  [ $(( f - $1 )) -ge "$MIN_FREE_GB" ] || die "only $f GB free; downloading $1 GB would leave < $MIN_FREE_GB GB (shared lab disk). Ask Atharva."
}
in_job() { [ -n "${SLURM_JOB_ID:-}" ] || die "run this inside a SLURM job (OnDemand session shell), not on a login node"; }

# pinned versions
OLLAMA_VERSION=0.40.22
OLLAMA_ASSET=ollama-linux-amd64.tar.zst
OLLAMA_SIZE=1681162041
OLLAMA_SHA256=6145ff43ff5238ad5ff4ddec271f45ab87e6f068dd6be8c288b95417e78c4bc2
UV_VERSION=0.13.15
UV_SHA256=0bfe1e1319fcf977189b2cae1e39de6525f9412714a580b5c6d209d03e7dceab
PY_VERSION=3.12
OLLAMA_BIN_DIR="$BASE/ollama-bin"
OLLAMA_MODELS_DIR="${SDLE_OLLAMA_MODELS:-$ALLOWED_DIR/ollama-models}"   # existing store (has mistral-small3.2:24b)
OLLAMA_HOME_DIR="$BASE/ollama-home"    # HOME for the server process only: its key pair goes here, not ~/.ollama
inside_allowed "$OLLAMA_BIN_DIR"; inside_allowed "$OLLAMA_MODELS_DIR"; inside_allowed "$OLLAMA_HOME_DIR"

# Gemma 4 models (official Google QAT Q4_0 weights in the Ollama library; smallest official 4-bit)
TAG_SMALL="${TAG_SMALL:-gemma4:e2b-it-qat}"          # ~4.3 GB  Gemma 4 E2B instruct
TAG_LARGE="${TAG_LARGE:-gemma4:26b-a4b-it-qat}"      # ~16 GB   Gemma 4 26B A4B (MoE) instruct
TAG_JUDGE="${TAG_JUDGE:-mistral-small3.2:24b}"       # already in ollama-models
HF_SMALL="${HF_SMALL:-google/gemma-4-E2B-it}"         # ~10.2 GB bf16 safetensors
