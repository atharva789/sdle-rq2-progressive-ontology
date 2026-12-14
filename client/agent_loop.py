"""Uncertainty-gated web-search agent loop for RQ2 (prompt-based ReAct-style protocol).  Pure stdlib.

Why prompt-based: Ollama 0.13.5 rejects native tool calling for the Unsloth Gemma 3 GGUFs
('... does not support tools'; capabilities = completion, vision), and the Gemma 3 chat template has no
tool role (only user/model turns), so tool results are sent back as user messages.

Exact protocol (also in docs/WEB_SEARCH.md section 3):
  turn 0   messages = [system(SYSTEM_WEB), user("QUESTION: <cq>")]          (vK+web: user = ontology + question)
  each turn: one stateless /api/chat call over the whole message list, temperature 0, fixed seed.
  parse    : CONFIDENCE = first 'CONFIDENCE: <0-100>' line (self-report, logged; never used to force a search)
             SEARCH     = first line matching  ^(action:)? SEARCH: <query>   (not 'SEARCH RESULTS')
             FINAL      = last 'FINAL ANSWER:' line (same regex as the baseline rule checker)
  decide   : if a SEARCH line exists and comes before any FINAL ANSWER line -> tool call.  Everything after the
             SEARCH line is cut off (logged as discarded_tail_chars) so a hallucinated result never enters
             the history; the kept assistant turn ends with the SEARCH line.
             else -> the reply is the answer (scored exactly like the baseline: rule / judge / formal).
  tool call: calls_used < MAX_CALLS (3): run the backend (through the cache), send a user message with the
             formatted results (<= 6000 chars, <= 3 results) and 'Searches left: n'.  Repeated identical
             queries are served again and still count.
             calls_used == MAX_CALLS: send 'SEARCH LIMIT REACHED ...' once; whatever comes back is the answer.
  stop     : answer produced, or MAX_TURNS (= MAX_CALLS + 2) reached (last reply is the answer).
Policy 'forced' (ablation arm 'webforced'): the system prompt requires at least one search; if the first reply
answers without searching, the harness sends FORCE_MSG once (logged as force_reminders).  It measures what
retrieval CAN contribute when the gate is taken away (gate failure vs retrieval failure).
Optional --gate conf:<T> (off by default): if the model answers WITHOUT having searched and its self-reported
confidence is < T, it gets one neutral reminder that it may search (logged as gate_nudges).
"""
import re
import time

SYS_LINE1 = "You answer questions about X-ray diffraction and synchrotron beamlines."
SYS_ONTO = ("A reference ontology (XRDBL, in RDF Turtle) is given before the question. Treat it as "
            "authoritative and use it together with your own knowledge; names such as beamlines or "
            "datasets in the question refer to it.")
WEB_TOOL = (
    "You can use a web search tool, but only when you need it. Search only if you are not confident that you "
    "can answer correctly from what you already know; if you are confident, answer directly without searching.\n"
    "Begin every reply with one line:\n"
    "CONFIDENCE: <a whole number from 0 to 100: the probability that you can answer correctly without (further) searching>\n"
    "Then do exactly one of the following.\n"
    "(a) To search, write one line\n"
    "SEARCH: <a short web search query>\n"
    "and stop. Write nothing after the SEARCH line; the results will be sent to you.\n"
    "(b) To answer, be concise. For calculations, show the steps briefly.\n"
    "End your reply with exactly one line of the form\n"
    "FINAL ANSWER: <the answer only: a value with its unit, or the names asked for>\n"
    "If you cannot determine the answer, end with\n"
    "FINAL ANSWER: UNKNOWN\n"
    "You can search at most %d times for this question. Web results may be incomplete or wrong.")


WEB_TOOL_FORCED_HEAD = (
    "You can use a web search tool. You must search at least once before you answer: your first reply must contain "
    "a SEARCH line. After that, search again only if you still need to.\n")


def system_web(with_ontology, max_calls, policy="gated"):
    tool = WEB_TOOL % max_calls
    if policy == "forced":   # replace the 'only when you need it' sentence pair with the forced instruction
        tool = WEB_TOOL_FORCED_HEAD + tool.split("\n", 1)[1]
    return SYS_LINE1 + "\n" + (SYS_ONTO + "\n" if with_ontology else "") + tool


LIMIT_MSG = ("SEARCH LIMIT REACHED: no more searches are available for this question. Answer now: "
             "CONFIDENCE line, then your answer ending with FINAL ANSWER.")
FORCE_MSG = ("You must search at least once before answering. Reply with the CONFIDENCE line and one SEARCH line.")
NUDGE_MSG = ("Note: you reported low confidence and did not search. You may use one SEARCH line now, or "
             "keep your answer by repeating it in the required format.")

CONF_RE = re.compile(r"CONFIDENCE\s*[:=]\s*\**\s*(\d{1,3})\s*%?", re.I)
SEARCH_RE = re.compile(r"^\s*(?:[-*>#]+\s*)?(?:\*\*)?\s*(?:action\s*:\s*)?(?:\*\*)?\s*SEARCH(?!\s+RESULTS)\s*(?:\*\*)?\s*:\s*(.*\S)\s*$", re.I)
FINAL_LINE_RE = re.compile(r"FINAL ANSWER\s*:", re.I)


_QUOTES = "\"'\x60\u201c\u201d\u2018\u2019\u00ab\u00bb"


def clean_query(q):
    q = q.strip().strip("*").strip()
    q = q.strip(_QUOTES).strip()
    if len(q) >= 2 and q[0] in "\"'\x60[(<" and q[-1] in "\"'\x60])>":
        q = q[1:-1]
    q = q.strip().strip("\"'\x60").strip()
    return q[:200]


def parse_reply(text):
    """Return dict(action='search'|'answer', query, confidence, kept_text, discarded_tail_chars)."""
    lines = text.split("\n")
    conf = None
    m = CONF_RE.search(text)
    if m:
        conf = min(100, int(m.group(1)))
    s_idx, query = None, None
    for i, ln in enumerate(lines):
        sm = SEARCH_RE.match(ln)
        if sm and clean_query(sm.group(1)):
            s_idx, query = i, clean_query(sm.group(1))
            break
    f_idx = next((i for i, ln in enumerate(lines) if FINAL_LINE_RE.search(ln)), None)
    if s_idx is not None and (f_idx is None or s_idx < f_idx):
        kept = "\n".join(lines[:s_idx + 1])
        return {"action": "search", "query": query, "confidence": conf, "kept_text": kept,
                "discarded_tail_chars": len(text) - len(kept)}
    return {"action": "answer", "query": None, "confidence": conf, "kept_text": text, "discarded_tail_chars": 0}


def run_agent(chat, question_user_msg, system, backend, cache, max_calls=3, gate_conf=None,
              format_results=None, clock=time.time, policy="gated"):
    """Run one CQ attempt.

    chat(messages) -> dict(content, prompt_eval_count, eval_count, done_reason, latency_s)
    cache.get(backend, query) -> (SearchResult, cache_hit)   (may raise PendingSearch in relay mode)
    Returns (final_answer_text, trace dict)."""
    from search.backends import format_for_model
    fmt = format_results or format_for_model
    msgs = [{"role": "system", "content": system}, {"role": "user", "content": question_user_msg}]
    trace = {"turns": [], "searches": [], "confidences": [], "gate_nudges": 0, "limit_hit": False,
             "policy": policy, "force_reminders": 0}
    calls, answer, limit_sent, nudged, forced_sent = 0, None, False, False, False
    max_turns = max_calls + 2 + (1 if gate_conf is not None else 0) + (1 if policy == "forced" else 0)
    for turn in range(max_turns):
        t0 = clock()
        r = chat(msgs)
        content = r.get("content", "")
        p = parse_reply(content)
        trace["confidences"].append(p["confidence"])
        trace["turns"].append({"turn": turn, "action": p["action"], "confidence": p["confidence"],
                               "query": p["query"], "latency_s": round(r.get("latency_s", clock() - t0), 2),
                               "prompt_eval_count": r.get("prompt_eval_count"), "eval_count": r.get("eval_count"),
                               "done_reason": r.get("done_reason"), "discarded_tail_chars": p["discarded_tail_chars"],
                               "raw": content})
        if p["action"] == "search" and not limit_sent:
            msgs.append({"role": "assistant", "content": p["kept_text"]})
            if calls >= max_calls:
                msgs.append({"role": "user", "content": LIMIT_MSG})
                limit_sent = True
                trace["limit_hit"] = True
                continue
            res, hit = cache.get(backend, p["query"])
            calls += 1
            block = fmt(res, max_calls - calls)
            trace["searches"].append({"n": calls, "query": p["query"], "backend": res.backend, "cache_hit": hit,
                                      "latency_s": round(res.latency_s, 2), "error": res.error,
                                      "urls": [it["url"] for it in res.items], "titles": [it["title"] for it in res.items],
                                      "chars": sum(len(it["text"]) for it in res.items), "meta": res.meta,
                                      "model_input": block})
            msgs.append({"role": "user", "content": block})
            continue
        if policy == "forced" and calls == 0 and not forced_sent:
            forced_sent = True
            trace["force_reminders"] += 1
            msgs.append({"role": "assistant", "content": content})
            msgs.append({"role": "user", "content": FORCE_MSG})
            continue
        if (gate_conf is not None and calls == 0 and not nudged and p["confidence"] is not None
                and p["confidence"] < gate_conf):
            nudged = True
            trace["gate_nudges"] += 1
            msgs.append({"role": "assistant", "content": content})
            msgs.append({"role": "user", "content": NUDGE_MSG})
            continue
        answer = content
        break
    if answer is None:
        answer = trace["turns"][-1]["raw"] if trace["turns"] else ""
        trace["turn_limit_hit"] = True
    trace["tool_calls"] = calls
    trace["messages"] = msgs + [{"role": "assistant", "content": answer}]
    return answer, trace
