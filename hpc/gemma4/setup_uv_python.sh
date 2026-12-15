#!/usr/bin/env bash
# hpc/gemma4/setup_uv_python.sh -- standalone Python 3.12 inside ALLOWED_DIR (system python3 is 3.6.8).
# Pinned uv release, sha256-checked.  Nothing outside $BASE is written; no PATH/dotfile edits.
# Alternative (no download): inside the job shell only, 'module spider Python' (read-only) then 'module load Python/<3.10+>'
# for that shell; never 'module save'.  Then PYTHON=$(command -v python3) ./setup_hf_venv.sh
source "$(dirname "$0")/common.sh"
UVDIR="$BASE/uv-$UV_VERSION"
if [ ! -x "$UVDIR/uv" ]; then
  need_space 1
  f="$BASE/downloads/uv-$UV_VERSION.tar.gz"
  curl -fL --proto '=https' --retry 3 -o "$f.part" "https://github.com/astral-sh/uv/releases/download/$UV_VERSION/uv-x86_64-unknown-linux-gnu.tar.gz"
  echo "$UV_SHA256  $f.part" | sha256sum -c - || die "uv checksum mismatch"
  mv "$f.part" "$f"; mkdir -p "$UVDIR"
  tar -xzf "$f" -C "$UVDIR" --strip-components=1 --no-same-owner
fi
"$UVDIR/uv" --version
"$UVDIR/uv" python install "$PY_VERSION"
PY=$("$UVDIR/uv" python find "$PY_VERSION"); inside_allowed "$PY"
echo "PYTHON=$PY"; "$PY" -V
