#!/usr/bin/env python3
"""BOX-SIDE SMT certification (Z3) of the gold answers that are constraint problems.

It proves, for the XRDBL fact base, that the certified answer is the UNIQUE solution (enumerate all models,
add a blocking clause after each), and proves the universal qualitative claim behind CQ-T2-05.
Facts are read from the graph by SPARQL (rdflib), not typed in by hand.

  /workspace/sdle/venv-ws/bin/python verify/certify_smt.py       (needs rdflib + z3-solver)
"""
import json
import pathlib
import sys

from rdflib import Graph
from z3 import And, Bool, Not, Or, Real, RealVal, Solver, sat, unsat

ROOT = pathlib.Path(__file__).resolve().parents[1]
P = "PREFIX : <https://w3id.org/sdle/xrdbl#> PREFIX skos: <http://www.w3.org/2004/02/skos/core#> PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#> "


def main():
    g = Graph()
    g.parse(str(ROOT / "ontology" / "xrdbl_full.ttl"), format="turtle")
    q = lambda s: list(g.query(P + s))
    loc = lambda x: str(x).split("#")[-1]
    report = {}

    def all_solutions(names, constraint_for):
        """names: candidate ids; constraint_for(name) -> z3 Bool expressing 'name satisfies all requirements'."""
        pick = {n: Bool("pick_" + n) for n in names}
        s = Solver()
        for n in names:
            s.add(pick[n] == constraint_for(n))
        s.add(Or([pick[n] for n in names]))
        sols = []
        while s.check() == sat:
            m = s.model()
            chosen = sorted(n for n in names if m.evaluate(pick[n], model_completion=True))
            sols.append(chosen)
            s.add(Or([pick[n] != m.evaluate(pick[n], model_completion=True) for n in names]))
        return sols

    bl = sorted(loc(r[0]) for r in q("SELECT ?b WHERE { ?b a :Beamline }"))
    val = lambda b, p: [float(r[0]) for r in q("SELECT ?v WHERE { :%s %s ?v }" % (b, p))]

    # CQ-T5-04: pressure >= 30 GPa, beam <= 5 um both ways, maxEnergy >= 30 keV
    def t504(b):
        pmax = max([float(r[0]) for r in q("SELECT ?p WHERE { :%s :hasSampleEnvironment/:maxPressure ?p }" % b)] or [0.0])
        return And(RealVal(pmax) >= 30, RealVal(val(b, ":beamSizeH")[0]) <= 5, RealVal(val(b, ":beamSizeV")[0]) <= 5,
                   RealVal(val(b, ":maxEnergy")[0]) >= 30)
    report["CQ-T5-04"] = all_solutions(bl, t504)

    # CQ-T4-04: defined class HighEnergyBeamline (maxEnergy >= 40.0, inclusive)
    report["CQ-T4-04"] = all_solutions(bl, lambda b: RealVal(val(b, ":maxEnergy")[0]) >= 40)

    # CQ-T5-01: supports total scattering (via skos:broader*) and has an environment whose range contains 1500 K
    def t501(b):
        ts = bool(g.query(P + "ASK { :%s :supportsTechnique/skos:broader* :TotalScattering }" % b).askAnswer)
        envs = q("SELECT ?lo ?hi WHERE { :%s :hasSampleEnvironment ?e . ?e :minTemperature ?lo ; :maxTemperature ?hi }" % b)
        return And(ts, Or([And(RealVal(float(lo)) <= 1500, RealVal(float(hi)) >= 1500) for lo, hi in envs] or [False]))
    report["CQ-T5-01"] = all_solutions(bl, t501)

    # CQ-T5-02: which B04 environment heats 300 K -> 1200 K in < 10 min at its max rate (exact rational arithmetic)
    envs = [(loc(r[0]), float(r[1]), float(r[2]), float(r[3])) for r in
            q("SELECT ?e ?lo ?hi ?rate WHERE { :B04 :hasSampleEnvironment ?e . ?e :minTemperature ?lo ; :maxTemperature ?hi ; :maxHeatingRate ?rate }")]
    report["CQ-T5-02"] = all_solutions([e[0] for e in envs], lambda n: next(
        And(RealVal(lo) <= 300, RealVal(hi) >= 1200, RealVal(900) / RealVal(rate) < 10) for e, lo, hi, rate in envs if e == n))

    # CQ-T2-05: for every d > 0 with both reflections present, theta(Cu) > theta(Mo)  <=>  lambda_Cu/(2d) > lambda_Mo/(2d)
    lcu = float(q("SELECT ?w WHERE { :CuKalpha1 :wavelength ?w }")[0][0]); lmo = float(q("SELECT ?w WHERE { :MoKalpha1 :wavelength ?w }")[0][0])
    d = Real("d")
    s = Solver()
    s.add(d > 0, RealVal(lcu) / (2 * d) <= 1, Not(RealVal(lcu) / (2 * d) > RealVal(lmo) / (2 * d)))
    report["CQ-T2-05"] = "PROVED (negation unsat): sin(theta_Cu) > sin(theta_Mo) for all d>0; sin monotone on [0,90deg]" if s.check() == unsat else "NOT PROVED"

    facts = json.loads((ROOT / "inputs" / "formal_facts.json").read_text())["cqs"]
    ok = True
    for cid, sols in report.items():
        if isinstance(sols, list):
            exp = sorted(facts[cid]["expect"]) if facts[cid]["kind"] == "set" else None
            uniq = len(sols) == 1
            line = "%s: solutions=%s unique=%s" % (cid, sols, uniq)
            if exp is not None:
                line += " matches certified=%s" % (sols == [exp])
                ok = ok and sols == [exp]
            print(line)
        else:
            print("%s: %s" % (cid, sols))
            ok = ok and sols.startswith("PROVED")
    print("SMT certification:", "ALL OK" if ok else "PROBLEM")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
