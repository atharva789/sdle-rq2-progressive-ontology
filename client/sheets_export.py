#!/usr/bin/env python3
"""Google Sheet logging path for RQ2 runs (stdlib).  One Sheet row per attempt.

  python3 client/sheets_export.py results/<RUN_ID>/results.csv --out results/<RUN_ID>/sheet_rows.csv
  python3 client/sheets_export.py results/<RUN_ID>/results.csv --json > rows.json   # values for spreadsheets.values.append

Works with both runners (run_rq2.py rows get condition = ontology_version, backend = none).
The Sheet tab 'RQ2 runs' must have exactly SHEET_COLUMNS as its header row.  Pushing is done box-side (the bot's
Google Sheets connector or any Sheets API client) with valueInputOption=RAW; never from Pioneer, so no Google
credential ever lives on the cluster."""
import argparse
import csv
import json
import sys

SHEET_COLUMNS = ["Timestamp (ET)", "Run ID", "Model", "CQ ID", "Tier", "Competency question", "Condition",
                 "Ontology version", "Layers loaded", "Search backend", "Search policy", "Tool calls", "Search queries",
                 "Answer satisfaction (rule/judge)", "Score 0-2", "Judge score", "Formal verdict", "Judge-formal agree",
                 "Contamination flag", "Final answer line", "Latency (s)", "Notes",
                 "Protocol", "Confidence (final)", "Confidence normalized (online Phi(z))"]   # appended for Gemma 4 runs


def to_sheet(r):
    cond = r.get("condition") or r.get("ontology_version", "")
    policy = ("forced" if "webforced" in cond else "normgate" if "webnormgate" in cond else
              "gated" if "+web" in cond else "none")
    notes = r.get("notes", "")
    final = ""
    for part in notes.split("; "):
        if part.startswith("final_line="):
            final = part[len("final_line="):]
    return [r.get("timestamp_et", ""), r.get("run_id", ""), r.get("model", ""), r.get("cq_id", ""), r.get("cq_tier", ""),
            r.get("cq_text", ""), cond, r.get("ontology_version", ""), r.get("layers_loaded", ""),
            r.get("search_backend", "none") or "none", policy, r.get("tool_calls", "0") or "0",
            "; ".join(json.loads(r["search_queries"])) if r.get("search_queries") else "",
            r.get("satisfied", ""), r.get("score_0_2", ""), r.get("judge_score", ""), r.get("formal_verdict", ""),
            r.get("judge_formal_agree", ""), r.get("contamination_flag", ""), final, r.get("latency_s", ""),
            "; ".join(p for p in notes.split("; ") if not p.startswith("final_line="))[:400],
            r.get("protocol", "text" if "+web" in cond else "plain") or "", r.get("confidence_final", ""), r.get("conf_norm_online", "")]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("csv")
    ap.add_argument("--out", default="")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()
    with open(a.csv, newline="", encoding="utf-8") as f:
        rows = [to_sheet(r) for r in csv.DictReader(f)]
    if a.json:
        json.dump({"values": [SHEET_COLUMNS] + rows}, sys.stdout, ensure_ascii=False)
        return
    with open(a.out or a.csv.replace(".csv", "_sheet.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, quoting=csv.QUOTE_ALL)
        w.writerow(SHEET_COLUMNS)
        w.writerows(rows)
    print("wrote %d rows" % len(rows))


if __name__ == "__main__":
    main()
