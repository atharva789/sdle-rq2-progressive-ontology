"""Helpers for the RQ2 mechanistic-interpretability notebook (gemma3_4b_interp.ipynb).

Everything here is plain PyTorch + transformers + nnsight. The notebook imports it so the cells
stay short. Design goals: (1) build prompts byte-identical to client/run_rq2.py, (2) work across
transformers 4.5x (decoder layers return a tuple) and 5.x (decoder layers return a tensor), and
(3) never materialise full-vocabulary logits for every position of a 12k-token prompt.
"""
from __future__ import annotations

import gc
import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Sequence

import torch

# ---------------------------------------------------------------- prompts (verbatim from client/run_rq2.py)
SYS_LINE1 = "You answer questions about X-ray diffraction and synchrotron beamlines."
SYS_ONTO = ("A reference ontology (XRDBL, in RDF Turtle) is given before the question. Treat it as "
            "authoritative and use it together with your own knowledge; names such as beamlines or "
            "datasets in the question refer to it.")
SYS_REST = ("Be concise. For calculations, show the steps briefly.\n"
            "End your reply with exactly one line of the form\n"
            "FINAL ANSWER: <the answer only: a value with its unit, or the names asked for>\n"
            "If you cannot determine the answer, end with\n"
            "FINAL ANSWER: UNKNOWN")
SYSTEM_V0 = SYS_LINE1 + "\n" + SYS_REST
SYSTEM_ONTO = SYS_LINE1 + "\n" + SYS_ONTO + "\n" + SYS_REST

# Gemma 3 chat template, used only when the tokenizer has none (e.g. the smoke-test tokenizer).
# Gemma 3 has no system role: the official template prepends the system text to the first user turn.
GEMMA3_FALLBACK = ("<bos><start_of_turn>user\n{system}\n\n{user}<end_of_turn>\n"
                   "<start_of_turn>model\n")


def load_run_inputs(repo: Path) -> dict:
    """inputs/run_inputs.json holds the exact CQs and ontology slice texts the RQ2 runner used."""
    return json.loads((Path(repo) / "inputs" / "run_inputs.json").read_text())


def load_results(repo: Path, run_id: str = "rq2-20261120") -> List[dict]:
    p = Path(repo) / "results" / run_id / "results.jsonl"
    return [json.loads(l) for l in p.read_text().splitlines() if l.strip()]


def is_false(v) -> bool:
    """`satisfied` is the string 'FALSE'/'TRUE' in results.jsonl but may be a bool elsewhere."""
    if isinstance(v, bool):
        return not v
    return str(v).strip().upper() in ("FALSE", "0", "NO")


def user_message(question: str, ontology_text: str) -> str:
    if not ontology_text:
        return "QUESTION: %s" % question
    return "REFERENCE ONTOLOGY (RDF Turtle):\n%sQUESTION: %s" % (ontology_text, question)


def chat_prompt(tok, question: str, ontology_text: str, answer_prefix: str = "") -> str:
    """Chat-formatted prompt exactly as the runner sent it, plus a forced start of the model turn."""
    system = SYSTEM_ONTO if ontology_text else SYSTEM_V0
    msgs = [{"role": "system", "content": system},
            {"role": "user", "content": user_message(question, ontology_text)}]
    if getattr(tok, "chat_template", None):
        text = tok.apply_chat_template(msgs, tokenize=False, add_generation_prompt=True)
    else:
        text = GEMMA3_FALLBACK.format(system=system, user=user_message(question, ontology_text))
    return text + answer_prefix


def encode(tok, text: str) -> List[int]:
    """The chat text already starts with <bos>; never add a second one."""
    return tok(text, add_special_tokens=False)["input_ids"]


@dataclass
class Probe:
    """One forced-continuation probe: prompt ids plus the target/foil next-token ids.

    Multi-token answers: the shared leading tokens of target and foil (e.g. the '▁' before a digit
    in Gemma's tokenizer, or 'Mon' in 'Monochromator') are appended to the prompt and the logit
    difference is read at the FIRST DIVERGENT token. So "first token" below means first token
    that differs between target and foil.
    """
    ids: List[int]
    target_id: int
    foil_id: int
    target_tok: str
    foil_tok: str
    shared: str = ""


def make_probe(tok, prompt_text: str, target: str, foil: str) -> Probe:
    base = encode(tok, prompt_text)
    ta = encode(tok, prompt_text + target)
    fa = encode(tok, prompt_text + foil)
    # Tokenisation can merge across the prompt/answer boundary; find where the sequences diverge.
    n = 0
    while n < min(len(ta), len(fa)) and ta[n] == fa[n]:
        n += 1
    if n >= len(ta) or n >= len(fa):
        raise ValueError("target %r and foil %r do not diverge" % (target, foil))
    if ta[:min(n, len(base))] != base[:min(n, len(base))]:
        raise ValueError("answer tokenisation changed the prompt tokens")
    ids = ta[:n]
    shared = tok.decode(ids[len(base):]) if n > len(base) else ""
    return Probe(ids=ids, target_id=ta[n], foil_id=fa[n],
                 target_tok=tok.convert_ids_to_tokens(ta[n]), foil_tok=tok.convert_ids_to_tokens(fa[n]),
                 shared=shared)


# ---------------------------------------------------------------- model loading
def pick_device() -> str:
    if torch.cuda.is_available():
        return "cuda"
    if getattr(torch.backends, "mps", None) is not None and torch.backends.mps.is_available():
        return "mps"
    return "cpu"


def _dtype_kw(dtype) -> dict:
    import transformers
    major, minor = (int(x) for x in transformers.__version__.split(".")[:2])
    return {"dtype": dtype} if (major, minor) >= (4, 56) else {"torch_dtype": dtype}


def load_hf_gemma3(path: str, device: str, dtype) -> torch.nn.Module:
    """Gemma 3 4B-it is multimodal (Gemma3ForConditionalGeneration). We load the full model and only
    feed text; the vision tower is simply never called."""
    from transformers import AutoConfig
    cfg = AutoConfig.from_pretrained(path)
    kw = dict(_dtype_kw(dtype), attn_implementation="sdpa", low_cpu_mem_usage=True)
    if getattr(cfg, "model_type", "") == "gemma3":
        from transformers import Gemma3ForConditionalGeneration as Cls
    else:  # gemma3_text checkpoints (e.g. gemma-3-1b) are plain causal LMs
        from transformers import AutoModelForCausalLM as Cls
    model = Cls.from_pretrained(path, **kw)
    return model.to(device).eval()


def wrap_nnsight(hf_model, tok):
    """Wrap an already-loaded HF model. Passing the module (not a repo id) avoids nnsight choosing
    AutoModelForCausalLM, which in some transformers versions cannot load the multimodal checkpoint."""
    try:
        from nnsight import LanguageModel
    except ImportError as e:  # pragma: no cover
        raise ImportError("nnsight is not installed in this environment. Part A runs without it; "
                          "Part B needs it (pip install nnsight in a user venv).") from e
    import warnings
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        return LanguageModel(hf_model, tokenizer=tok)


def find_decoder_layers(module: torch.nn.Module) -> str:
    """Dotted path of the text decoder's layer ModuleList, discovered rather than hard-coded.
    transformers >=4.52: model.language_model.layers ; older: language_model.model.layers."""
    best = None
    for name, mod in module.named_modules():
        if isinstance(mod, torch.nn.ModuleList) and name.endswith("layers") and "vision" not in name:
            if best is None or len(mod) > best[1]:
                best = (name, len(mod))
    if best is None:
        raise RuntimeError("no decoder layer list found")
    return best[0]


def get_path(obj, dotted: str):
    for part in dotted.split("."):
        obj = obj[int(part)] if part.isdigit() else getattr(obj, part)
    return obj


@dataclass
class Handles:
    lm: object            # nnsight LanguageModel (or None if nnsight missing)
    hf: torch.nn.Module   # underlying HF model
    tok: object
    layers_path: str
    n_layers: int
    layer_returns_tuple: bool = False
    device: str = "cpu"

    def layers(self):
        return get_path(self.lm, self.layers_path)


def detect_layer_output(h: Handles) -> bool:
    """transformers 4.x decoder layers return (hidden_states, ...); 5.x return the tensor. Check once."""
    layer0 = get_path(h.hf, h.layers_path)[0]
    seen = {}

    def _hook(m, i, o):
        seen["tuple"] = isinstance(o, tuple)   # must return None (a return value replaces the output)

    hook = layer0.register_forward_hook(_hook)
    try:
        with torch.no_grad():
            h.hf(input_ids=torch.tensor([encode(h.tok, "<bos>hi")], device=h.device))
    finally:
        hook.remove()
    return seen["tuple"]


def resid(layer_envoy, as_tuple: bool):
    """Residual stream after a decoder layer, as an nnsight proxy [batch, seq, d_model]."""
    out = layer_envoy.output
    return out[0] if as_tuple else out


# ---------------------------------------------------------------- Part A: next-token logit differences
@torch.no_grad()
def final_logits(h: Handles, ids: Sequence[int]) -> torch.Tensor:
    """Logits at the last position only (logits_to_keep=1 keeps a 12k-token prompt from
    materialising 12k x 262k logits)."""
    x = torch.tensor([list(ids)], device=h.device)
    try:
        out = h.hf(input_ids=x, logits_to_keep=1)
    except TypeError:
        out = h.hf(input_ids=x, num_logits_to_keep=1)
    return out.logits[0, -1].float()


def probe_metrics(h: Handles, p: Probe) -> Dict[str, float]:
    lg = final_logits(h, p.ids)
    lp = torch.log_softmax(lg, -1)
    top = int(lg.argmax())
    return {"ld": float(lg[p.target_id] - lg[p.foil_id]), "logit_target": float(lg[p.target_id]),
            "logit_foil": float(lg[p.foil_id]), "logp_target": float(lp[p.target_id]),
            "logp_foil": float(lp[p.foil_id]), "p_target": float(lp[p.target_id].exp()),
            "rank_target": int((lg > lg[p.target_id]).sum()), "top1": h.tok.convert_ids_to_tokens(top),
            "n_tokens": len(p.ids)}


def apply_edit(text: str, find: str, replace: str) -> str:
    n = text.count(find)
    if n != 1:
        raise ValueError("edit anchor %r occurs %d times (need exactly 1)" % (find[:60], n))
    return text.replace(find, replace)


# ---------------------------------------------------------------- Part B: residual stream patching (nnsight)
def val(x):
    """nnsight <0.5 returns proxies whose data is in .value; >=0.5 returns the tensor itself."""
    return getattr(x, "value", x)


def free_memory():
    gc.collect()
    if torch.cuda.is_available():
        torch.cuda.empty_cache()


def _trace_kwargs():
    return {"logits_to_keep": 1}


@torch.no_grad()
def cache_resid(h: Handles, ids: Sequence[int], positions: Sequence[int]) -> torch.Tensor:
    """Run once and keep the residual stream at `positions` after every layer -> [L, P, d]."""
    x = torch.tensor([list(ids)], device=h.device)
    pos = torch.tensor(list(positions), device=h.device)
    saved = []
    with h.lm.trace(x, **_trace_kwargs()):
        for l in range(h.n_layers):
            saved.append(resid(h.layers()[l], h.layer_returns_tuple)[0, pos, :].save())
    return torch.stack([val(s).detach() for s in saved])


@torch.no_grad()
def ld_of(h: Handles, ids, target_id, foil_id) -> float:
    lg = final_logits(h, ids)
    return float(lg[target_id] - lg[foil_id])


@torch.no_grad()
def patch_grid(h: Handles, clean_ids, corrupt_ids, clean_positions, corrupt_positions,
               target_id: int, foil_id: int, batch: int = 4, layers: Optional[Sequence[int]] = None,
               progress=None) -> torch.Tensor:
    """Residual stream activation patching, exactly the IOI recipe:
    1) cache clean resid x_l^(t) at every (layer, position); 2) run corrupted prompt, overwrite ONE
    (l, t) with the clean value; 3) let the pass finish; record LD = logit(target) - logit(foil).
    Positions are given as two aligned lists (clean index, corrupt index) so prompts of different
    lengths can be aligned (e.g. from the end). A batch of `batch` copies of the corrupted prompt
    patches `batch` different positions of one layer in a single forward pass.
    Returns LD_patched as [n_layers, n_positions]."""
    assert len(clean_positions) == len(corrupt_positions)
    layers = list(range(h.n_layers)) if layers is None else list(layers)
    clean_cache = cache_resid(h, clean_ids, clean_positions)            # [L, P, d]
    P = len(corrupt_positions)
    out = torch.full((h.n_layers, P), float("nan"))
    x1 = torch.tensor([list(corrupt_ids)], device=h.device)
    for l in layers:
        for s in range(0, P, batch):
            idx = list(range(s, min(P, s + batch)))
            b = len(idx)
            xb = x1.expand(b, -1)
            rows = torch.arange(b, device=h.device)
            cpos = torch.tensor([corrupt_positions[i] for i in idx], device=h.device)
            vals = clean_cache[l, idx, :]
            with h.lm.trace(xb, **_trace_kwargs()):
                hs = resid(h.layers()[l], h.layer_returns_tuple)
                hs[rows, cpos, :] = vals
                logits = h.lm.output.logits[:, -1, :]
                ld = (logits[:, target_id] - logits[:, foil_id]).float().save()
            out[l, s:s + b] = val(ld).detach().cpu()
        if progress:
            progress(l)
    del clean_cache
    free_memory()
    return out


def recovery(ld_patched: torch.Tensor, ld_clean: float, ld_corrupt: float) -> torch.Tensor:
    """0 = no effect, 1 = clean behaviour fully restored."""
    denom = ld_clean - ld_corrupt
    if abs(denom) < 1e-6:
        return torch.full_like(ld_patched, float("nan"))
    return (ld_patched - ld_corrupt) / denom


def diff_positions(a: Sequence[int], b: Sequence[int]) -> List[int]:
    assert len(a) == len(b), "clean/corrupt prompts must have equal token counts"
    return [i for i, (x, y) in enumerate(zip(a, b)) if x != y]


def tail_alignment(clean_ids, corrupt_ids, n_tail: int):
    """For v0-vs-vK pairs the prompts differ in length. Their tails (question + answer prefix) are
    identical text, so align positions from the end: clean[-k] <-> corrupt[-k]."""
    k = 0
    while k < min(len(clean_ids), len(corrupt_ids)) and clean_ids[-1 - k] == corrupt_ids[-1 - k]:
        k += 1
    k = min(k, n_tail)
    cpos = list(range(len(clean_ids) - k, len(clean_ids)))
    rpos = list(range(len(corrupt_ids) - k, len(corrupt_ids)))
    return cpos, rpos


# ---------------------------------------------------------------- optional: MLP-neuron attribution patching
def mlp_neuron_attribution(h: Handles, clean_ids, corrupt_ids, target_id, foil_id,
                           position: int = -1, layers: Optional[Sequence[int]] = None):
    """Attribution patching (Nanda 2023; Syed et al. 2023): first-order estimate of the effect of
    patching each MLP neuron (input of down_proj) from clean into corrupt at one position:
        effect ~= (a_clean - a_corrupt) . dLD/da |_corrupt
    Costs one forward (clean) + one forward/backward (corrupt). Pure-torch hooks so it does not
    depend on the nnsight gradient API, which changed between nnsight versions.
    Returns [n_layers, d_mlp] estimated LD change. Equal-length prompts only."""
    assert len(clean_ids) == len(corrupt_ids)
    decoder = get_path(h.hf, h.layers_path)
    layers = list(range(len(decoder))) if layers is None else list(layers)
    acts: Dict[str, Dict[int, torch.Tensor]] = {"clean": {}, "corrupt": {}}
    mode = {"m": "clean"}

    def mk(l):
        def pre_hook(mod, args):
            a = args[0]
            if mode["m"] == "corrupt":
                a.retain_grad()
            acts[mode["m"]][l] = a
        return pre_hook

    hooks = [decoder[l].mlp.down_proj.register_forward_pre_hook(mk(l)) for l in layers]
    try:
        with torch.no_grad():
            h.hf(input_ids=torch.tensor([list(clean_ids)], device=h.device), logits_to_keep=1)
        clean = {l: a[0, position].detach().float() for l, a in acts["clean"].items()}
        acts["clean"].clear()
        mode["m"] = "corrupt"
        emb = h.hf.get_input_embeddings()
        e = emb(torch.tensor([list(corrupt_ids)], device=h.device)).detach().requires_grad_(True)
        with torch.enable_grad():
            out = h.hf(inputs_embeds=e, logits_to_keep=1)
            lg = out.logits[0, -1]
            (lg[target_id] - lg[foil_id]).float().backward()
        res = torch.stack([((clean[l] - acts["corrupt"][l][0, position].detach().float())
                            * acts["corrupt"][l].grad[0, position].float()) for l in layers])
    finally:
        for hk in hooks:
            hk.remove()
        acts.clear()
        h.hf.zero_grad(set_to_none=True)
        free_memory()
    return res.cpu()


@torch.no_grad()
def patch_neurons(h: Handles, clean_ids, corrupt_ids, neurons: Sequence[tuple], target_id, foil_id,
                  position: int = -1) -> float:
    """Ground-truth check of attribution: actually patch the listed (layer, neuron) MLP activations
    (down_proj input) from clean into corrupt at one position, all at once, and return LD."""
    by_layer: Dict[int, List[int]] = {}
    for l, n in neurons:
        by_layer.setdefault(int(l), []).append(int(n))
    xc = torch.tensor([list(clean_ids)], device=h.device)
    xr = torch.tensor([list(corrupt_ids)], device=h.device)
    saved = {}
    with h.lm.trace(xc, **_trace_kwargs()):
        for l, ns in sorted(by_layer.items()):   # nnsight needs execution order
            saved[l] = h.layers()[l].mlp.down_proj.input[0, position, ns].save()
    with h.lm.trace(xr, **_trace_kwargs()):
        for l, ns in sorted(by_layer.items()):   # nnsight needs execution order
            h.layers()[l].mlp.down_proj.input[0, position, ns] = saved[l]
        logits = h.lm.output.logits[0, -1, :]
        ld = (logits[target_id] - logits[foil_id]).float().save()
    return float(val(ld))
