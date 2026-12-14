#!/usr/bin/env python3
"""BOX-SIDE: derive a CERTIFIED answer spec for every CQ directly from the XRDBL graph (rdflib + SPARQL 1.1
property paths + exact arithmetic), independently of the hand-written gold text in cqs.yaml, and write
inputs/formal_facts.json for the stdlib verifier (verify/formal.py) that also runs on Pioneer.

Then it cross-checks each certified answer against cqs.yaml's gold/auto_check and fails loudly on mismatch.

  /workspace/sdle/venv-ws/bin/python verify/build_facts.py      (needs rdflib + pyyaml)
"""
import hashlib
import json
import math
import pathlib
import sys

import yaml
from rdflib import Graph

ROOT = pathlib.Path(__file__).resolve().parents[1]
ONT = ROOT / "ontology"
PFX = """PREFIX : <https://w3id.org/sdle/xrdbl#>
PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>
PREFIX owl: <http://www.w3.org/2002/07/owl#>
PREFIX skos: <http://www.w3.org/2004/02/skos/core#>
PREFIX prov: <http://www.w3.org/ns/prov#>
"""
HC = 12.398   # keV*Å, the XRDBL L3 EnergyWavelengthRelation constant


def local(x):
    return str(x).split("#")[-1]


def main():
    g = Graph()
    ttl = (ONT / "xrdbl_full.ttl").read_bytes()
    g.parse(data=ttl.decode("utf-8"), format="turtle")

    def q(sparql):
        return list(g.query(PFX + sparql))

    def one(sparql):
        rows = q(sparql)
        assert len(rows) == 1, (sparql, rows)
        return rows[0]

    def num(sparql):
        return float(one(sparql)[0])

    classes = sorted({local(r[0]) for r in q("SELECT ?c WHERE { ?c a owl:Class . FILTER(isIRI(?c)) }")})
    beamlines = sorted(local(r[0]) for r in q("SELECT ?b WHERE { ?b a :Beamline }"))
    props = sorted({local(r[0]) for r in q("SELECT ?p WHERE { { ?p a owl:ObjectProperty } UNION { ?p a owl:DatatypeProperty } }")})
    devices = sorted({local(r[0]) for r in q("SELECT ?d WHERE { ?b :hasDetector|:hasSampleEnvironment|:hasSource|:hasMonochromator|:hasOptic|:hasMotor ?d }")})
    mnemonics = sorted(str(r[0]) for r in q("SELECT ?m WHERE { ?x :mnemonic ?m }"))
    F = {}

    # ---------- tier 1
    lab = one('SELECT ?l WHERE { ?c skos:altLabel "CRL" ; skos:prefLabel ?l }')[0]
    F["CQ-T1-01"] = {"kind": "lexical", "expect": str(lab), "derivation": "SKOS: ?c skos:altLabel 'CRL' ; skos:prefLabel ?l"}
    F["CQ-T1-02"] = {"kind": "not_verifiable", "why": "free-text definition; meaning equivalence is not mechanically decidable (judge only)"}
    sup = [local(r[0]) for r in q("SELECT ?s WHERE { :LaueMonochromator rdfs:subClassOf ?s . FILTER(isIRI(?s)) }")]
    F["CQ-T1-03"] = {"kind": "set", "expect": sup, "universe": "classes", "derivation": "SPARQL :LaueMonochromator rdfs:subClassOf ?s (asserted, direct)"}
    F["CQ-T1-04"] = {"kind": "numeric", "values": [num("SELECT ?w WHERE { :CuKalpha1 :wavelength ?w }")], "dim": "length_A",
                     "tol_rel": 0.0002, "derivation": "L3 :CuKalpha1 :wavelength (Å)"}
    F["CQ-T1-05"] = {"kind": "numeric", "values": [num("SELECT ?e WHERE { ?b rdfs:label 'P02' ; :maxEnergy ?e }")], "dim": "energy_keV",
                     "tol_abs": 0.01, "derivation": "L4 :P02 :maxEnergy (keV)"}
    # ---------- tier 2
    src = [local(r[0]) for r in q("SELECT ?t WHERE { :I15 :hasSource ?s . ?s a ?t }")]
    F["CQ-T2-01"] = {"kind": "set", "expect": src, "universe": ["Wiggler", "Undulator", "BendingMagnet", "SealedTube", "InsertionDevice"],
                     "ignore": ["InsertionDevice"], "derivation": "SPARQL :I15 :hasSource/rdf:type"}
    mn = [str(r[0]) for r in q("SELECT ?m WHERE { :B04 :hasMotor ?x . ?x rdfs:label 'sample stage vertical translation' ; :mnemonic ?m }")]
    F["CQ-T2-02"] = {"kind": "set", "expect": mn, "universe": "mnemonics", "derivation": "SPARQL :B04 :hasMotor ?x (label vertical translation) :mnemonic"}
    subs = sorted(local(r[0]) for r in q("SELECT ?c WHERE { ?c rdfs:subClassOf+ :Monochromator }"))
    F["CQ-T2-03"] = {"kind": "set", "expect": subs, "universe": "classes", "ignore": ["Monochromator"],
                     "derivation": "SPARQL property path ?c rdfs:subClassOf+ :Monochromator (transitive closure)"}
    p = one("SELECT ?p WHERE { ?p rdfs:domain :Measurement ; rdfs:range :SampleEnvironment }")[0]
    F["CQ-T2-04"] = {"kind": "set", "expect": [local(p), "Measurement", "SampleEnvironment"], "universe": "props+classes",
                     "derivation": "SPARQL ?p rdfs:domain :Measurement ; rdfs:range :SampleEnvironment"}
    wcu = num("SELECT ?w WHERE { :CuKalpha1 :wavelength ?w }"); wmo = num("SELECT ?w WHERE { :MoKalpha1 :wavelength ?w }")
    F["CQ-T2-05"] = {"kind": "choice", "expect": "Cu" if wcu > wmo else "Mo",
                     "options": {"Cu": ["\\bCu\\b", "copper"], "Mo": ["\\bMo\\b", "molybdenum"]},
                     "derivation": "Bragg: sin(theta)=lambda/(2d) is increasing in lambda for fixed d>0; lambda(Cu)=%.4f > lambda(Mo)=%.4f (Z3-certified in verify/certify_smt.py)" % (wcu, wmo)}
    # ---------- tier 3
    F["CQ-T3-01"] = {"kind": "numeric", "values": [HC / 30.0], "dim": "length_A", "tol_rel": 0.005,
                     "chain": {"lambda_A": HC / 30.0, "E_keV": 30.0}, "derivation": "lambda = 12.398/E"}
    F["CQ-T3-02"] = {"kind": "numeric", "values": [num("SELECT ?e WHERE { :I09 :atFacility/:hasStorageRing/:ringEnergy ?e }")],
                     "dim": "energy_GeV", "tol_abs": 0.01, "derivation": "SPARQL path :I09 :atFacility/:hasStorageRing/:ringEnergy"}
    e1 = num("SELECT ?e WHERE { :M001 :photonEnergy ?e }")
    F["CQ-T3-03"] = {"kind": "numeric", "values": [HC / e1], "dim": "length_A", "tol_rel": 0.005,
                     "chain": {"E_keV": e1, "lambda_A": HC / e1}, "derivation": "M001 photonEnergy -> lambda = 12.398/E"}
    det = [local(r[0]) for r in q("SELECT DISTINCT ?d WHERE { :DS001_pdf prov:wasDerivedFrom* ?r . ?r a :RawDataset ; prov:wasGeneratedBy/:usedDetector ?d }")]
    dtype = [local(r[0]) for r in q("SELECT ?t WHERE { :%s a ?t }" % det[0])]
    F["CQ-T3-04"] = {"kind": "set", "expect": det, "universe": "devices", "type_expect": dtype,
                     "type_patterns": {"FlatPanelDetector": ["flat[- ]?panel"]},
                     "derivation": "property chain recordedBy = wasGeneratedBy o usedDetector, closed over wasDerivedFrom*"}
    pc = sorted({local(r[0]) for r in q("SELECT ?b WHERE { ?b a :Beamline ; :hasDetector ?d . ?d a/rdfs:subClassOf* :PhotonCountingDetector }")})
    F["CQ-T3-05"] = {"kind": "set", "expect": pc, "universe": "beamlines", "derivation": "?b :hasDetector ?d . ?d a/rdfs:subClassOf* :PhotonCountingDetector"}
    # ---------- tier 4
    lam = HC / 22.0; d220 = 4.050 / math.sqrt(8); th = math.degrees(math.asin(lam / (2 * d220)))
    F["CQ-T4-01"] = {"kind": "numeric", "values": [2 * th], "dim": "angle_deg", "tol_abs": 0.1,
                     "chain": {"lambda_A": lam, "d_A": d220, "theta_deg": th, "two_theta_deg": 2 * th, "E_keV": 22.0},
                     "derivation": "lambda=12.398/E; d=a/sqrt(h2+k2+l2); 2theta=2 asin(lambda/2d)"}
    wl = num("SELECT ?w WHERE { :M005 :performedAt/:hasSource/:emitsLine/:wavelength ?w }")
    a = num("SELECT ?a WHERE { :M005 :onSample/:latticeParameter ?a }")
    d200 = a / 2.0; th = math.degrees(math.asin(wl / (2 * d200)))
    F["CQ-T4-02"] = {"kind": "numeric", "values": [2 * th], "dim": "angle_deg", "tol_abs": 0.1,
                     "chain": {"lambda_A": wl, "d_A": d200, "theta_deg": th, "two_theta_deg": 2 * th},
                     "derivation": "SPARQL :M005 :performedAt/:hasSource/:emitsLine/:wavelength ; :onSample/:latticeParameter; Bragg"}
    pd = sorted({local(r[0]) for r in q("SELECT ?b WHERE { ?b a :Beamline ; :supportsTechnique/skos:broader* :PowderDiffraction }")})
    F["CQ-T4-03"] = {"kind": "set", "expect": pd, "universe": "beamlines",
                     "derivation": "property chain supportsTechnique o skos:broader => ?b :supportsTechnique/skos:broader* :PowderDiffraction"}
    he = sorted({local(r[0]) for r in q("SELECT ?b WHERE { ?b a :Beamline ; :maxEnergy ?e . FILTER(?e >= 40.0) }")})
    F["CQ-T4-04"] = {"kind": "set", "expect": he, "universe": "beamlines", "derivation": "defined class: Beamline and maxEnergy some decimal[>= 40.0]"}
    dsi = num("SELECT ?d WHERE { :B04 :hasMonochromator/:usesReflection/:dSpacing ?d }")
    lam = HC / 10.0; th = math.degrees(math.asin(lam / (2 * dsi)))
    F["CQ-T4-05"] = {"kind": "numeric", "values": [th], "dim": "angle_deg", "tol_abs": 0.06,
                     "chain": {"lambda_A": lam, "d_A": dsi, "theta_deg": th, "E_keV": 10.0},
                     "derivation": "SPARQL :B04 :hasMonochromator/:usesReflection/:dSpacing; theta=asin(lambda/2d)"}
    # ---------- tier 5
    rows = q("""SELECT ?b ?env WHERE { ?b a :Beamline ; :supportsTechnique/skos:broader* :TotalScattering ;
               :hasSampleEnvironment ?env . ?env :minTemperature ?lo ; :maxTemperature ?hi . FILTER(?lo <= 1500 && ?hi >= 1500) }""")
    F["CQ-T5-01"] = {"kind": "set", "expect": sorted({local(r[0]) for r in rows}), "universe": "beamlines",
                     "also_require": [["furnace", "P02_Furnace"]], "envs": sorted(local(r[1]) for r in rows),
                     "derivation": "planning: supports TotalScattering AND env range contains 1500 K (Z3-certified unique)"}
    rows = q("""SELECT ?env ?rate ?hi ?lo WHERE { :B04 :hasSampleEnvironment ?env . ?env :maxHeatingRate ?rate ; :maxTemperature ?hi ; :minTemperature ?lo }""")
    ok = [(local(r[0]), 900.0 / float(r[1])) for r in rows if float(r[2]) >= 1200 and float(r[3]) <= 300 and 900.0 / float(r[1]) < 10]
    assert len(ok) == 1, ok
    F["CQ-T5-02"] = {"kind": "composite", "parts": [
        {"kind": "regex", "patterns": ["\\byes\\b"], "what": "feasibility yes"},
        {"kind": "regex", "patterns": ["blower", "hot[- ]air"], "what": "device %s" % ok[0][0]},
        {"kind": "numeric", "values": [ok[0][1]], "dim": "time_min", "tol_abs": 0.05, "what": "duration"}],
        "derivation": "planning over B04 environments: maxT>=1200, minT<=300, 900 K / maxHeatingRate < 10 min -> %s %.2f min" % ok[0]}
    qreq = num("SELECT ?q WHERE { :TotalScattering :minQmax ?q }")
    qv = {}
    for bl in ("P07", "P02"):
        emax = num("SELECT ?e WHERE { :%s :maxEnergy ?e }" % bl); tt = num("SELECT ?t WHERE { :%s :max2Theta ?t }" % bl)
        qv[bl] = 4 * math.pi * math.sin(math.radians(tt / 2)) / (HC / emax)
    F["CQ-T5-03"] = {"kind": "numeric", "values": [qv["P07"], qv["P02"]], "dim": "invlength_A", "tol_rel": 0.012,
                     "meets": {k: v >= qreq for k, v in qv.items()}, "qmin": qreq,
                     "derivation": "Qmax = 4 pi sin(max2Theta/2) / (12.398/maxEnergy); requirement minQmax=%.1f" % qreq}
    rows = q("""SELECT DISTINCT ?b WHERE { ?b a :Beamline ; :beamSizeH ?h ; :beamSizeV ?v ; :maxEnergy ?e ; :hasSampleEnvironment ?c .
               ?c :maxPressure ?p . FILTER(?p >= 30 && ?h <= 5 && ?v <= 5 && ?e >= 30) }""")
    F["CQ-T5-04"] = {"kind": "set", "expect": sorted(local(r[0]) for r in rows), "universe": "beamlines",
                     "derivation": "planning: pressure>=30 GPa, beam<=5x5 um, maxEnergy>=30 keV (Z3-certified unique)"}
    px = num("SELECT ?p WHERE { :B04_Pix :pixelSize ?p }"); nh = num("SELECT ?p WHERE { :B04_Pix :pixelsH ?p }"); nv = num("SELECT ?p WHERE { :B04_Pix :pixelsV ?p }")
    r_mm = min(nh, nv) * px / 1000.0 / 2; lam = HC / 12.0; tt = 2 * math.degrees(math.asin(lam / 3.0))
    L = r_mm / math.tan(math.radians(tt))
    F["CQ-T5-05"] = {"kind": "numeric", "values": [L], "dim": "length_mm", "tol_rel": 0.02,
                     "chain": {"lambda_A": lam, "two_theta_deg": tt, "theta_deg": tt / 2, "d_A": 1.5, "E_keV": 12.0},
                     "derivation": "r = min(pixels)*pixelSize/2; 2theta = 2 asin(lambda/2d); L = r/tan(2theta)"}

    # ---------- cross-check against cqs.yaml (independent derivations must agree with the gold)
    cqs = {c["id"]: c for c in yaml.safe_load((ONT / "cqs.yaml").read_text())["cqs"]}
    problems = []
    for cid, f in F.items():
        ac = cqs[cid]["auto_check"]
        if f["kind"] == "numeric" and ac["type"] == "numeric":
            for v, spec in zip(f["values"], ac["values"]):
                tol = spec.get("tol_abs", abs(spec["value"]) * spec.get("tol_rel", 0))
                if abs(v - spec["value"]) > tol:
                    problems.append("%s certified %.5f vs gold %.5f" % (cid, v, spec["value"]))
        if f["kind"] == "set":
            gold = cqs[cid]["gold"]["answer"]
            for e in f["expect"]:
                if e.lower().replace("_", "") not in gold.lower().replace(" ", "").replace("_", "").replace("-", ""):
                    problems.append("%s certified member %s not in gold text" % (cid, e))
    universes = {"classes": classes, "beamlines": beamlines, "devices": devices, "mnemonics": mnemonics,
                 "props+classes": props + classes}
    out = {"generated_by": "verify/build_facts.py", "ontology_sha256": hashlib.sha256(ttl).hexdigest(),
           "hc_keV_A": HC, "universes": universes, "cqs": F, "crosscheck_problems": problems}
    (ROOT / "inputs" / "formal_facts.json").write_text(json.dumps(out, indent=1) + "\n")
    print("wrote inputs/formal_facts.json: %d CQs; kinds %s" % (len(F), sorted({f["kind"] for f in F.values()})))
    print("cross-check vs cqs.yaml gold:", "OK" if not problems else problems)
    for cid in sorted(F):
        f = F[cid]
        print(cid, f["kind"], f.get("expect", f.get("values", "")))
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
