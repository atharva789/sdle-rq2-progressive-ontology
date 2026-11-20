"""RQ2 overnight-run analysis (rq2-20261120). Usage: python analysis/analyze.py
Reads results/rq2-20261120/results.csv + inputs/run_inputs.json, writes analysis/tables/*.csv,
analysis/figures/*.png and analysis/summary.json."""
import json, os, re
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RES = os.path.join(ROOT, "results", "rq2-20261120", "results.csv")
OUT_T = os.path.join(ROOT, "analysis", "tables"); OUT_F = os.path.join(ROOT, "analysis", "figures")
os.makedirs(OUT_T, exist_ok=True); os.makedirs(OUT_F, exist_ok=True)
V = ["v0", "v1", "v2", "v3", "v4", "v5"]; VI = {v: i for i, v in enumerate(V)}
MODELS = ["gemma3-4b", "gemma3-27b"]

df = pd.read_csv(RES)
df["vi"] = df.ontology_version.map(VI)
df["sat"] = df.satisfied.astype(str).str.upper().eq("TRUE")
inp = json.load(open(os.path.join(ROOT, "inputs", "run_inputs.json")))
cqmeta = {c["id"]: c for c in inp["cqs"]}
S = {}

# 1. minimum satisfying version per model per CQ
rows = []
for cq in sorted(df.cq_id.unique()):
    m = cqmeta[cq]
    r = {"cq_id": cq, "tier": m["tier"], "designed_min_version": m["min_version"], "check": m["auto_check"]["type"],
         "judge_required": m.get("judge_required", False)}
    for mod in MODELS:
        g = df[(df.model == mod) & (df.cq_id == cq)].sort_values("vi")
        s = g[g.sat]
        r[mod] = s.ontology_version.iloc[0] if len(s) else "never"
        r[mod + "_scores"] = " ".join(str(x) for x in g.score_0_2.tolist())
    rows.append(r)
mv = pd.DataFrame(rows); mv.to_csv(os.path.join(OUT_T, "min_version_per_cq.csv"), index=False)

def early_late(row, mod):
    v = row[mod]
    if v == "never": return "never"
    d = VI[v] - VI[row.designed_min_version]
    return "before designed" if d < 0 else ("at designed" if d == 0 else "after designed")
for mod in MODELS:
    mv[mod + "_vs_design"] = mv.apply(lambda r: early_late(r, mod), axis=1)
mv.to_csv(os.path.join(OUT_T, "min_version_per_cq.csv"), index=False)

# 2. per tier summary
tier_rows = []
for t in range(1, 6):
    g = mv[mv.tier == t]
    r = {"tier": t, "n": len(g)}
    for mod in MODELS:
        sat = g[g[mod] != "never"]
        r[mod + "_pct_sat"] = round(100 * len(sat) / len(g))
        r[mod + "_n_sat"] = len(sat)
        vals = sorted(VI[v] for v in sat[mod])
        r[mod + "_median_min_v"] = ("v%g" % pd.Series(vals).median()) if vals else "—"
        r[mod + "_at_v0"] = int((g[mod] == "v0").sum())
    tier_rows.append(r)
tt = pd.DataFrame(tier_rows); tt.to_csv(os.path.join(OUT_T, "tier_summary.csv"), index=False)
S["tier_summary"] = tier_rows

# 3. cumulative satisfaction curve
curve = {}
for mod in MODELS:
    curve[mod] = [round(100 * sum((mv[mod] != "never") & (mv[mod].map(lambda v: VI.get(v, 99)) <= i)) / len(mv), 1) for i in range(6)]
S["curve_pct"] = curve
pd.DataFrame(curve, index=V).to_csv(os.path.join(OUT_T, "cumulative_satisfaction.csv"))
# marginal gains: CQs first satisfied at version k, plus conditional hit rate among CQs still open at k
marg = []
for mod in MODELS:
    for i, v in enumerate(V):
        tried = df[(df.model == mod) & (df.ontology_version == v)]
        newly = int((mv[mod] == v).sum())
        marg.append({"model": mod, "version": v, "layer_added": ["none", "L0 vocabulary", "L1 taxonomy", "L2 properties", "L3 axioms", "L4 instances"][i],
                     "cqs_attempted": len(tried), "newly_satisfied": newly,
                     "hit_rate_pct": round(100 * newly / len(tried), 1) if len(tried) else None,
                     "mean_prompt_tokens": round(tried.prompt_tokens.mean()) if len(tried) else None})
mg = pd.DataFrame(marg); mg.to_csv(os.path.join(OUT_T, "marginal_gains.csv"), index=False)
S["marginal"] = marg

# 4. latency vs prompt tokens
lat = df.groupby(["model", "ontology_version"]).agg(n=("latency_s", "size"), median_latency_s=("latency_s", "median"),
        mean_prompt_tokens=("prompt_tokens", "mean")).reset_index()
lat.to_csv(os.path.join(OUT_T, "latency_by_version.csv"), index=False)
S["latency"] = lat.round(2).to_dict("records")
S["latency_total_s"] = df.groupby("model").latency_s.sum().round(1).to_dict()
S["answer_chars_median"] = df.assign(c=df.answer.str.len()).groupby("model").c.median().to_dict()

# 5. judge vs rule disagreements
dis = df[df.notes.fillna("").str.contains("disagree")]
dis[["model", "cq_id", "ontology_version", "score_0_2", "satisfied", "judge", "notes", "judge_rationale"]].to_csv(
    os.path.join(OUT_T, "judge_rule_disagreements.csv"), index=False)
jr = df[df.judge.str.startswith("rule+")]
S["judge"] = {"rows_judged": int(df.judge.ne("rule").sum()), "rows_rule_plus_judge": len(jr),
              "rows_judge_only": int((df.judge == "mistral-small3.2:24b").sum()),
              "disagreements": len(dis), "disagreement_detail": dis[["model", "cq_id", "ontology_version", "notes"]].to_dict("records")}

# 6. regressions: score dropped at a higher version
reg = []
for (mod, cq), g in df.sort_values("vi").groupby(["model", "cq_id"]):
    sc = g.score_0_2.tolist(); vs = g.ontology_version.tolist()
    best = -1; bestv = None
    for s, v in zip(sc, vs):
        if s < best:
            reg.append({"model": mod, "cq_id": cq, "from_version": bestv, "from_score": best, "to_version": v, "to_score": s})
        if s > best: best, bestv = s, v
regdf = pd.DataFrame(reg); regdf.to_csv(os.path.join(OUT_T, "regressions.csv"), index=False)
S["regressions"] = {"n_rows": len(regdf), "n_model_cq": int(regdf.groupby(["model", "cq_id"]).ngroups) if len(regdf) else 0,
                    "by_model": regdf.groupby("model").size().to_dict() if len(regdf) else {}}
# score distribution
S["score_dist"] = df.groupby(["model", "score_0_2"]).size().unstack(fill_value=0).to_dict("index")

# 7. never-satisfied: final answers per version
nev = []
for mod in MODELS:
    for cq in mv[mv[mod] == "never"].cq_id:
        g = df[(df.model == mod) & (df.cq_id == cq)].sort_values("vi")
        for _, r in g.iterrows():
            fl = re.search(r"FINAL ANSWER:\s*(.*)", str(r.answer))
            nev.append({"model": mod, "cq_id": cq, "version": r.ontology_version, "score": r.score_0_2,
                        "final_answer": (fl.group(1).strip() if fl else "(no FINAL ANSWER line)")[:200],
                        "gold": cqmeta[cq]["gold_answer"][:200]})
pd.DataFrame(nev).to_csv(os.path.join(OUT_T, "never_satisfied_final_answers.csv"), index=False)
S["never"] = {mod: mv[mv[mod] == "never"].cq_id.tolist() for mod in MODELS}
S["both_never"] = mv[(mv["gemma3-4b"] == "never") & (mv["gemma3-27b"] == "never")].cq_id.tolist()
S["vs_design"] = {mod: mv[mod + "_vs_design"].value_counts().to_dict() for mod in MODELS}
S["before_design"] = {mod: mv[mv[mod + "_vs_design"] == "before designed"][["cq_id", mod, "designed_min_version"]].to_dict("records") for mod in MODELS}
S["no_final_line"] = df[~df.answer.fillna("").str.contains("FINAL ANSWER")].groupby("model").size().to_dict()
S["attempts"] = df.groupby("model").size().to_dict()
json.dump(S, open(os.path.join(ROOT, "analysis", "summary.json"), "w"), indent=1, default=str)

# ---------------- figures ----------------
col = {"gemma3-4b": "#1f77b4", "gemma3-27b": "#d62728"}
plt.figure(figsize=(6.4, 4))
for mod in MODELS:
    plt.plot(V, curve[mod], marker="o", color=col[mod], label=mod)
    for x, y in zip(V, curve[mod]): plt.annotate(f"{y:.0f}%", (x, y), textcoords="offset points", xytext=(0, 6), ha="center", fontsize=8)
plt.ylim(0, 100); plt.ylabel("% of 25 CQs satisfied (cumulative)")
plt.xlabel("ontology version (v0 none → v5 = L0–L4)")
plt.title("RQ2 satisfaction curve, rq2-20261120"); plt.legend(); plt.grid(alpha=.3); plt.tight_layout()
plt.savefig(os.path.join(OUT_F, "satisfaction_curve.png"), dpi=150); plt.close()

import numpy as np
fig, ax = plt.subplots(figsize=(7.5, 3.2))
order = ["v0", "v1", "v2", "v3", "v4", "v5", "never"]
mat = np.array([[order.index(v) for v in mv[m]] for m in MODELS])
cmap = matplotlib.colors.ListedColormap(["#1a9850", "#66bd63", "#a6d96a", "#fee08b", "#fdae61", "#f46d43", "#555555"])
ax.imshow(mat, cmap=cmap, vmin=-.5, vmax=6.5, aspect="auto")
for i in range(2):
    for j in range(len(mv)):
        ax.text(j, i, order[mat[i, j]].replace("never", "✗"), ha="center", va="center", fontsize=7, color="white" if mat[i, j] == 6 else "black")
ax.set_yticks([0, 1]); ax.set_yticklabels(MODELS)
ax.set_xticks(range(len(mv))); ax.set_xticklabels([c.replace("CQ-", "") for c in mv.cq_id], rotation=90, fontsize=7)
for b in [4.5, 9.5, 14.5, 19.5]: ax.axvline(b, color="k", lw=1)
ax.set_title("Minimum ontology version that satisfied each CQ (✗ = never, even at v5)")
plt.tight_layout(); plt.savefig(os.path.join(OUT_F, "min_version_heatmap.png"), dpi=150); plt.close()

plt.figure(figsize=(6.4, 4))
for mod in MODELS:
    g = df[df.model == mod]
    plt.scatter(g.prompt_tokens, g.latency_s, s=14, alpha=.6, color=col[mod], label=mod)
plt.xlabel("prompt tokens (Ollama prompt_eval_count)"); plt.ylabel("latency per attempt (s)")
plt.title("Latency vs prompt size"); plt.legend(); plt.grid(alpha=.3); plt.tight_layout()
plt.savefig(os.path.join(OUT_F, "latency_vs_tokens.png"), dpi=150); plt.close()
print(json.dumps(S, indent=1, default=str))

# ---------------- sensitivity: lenient re-score of rows with no FINAL ANSWER line ----------------
import importlib.util
spec = importlib.util.spec_from_file_location("runner", os.path.join(ROOT, "client", "run_rq2.py"))
runner = importlib.util.module_from_spec(spec); spec.loader.exec_module(runner)
len_rows = []
for _, r in df.iterrows():
    ans = str(r.answer)
    if runner.final_answer_line(ans) is None and cqmeta[r.cq_id]["auto_check"]["type"] != "judge_only":
        last = [l for l in ans.strip().splitlines() if l.strip()]
        alt = "FINAL ANSWER: " + (last[-1] if last else "")
        ok = runner.auto_check(cqmeta[r.cq_id]["auto_check"], alt)
        len_rows.append({"model": r.model, "cq_id": r.cq_id, "version": r.ontology_version, "last_line": alt[14:][:120], "would_pass_rule": ok,
                         "judge_required": cqmeta[r.cq_id].get("judge_required", False)})
ld = pd.DataFrame(len_rows); ld.to_csv(os.path.join(OUT_T, "no_final_line_lenient_rescore.csv"), index=False)
S["no_final_line_lenient"] = {"rows": len(ld), "would_pass": ld[ld.would_pass_rule][["model", "cq_id", "version", "judge_required"]].to_dict("records")}

# ---------------- determinism: pilot1 vs full run on overlapping attempts ----------------
pil = pd.read_csv(os.path.join(ROOT, "results", "pilot1", "results.csv"))
mg2 = pil.merge(df, on=["model", "cq_id", "ontology_version"], suffixes=("_p", "_f"))
S["pilot_overlap"] = {"pilot_rows": len(pil), "overlap": len(mg2), "identical_answers": int((mg2.answer_p == mg2.answer_f).sum()),
                      "same_score": int((mg2.score_0_2_p == mg2.score_0_2_f).sum())}
json.dump(S, open(os.path.join(ROOT, "analysis", "summary.json"), "w"), indent=1, default=str)
print(json.dumps({k: S[k] for k in ["no_final_line_lenient", "pilot_overlap"]}, indent=1, default=str))
print(ld.to_string())
