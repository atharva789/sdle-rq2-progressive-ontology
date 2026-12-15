#!/usr/bin/env python3
"""Compare the two Gemma 4 serving paths on the same CQs: Ollama (path A, GGUF) vs HF transformers (path B).

  python compare/compare_backends.py --ollama-url $OLLAMA_URL --ollama-tag gemma4:e2b-it-qat \
      --hf-model google/gemma-4-E2B-it --cqs T1-01,T2-01,T3-01,T4-01,T5-01 --backend offline --out results/compare-e2b

For each CQ and each serving path it runs (1) plain v0 (no tools) and (2) the native tool-calling gated arm (and
forced with --policies gated,forced), with greedy decoding, the SAME search backend and a SHARED search cache, so
both paths see byte-identical results for identical queries.  Default backend 'offline' (deterministic corpus) keeps
search noise out of the comparison; use firecrawl/ddg for a live check.
Metrics: latency, prompt/generated tokens, generation tokens/s, tool-call emitted/parsed/malformed (parse success),
final-answer agreement (normalized FINAL ANSWER line), rule-check and formal-verdict agreement, search decision
agreement.  No judge needed.  Needs Python >= 3.10 with the venv-hf packages when --hf-model is given.
"""
import argparse, csv, json, os, re, sys, time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path[:0] = [os.path.join(ROOT, "client"), ROOT]
import run_rq2 as base                  # noqa: E402
import native_tools as nt               # noqa: E402
from search import backends as sb       # noqa: E402
from search.cache import SearchCache    # noqa: E402
from verify import formal               # noqa: E402


def norm_final(ans):
    f = base.final_answer_line(ans or "") or ""
    return re.sub(r"[\s*_\x60]+", " ", f).strip().lower().rstrip(".")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--ollama-url", default=""); ap.add_argument("--ollama-tag", default="gemma4:e2b-it-qat")
    ap.add_argument("--hf-model", default=""); ap.add_argument("--hf-quant", default="none")
    ap.add_argument("--inputs", default=os.path.join(ROOT, "inputs", "run_inputs.json"))
    ap.add_argument("--cqs", default=""); ap.add_argument("--backend", default="offline")
    ap.add_argument("--policies", default="gated"); ap.add_argument("--max-calls", type=int, default=3)
    ap.add_argument("--num-ctx", type=int, default=16384); ap.add_argument("--num-predict", type=int, default=1024)
    ap.add_argument("--seed", type=int, default=20261119); ap.add_argument("--out", required=True)
    a = ap.parse_args()
    inp = json.load(open(a.inputs, encoding="utf-8"))
    cqs = sorted(inp["cqs"], key=lambda c: (c["tier"], c["id"]))
    if a.cqs:
        want = set(x.strip() for x in a.cqs.split(","))
        cqs = [c for c in cqs if c["id"] in want]
    os.makedirs(a.out, exist_ok=True)
    cache = SearchCache(os.path.join(a.out, "search_cache.jsonl"), mode="live")
    bk = sb.make(a.backend, budget=6000)
    paths = {}
    if a.ollama_url:
        opts = {"num_ctx": a.num_ctx, "temperature": 0, "seed": a.seed, "num_predict": a.num_predict, "top_k": 1, "top_p": 1.0}
        tchat = nt.ollama_tool_chat(base.http_json, a.ollama_url, a.ollama_tag, opts)
        paths["ollama:" + a.ollama_tag] = {"tools": tchat, "plain": lambda m: tchat(m, None)}
    if a.hf_model:
        import hf_backend
        h = hf_backend.HFChat(a.hf_model, quant=a.hf_quant, max_new_tokens=a.num_predict, seed=a.seed)
        paths["hf:%s:%s" % (a.hf_model, a.hf_quant)] = {"tools": h.tools, "plain": h.plain, "info": h.info}
    if not paths:
        sys.exit("give --ollama-url and/or --hf-model")
    rows = []
    tr_f = open(os.path.join(a.out, "traces.jsonl"), "a")
    for cq in cqs:
        um = "QUESTION: %s" % cq["question"]
        for pname, p in paths.items():
            for arm in ["v0"] + ["native-" + x for x in a.policies.split(",")]:
                t0 = time.time()
                try:
                    if arm == "v0":
                        r = p["plain"]([{"role": "system", "content": base.SYSTEM_V0}, {"role": "user", "content": um}])
                        ans, turns = r["content"], [r]
                        tr = {"tool_calls": 0, "tool_calls_emitted": 0, "tool_calls_parsed": 0, "malformed_turns": 0, "parse_errors": []}
                    else:
                        pol = arm.split("-", 1)[1]
                        ans, tr = nt.run_native_agent(p["tools"], um, nt.system_native(False, a.max_calls, pol), bk, cache,
                                                      max_calls=a.max_calls, policy=pol)
                        turns = tr["turns"]
                    err = ""
                except Exception as e:      # noqa: BLE001
                    ans, turns, tr, err = "", [], {}, str(e)[:300]
                gen = sum((t.get("eval_count") or 0) for t in turns)
                gdur = sum((t.get("eval_duration_s") or 0) for t in turns)
                rule = base.auto_check(cq["auto_check"], ans) if ans else None
                fv = formal.verify(cq["id"], ans)
                row = {"cq_id": cq["id"], "tier": cq["tier"], "path": pname, "arm": arm, "latency_s": round(time.time() - t0, 2),
                       "turns": len(turns), "prompt_tokens_max": max([t.get("prompt_eval_count") or 0 for t in turns] or [0]),
                       "gen_tokens": gen, "gen_tok_per_s": round(gen / gdur, 2) if gdur else "",
                       "searches": tr.get("tool_calls", 0), "tool_calls_emitted": tr.get("tool_calls_emitted", 0),
                       "tool_calls_parsed": tr.get("tool_calls_parsed", 0), "malformed_turns": tr.get("malformed_turns", 0),
                       "parse_errors": len(tr.get("parse_errors") or []), "confidence": nt.last_confidence(ans),
                       "final": norm_final(ans), "rule_pass": rule, "formal_verdict": fv["verdict"], "error": err}
                rows.append(row)
                tr_f.write(json.dumps({"row": row, "answer": ans, "trace": {k: v for k, v in tr.items() if k != "messages"}}, default=str) + "\n")
                tr_f.flush()
                base.log("%s %s %s %.1fs searches=%s final=%s" % (cq["id"], pname, arm, row["latency_s"], row["searches"], row["final"][:60]))
    cols = list(rows[0].keys())
    with open(os.path.join(a.out, "compare.csv"), "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=cols); w.writeheader(); w.writerows(rows)
    L = ["# Serving-path comparison", "", "backend=%s, CQs=%d, greedy decoding, shared search cache" % (a.backend, len(cqs)), "",
         "| path | arm | n | mean latency s | gen tok/s | rule pass | tool calls emitted | parsed | malformed turns | parse success |",
         "|---|---|---|---|---|---|---|---|---|---|"]
    for pname in paths:
        for arm in sorted(set(r["arm"] for r in rows)):
            rs = [r for r in rows if r["path"] == pname and r["arm"] == arm]
            if not rs:
                continue
            em = sum(r["tool_calls_emitted"] + r["malformed_turns"] for r in rs)
            ps = sum(r["tool_calls_parsed"] for r in rs)
            tps = [r["gen_tok_per_s"] for r in rs if r["gen_tok_per_s"] != ""]
            L.append("| %s | %s | %d | %.1f | %s | %d/%d | %d | %d | %d | %s |" % (
                pname, arm, len(rs), sum(r["latency_s"] for r in rs) / len(rs), ("%.1f" % (sum(tps) / len(tps))) if tps else "",
                sum(1 for r in rs if r["rule_pass"]), len(rs), em, ps, sum(r["malformed_turns"] for r in rs),
                ("%.0f%%" % (100.0 * ps / em)) if em else "n/a"))
    if len(paths) == 2:
        p1, p2 = list(paths)
        L += ["", "## Agreement (%s vs %s)" % (p1, p2), "", "| arm | n pairs | final-line agree | rule agree | formal agree | search-decision agree |", "|---|---|---|---|---|---|"]
        for arm in sorted(set(r["arm"] for r in rows)):
            pairs = []
            for cq in cqs:
                x = [r for r in rows if r["cq_id"] == cq["id"] and r["arm"] == arm and r["path"] == p1]
                y = [r for r in rows if r["cq_id"] == cq["id"] and r["arm"] == arm and r["path"] == p2]
                if x and y:
                    pairs.append((x[0], y[0]))
            n = len(pairs) or 1
            L.append("| %s | %d | %d | %d | %d | %d |" % (arm, len(pairs), sum(1 for x, y in pairs if x["final"] == y["final"]),
                     sum(1 for x, y in pairs if x["rule_pass"] == y["rule_pass"]), sum(1 for x, y in pairs if x["formal_verdict"] == y["formal_verdict"]),
                     sum(1 for x, y in pairs if (x["searches"] > 0) == (y["searches"] > 0))))
    L += ["", "Paths info: " + json.dumps({k: v.get("info") for k, v in paths.items()}, default=str)]
    open(os.path.join(a.out, "compare.md"), "w").write("\n".join(L) + "\n")
    print("\n".join(L))


if __name__ == "__main__":
    main()
