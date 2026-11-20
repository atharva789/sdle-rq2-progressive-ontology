"""Builds analysis/claude_context.md (input given to the Opus and Fable analysis runs)."""
import pandas as pd, json
S=json.load(open("analysis/summary.json"))
inp=json.load(open("inputs/run_inputs.json"))
out=[]
out.append("# RQ2 overnight run rq2-20261120 — context for analysis\n")
out.append(open("analysis/context_setup.md").read())
out.append("## CQ list\n| id | tier | designed min | check | question |\n|---|---|---|---|---|")
for c in inp["cqs"]:
    out.append(f"| {c['id']} | {c['tier']} | {c['min_version']} | {c['auto_check']['type']}{' +judge' if c.get('judge_required') else ''} | {c['question']} |")
out.append("\n## Minimum satisfying version per CQ (scores per attempted version v0..)\n")
out.append(pd.read_csv("analysis/tables/min_version_per_cq.csv")[["cq_id","designed_min_version","gemma3-4b","gemma3-4b_scores","gemma3-27b","gemma3-27b_scores"]].to_markdown(index=False))
out.append("\n## Per-tier summary\n"+pd.read_csv("analysis/tables/tier_summary.csv").to_markdown(index=False))
out.append("\n## Cumulative % satisfied by version\n"+pd.read_csv("analysis/tables/cumulative_satisfaction.csv").to_markdown(index=False))
out.append("\n## Marginal gains per layer (newly satisfied / CQs still open at that version)\n"+pd.read_csv("analysis/tables/marginal_gains.csv").to_markdown(index=False))
out.append("\n## Latency by version\n"+pd.read_csv("analysis/tables/latency_by_version.csv").round(2).to_markdown(index=False))
out.append("\n## Other computed facts\n```json\n"+json.dumps({k:S[k] for k in ["judge","regressions","score_dist","vs_design","before_design","no_final_line","no_final_line_lenient","pilot_overlap","both_never"]},indent=1,default=str)+"\n```")
out.append(open("analysis/context_notes.md").read())
out.append("\n## Ontology DESIGN.md (excerpt: scope, rationale, protocol)\n")
out.append(open("ontology/DESIGN.md").read()[:14000])
open("analysis/claude_context.md","w").write("\n".join(out))
