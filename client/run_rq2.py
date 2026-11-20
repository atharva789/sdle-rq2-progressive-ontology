#!/usr/bin/env python3
"""RQ2 runner: adaptive progressive-ontology loading against one Ollama subject model.

Pure Python 3 stdlib (tested on 3.6+ syntax). Protocol (ontology/LOADER_SPEC.md §4.3b, online loop):
  for each CQ in tier order: fresh stateless /api/chat at v0; if final score == 2 -> record and go to
  the next (harder) CQ; else step up v1..v5. Every attempt = one CSV row.
Scoring (cqs.yaml meta.judging.final_score): rule-only CQs are scored locally with the reference
auto_check(); judge_only / judge_required CQs also call the judge model (blind: question, gold, rubric,
response only).

Output: <out-dir>/results.csv (primary; header once; QUOTE_ALL; flock-protected append+flush, safe for
two runner processes sharing one run dir) and <out-dir>/results.jsonl (same rows).
Resumable: completed (model_tag, cq_id, ontology_version) rows are skipped; a CQ already satisfied is skipped.
Rows whose notes contain 'error' are not counted as done and are retried on resume.
"""
from __future__ import print_function
import argparse, csv, fcntl, hashlib, io, json, os, re, signal, sys, time
import urllib.request, urllib.error

COLUMNS = ["run_id", "timestamp_et", "model", "model_tag", "cq_id", "cq_tier", "cq_text",
           "ontology_version", "ontology_hash", "layers_loaded", "prompt_tokens", "num_ctx", "answer",
           "score_0_2", "satisfied", "judge", "judge_rationale", "latency_s", "temperature", "seed",
           "hpc_job_id", "notes"]

# ---------------- prompts: LOADER_SPEC.md §2 and §3.3 (verbatim) ----------------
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
JUDGE_SYSTEM = ("You grade one answer to one question about X-ray diffraction and synchrotron beamlines.\n"
                "You are given the question, the gold answer, a scoring rubric and the answer to grade.\n"
                "Grade only against the gold answer and the rubric. Do not use your own knowledge to overrule the gold answer.\n"
                "Ignore style and length. If the answer contradicts itself, grade the statement on its FINAL ANSWER line.\n"
                "Return JSON: {\"score\": 0, 1 or 2, \"reason\": one sentence}.")
JUDGE_SCHEMA = {"type": "object", "properties": {"score": {"type": "integer", "enum": [0, 1, 2]},
                                                  "reason": {"type": "string"}}, "required": ["score", "reason"]}

# ---------------- rule checker: copied unchanged in logic from ontology/validate_cqs.py ----------------
FINAL_RE = re.compile(r"FINAL ANSWER\s*:\s*(.*)", re.IGNORECASE)
NUM_RE = re.compile(r"(?<![A-Za-z_\d.])[-+]?\d+(?:[.,]\d+)?(?:[eE][-+]?\d+)?")

def final_answer_line(response):
    hits = FINAL_RE.findall(response)
    return hits[-1].strip() if hits else None

def numbers_in(text):
    out = []
    for tok in NUM_RE.findall(text):
        tok = tok.replace(",", ".") if re.fullmatch(r"[-+]?\d+,\d+", tok) else tok
        try:
            out.append(float(tok))
        except ValueError:
            pass
    return out

def _num_ok(nums, spec):
    tol = spec["tol_abs"] if "tol_abs" in spec else abs(spec["value"]) * spec["tol_rel"]
    return any(abs(n - spec["value"]) <= tol + 1e-12 for n in nums)

def auto_check(check, response):
    if check["type"] == "judge_only":
        return None
    line = final_answer_line(response)
    if line is None or re.fullmatch(r"\W*UNKNOWN\W*", line, re.IGNORECASE):
        return False
    if check["type"] == "numeric":
        nums = numbers_in(line)
        if all(_num_ok(nums, v) for v in check["values"]):
            return True
        return any(_num_ok(nums, v) for v in check.get("also_accept", []))
    if check["type"] == "entities":
        def hit(group):
            return any(re.search(p, line, re.IGNORECASE) for p in group)
        return all(hit(g) for g in check["all_of"]) and not any(hit(g) for g in check.get("none_of", []))
    raise ValueError("unknown auto_check type %s" % check["type"])

# ---------------- infrastructure ----------------
class Stop(Exception):
    pass

STOP = {"flag": False}
def _on_signal(signum, frame):
    STOP["flag"] = True
    raise Stop("signal %d" % signum)

def log(msg):
    sys.stderr.write("[%s] %s\n" % (time.strftime("%Y-%m-%d %H:%M:%S %Z"), msg))
    sys.stderr.flush()

def now_et():
    s = time.strftime("%Y-%m-%dT%H:%M:%S%z", time.localtime())  # TZ=America/New_York set by launcher
    return s[:-2] + ":" + s[-2:]

def http_json(url, payload=None, timeout=60, retries=3, deadline=None):
    """POST (or GET when payload is None). Retries 503/429/5xx/connection errors with backoff."""
    data = None if payload is None else json.dumps(payload).encode("utf-8")
    last = None
    for i in range(retries + 1):
        t = timeout
        if deadline:
            t = min(t, deadline - time.time())
            if t <= 5:
                raise Stop("deadline reached")
        req = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=t) as r:
                return json.loads(r.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            body = e.read().decode("utf-8", "replace")[:300]
            last = "HTTP %d %s" % (e.code, body)
            if e.code not in (429, 500, 502, 503, 504):
                raise RuntimeError(last)
        except Stop:
            raise
        except Exception as e:  # timeout, connection refused/reset
            last = "%s: %s" % (type(e).__name__, e)
        if i < retries:
            wait = min(60, 5 * 2 ** i)
            log("request failed (%s); retry %d/%d in %ds" % (last, i + 1, retries, wait))
            time.sleep(wait)
    raise RuntimeError(last)

class Sink(object):
    def __init__(self, out_dir):
        self.csv_path = os.path.join(out_dir, "results.csv")
        self.jsonl_path = os.path.join(out_dir, "results.jsonl")

    def append(self, row):
        buf = io.StringIO()
        w = csv.writer(buf, quoting=csv.QUOTE_ALL, lineterminator="\r\n")
        w.writerow([row.get(c, "") for c in COLUMNS])
        with open(self.csv_path, "a", newline="", encoding="utf-8") as f:
            fcntl.flock(f, fcntl.LOCK_EX)
            try:
                if f.tell() == 0 and os.path.getsize(self.csv_path) == 0:
                    hb = io.StringIO()
                    csv.writer(hb, quoting=csv.QUOTE_ALL, lineterminator="\r\n").writerow(COLUMNS)
                    f.write(hb.getvalue())
                f.write(buf.getvalue())
                f.flush(); os.fsync(f.fileno())
            finally:
                fcntl.flock(f, fcntl.LOCK_UN)
        with open(self.jsonl_path, "a", encoding="utf-8") as f:
            fcntl.flock(f, fcntl.LOCK_EX)
            try:
                f.write(json.dumps({c: row.get(c, "") for c in COLUMNS}, ensure_ascii=False) + "\n")
                f.flush()
            finally:
                fcntl.flock(f, fcntl.LOCK_UN)

    def done(self, model_tag):
        """{(cq_id, version): row} for completed (non-error) attempts of this model."""
        out = {}
        if not os.path.exists(self.csv_path):
            return out
        with open(self.csv_path, newline="", encoding="utf-8") as f:
            for r in csv.DictReader(f):
                if r.get("model_tag") == model_tag and "error" not in (r.get("notes") or "").lower():
                    out[(r["cq_id"], r["ontology_version"])] = r
        return out

def judge_call(args, cq, response, seed):
    rub = cq["rubric"]
    user = ("QUESTION:\n%s\n\nGOLD ANSWER:\n%s\n\nRUBRIC:\n2 = %s\n1 = %s\n0 = %s\n\nANSWER TO GRADE:\n%s"
            % (cq["question"], cq["gold_answer"], rub.get("2", ""), rub.get("1", ""),
               rub.get("0", args.rubric0), response))
    last = None
    for attempt, fmt in enumerate([JUDGE_SCHEMA, "json"]):
        payload = {"model": args.judge_model, "stream": False, "keep_alive": "30m", "format": fmt,
                   "messages": [{"role": "system", "content": JUDGE_SYSTEM}, {"role": "user", "content": user}],
                   "options": {"num_ctx": args.judge_num_ctx, "temperature": 0, "seed": seed + attempt,
                               "num_predict": 300}}
        try:
            r = http_json(args.judge_url.rstrip("/") + "/api/chat", payload, timeout=args.timeout,
                          deadline=args.deadline)
            obj = json.loads(r["message"]["content"])
            sc = int(obj["score"])
            if sc in (0, 1, 2):
                return sc, str(obj.get("reason", "")).strip(), None
            last = "judge score out of range: %r" % sc
        except Stop:
            raise
        except Exception as e:
            last = "judge %s: %s" % (type(e).__name__, e)
    return None, "", last

def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--url", required=True, help="subject Ollama base URL, e.g. http://host:port")
    ap.add_argument("--model-tag", required=True)
    ap.add_argument("--model-name", required=True, help="short name for the 'model' column, e.g. gemma3-4b")
    ap.add_argument("--judge-url", required=True)
    ap.add_argument("--judge-model", default="mistral-small3.2:24b")
    ap.add_argument("--inputs", default="inputs/run_inputs.json")
    ap.add_argument("--out-dir", required=True)
    ap.add_argument("--run-id", required=True)
    ap.add_argument("--num-ctx", type=int, default=16384)
    ap.add_argument("--judge-num-ctx", type=int, default=8192)
    ap.add_argument("--num-predict", type=int, default=1024)
    ap.add_argument("--seed", type=int, default=20261119)
    ap.add_argument("--timeout", type=float, default=900, help="per-request seconds")
    ap.add_argument("--deadline", type=float, default=0, help="unix ts; stop cleanly before it")
    ap.add_argument("--cqs", default="", help="comma list of CQ ids (default: all, tier order)")
    ap.add_argument("--max-version", default="v5")
    ap.add_argument("--hpc-job-id", default=os.environ.get("SLURM_JOB_ID", ""))
    ap.add_argument("--keep-loaded", action="store_true", help="skip keep_alive:0 unload at exit")
    ap.add_argument("--rubric0", default="Wrong, missing, UNKNOWN, or no FINAL ANSWER line.")
    args = ap.parse_args()
    args.deadline = args.deadline or None

    signal.signal(signal.SIGTERM, _on_signal)
    signal.signal(signal.SIGINT, _on_signal)
    if hasattr(signal, "SIGHUP"):
        signal.signal(signal.SIGHUP, _on_signal)

    with open(args.inputs, encoding="utf-8") as f:
        inp = json.load(f)
    versions = [v for v in inp["versions"]]
    for v in versions:  # integrity check (LOADER_SPEC §1)
        if hashlib.sha256(v["text"].encode("utf-8")).hexdigest() != v["sha256"]:
            sys.exit("slice hash mismatch for %s" % v["ontology_version"])
    maxi = [v["ontology_version"] for v in versions].index(args.max_version)
    versions = versions[:maxi + 1]
    cqs = sorted(inp["cqs"], key=lambda c: (c["tier"], c["id"]))
    if args.cqs:
        want = [x.strip() for x in args.cqs.split(",") if x.strip()]
        cqs = [c for c in cqs if c["id"] in want]
    args.rubric0 = inp.get("rubric_scores", {}).get("0", args.rubric0)

    if not os.path.isdir(args.out_dir):
        os.makedirs(args.out_dir)
    sink = Sink(args.out_dir)
    base = args.url.rstrip("/")

    # environment snapshot (LOADER_SPEC §3.1)
    meta = {"run_id": args.run_id, "started_et": now_et(), "argv": sys.argv, "python": sys.version,
            "cqs_sha256": inp.get("cqs_sha256"), "cq_set_version": inp.get("cq_set_version"),
            "hpc_job_id": args.hpc_job_id, "host": os.uname()[1]}
    try:
        meta["ollama_version"] = http_json(base + "/api/version", timeout=20, retries=2).get("version")
        tags = http_json(base + "/api/tags", timeout=30, retries=2)
        found = [m for m in tags.get("models", []) if m.get("name") == args.model_tag or m.get("model") == args.model_tag]
        if not found:
            sys.exit("model %s not present on %s (the runner never pulls)" % (args.model_tag, base))
        meta["model"] = found[0]
        meta["judge_ollama_version"] = http_json(args.judge_url.rstrip("/") + "/api/version", timeout=20, retries=2).get("version")
        jt = http_json(args.judge_url.rstrip("/") + "/api/tags", timeout=30, retries=2)
        jf = [m for m in jt.get("models", []) if m.get("name") == args.judge_model or m.get("model") == args.judge_model]
        meta["judge"] = jf[0] if jf else None
        if not jf:
            log("WARNING: judge model %s not found on judge endpoint; judge CQs will be logged with error" % args.judge_model)
    except Stop:
        sys.exit("stopped during startup")
    with open(os.path.join(args.out_dir, "meta_%s.json" % re.sub(r"[^A-Za-z0-9_.-]", "_", args.model_name)), "w") as f:
        json.dump(meta, f, indent=1, default=str)
    log("ollama %s, model %s digest %s" % (meta.get("ollama_version"), args.model_tag,
                                           (meta["model"].get("digest") or "")[:12]))

    done = sink.done(args.model_tag)
    stats = {"attempts": 0, "skipped": 0, "satisfied": 0, "errors": 0}
    t_start = time.time()
    try:
        for cq in cqs:
            prev = [done.get((cq["id"], v["ontology_version"])) for v in versions]
            if any(r and r.get("satisfied") == "TRUE" for r in prev):
                stats["skipped"] += 1
                continue
            for v in versions:
                ver = v["ontology_version"]
                if (cq["id"], ver) in done:
                    stats["skipped"] += 1
                    continue
                if STOP["flag"]:
                    raise Stop("stop flag")
                if args.deadline and time.time() > args.deadline - 30:
                    raise Stop("deadline reached")
                system = SYSTEM_V0 if ver == "v0" else SYSTEM_ONTO
                user = ("QUESTION: %s" % cq["question"]) if ver == "v0" else \
                       ("REFERENCE ONTOLOGY (RDF Turtle):\n%sQUESTION: %s" % (v["text"], cq["question"]))
                payload = {"model": args.model_tag, "stream": False, "keep_alive": "30m",
                           "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
                           "options": {"num_ctx": args.num_ctx, "temperature": 0, "seed": args.seed,
                                       "num_predict": args.num_predict, "top_k": 1, "top_p": 1.0,
                                       "repeat_penalty": 1.0}}
                row = {"run_id": args.run_id, "timestamp_et": now_et(), "model": args.model_name,
                       "model_tag": args.model_tag, "cq_id": cq["id"], "cq_tier": cq["tier"],
                       "cq_text": cq["question"], "ontology_version": ver, "ontology_hash": v["sha256"][:16],
                       "layers_loaded": "+".join(v["layers"]) if v["layers"] else "none",
                       "num_ctx": args.num_ctx, "temperature": 0, "seed": args.seed,
                       "hpc_job_id": args.hpc_job_id}
                notes = []
                t0 = time.time()
                try:
                    r = http_json(base + "/api/chat", payload, timeout=args.timeout, deadline=args.deadline)
                except Stop:
                    raise
                except Exception as e:
                    row.update({"latency_s": round(time.time() - t0, 2), "answer": "", "score_0_2": "",
                                "satisfied": "", "judge": "", "notes": "error: %s" % str(e)[:300]})
                    sink.append(row); stats["errors"] += 1
                    log("%s %s %s ERROR %s" % (args.model_name, cq["id"], ver, e))
                    break  # outcome invalid for this CQ (LOADER_SPEC §4.3b); retried on resume
                latency = round(time.time() - t0, 2)
                answer = (r.get("message") or {}).get("content", "")
                pt = r.get("prompt_eval_count"); ec = r.get("eval_count") or 0
                row["prompt_tokens"] = pt if pt is not None else ""
                if r.get("done_reason") == "length":
                    notes.append("hit num_predict limit")
                if pt is None or pt == 0:
                    notes.append("prompt_eval_count missing")
                elif pt + ec >= args.num_ctx - 8 or (v["tokens_est"] and pt < 0.7 * v["tokens_est"]):
                    notes.append("TRUNCATION_SUSPECT (prompt_tokens+eval=%d, est=%d)" % (pt + ec, v["tokens_est"]))
                if final_answer_line(answer) is None:
                    notes.append("no FINAL ANSWER line")
                rule = auto_check(cq["auto_check"], answer)
                needs_judge = cq["auto_check"]["type"] == "judge_only" or cq.get("judge_required")
                js, jr, jerr = (None, "", None)
                if needs_judge:
                    js, jr, jerr = judge_call(args, cq, answer, args.seed)
                if cq["auto_check"]["type"] == "judge_only":
                    sat = (js == 2) if js is not None else None
                    judge_label = args.judge_model
                elif cq.get("judge_required"):
                    sat = (bool(rule) and js == 2) if js is not None else (False if not rule else None)
                    judge_label = "rule+" + args.judge_model
                else:
                    sat = bool(rule)
                    judge_label = "rule"
                if sat is None:
                    score = ""
                    notes.append("error: judge unavailable (%s)" % jerr)
                    stats["errors"] += 1
                else:
                    score = 2 if sat else (js if js in (0, 1) else 0)
                if jerr and sat is not None:
                    notes.append("judge failed (%s); rule decided" % jerr)
                if rule is not None and js is not None and bool(rule) != (js == 2):
                    notes.append("rule/judge disagree (rule=%s judge=%s)" % (rule, js))
                notes.append("final_line=%s" % (final_answer_line(answer) or "")[:120])
                rationale = jr if needs_judge else ("auto_check %s: %s" % (cq["auto_check"]["type"], "pass" if rule else "fail"))
                row.update({"answer": answer, "score_0_2": score,
                            "satisfied": "" if sat is None else ("TRUE" if sat else "FALSE"),
                            "judge": judge_label, "judge_rationale": rationale, "latency_s": latency,
                            "notes": "; ".join(notes)})
                sink.append(row)
                stats["attempts"] += 1
                log("%s %s %s score=%s sat=%s %.1fs prompt_tokens=%s" % (args.model_name, cq["id"], ver, score,
                                                                        row["satisfied"], latency, row["prompt_tokens"]))
                if sat is None:
                    break
                if sat:
                    stats["satisfied"] += 1
                    break
    except Stop as e:
        log("stopping cleanly: %s" % e)
    finally:
        signal.signal(signal.SIGTERM, signal.SIG_IGN); signal.signal(signal.SIGINT, signal.SIG_IGN)
        if not args.keep_loaded:
            try:
                http_json(base + "/api/generate", {"model": args.model_tag, "keep_alive": 0}, timeout=30, retries=0)
                log("unloaded %s (keep_alive 0)" % args.model_tag)
            except Exception as e:
                log("unload failed: %s" % e)
        log("summary %s: %s, elapsed %.0fs" % (args.model_name, json.dumps(stats), time.time() - t_start))
    return 0

if __name__ == "__main__":
    sys.exit(main())
