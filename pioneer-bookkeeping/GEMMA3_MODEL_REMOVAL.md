# Gemma 3 model removal on Pioneer: exact record

Date: Dec 23, 2026, ~1:41 AM ET (Pioneer Shell Access, `hpc6`).

All paths below are inside the allowed folder:

```
ALLOWED_DIR = /home/axg1395/CSE_MSE_RXF131/cradle-members/mds3/axg1395
              (symlink to /mnt/vstor/CSE_MSE_RXF131/cradle-members/mds3/axg1395)
```

## 1. Summary

Following Atharva's instruction to delete the Gemma 3 models and keep Gemma 4 (for tool-calling support) and the Mistral judge, the two Hugging Face Ollama Gemma 3 manifests and their eight exclusive blobs were removed from `$ALLOWED_DIR/ollama-models/`. No SLURM jobs were started, no OnDemand apps were launched, no config files or dotfiles were modified, and nothing outside `ALLOWED_DIR` was touched.

## 2. Files removed

Manifests (under `$ALLOWED_DIR/ollama-models/`):
- `manifests/hf.co/unsloth/gemma-3-27b-it-GGUF/Q4_K_M` (865 B) and empty parent directory `gemma-3-27b-it-GGUF/`
- `manifests/hf.co/unsloth/gemma-3-4b-it-GGUF/Q4_K_M` (864 B) and empty parent directory `gemma-3-4b-it-GGUF/`

Exclusive blobs (verified unreferenced by all remaining manifests, including `manifests-v2/`):
- `blobs/sha256-f1b699659942c777bd3ec0bcb527d6ebf34ae14ca76e3af103d58d0c9cbdadee` (16,546,688,736 B — 27B weights)
- `blobs/sha256-debe2545831a2566dcec81992b9aa8fa8381c5a0a3588c0b59a41cc9c610cfe7` (857,739,392 B — 27B projector)
- `blobs/sha256-04a43a22e8d2003deda5acc262f68ec1005fa76c735a9962a8c77042a74a7d19` (2,489,894,016 B — 4B weights)
- `blobs/sha256-731199e016ec5f227b8293fef839899472e0ee4c51adf5f9e5cb66f6558fa142` (851,251,328 B — 4B projector)
- Four small metadata blobs used only by the Gemma 3 manifests (`sha256-3e9e3b...`, 625 B; `sha256-ec6489...`, 629 B; `sha256-4b19ac...`, 476 B; `sha256-39bfa1...`, 201 B)

Total removed: **20,745,576,132 bytes (~20.75 GB)**.

## 3. Disk usage & post-removal verification

- `ollama-models/`: **53 GB → 33 GB** (~20.75 GB freed).
- `df -h "$ALLOWED_DIR"` available: **678G → 681G** (+20,745,576,448 bytes reported free).
- Verified intact (every remaining manifest re-read; all 16 remaining blobs present, 0 unreferenced):
  - `registry.ollama.ai/library/gemma4/e2b-it-qat` (6 blobs)
  - `registry.ollama.ai/library/gemma4/26b-a4b-it-qat` (6 blobs)
  - `registry.ollama.ai/library/mistral-small3.2/24b` (6 blobs)
  - `manifests-v2/.../gemma4/e2b-it-qat` and `26b-a4b-it-qat` (5 blobs each)
- Project files, notebooks, and results under `sdle-rq2/` were left untouched.
