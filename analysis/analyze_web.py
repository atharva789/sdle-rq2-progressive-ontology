#!/usr/bin/env python3
"""Summarize a web-search run (stdlib only; runs on Pioneer or the box).

  python3 analysis/analyze_web.py results/<RUN_ID> > results/<RUN_ID>/summary.md

Reports per model: v0 baseline, every (policy, backend) arm (satisfied, search rate, calls, rescues/harms vs v0,
contamination flags, formal verdicts), the adaptive ladder v0 -> web(<backend>) -> v1..v5 read off the stateless rows,
confidence calibration, rule/judge/formal agreement, and a per-CQ grid."""
import collections
import csv
import json
import os
import sys

LADDER = ["v1", "v2", "v3", "v4", "v5"]


def load(run_dir):
    with open(os.path.join(run_dir, "results.csv"), newline="", encoding="utf-8") as f:
        rows = [r for r in csv.DictReader(f) if r.get("satisfied") in ("TRUE", "FALSE")]
    return rows


def pct(a, b):
    return "%d/%d (%.0f%%)" % (a, b, 100.0 * a / b) if b else "0/0"


def main(run_dir):
    rows = load(run_dir)
    out = ["# Web-search run summary: %s" % os.path.basename(run_dir.rstrip("/")), ""]
    models = sorted({r["model"] for r in rows})
    for m in models:
        R = [r for r in rows if r["model"] == m]
        by = collections.defaultdict(dict)       # cq -> condition -> row
        for r in R:
            by[r["cq_id"]][r["condition"]] = r
        cqs = sorted(by, key=lambda c: (int(by[c][next(iter(by[c]))]["cq_tier"]), c))
        conds = sorted({r["condition"] for r in R if "+web" in r["condition"]})
        sat = lambda c, cond: by[c].get(cond, {}).get("satisfied") == "TRUE"
        v0 = sum(sat(c, "v0") for c in cqs)
        out += ["## %s" % m, "", "Baseline v0 satisfied: %s" % pct(v0, len(cqs)), "",
                "| arm | satisfied | searched (rows with >=1 call) | mean calls | rescued (v0 fail -> pass) | harmed (v0 pass -> fail) | contamination-flagged | formal VERIFIED / UNSOUND / REFUTED / NO_ANSWER |",
                "|---|---:|---:|---:|---:|---:|---:|---|"]
        for cond in conds:
            rr = [by[c][cond] for c in cqs if cond in by[c]]
            s = sum(r["satisfied"] == "TRUE" for r in rr)
            searched = sum(int(r["tool_calls"] or 0) > 0 for r in rr)
            calls = sum(int(r["tool_calls"] or 0) for r in rr) / float(len(rr) or 1)
            resc = sum(1 for c in cqs if cond in by[c] and not sat(c, "v0") and sat(c, cond))
            harm = sum(1 for c in cqs if cond in by[c] and sat(c, "v0") and not sat(c, cond))
            cont = sum(1 for r in rr if "real_beamline_overlap" in (r.get("contamination_flag") or ""))
            fv = collections.Counter(r["formal_verdict"] for r in rr)
            out.append("| %s | %s | %s | %.2f | %d | %d | %d | %d / %d / %d / %d |" % (
                cond, pct(s, len(rr)), pct(searched, len(rr)), calls, resc, harm, cont, fv["VERIFIED"],
                fv["CORRECT_BUT_UNSOUND"], fv["REFUTED"], fv["NO_ANSWER"]))
        # adaptive ladder per gated backend
        gated = [c for c in conds if c.startswith("v0+web:")]
        out += ["", "**Adaptive ladder** (minimum rung that satisfies; stateless rows => offline read-out). "
                "Columns: cumulative satisfied after each rung.", "",
                "| ladder | v0 | +web | v1 | v2 | v3 | v4 | v5 | exhausted |", "|---|---:|---:|---:|---:|---:|---:|---:|---:|"]
        for g in [None] + gated:
            counts, cum = [], 0
            rungs = ["v0"] + ([g] if g else []) + LADDER
            first = {}
            for c in cqs:
                for rung in rungs:
                    if sat(c, rung):
                        first[c] = rung
                        break
            for rung in ["v0", "web"] + LADDER:
                key = g if rung == "web" else rung
                if rung == "web" and not g:
                    counts.append("-")
                    continue
                cum += sum(1 for c in cqs if first.get(c) == key)
                counts.append(str(cum))
            out.append("| %s | %s | %d |" % ("v0 -> " + (g.split(":")[1] if g else "(no web)") + " -> v1..v5",
                                            " | ".join(counts), len(cqs) - len(first)))
        # calibration
        conf_ok, conf_bad, srch_ok, srch_bad = [], [], [], []
        for c in cqs:
            for cond in gated:
                r = by[c].get(cond)
                if not r:
                    continue
                confs = [x for x in json.loads(r["confidence_reports"] or "[]") if x is not None]
                if confs:
                    (conf_ok if sat(c, "v0") else conf_bad).append(confs[0])
                (srch_ok if sat(c, "v0") else srch_bad).append(int(r["tool_calls"] or 0) > 0)
        mean = lambda xs: (sum(xs) / float(len(xs))) if xs else float("nan")
        out += ["", "**Gate calibration (gated arms)**: first-turn self-reported confidence: mean %.1f on CQs the model "
                "gets right at v0 vs %.1f on CQs it gets wrong. Search rate: %.0f%% on v0-correct CQs vs %.0f%% on "
                "v0-wrong CQs (a well-calibrated gate searches much more on the second)." % (
                    mean(conf_ok), mean(conf_bad), 100 * mean(srch_ok), 100 * mean(srch_bad)), ""]
        # agreement
        ag = collections.Counter()
        for r in R:
            if r["formal_pass"] in ("TRUE", "FALSE"):
                ag[("sat=" + r["satisfied"], "formal=" + r["formal_pass"])] += 1
            if r["judge_score"] != "" and r["formal_pass"] in ("TRUE", "FALSE"):
                ag[("judge2=" + str(r["judge_score"] == "2"), "formal=" + r["formal_pass"])] += 1
        out += ["**Agreement** (counts): " + ", ".join("%s & %s: %d" % (a, b, n) for (a, b), n in sorted(ag.items())), ""]
        # per-CQ grid
        cols = ["v0"] + conds + LADDER
        out += ["| CQ | " + " | ".join(c.replace("+web", "+w").replace("forced", "F") for c in cols) + " |",
                "|---|" + "---|" * len(cols)]
        for c in cqs:
            cells = []
            for cond in cols:
                r = by[c].get(cond)
                if not r:
                    cells.append("")
                    continue
                mark = "✓" if r["satisfied"] == "TRUE" else "✗"
                if r.get("formal_verdict") == "CORRECT_BUT_UNSOUND":
                    mark += "u"
                if int(r.get("tool_calls") or 0):
                    mark += "%ss" % r["tool_calls"]
                if "real_beamline_overlap" in (r.get("contamination_flag") or ""):
                    mark += "!"
                cells.append(mark)
            out.append("| %s | %s |" % (c, " | ".join(cells)))
        out += ["", "Legend: ✓ satisfied, ✗ not, u = formally correct-but-unsound, Ns = N searches, ! = retrieved text about a REAL beamline with the same id.", ""]
    print("\n".join(out))


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else ".")
