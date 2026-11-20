# Model verification for RQ2 (2026-11-19, ~11:15 PM–12:00 AM ET, box only, no HPC)

Test rig: official Ollama v0.13.5 linux-amd64 binary (https://github.com/ollama/ollama/releases/download/v0.13.5/ollama-linux-amd64.tgz), CPU-only, on the box, private OLLAMA_MODELS dir.

## Result: `ollama pull gemma3:*` FAILS on 0.13.5 today
`ollama pull` of gemma3:4b, gemma3:27b, gemma3:4b-it-q4_K_M, gemma3:27b-it-q4_K_M, gemma3:4b-it-qat, gemma3:1b, gemma3:12b
-> `Error: pull model manifest: 412` (registry's "requires a newer version of Ollama" response; see https://github.com/ollama/ollama/issues/6396).
Control pulls on the same 0.13.5 started normally: llama3.2:1b, mistral:7b, mistral-small3.2:24b, llama3.3:70b (manifest accepted; downloads aborted, not run).

Likely cause (inference, not confirmed by Ollama): the library/gemma3 manifests were repackaged ~1 month ago for the llama.cpp runner
(registry manifest now has `"runner": "llamacpp"`, layers `from: dhiltgen/gemma3:<tag>-llamacpp`, split model + projector;
see https://github.com/ollama/ollama/pull/15122 and https://pkg.go.dev/github.com/ollama/ollama/manifest). The minimum Ollama version that can now pull library/gemma3 was not determined.

## Workaround that works on 0.13.5 (verified for 4B)
`ollama pull hf.co/unsloth/gemma-3-4b-it-GGUF:Q4_K_M` -> success, 3.3 GB (2.49 GB Q4_K_M + 0.85 GB mmproj), `ollama show`: arch gemma3, 3.88B params, context length 131072.
Smoke test /api/chat with options num_ctx=8192, temperature=0, seed=42: runner loaded with n_ctx=8192 and answered (CPU, 6.7 s).
`hf.co/unsloth/gemma-3-27b-it-GGUF:Q4_K_M`: manifest accepted and download started on 0.13.5 (16.55 GB Q4_K_M + 0.86 GB mmproj per HF API); NOT downloaded or run (box has no GPU / insufficient RAM).
`hf.co/google/gemma-3-4b-it-qat-q4_0-gguf`: refused (gated repo, needs HF auth).
Unsloth GGUFs are third-party re-quantizations of Google's Gemma 3 weights (Gemma license), not the Ollama library builds.

## Official library sizes / context (https://ollama.com/library/gemma3/tags, https://ollama.com/library/gemma3)
- gemma3:4b = gemma3:4b-it-q4_K_M (digest 68ceab7e468a) 3.4 GB, 128K context
- gemma3:27b = gemma3:27b-it-q4_K_M (digest 6be2e2ba6843) 17 GB, 128K context
- Library readme: "requires Ollama 0.6 or later"; Gemma 3 support added in v0.6.0 (https://github.com/ollama/ollama/releases/tag/v0.6.0)

## Default context in 0.13.5
`envconfig/config.go` at v0.13.5: `OLLAMA_CONTEXT_LENGTH` default 4096 (https://raw.githubusercontent.com/ollama/ollama/v0.13.5/envconfig/config.go); observed in serve log `OLLAMA_CONTEXT_LENGTH:4096`. (The v0.13.5 docs/faq.mdx still says 2048 — stale.) v3–v5 slices exceed 4096 tokens, so num_ctx must be set per request.
