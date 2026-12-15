#!/usr/bin/env python3
"""HF transformers serving path for Gemma 4 (path B).  Loaded in-process by the runner / comparison harness.

  chat = HFChat("google/gemma-4-E2B-it", quant="none")      # or a local snapshot dir
  chat.plain(messages)                -> reply dict (same keys as the Ollama chat in run_rq2_web.py)
  chat.tools(messages, [TOOL])        -> reply dict + tool_calls parsed from <|tool_call>...<tool_call|>

Greedy decoding (do_sample=False) to match Ollama's temperature 0 / top_k 1.  enable_thinking=False (the Gemma 4
template default) so both paths answer without a thought channel.  Tool calls are parsed with
tokenizer.parse_response() when this transformers version provides it (the Gemma 4 tokenizer_config ships a
response_schema), else with client/native_tools.parse_gemma4_output; both results are logged.
quant: none (bf16) | 8bit | 4bit (bitsandbytes).  NOTE: in transformers' Gemma 4 MoE the experts are stored as
fused 3-D parameters (experts.gate_up_proj / experts.down_proj), which bitsandbytes does not quantize, so 8bit/4bit
shrinks only attention/dense layers of the 26B A4B; see docs/HPC_WEB_RUN.md before relying on it.
"""
import os
import time

from native_tools import parse_gemma4_output, has_call_markers


class HFChat(object):
    def __init__(self, model_id, quant="none", max_new_tokens=1024, seed=20261119, revision=None, device_map="auto",
                 attn_implementation=None):
        import torch
        import transformers
        from transformers import AutoTokenizer
        self.torch = torch
        self.model_id = model_id
        self.max_new_tokens = max_new_tokens
        self.seed = seed
        self.tok = AutoTokenizer.from_pretrained(model_id, revision=revision)
        kw = {"revision": revision, "device_map": device_map}
        if attn_implementation:
            kw["attn_implementation"] = attn_implementation
        if quant == "none":
            kw["dtype"] = torch.bfloat16
        else:
            from transformers import BitsAndBytesConfig
            kw["quantization_config"] = (BitsAndBytesConfig(load_in_8bit=True) if quant == "8bit" else
                                         BitsAndBytesConfig(load_in_4bit=True, bnb_4bit_quant_type="nf4",
                                                            bnb_4bit_compute_dtype=torch.bfloat16))
        self.model = None
        for cls in ("AutoModelForCausalLM", "AutoModelForImageTextToText"):
            try:
                self.model = getattr(transformers, cls).from_pretrained(model_id, **kw)
                self.model_class = cls
                break
            except (ValueError, KeyError) as e:
                last = e
        if self.model is None:
            raise last
        self.model.eval()
        self.info = {"serving": "hf", "model_id": model_id, "quant": quant, "model_class": self.model_class,
                     "transformers": transformers.__version__, "torch": torch.__version__,
                     "device": str(next(self.model.parameters()).device),
                     "cuda": torch.cuda.get_device_name(0) if torch.cuda.is_available() else None,
                     "has_parse_response": hasattr(self.tok, "parse_response")}

    def _generate(self, messages, tools=None):
        torch = self.torch
        kw = {"add_generation_prompt": True, "return_tensors": "pt", "return_dict": True, "enable_thinking": False}
        if tools:
            kw["tools"] = tools
        enc = self.tok.apply_chat_template(messages, **kw)
        enc = {k: v.to(self.model.device) for k, v in enc.items()}
        n_in = enc["input_ids"].shape[-1]
        self._prefix = self.tok.decode(enc["input_ids"][0], skip_special_tokens=False)
        torch.manual_seed(self.seed)
        t0 = time.time()
        with torch.inference_mode():
            out = self.model.generate(**enc, max_new_tokens=self.max_new_tokens, do_sample=False,
                                      pad_token_id=self.tok.pad_token_id or self.tok.eos_token_id)
        dt = time.time() - t0
        new = out[0][n_in:]
        raw = self.tok.decode(new, skip_special_tokens=False)
        n_out = int(new.shape[-1])
        return raw, n_in, n_out, dt

    def plain(self, messages, stop=None):
        raw, n_in, n_out, dt = self._generate(messages)
        content, _, _ = parse_gemma4_output(raw)
        if stop:
            for s in stop:
                if s in content:
                    content = content[:content.index(s)]
        return {"content": content, "raw": raw, "prompt_eval_count": n_in, "eval_count": n_out,
                "eval_duration_s": dt, "done_reason": "length" if n_out >= self.max_new_tokens else "stop", "latency_s": dt}

    def tools(self, messages, tools):
        raw, n_in, n_out, dt = self._generate(messages, tools)
        content, calls, errors = parse_gemma4_output(raw)
        via = "regex"
        if getattr(self.tok, "parse_response", None):
            try:
                pr = self.tok.parse_response(raw, prefix=self._prefix)
                pcalls = []
                for tc in (pr or {}).get("tool_calls") or []:
                    fn = tc.get("function", tc)
                    pcalls.append({"name": fn.get("name"), "arguments": fn.get("arguments") or {}})
                if pcalls or not calls:
                    if [c["name"] for c in pcalls] != [c["name"] for c in calls]:
                        errors.append("parse_response/regex disagree: %s vs %s" % (pcalls, calls))
                    calls, via = pcalls, "parse_response"
            except Exception as e:     # noqa: BLE001 - logged, regex result kept
                errors.append("parse_response failed: %s" % str(e)[:200])
        for k, c in enumerate(calls):
            c["id"] = "call_%d" % k
        return {"content": content, "tool_calls": calls, "raw": raw, "parse_errors": errors, "parsed_via": via,
                "malformed": (not calls) and has_call_markers(raw), "prompt_eval_count": n_in, "eval_count": n_out,
                "eval_duration_s": dt, "done_reason": "length" if n_out >= self.max_new_tokens else "stop", "latency_s": dt}
