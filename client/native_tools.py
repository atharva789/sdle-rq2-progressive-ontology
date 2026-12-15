#!/usr/bin/env python3
"""Native tool calling for the RQ2 web condition (Gemma 4).

Same experiment as client/agent_loop.py (the text SEARCH: protocol), but the model calls a real function
'web_search' through the model's own chat template instead of writing a SEARCH: line:

  * Ollama >= 0.30 /api/chat with tools=[WEB_SEARCH_TOOL]; results go back as role=tool messages
    (Ollama's gemma4 renderer/parser; the gemma4 library models need Ollama >= 0.30.0).
  * HF transformers: tokenizer.apply_chat_template(messages, tools=[WEB_SEARCH_TOOL]); the generated
    <|tool_call>call:web_search{query:<|"|>...<|"|>}<tool_call|> block is parsed (tokenizer.parse_response
    when available, else the regex parser below) and the result is appended as a role=tool message.

Identical limits to the text protocol: at most max_calls searches, top-3 results, 6000 characters per search
(the backend's budget), same backends and cache.  Arms:
  gated     the model decides whether to call web_search (primary arm)
  forced    must search at least once.  Neither Ollama nor the Gemma 4 template has tool_choice='required', so
            'forced' = system instruction + (if the first reply has no call) one reminder and retry.  Identical
            on both serving paths.
  normgate  gated, plus: if the model answers WITHOUT searching and its running-normalized confidence
            Phi(z) < threshold (analysis/confidence.py RunningNormal, previous answers only), it gets one
            instruction to search before answering.
The final answer keeps the confidence self-report:  CONFIDENCE: <0-100>  and  FINAL ANSWER: <...>.
"""
import json
import re
import time
import uuid

WEB_SEARCH_TOOL = {
    "type": "function",
    "function": {
        "name": "web_search",
        "description": ("Search the public web. Returns up to 3 results (title, URL and the most relevant passages), "
                        "at most 6000 characters in total. Results may be incomplete or wrong."),
        "parameters": {
            "type": "object",
            "properties": {"query": {"type": "string", "description": "A short web search query (a few keywords)."}},
            "required": ["query"],
        },
    },
}

SYS_LINE1 = "You answer questions about X-ray diffraction and synchrotron beamlines."
SYS_ONTO = ("A reference ontology (XRDBL, in RDF Turtle) is given before the question. Treat it as "
            "authoritative and use it together with your own knowledge; names such as beamlines or "
            "datasets in the question refer to it.")
GATED = ("You have a web_search tool. Call it only if you are not confident that you can answer correctly from what "
         "you already know; if you are confident, answer directly without calling it.")
FORCED = ("You have a web_search tool. You must call web_search at least once before you answer. After that, call it "
          "again only if you still need to.")
ANSWER_FMT = ("You can call web_search at most %d times for this question.\n"
              "When you answer, be concise; for calculations, show the steps briefly. End your answer with exactly two lines:\n"
              "CONFIDENCE: <a whole number from 0 to 100: the probability that your answer is correct>\n"
              "FINAL ANSWER: <the answer only: a value with its unit, or the names asked for>\n"
              "If you cannot determine the answer, end with\nCONFIDENCE: 0\nFINAL ANSWER: UNKNOWN")

LIMIT_TOOL_MSG = "SEARCH LIMIT REACHED: no more searches are available for this question. Answer now in the required format."
FORCE_MSG = "You must call the web_search tool at least once before answering. Call it now."
NORMGATE_MSG = ("Your confidence for this answer is low compared with your usual confidence. Call the web_search tool "
                "before answering, then answer in the required format.")
CONF_RE = re.compile(r"CONFIDENCE\s*[:=]\s*\**\s*(\d{1,3})\s*%?", re.I)


def system_native(with_ontology, max_calls, policy="gated"):
    head = FORCED if policy == "forced" else GATED
    return SYS_LINE1 + "\n" + (SYS_ONTO + "\n" if with_ontology else "") + head + "\n" + ANSWER_FMT % max_calls


def last_confidence(text):
    hits = CONF_RE.findall(text or "")
    return min(100, int(hits[-1])) if hits else None


# ---------------------------------------------------------------- Gemma 4 tool-call text parser (HF path)
TOOL_CALL_RE = re.compile(r"<\|tool_call>(.*?)(?:<tool_call\|>|$)", re.S)
CALL_RE = re.compile(r"\s*call\s*:\s*(?P<name>\w+)\s*(?P<args>\{.*\})\s*$", re.S)
STR_DELIM = '<|"|>'
THOUGHT_RE = re.compile(r"<\|channel>.*?<channel\|>", re.S)
MARKERS = ("<|tool_call>", "call:web_search", "<tool_call|>")


def _parse_gemma_value(s, i):
    """Parse one value of Gemma 4's tool-call argument syntax starting at s[i]; returns (value, next_index)."""
    while i < len(s) and s[i].isspace():
        i += 1
    if s.startswith(STR_DELIM, i):
        j = s.find(STR_DELIM, i + len(STR_DELIM))
        if j < 0:
            raise ValueError("unterminated string")
        return s[i + len(STR_DELIM):j], j + len(STR_DELIM)
    if s.startswith("{", i):
        return _parse_gemma_object(s, i)
    if s.startswith("[", i):
        out, i = [], i + 1
        while True:
            while i < len(s) and s[i] in " \n\t,":
                i += 1
            if s.startswith("]", i):
                return out, i + 1
            v, i = _parse_gemma_value(s, i)
            out.append(v)
    m = re.compile(r"[^,}\]]+").match(s, i)
    if not m:
        raise ValueError("bad value at %d" % i)
    tok = m.group(0).strip()
    for conv in (int, float):
        try:
            return conv(tok), m.end()
        except ValueError:
            pass
    return {"true": True, "false": False, "null": None}.get(tok, tok), m.end()


def _parse_gemma_object(s, i):
    assert s[i] == "{"
    out, i = {}, i + 1
    while True:
        while i < len(s) and s[i] in " \n\t,":
            i += 1
        if i >= len(s):
            raise ValueError("unterminated object")
        if s[i] == "}":
            return out, i + 1
        m = re.compile(r"(\w+)\s*:").match(s, i)
        if not m:
            raise ValueError("bad key at %d" % i)
        v, i = _parse_gemma_value(s, m.end())
        out[m.group(1)] = v


def parse_gemma4_output(text):
    """Split raw Gemma 4 generated text into (content, tool_calls, parse_errors).

    tool_calls = [{"name", "arguments": dict}]; content excludes tool-call blocks and thought channels."""
    calls, errors = [], []
    for block in TOOL_CALL_RE.findall(text):
        m = CALL_RE.match(block)
        if not m:
            errors.append("unparseable tool call: %r" % block[:200]); continue
        try:
            args, end = _parse_gemma_object(m.group("args"), 0)
            calls.append({"name": m.group("name"), "arguments": args})
        except (ValueError, AssertionError) as e:
            # last resort: JSON arguments
            try:
                calls.append({"name": m.group("name"), "arguments": json.loads(m.group("args"))})
            except ValueError:
                errors.append("bad arguments (%s): %r" % (e, block[:200]))
    content = TOOL_CALL_RE.sub("", THOUGHT_RE.sub("", text))
    for tok in ("<turn|>", "<eos>", "<end_of_turn>", "<|tool_response>"):
        content = content.replace(tok, "")
    return content.strip(), calls, errors


def has_call_markers(text):
    return any(m in (text or "") for m in MARKERS)


# ---------------------------------------------------------------- Ollama native chat
def ollama_tool_chat(http_json, base_url, model, options, timeout=900, deadline=None, think=False):
    """Returns chat(messages, tools) -> normalized reply dict.  http_json is run_rq2.http_json."""
    def chat(messages, tools=None):
        payload = {"model": model, "stream": False, "keep_alive": "30m", "messages": messages, "options": options}
        if tools:
            payload["tools"] = tools
        if think is not None:
            payload["think"] = think
        t0 = time.time()
        r = http_json(base_url.rstrip("/") + "/api/chat", payload, timeout=timeout, deadline=deadline)
        msg = r.get("message") or {}
        calls = []
        for k, tc in enumerate(msg.get("tool_calls") or []):
            fn = tc.get("function") or {}
            args = fn.get("arguments")
            if isinstance(args, str):
                try:
                    args = json.loads(args)
                except ValueError:
                    args = {"_raw": args}
            calls.append({"id": tc.get("id") or "call_%d" % k, "name": fn.get("name"), "arguments": args or {}})
        content = msg.get("content", "") or ""
        return {"content": content, "tool_calls": calls, "raw": json.dumps(msg, ensure_ascii=False),
                "parse_errors": [], "malformed": (not calls) and has_call_markers(content),
                "thinking": msg.get("thinking"), "prompt_eval_count": r.get("prompt_eval_count"),
                "eval_count": r.get("eval_count"), "eval_duration_s": (r.get("eval_duration") or 0) / 1e9,
                "done_reason": r.get("done_reason"), "latency_s": time.time() - t0}
    return chat


# ---------------------------------------------------------------- the loop
def _tool_call_msg(calls):
    return [{"id": c["id"], "type": "function", "function": {"name": c["name"], "arguments": c["arguments"]}} for c in calls]


def run_native_agent(chat, user_msg, system, backend, cache, max_calls=3, policy="gated", normgate=None,
                     format_results=None, clock=time.time):
    """One CQ attempt with native tool calling.

    chat(messages, tools) -> dict(content, tool_calls[{id,name,arguments}], raw, parse_errors, malformed, ...)
    normgate(conf) -> (trigger: bool, info: dict)  (only for policy='normgate'; causal running normal)
    Returns (final_answer_text, trace)."""
    from search.backends import format_for_model
    fmt = format_results or format_for_model
    msgs = [{"role": "system", "content": system}, {"role": "user", "content": user_msg}]
    trace = {"protocol": "native", "policy": policy, "turns": [], "searches": [], "confidences": [],
             "force_reminders": 0, "normgate": None, "limit_hit": False, "tool_calls_emitted": 0,
             "tool_calls_parsed": 0, "parse_errors": [], "malformed_turns": 0, "unknown_tool_calls": 0}
    calls, answer, forced_sent, gated_sent = 0, None, False, False
    max_turns = max_calls + 3
    for turn in range(max_turns):
        t0 = clock()
        r = chat(msgs, [WEB_SEARCH_TOOL])
        content, tcs = r.get("content", ""), r.get("tool_calls") or []
        for k, c in enumerate(tcs):
            c.setdefault("id", "call_%d_%d" % (turn, k))
        conf = last_confidence(content)
        trace["confidences"].append(conf)
        trace["tool_calls_emitted"] += len(tcs) + len(r.get("parse_errors") or [])
        trace["tool_calls_parsed"] += len(tcs)
        trace["parse_errors"] += r.get("parse_errors") or []
        trace["malformed_turns"] += 1 if r.get("malformed") else 0
        trace["turns"].append({"turn": turn, "action": "tool_call" if tcs else "answer", "confidence": conf,
                               "tool_calls": [{"name": c["name"], "arguments": c["arguments"]} for c in tcs],
                               "latency_s": round(r.get("latency_s", clock() - t0), 2),
                               "prompt_eval_count": r.get("prompt_eval_count"), "eval_count": r.get("eval_count"),
                               "eval_duration_s": r.get("eval_duration_s"), "done_reason": r.get("done_reason"),
                               "malformed": r.get("malformed"), "raw": r.get("raw", content), "content": content})
        if tcs:
            msgs.append({"role": "assistant", "content": content, "tool_calls": _tool_call_msg(tcs)})
            for c in tcs:
                tmsg = {"role": "tool", "tool_call_id": c["id"], "name": c["name"], "tool_name": c["name"]}
                q = (c.get("arguments") or {}).get("query") if isinstance(c.get("arguments"), dict) else None
                if c["name"] != "web_search" or not isinstance(q, str) or not q.strip():
                    trace["unknown_tool_calls"] += 1
                    tmsg["content"] = "ERROR: only web_search(query: string) is available."
                elif calls >= max_calls:
                    trace["limit_hit"] = True
                    tmsg["content"] = LIMIT_TOOL_MSG
                else:
                    res, hit = cache.get(backend, q.strip())
                    calls += 1
                    block = fmt(res, max_calls - calls)
                    trace["searches"].append({"n": calls, "query": q.strip(), "backend": res.backend, "cache_hit": hit,
                                              "latency_s": round(res.latency_s, 2), "error": res.error,
                                              "urls": [it["url"] for it in res.items],
                                              "titles": [it["title"] for it in res.items],
                                              "chars": sum(len(it["text"]) for it in res.items), "meta": res.meta,
                                              "model_input": block})
                    tmsg["content"] = block
                msgs.append(tmsg)
            continue
        if policy == "forced" and calls == 0 and not forced_sent:
            forced_sent = True
            trace["force_reminders"] += 1
            msgs.append({"role": "assistant", "content": content})
            msgs.append({"role": "user", "content": FORCE_MSG})
            continue
        if policy == "normgate" and calls == 0 and not gated_sent and normgate is not None and conf is not None:
            trig, info = normgate(conf)
            trace["normgate"] = dict(info, triggered=bool(trig))
            if trig:
                gated_sent = True
                msgs.append({"role": "assistant", "content": content})
                msgs.append({"role": "user", "content": NORMGATE_MSG})
                continue
        answer = content
        break
    if answer is None:
        answer = trace["turns"][-1]["content"] if trace["turns"] else ""
        trace["turn_limit_hit"] = True
    trace["tool_calls"] = calls
    trace["final_confidence"] = last_confidence(answer)
    trace["messages"] = msgs + [{"role": "assistant", "content": answer}]
    return answer, trace
