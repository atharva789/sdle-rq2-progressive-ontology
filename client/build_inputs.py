#!/usr/bin/env python3
"""Box-side: compile ontology/cqs.yaml + ontology/slices/* into inputs/run_inputs.json
so the cluster runner needs only the Python stdlib (no pyyaml). Needs pyyaml here only.
Usage: python client/build_inputs.py   (from the repo root)"""
import hashlib, json, pathlib
import yaml
root = pathlib.Path(__file__).resolve().parents[1]
ont = root / "ontology"
cq_bytes = (ont / "cqs.yaml").read_bytes()
cqs = yaml.safe_load(cq_bytes)
man = json.loads((ont / "slices" / "manifest.json").read_text())
versions = []
for v in man["versions"]:
    text = (ont / v["file"]).read_text(encoding="utf-8")
    h = hashlib.sha256(text.encode("utf-8")).hexdigest()
    assert h == v["sha256"], "slice hash mismatch for %s" % v["file"]
    versions.append({k: v[k] for k in ("ontology_version", "ontology_version_id", "layers", "sha256", "tokens_est", "chars")} | {"text": text})
out = []
for c in cqs["cqs"]:
    out.append({"id": c["id"], "tier": int(c["tier"]), "question": c["question"],
                "gold_answer": c["gold"]["answer"], "rubric": {str(k): v for k, v in c["rubric"].items()},
                "auto_check": c["auto_check"], "judge_required": bool(c.get("judge_required", False)),
                "min_version": c.get("min_version")})
out.sort(key=lambda c: (c["tier"], c["id"]))
doc = {"generated_by": "client/build_inputs.py", "cq_set_version": cqs["meta"]["cq_set_version"],
       "ontology_version": man["ontology_version"], "cqs_sha256": hashlib.sha256(cq_bytes).hexdigest(),
       "rubric_scores": {str(k): v for k, v in cqs["meta"]["judging"]["scores"].items()},
       "versions": versions, "cqs": out}
p = root / "inputs" / "run_inputs.json"
p.write_text(json.dumps(doc, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
print("wrote %s: %d CQs, %d versions" % (p, len(out), len(versions)))
