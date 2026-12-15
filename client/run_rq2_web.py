#!/usr/bin/env python3
"""RQ2 web-search runner: baseline v0 -> uncertainty-gated web search (parallel backends) -> ontology v1..v5.

Pure Python 3 stdlib (runs on the Pioneer Code Server client).  Reuses client/run_rq2.py for the baseline and
ontology prompts, the rule checker, the judge call, retries and signal handling, so v0..v5 rows are produced by
exactly the same code path as run rq2-20261120.  The web condition is client/agent_loop.py.

Per CQ (tier order), every attempt is a fresh stateless chat and one CSV row:
  1. v0                       baseline, no tools (original prompt).
  2. v0+web:<backend>         GATED arm (primary): model decides whether to search; one arm per backend (default firecrawl, ddg, wikipedia, sdle), ALWAYS run (also when v0
                              passed) so that 'does the model search only when it needs to?' can be measured.
                              --web-only-if-v0-fails restores strict adaptive escalation.
     v0+webforced:<backend>   FORCED ablation arm: must search at least once (--policies gated,forced).
     vK+web:<backend>         optional ontology+search combos via --web-versions v0,v5 (e.g. the L4 contamination probe).
  3. v1..v5                   ontology ladder, only if v0 failed, stops at the first satisfied version (as in rq2-20261120).
The adaptive ladder 'v0 -> web -> v1 -> ... -> v5' is read off these rows offline (analysis/analyze_web.py):
because attempts are stateless, the ladder is a subset of what is run here.

Output (in --out-dir): results.csv (WEB_COLUMNS, QUOTE_ALL, flock), results.jsonl, traces.jsonl (full transcripts,
queries, URLs, the exact search text the model saw), search_cache.jsonl, meta_<model>.json.
Resumable: (model_tag, cq_id, condition) rows without 'error' in notes are skipped.  Deadline/SIGTERM safe.
"""
from __future__ import print_function
import argparse, csv, fcntl, hashlib, io, json, os, re, signal, sys, time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
sys.path.insert(0, ROOT)
import run_rq2 as base                                   # noqa: E402
import agent_loop                                         # noqa: E402
import native_tools                                       # noqa: E402
sys.path.insert(0, os.path.join(ROOT, 'analysis'))
from confidence import RunningNormal                       # noqa: E402
from search import backends as sb                         # noqa: E402
from search.cache import SearchCache, PendingSearch       # noqa: E402
from verify import formal                                 # noqa: E402

WEB_COLUMNS = base.COLUMNS + ["condition", "search_backend", "tool_calls", "search_queries", "search_urls",
                              "search_errors", "confidence_reports", "turns", "retrieved_chars", "contamination_flag",
                              "rule_pass", "judge_score", "formal_verdict", "formal_pass", "formal_detail",
                              "judge_formal_agree", "prompt_tokens_max", "eval_tokens_total",
                              "protocol", "serving", "confidence_final", "conf_z_online", "conf_norm_online",
                              "normgate_triggered", "tool_parse_errors"]

REAL_OVERLAP_IDS = ["I09", "I15", "P02", "P07"]       # XRDBL's invented beamline ids that also exist at real facilities
# Real facilities: long names case-insensitive; acronyms case-sensitive (avoids 'diamond anvil cell', 'Compact Light Source (CLS)')
REAL_FACILITY_RE = re.compile(r"(?i:Diamond Light Source|diamond\.ac\.uk|PETRA|DESY|Advanced Photon Source|SPring-?8|"
                              r"Swiss Light Source|Advanced Light Source|SOLEIL|MAX IV|Elettra|BESSY|Canadian Light Source|"
                              r"Australian Synchrotron|Photon Factory|Stanford Synchrotron)|\b(?:ESRF|APS|NSLS(?:-II)?|SLS|ALS|CHESS|SSRL|ALBA|SSRF)\b")
FICTIONAL_RE = re.compile(r"\b(?:I09|I15|P02|P07|B04|ELS|FNS|EUL|XRD1|M00\d|DS00\d\w*|CAL[-_]A|XRDBL)\b")


class WebSink(base.Sink):
    def append(self, row):
        buf = io.StringIO()
        csv.writer(buf, quoting=csv.QUOTE_ALL, lineterminator="\r\n").writerow([row.get(c, "") for c in WEB_COLUMNS])
        with open(self.csv_path, "a", newline="", encoding="utf-8") as f:
            fcntl.flock(f, fcntl.LOCK_EX)
            try:
                if os.path.getsize(self.csv_path) == 0:
                    hb = io.StringIO()
                    csv.writer(hb, quoting=csv.QUOTE_ALL, lineterminator="\r\n").writerow(WEB_COLUMNS)
                    f.write(hb.getvalue())
                f.write(buf.getvalue())
                f.flush(); os.fsync(f.fileno())
            finally:
                fcntl.flock(f, fcntl.LOCK_UN)
        self._jsonl(self.jsonl_path, {c: row.get(c, "") for c in WEB_COLUMNS})

    def _jsonl(self, path, obj):
        with open(path, "a", encoding="utf-8") as f:
            fcntl.flock(f, fcntl.LOCK_EX)
            try:
                f.write(json.dumps(obj, ensure_ascii=False, default=str) + "\n")
                f.flush()
            finally:
                fcntl.flock(f, fcntl.LOCK_UN)

    def done_web(self, model_tag):
        out = {}
        if not os.path.exists(self.csv_path):
            return out
        with open(self.csv_path, newline="", encoding="utf-8") as f:
            for r in csv.DictReader(f):
                if r.get("model_tag") == model_tag and "error" not in (r.get("notes") or "").lower():
                    out[(r["cq_id"], r["condition"])] = r
        return out


def retrieved_text(trace):
    """What the backends returned (titles, URLs, texts): the model_input blocks minus the echoed header/footer."""
    out = []
    for s in trace.get("searches", []):
        lines = s.get("model_input", "").split("\n")
        out.append("\n".join(l for l in lines[1:] if not l.startswith("END OF SEARCH RESULTS")))
    return "\n".join(out)


def contamination(cq, trace):
    flags = []
    text = retrieved_text(trace)
    if not text:
        return ""
    ids = [i for i in REAL_OVERLAP_IDS if re.search(r"\b%s\b" % i, cq["question"])]
    if ids and REAL_FACILITY_RE.search(text) and any(re.search(r"\b%s\b" % i, text) for i in ids):
        flags.append("real_beamline_overlap:" + "+".join(ids))
    if FICTIONAL_RE.search(cq["question"]):
        flags.append("fictional_target_searched")
    return ";".join(flags)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--url", required=True); ap.add_argument("--model-tag", required=True)
    ap.add_argument("--model-name", required=True); ap.add_argument("--judge-url", required=True)
    ap.add_argument("--judge-model", default="mistral-small3.2:24b")
    ap.add_argument("--inputs", default=os.path.join(ROOT, "inputs", "run_inputs.json"))
    ap.add_argument("--out-dir", required=True); ap.add_argument("--run-id", required=True)
    ap.add_argument("--num-ctx", type=int, default=16384); ap.add_argument("--judge-num-ctx", type=int, default=8192)
    ap.add_argument("--num-predict", type=int, default=1024); ap.add_argument("--seed", type=int, default=20261119)
    ap.add_argument("--timeout", type=float, default=900); ap.add_argument("--deadline", type=float, default=0)
    ap.add_argument("--cqs", default=""); ap.add_argument("--max-version", default="v5")
    ap.add_argument("--hpc-job-id", default=os.environ.get("SLURM_JOB_ID", ""))
    ap.add_argument("--keep-loaded", action="store_true")
    ap.add_argument("--backends", default="firecrawl,ddg,wikipedia,sdle")
    ap.add_argument("--policies", default="gated,forced", help="gated (model decides; primary) and/or forced (ablation)")
    ap.add_argument("--web-versions", default="v0", help="ontology versions to combine with search, e.g. v0,v5")
    ap.add_argument("--web-only-if-v0-fails", action="store_true")
    ap.add_argument("--skip-ontology", action="store_true", help="only v0 and the web arms")
    ap.add_argument("--max-calls", type=int, default=3); ap.add_argument("--budget-chars", type=int, default=6000)
    ap.add_argument("--gate", default="none", help="none | conf:<T> (one neutral nudge if conf<T and no search)")
    ap.add_argument("--search-mode", default="live", choices=["live", "relay"])
    ap.add_argument("--search-cache", default="", help="default <out-dir>/search_cache.jsonl")
    ap.add_argument("--no-judge-all", action="store_true", help="judge only judge-CQs (old behaviour)")
    ap.add_argument("--no-preflight", action="store_true")
    ap.add_argument("--protocol", default="text", choices=["text", "native"],
                    help="text = SEARCH: line protocol (agent_loop); native = model's own tool calling (native_tools)")
    ap.add_argument("--serving", default="ollama", choices=["ollama", "hf"], help="subject model served by Ollama (--url) or in-process HF")
    ap.add_argument("--hf-model", default="", help="HF repo id or local snapshot dir (serving=hf)")
    ap.add_argument("--hf-quant", default="none", choices=["none", "8bit", "4bit"])
    ap.add_argument("--confidence-all", action="store_true",
                    help="also ask for a CONFIDENCE line in the v0/ontology prompts (needed for confidence analysis)")
    ap.add_argument("--conf-key", default="model", help="running-normal key: model or model,condition")
    ap.add_argument("--normgate-threshold", type=float, default=0.25, help="policy normgate: search if Phi(z) < this")
    ap.add_argument("--normgate-min-n", type=int, default=5)
    ap.add_argument("--think", default="auto", choices=["auto", "false", "true", "omit"],
                    help="Ollama 'think' field for the subject: auto = false for gemma4* tags (Gemma 4 thinks by default in Ollama), else omitted")
    ap.add_argument("--rubric0", default="Wrong, missing, UNKNOWN, or no FINAL ANSWER line.")
    args = ap.parse_args()
    args.deadline = args.deadline or None
    gate_conf = None if args.gate == "none" else int(args.gate.split(":")[1])

    for s in (signal.SIGTERM, signal.SIGINT, getattr(signal, "SIGHUP", signal.SIGTERM)):
        signal.signal(s, base._on_signal)

    with open(args.inputs, encoding="utf-8") as f:
        inp = json.load(f)
    versions = inp["versions"]
    for v in versions:
        if hashlib.sha256(v["text"].encode("utf-8")).hexdigest() != v["sha256"]:
            sys.exit("slice hash mismatch for %s" % v["ontology_version"])
    vnames = [v["ontology_version"] for v in versions]
    versions = versions[:vnames.index(args.max_version) + 1]
    vmap = {v["ontology_version"]: v for v in versions}
    cqs = sorted(inp["cqs"], key=lambda c: (c["tier"], c["id"]))
    if args.cqs:
        want = [x.strip() for x in args.cqs.split(",") if x.strip()]
        cqs = [c for c in cqs if c["id"] in want]
    args.rubric0 = inp.get("rubric_scores", {}).get("0", args.rubric0)
    web_versions = [w.strip() for w in args.web_versions.split(",") if w.strip()]
    policies = [p.strip() for p in args.policies.split(",") if p.strip()]
    assert all(p in ("gated", "forced", "normgate") for p in policies), policies
    if not os.path.isdir(args.out_dir):
        os.makedirs(args.out_dir)
    sink = WebSink(args.out_dir)
    trace_path = os.path.join(args.out_dir, "traces.jsonl")
    cache = SearchCache(args.search_cache or os.path.join(args.out_dir, "search_cache.jsonl"), mode=args.search_mode)
    base_url = args.url.rstrip("/")

    meta = {"run_id": args.run_id, "started_et": base.now_et(), "argv": [a for a in sys.argv], "python": sys.version,
            "cqs_sha256": inp.get("cqs_sha256"), "hpc_job_id": args.hpc_job_id, "host": os.uname()[1],
            "protocol": "web-v1 (client/agent_loop.py)", "system_web": agent_loop.system_web(False, args.max_calls),
            "system_web_forced": agent_loop.system_web(False, args.max_calls, "forced"), "policies": args.policies,
            "max_calls": args.max_calls, "budget_chars": args.budget_chars, "gate": args.gate,
            "search_mode": args.search_mode, "formal_facts_sha256": formal.facts().get("ontology_sha256")}
    bks = {}
    for b in [x.strip() for x in args.backends.split(",") if x.strip()]:
        bk = sb.make(b, budget=args.budget_chars)
        if args.search_mode == "live" and not args.no_preflight:
            ok, detail = bk.preflight()
            meta.setdefault("preflight", {})[b] = detail
            base.log("preflight %s: %s %s" % (b, "OK" if ok else "FAIL", detail))
            if not ok:
                base.log("dropping backend %s for this run (preflight failed)" % b)
                continue
        bks[b] = bk
    meta["backends"] = {b: bk.kind for b, bk in bks.items()}
    hf = None
    meta.update({"protocol_native": args.protocol == "native", "serving": args.serving, "confidence_all": args.confidence_all,
                 "conf_key": args.conf_key, "normgate_threshold": args.normgate_threshold,
                 "system_native": native_tools.system_native(False, args.max_calls),
                 "tool_schema": native_tools.WEB_SEARCH_TOOL})
    if args.serving == "hf":
        import hf_backend
        hf = hf_backend.HFChat(args.hf_model or args.model_tag, quant=args.hf_quant, max_new_tokens=args.num_predict,
                               seed=args.seed)
        meta["hf"] = hf.info
    try:
        meta["ollama_version"] = base.http_json(base_url + "/api/version", timeout=20, retries=2).get("version")
        tags = base.http_json(base_url + "/api/tags", timeout=30, retries=2)
        found = [m for m in tags.get("models", []) if args.model_tag in (m.get("name"), m.get("model"))]
        if hf is not None:
            found = found or [{"name": args.model_tag, "serving": "hf"}]
        if not found:
            sys.exit("model %s not present on %s (the runner never pulls)" % (args.model_tag, base_url))
        meta["model"] = found[0]
        jt = base.http_json(args.judge_url.rstrip("/") + "/api/tags", timeout=30, retries=2)
        meta["judge"] = ([m for m in jt.get("models", []) if args.judge_model in (m.get("name"), m.get("model"))] or [None])[0]
        if not meta["judge"]:
            base.log("WARNING: judge model %s not found on judge endpoint" % args.judge_model)
    except base.Stop:
        sys.exit("stopped during startup")
    with open(os.path.join(args.out_dir, "meta_%s.json" % re.sub(r"[^A-Za-z0-9_.-]", "_", args.model_name)), "w") as f:
        json.dump(meta, f, indent=1, default=str)

    opts = {"num_ctx": args.num_ctx, "temperature": 0, "seed": args.seed, "num_predict": args.num_predict,
            "top_k": 1, "top_p": 1.0, "repeat_penalty": 1.0}

    think_val = {"false": False, "true": True, "omit": None}.get(args.think, False if "gemma4" in args.model_tag.lower() else None)
    meta["think"] = think_val

    def chat(messages, stop=None):
        if hf is not None:
            return hf.plain(messages, stop=stop)
        o = dict(opts)
        if stop:
            o["stop"] = stop
        payload = {"model": args.model_tag, "stream": False, "keep_alive": "30m", "messages": messages, "options": o}
        if think_val is not None:
            payload["think"] = think_val
        t0 = time.time()
        r = base.http_json(base_url + "/api/chat", payload, timeout=args.timeout, deadline=args.deadline)
        return {"content": (r.get("message") or {}).get("content", ""), "prompt_eval_count": r.get("prompt_eval_count"),
                "eval_count": r.get("eval_count"), "done_reason": r.get("done_reason"), "latency_s": time.time() - t0}

    def score(cq, answer, notes):
        rule = base.auto_check(cq["auto_check"], answer)
        needs_judge = cq["auto_check"]["type"] == "judge_only" or cq.get("judge_required")
        js, jr, jerr = (None, "", None)
        if needs_judge or not args.no_judge_all:
            js, jr, jerr = base.judge_call(args, cq, answer, args.seed)
        if cq["auto_check"]["type"] == "judge_only":
            sat, label = ((js == 2) if js is not None else None), args.judge_model
        elif cq.get("judge_required"):
            sat, label = ((bool(rule) and js == 2) if js is not None else (False if not rule else None)), "rule+" + args.judge_model
        else:
            sat, label = bool(rule), ("rule (judge advisory)" if js is not None else "rule")
        if sat is None:
            notes.append("error: judge unavailable (%s)" % jerr)
            sc = ""
        else:
            sc = 2 if sat else (js if js in (0, 1) else 0)
        if jerr and sat is not None:
            notes.append("judge failed (%s)" % jerr)
        if rule is not None and js is not None and bool(rule) != (js == 2):
            notes.append("rule/judge disagree (rule=%s judge=%s)" % (rule, js))
        fv = formal.verify(cq["id"], answer)
        notes.append("final_line=%s" % (base.final_answer_line(answer) or "")[:120])
        agree = "" if (fv["formal_pass"] is None or js is None) else ("TRUE" if fv["formal_pass"] == (js == 2) else "FALSE")
        return {"score_0_2": sc, "satisfied": "" if sat is None else ("TRUE" if sat else "FALSE"), "judge": label,
                "judge_rationale": jr or ("auto_check %s: %s" % (cq["auto_check"]["type"], "pass" if rule else "fail")),
                "rule_pass": "" if rule is None else ("TRUE" if rule else "FALSE"), "judge_score": "" if js is None else js,
                "formal_verdict": fv["verdict"], "formal_pass": "" if fv["formal_pass"] is None else ("TRUE" if fv["formal_pass"] else "FALSE"),
                "formal_detail": fv["detail"], "judge_formal_agree": agree}, sat

    CONF_ALL = ("Immediately before the FINAL ANSWER line, write one line\n"
                "CONFIDENCE: <a whole number from 0 to 100: the probability that your answer is correct>")
    conf_fields = [k.strip() for k in args.conf_key.split(",") if k.strip()]
    rnorm = RunningNormal(min_n=args.normgate_min_n)
    cpath = os.path.join(args.out_dir, "results.csv")
    if os.path.exists(cpath):          # causal replay of earlier rows (resume)
        with open(cpath, newline="", encoding="utf-8") as f:
            for r0 in sorted(csv.DictReader(f), key=lambda r: r.get("timestamp_et", "")):
                if r0.get("confidence_final") and "error" not in (r0.get("notes") or ""):
                    rnorm.update("|".join(r0.get(k, "") for k in conf_fields), float(r0["confidence_final"]))

    def add_conf(row, answer):
        c = native_tools.last_confidence(answer)
        if c is None:
            return
        key = "|".join(str(row.get(k, "")) for k in conf_fields)
        z, p = rnorm.score_then_update(key, float(c))
        row.update({"confidence_final": c, "conf_z_online": "" if z is None else round(z, 4),
                    "conf_norm_online": "" if p is None else round(p, 4)})

    def base_row(cq, cond, ver):
        v = vmap[ver]
        return {"run_id": args.run_id, "timestamp_et": base.now_et(), "model": args.model_name, "model_tag": args.model_tag,
                "cq_id": cq["id"], "cq_tier": cq["tier"], "cq_text": cq["question"], "ontology_version": ver,
                "ontology_hash": v["sha256"][:16], "layers_loaded": "+".join(v["layers"]) if v["layers"] else "none",
                "num_ctx": args.num_ctx, "temperature": 0, "seed": args.seed, "hpc_job_id": args.hpc_job_id,
                "condition": cond, "search_backend": "none", "tool_calls": 0,
                "protocol": "plain" if cond == ver else args.protocol,
                "serving": args.serving + ((":" + args.hf_quant) if args.serving == "hf" else "")}

    def user_msg(cq, ver):
        return ("QUESTION: %s" % cq["question"]) if ver == "v0" else \
               ("REFERENCE ONTOLOGY (RDF Turtle):\n%sQUESTION: %s" % (vmap[ver]["text"], cq["question"]))

    def run_plain(cq, ver):
        row, notes = base_row(cq, ver, ver), []
        system = base.SYSTEM_V0 if ver == "v0" else base.SYSTEM_ONTO
        if args.confidence_all:
            system = system + "\n" + CONF_ALL
        t0 = time.time()
        try:
            r = chat([{"role": "system", "content": system}, {"role": "user", "content": user_msg(cq, ver)}])
        except base.Stop:
            raise
        except Exception as e:
            row.update({"latency_s": round(time.time() - t0, 2), "notes": "error: %s" % str(e)[:300]})
            sink.append(row); return None
        ans = r["content"]; pt = r["prompt_eval_count"]
        row.update({"answer": ans, "latency_s": round(r["latency_s"], 2), "prompt_tokens": pt if pt is not None else "",
                    "prompt_tokens_max": pt or "", "eval_tokens_total": r["eval_count"] or "", "turns": 1})
        if r["done_reason"] == "length":
            notes.append("hit num_predict limit")
        if pt and (pt + (r["eval_count"] or 0) >= args.num_ctx - 8 or (vmap[ver]["tokens_est"] and pt < 0.7 * vmap[ver]["tokens_est"])):
            notes.append("TRUNCATION_SUSPECT")
        if base.final_answer_line(ans) is None:
            notes.append("no FINAL ANSWER line")
        s, sat = score(cq, ans, notes)
        row.update(s); row["notes"] = "; ".join(notes)
        add_conf(row, ans)
        sink.append(row)
        sink._jsonl(trace_path, {"run_id": args.run_id, "model": args.model_name, "cq_id": cq["id"], "condition": ver,
                                 "messages": [{"role": "system", "content": system}, {"role": "user", "content": user_msg(cq, ver)[-400:]},
                                              {"role": "assistant", "content": ans}]})
        base.log("%s %s %s sat=%s formal=%s %.1fs" % (args.model_name, cq["id"], ver, row["satisfied"], row["formal_verdict"], r["latency_s"]))
        return sat

    def cond_name(ver, policy, bname):
        return "%s+%s:%s" % (ver, {"gated": "web", "forced": "webforced", "normgate": "webnormgate"}[policy], bname)

    def run_web(cq, ver, bname, policy):
        cond = cond_name(ver, policy, bname)
        row, notes = base_row(cq, cond, ver), []
        row["search_backend"] = bname
        t0 = time.time()
        gkey = "|".join(str(row.get(k, "")) for k in conf_fields)

        def normgate(c):
            z, p = rnorm.score(gkey, float(c))
            return (p is not None and p < args.normgate_threshold), {"conf": c, "z": z, "phi": p,
                                                                     "threshold": args.normgate_threshold}
        try:
            if args.protocol == "native":
                system = native_tools.system_native(ver != "v0", args.max_calls, "forced" if policy == "forced" else "gated")
                nchat = (hf.tools if hf is not None else
                         native_tools.ollama_tool_chat(base.http_json, base_url, args.model_tag, opts,
                                                       timeout=args.timeout, deadline=args.deadline, think=think_val))
                ans, tr = native_tools.run_native_agent(nchat, user_msg(cq, ver), system, bks[bname], cache,
                                                        max_calls=args.max_calls, policy=policy, normgate=normgate)
            else:
                if policy == "normgate":
                    raise ValueError("policy normgate needs --protocol native")
                system = agent_loop.system_web(ver != "v0", args.max_calls, policy)
                ans, tr = agent_loop.run_agent(lambda m: chat(m, stop=["SEARCH RESULTS for"]), user_msg(cq, ver), system,
                                               bks[bname], cache, max_calls=args.max_calls, gate_conf=gate_conf,
                                               policy=policy)
        except (base.Stop, PendingSearch):
            raise
        except Exception as e:
            row.update({"latency_s": round(time.time() - t0, 2), "notes": "error: %s" % str(e)[:300]})
            sink.append(row); return None
        turns = tr["turns"]
        pts = [t["prompt_eval_count"] or 0 for t in turns]
        row.update({"answer": ans, "latency_s": round(time.time() - t0, 2), "prompt_tokens": sum(pts),
                    "prompt_tokens_max": max(pts) if pts else "", "eval_tokens_total": sum(t["eval_count"] or 0 for t in turns),
                    "tool_calls": tr["tool_calls"], "turns": len(turns),
                    "search_queries": json.dumps([s["query"] for s in tr["searches"]], ensure_ascii=False),
                    "search_urls": json.dumps([u for s in tr["searches"] for u in s["urls"]], ensure_ascii=False),
                    "search_errors": sum(1 for s in tr["searches"] if s["error"]),
                    "confidence_reports": json.dumps(tr["confidences"]),
                    "retrieved_chars": sum(s["chars"] for s in tr["searches"]),
                    "contamination_flag": contamination(cq, tr)})
        if tr["searches"] and all(s["error"] for s in tr["searches"]):
            notes.append("error: all searches failed (%s)" % tr["searches"][-1]["error"][:120])
        if tr.get("limit_hit"):
            notes.append("search limit reached")
        if tr.get("turn_limit_hit"):
            notes.append("turn limit reached")
        if tr.get("force_reminders"):
            notes.append("force reminder sent")
        if tr.get("normgate"):
            row["normgate_triggered"] = "TRUE" if tr["normgate"]["triggered"] else "FALSE"
            if tr["normgate"]["triggered"]:
                notes.append("normgate triggered (phi=%.3f)" % tr["normgate"]["phi"])
        if args.protocol == "native":
            row["tool_parse_errors"] = len(tr.get("parse_errors") or []) + tr.get("malformed_turns", 0)
            if tr.get("unknown_tool_calls"):
                notes.append("bad tool calls=%d" % tr["unknown_tool_calls"])
        if tr.get("gate_nudges"):
            notes.append("gate nudges=%d" % tr["gate_nudges"])
        if any(t["done_reason"] == "length" for t in turns):
            notes.append("hit num_predict limit")
        if max(pts or [0]) + max([t["eval_count"] or 0 for t in turns] or [0]) >= args.num_ctx - 8:
            notes.append("TRUNCATION_SUSPECT")
        if base.final_answer_line(ans) is None:
            notes.append("no FINAL ANSWER line")
        s, sat = score(cq, ans, notes)
        row.update(s); row["notes"] = "; ".join(notes)
        add_conf(row, ans)
        sink.append(row)
        sink._jsonl(trace_path, {"run_id": args.run_id, "model": args.model_name, "cq_id": cq["id"], "condition": cond,
                                 "trace": {k: v for k, v in tr.items() if k != "messages"}, "messages": tr["messages"]})
        base.log("%s %s %s calls=%d sat=%s formal=%s %.1fs q=%s" % (args.model_name, cq["id"], cond, tr["tool_calls"],
                 row["satisfied"], row["formal_verdict"], row["latency_s"], row["search_queries"][:100]))
        return sat

    done = sink.done_web(args.model_tag)
    stats = {"attempts": 0, "skipped": 0, "pending_search": 0, "errors": 0}
    t_start = time.time()

    def guard():
        if base.STOP["flag"]:
            raise base.Stop("stop flag")
        if args.deadline and time.time() > args.deadline - 60:
            raise base.Stop("deadline reached")

    try:
        for cq in cqs:
            def is_done(cond):
                return (cq["id"], cond) in done
            def sat_of(cond):
                r = done.get((cq["id"], cond)); return r is not None and r.get("satisfied") == "TRUE"
            # 1. baseline
            if is_done("v0"):
                v0_sat = sat_of("v0"); stats["skipped"] += 1
            else:
                guard(); v0_sat = run_plain(cq, "v0"); stats["attempts"] += 1
                if v0_sat is None:
                    stats["errors"] += 1; continue
            # 2. web arms
            if not (args.web_only_if_v0_fails and v0_sat):
                for ver in web_versions:
                    if ver not in vmap:
                        continue
                    for policy, b in [(p, b) for p in policies for b in bks]:
                        cond = cond_name(ver, policy, b)
                        if is_done(cond):
                            stats["skipped"] += 1; continue
                        guard()
                        try:
                            run_web(cq, ver, b, policy); stats["attempts"] += 1
                        except PendingSearch as e:
                            stats["pending_search"] += 1
                            base.log("%s %s %s pending search (relay mode): %s" % (args.model_name, cq["id"], cond, e))
            # 3. ontology ladder (stateless, independent of the web arms)
            if v0_sat or args.skip_ontology:
                continue
            for v in versions[1:]:
                ver = v["ontology_version"]
                if is_done(ver):
                    stats["skipped"] += 1
                    if sat_of(ver):
                        break
                    continue
                guard()
                s = run_plain(cq, ver); stats["attempts"] += 1
                if s is None or s:
                    break
    except base.Stop as e:
        base.log("stopping cleanly: %s" % e)
    finally:
        signal.signal(signal.SIGTERM, signal.SIG_IGN); signal.signal(signal.SIGINT, signal.SIG_IGN)
        if not args.keep_loaded and hf is None:
            try:
                base.http_json(base_url + "/api/generate", {"model": args.model_tag, "keep_alive": 0}, timeout=30, retries=0)
                base.log("unloaded %s" % args.model_tag)
            except Exception as e:
                base.log("unload failed: %s" % e)
        base.log("summary %s: %s, elapsed %.0fs" % (args.model_name, json.dumps(stats), time.time() - t_start))
    return 0


if __name__ == "__main__":
    sys.exit(main())
