#!/usr/bin/env bash
# hpc/gemma4/setup_ollama_userspace.sh -- PATH A: user-space Ollama $OLLAMA_VERSION unpacked in $BASE/ollama-bin.
# Run once (login-node shell is fine for the download; nothing is started).  Pinned + sha256 + size checked.
# .tar.zst is unpacked with 'zstd' if present, else with python 'zstandard' in a tools venv on the uv Python
# (setup_uv_python.sh), all inside ALLOWED_DIR.  Writes only $BASE/{downloads,ollama-bin,venv-tools,tmp,cache}.
source "$(dirname "$0")/common.sh"
if [ -x "$OLLAMA_BIN_DIR/bin/ollama" ] && "$OLLAMA_BIN_DIR/bin/ollama" --version 2>&1 | grep -q "$OLLAMA_VERSION"; then
  echo "ollama $OLLAMA_VERSION already in $OLLAMA_BIN_DIR"; exit 0; fi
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
  PY="${PYTHON:-}"
  if [ -z "$PY" ]; then PY=$("$BASE/uv-$UV_VERSION/uv" python find "$PY_VERSION" 2>/dev/null) || die "no zstd and no Python>=3.8: run setup_uv_python.sh first (or PYTHON=...)"; fi
  [ -x "$BASE/venv-tools/bin/python" ] || "$PY" -m venv "$BASE/venv-tools"
  "$BASE/venv-tools/bin/pip" install -q zstandard==0.26.0
  "$BASE/venv-tools/bin/python" - "$f" "$stage" <<'PY'
import sys, tarfile, os, zstandard
src, dst = sys.argv[1], os.path.realpath(sys.argv[2])
with open(src, "rb") as fh, zstandard.ZstdDecompressor().stream_reader(fh) as r, tarfile.open(fileobj=r, mode="r|") as t:
    for m in t:
        target = os.path.realpath(os.path.join(dst, m.name))
        if not (target == dst or target.startswith(dst + os.sep)) or m.isdev():
            sys.exit("unsafe member %r" % m.name)
        if m.issym() or m.islnk():
            link = os.path.realpath(os.path.join(os.path.dirname(target), m.linkname))
            if not link.startswith(dst + os.sep):
                sys.exit("unsafe link %r -> %r" % (m.name, m.linkname))
        t.extract(m, dst)
print("unpacked")
PY
fi
rm -rf "$OLLAMA_BIN_DIR"; mv "$stage" "$OLLAMA_BIN_DIR"
[ "${KEEP_ARCHIVE:-0}" = 1 ] || rm -f "$f"
"$OLLAMA_BIN_DIR/bin/ollama" --version 2>&1 | tail -1
du -sh "$OLLAMA_BIN_DIR"
