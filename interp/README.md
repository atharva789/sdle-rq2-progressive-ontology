# RQ2 interpretability (Gemma 3 4B-it)

Notebook: [`../gemma3_4b_interp.ipynb`](../gemma3_4b_interp.ipynb). Helpers: `rq2_interp.py`.

* **Part A** (behavioural): forced answer prefix, next-token logit difference `logit(target) - logit(foil)` for v0 and
  the cumulative ontology sets v1 = L0 ... v5 = L0..L4, plus six counterfactual ontology edits (one fact changed,
  equal token count) that should flip the answer A -> B.
* **Part B** (`nnsight`): residual stream activation patching (clean -> corrupted at every layer x position, recovery
  heatmaps), v0-vs-vK patching with tail alignment, an across-CQ comparison (shared vs CQ-dependent layers), and an
  optional MLP-neuron attribution-patching cell with a ground-truth check.

Run from the repo root. `RQ2_SMOKE=1` runs everything on a tiny random Gemma 3 (needs only the Gemma 3 tokenizer,
path in `RQ2_SMOKE_TOKENIZER`) to test the code:

```bash
RQ2_SMOKE=1 jupyter nbconvert --to notebook --execute gemma3_4b_interp.ipynb --output /tmp/smoke.ipynb
```

Validated (smoke, CPU) with Python 3.13, torch 2.15.0+cpu, transformers 5.26.0, nnsight 0.8.4. The helper handles
transformers 4.5x (decoder layers return tuples, needs >= 4.50 for Gemma 3) and 5.x (tensors), and nnsight < 0.5
(`.value`) and >= 0.5. Use a bf16 GPU (L40S / A100) for the real model: V100 has no bf16 and Gemma 3 overflows in fp16.

Weights: `google/gemma-3-4b-it` (gated; accept the licence on Hugging Face first), downloaded into
`$MODEL_DIR/hf/gemma-3-4b-it` with `allow_patterns`, so Ollama's `blobs/` and `manifests/` are never touched.
