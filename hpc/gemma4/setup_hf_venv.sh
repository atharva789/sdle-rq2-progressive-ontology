#!/usr/bin/env bash
# hpc/gemma4/setup_hf_venv.sh -- PATH B: HF transformers venv in $BASE/venv-hf + E2B weights in $HF_HOME.
# PYTHON must be >= 3.10: either the uv Python from setup_uv_python.sh (default) or a cluster module loaded in this
# shell only (module load Python/3.11.x; never module save).  Pinned: torch 2.15.0 (CUDA wheel set by TORCH_CUDA,
# default cu126 = works on V100/L40S/H100 with driver >= 560; cu128 needs driver >= 570 and drops sm_70),
# transformers 5.27.1, accelerate 1.16.0, bitsandbytes 0.51.0.  Writes only inside $BASE.
source "$(dirname "$0")/common.sh"
PY="${PYTHON:-$("$BASE/uv-$UV_VERSION/uv" python find "$PY_VERSION" 2>/dev/null || true)}"
[ -n "$PY" ] || die "no Python >= 3.10: run setup_uv_python.sh or set PYTHON"
"$PY" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)' || die "$PY is older than 3.10"
TORCH_CUDA="${TORCH_CUDA:-cu126}"
V="$BASE/venv-hf"; inside_allowed "$V"
if [ ! -x "$V/bin/python" ]; then need_space 8; "$PY" -m venv "$V"; fi
"$V/bin/pip" install -q --index-url "https://download.pytorch.org/whl/$TORCH_CUDA" torch==2.15.0
"$V/bin/pip" install -q transformers==5.27.1 accelerate==1.16.0 bitsandbytes==0.51.0 safetensors jinja2
"$V/bin/pip" freeze > "$BASE/venv-hf.lock.txt"
"$V/bin/python" - <<'PY'
import torch, transformers
print("torch", torch.__version__, "cuda", torch.version.cuda, "arch", torch.cuda.get_arch_list() if torch.cuda.is_available() else "no GPU here")
print("transformers", transformers.__version__)
PY
if [ "${DOWNLOAD:-1}" = 1 ]; then
  need_space 11
  "$V/bin/python" - "$HF_SMALL" <<'PY'
import sys
from huggingface_hub import snapshot_download
p = snapshot_download(sys.argv[1], allow_patterns=["*.json", "*.safetensors", "*.jinja", "tokenizer*", "*.model"])
print("weights at", p)
PY
fi
du -sh "$V" "$HF_HOME" 2>/dev/null || true
