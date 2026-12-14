#!/usr/bin/env python3
"""Offline: run the formal verifier over a results.csv (old runner or web runner) and report agreement.

  python3 verify/run_verify.py results/rq2-20261120/results.csv [--out-dir analysis/formal_rq2-20261120]

Writes <out>/results_formal.csv (input rows + formal_verdict, formal_pass, formal_detail) and
<out>/agreement.md (formal vs rule-based satisfaction vs LLM judge; per-CQ and per-verdict counts)."""
import argparse
import collections
import csv
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from verify import formal  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("csv")
    ap.add_argument("--out-dir", default="")
    a = ap.parse_args()
    out = a.out_dir or os.path.join(os.path.dirname(a.csv), "formal")
    os.makedirs(out, exist_ok=True)
    with open(a.csv, newline="", encoding="utf-8") as f:
        rows = [r for r in csv.DictReader(f) if r.get("satisfied") in ("TRUE", "FALSE")]
    F = formal.facts()
    verd = collections.Counter()
    conf = collections.Counter()      # (satisfied, formal_pass)
    jconf = collections.Counter()     # (judge==2, formal_pass) where the judge scored
    dis = []
    for r in rows:
        v = formal.verify(r["cq_id"], r["answer"], F)
        r["formal_verdict"], r["formal_pass"], r["formal_detail"] = v["verdict"], v["formal_pass"], v["detail"]
        verd[v["verdict"]] += 1
        if v["formal_pass"] is None:
            continue
        sat = r["satisfied"] == "TRUE"
        conf[(sat, v["formal_pass"])] += 1
        if sat != v["formal_pass"] or v["verdict"] in ("CORRECT_BUT_UNSOUND", "PARTIAL"):
            dis.append(r)
    cols = list(rows[0].keys()) if rows else []
    with open(os.path.join(out, "results_formal.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=cols, quoting=csv.QUOTE_ALL)
        w.writeheader()
        w.writerows(rows)
    n = sum(conf.values())
    agree = conf[(True, True)] + conf[(False, False)]
    po = agree / float(n) if n else 0
    p_sat = (conf[(True, True)] + conf[(True, False)]) / float(n or 1)
    p_fp = (conf[(True, True)] + conf[(False, True)]) / float(n or 1)
    pe = p_sat * p_fp + (1 - p_sat) * (1 - p_fp)
    kappa = (po - pe) / (1 - pe) if pe < 1 else 1.0
    L = ["# Formal verification vs runner satisfaction: %s" % a.csv, "",
         "Rows scored: %d (verifiable: %d). Verdicts: %s" % (len(rows), n, dict(verd)), "",
         "| | formal pass | formal fail |", "|---|---:|---:|",
         "| satisfied (rule/judge) | %d | %d |" % (conf[(True, True)], conf[(True, False)]),
         "| not satisfied | %d | %d |" % (conf[(False, True)], conf[(False, False)]), "",
         "Agreement %.1f%%, Cohen's kappa %.3f." % (100 * po, kappa), "",
         "## Disagreements and unsound/partial passes", "",
         "| model | CQ | version | satisfied | formal | detail | final line |", "|---|---|---|---|---|---|---|"]
    for r in dis:
        L.append("| %s | %s | %s | %s | %s | %s | %s |" % (r.get("model"), r["cq_id"], r.get("condition") or r.get("ontology_version"),
                 r["satisfied"], r["formal_verdict"], r["formal_detail"].replace("|", "/")[:220],
                 (formal.final_line(r["answer"]) or "").replace("|", "/")[:120]))
    with open(os.path.join(out, "agreement.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(L) + "\n")
    print("\n".join(L[:12]))
    print("disagreement/unsound rows: %d -> %s" % (len(dis), os.path.join(out, "agreement.md")))


if __name__ == "__main__":
    main()
