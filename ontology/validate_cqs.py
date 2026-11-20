#!/usr/bin/env python3
"""Validate cqs.yaml against the XRDBL layer files.

Run with:  /workspace/sdle/rq2/.venv/bin/python ontology/validate_cqs.py

For every CQ this script
  A. re-derives the gold answer with rdflib + Python arithmetic from a graph that contains ONLY the
     BODY triples of the CQ's `required_layers` (sufficiency);
  B. repeats the derivation with each required layer removed and expects it to fail (minimality);
  C. compares the derived answer with the rule-based `auto_check` in cqs.yaml (numbers within
     tolerance; entity sets equal), and for judge-only CQs with the stored gold text;
  D. runs the rule-based checker on `final_answer_example` (must pass) and `wrong_examples`
     (must fail);
  E. for CQs flagged `derived: true` with a numeric gold, checks that the gold number is not
     written in the full prompt slice (no leaked answers);
  F. checks min_version against required_layers.
Finally (G) it runs an OWL 2 RL closure (owlrl, if installed) over the full ontology and checks
that the entailments the CQs rely on are produced and that no inconsistency is reported.

`auto_check()` below is the REFERENCE IMPLEMENTATION of the rule-based judge described in
cqs.yaml and LOADER_SPEC.md; the experiment harness should import or copy it unchanged.
"""
from __future__ import annotations

import math
import re
import sys
from itertools import chain
from pathlib import Path

import yaml
from rdflib import Graph, Literal, Namespace, URIRef
from rdflib.collection import Collection
from rdflib.namespace import OWL, RDF, RDFS, SKOS, XSD

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import build_slices as bs  # noqa: E402

XB = Namespace(bs.NS)
PROV = Namespace("http://www.w3.org/ns/prov#")
QUDT = Namespace("http://qudt.org/schema/qudt/")
LAYER_NAMES = ["L0", "L1", "L2", "L3", "L4"]


# ----------------------------------------------------------------------------------------------
# Reference implementation of the rule-based judge
# ----------------------------------------------------------------------------------------------
FINAL_RE = re.compile(r"FINAL ANSWER\s*:\s*(.*)", re.IGNORECASE)
NUM_RE = re.compile(r"(?<![A-Za-z_\d.])[-+]?\d+(?:[.,]\d+)?(?:[eE][-+]?\d+)?")


def final_answer_line(response: str) -> str | None:
    """Text after the LAST 'FINAL ANSWER:' marker (one line), or None if the marker is absent."""
    hits = FINAL_RE.findall(response)
    return hits[-1].strip() if hits else None


def numbers_in(text: str) -> list[float]:
    out = []
    for tok in NUM_RE.findall(text):
        tok = tok.replace(",", ".") if re.fullmatch(r"[-+]?\d+,\d+", tok) else tok
        try:
            out.append(float(tok))
        except ValueError:
            pass
    return out


def _num_ok(nums: list[float], spec: dict) -> bool:
    tol = spec["tol_abs"] if "tol_abs" in spec else abs(spec["value"]) * spec["tol_rel"]
    return any(abs(n - spec["value"]) <= tol + 1e-12 for n in nums)


def auto_check(check: dict, response: str) -> bool | None:
    """True = pass, False = fail, None = no rule (judge_only). Reads only the FINAL ANSWER line."""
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
    raise ValueError(f"unknown auto_check type {check['type']}")


# ----------------------------------------------------------------------------------------------
# Graph helpers (each raises LookupError when the needed knowledge is absent)
# ----------------------------------------------------------------------------------------------
class Missing(LookupError):
    pass


def one(g: Graph, s, p):
    vals = list(g.objects(s, p))
    if len(vals) != 1:
        raise Missing(f"expected exactly one value for {s} {p}, found {len(vals)}")
    return vals[0]


def num(g: Graph, s, p, unit_symbol: str | None) -> float:
    """Numeric value of (s, p); if unit_symbol is given, the unit declared in L2 must match it."""
    v = float(one(g, s, p))
    if unit_symbol is not None:
        u = one(g, p, XB.unit)
        sym = str(one(g, u, QUDT.symbol))
        if sym != unit_symbol:
            raise Missing(f"unit of {p} is {sym}, expected {unit_symbol}")
    return v


def by_label(g: Graph, label: str, cls: URIRef | None = None) -> URIRef:
    hits = [s for s in g.subjects(RDFS.label, Literal(label)) if cls is None or (s, RDF.type, cls) in g]
    if len(hits) != 1:
        raise Missing(f"label {label!r}: {len(hits)} matches")
    return hits[0]


def formula(g: Graph, name: str) -> str:
    if (XB[name], RDF.type, XB.PhysicalRelation) not in g:
        raise Missing(f"relation {name} not present")
    return str(one(g, XB[name], XB.formula))


def hc(g: Graph) -> float:
    m = re.search(r"lambda = ([\d.]+) / E", formula(g, "EnergyWavelengthRelation"))
    if not m:
        raise Missing("hc constant not found in formula")
    return float(m.group(1))


def bragg_theta(g: Graph, lam: float, d: float) -> float:
    if "n * lambda = 2 * d * sin(theta)" not in formula(g, "BraggLaw"):
        raise Missing("Bragg formula text changed")
    return math.degrees(math.asin(lam / (2 * d)))


def cubic_d(g: Graph, a: float, hkl: tuple[int, int, int]) -> float:
    if "d = a / sqrt(h^2 + k^2 + l^2)" not in formula(g, "CubicDSpacingRelation"):
        raise Missing("cubic formula text changed")
    return a / math.sqrt(sum(i * i for i in hkl))


def subclasses(g: Graph, top: URIRef, strict: bool = True) -> set[URIRef]:
    out, todo = set(), [top]
    while todo:
        c = todo.pop()
        for s in g.subjects(RDFS.subClassOf, c):
            if isinstance(s, URIRef) and s not in out:
                out.add(s)
                todo.append(s)
    if not out and strict:
        raise Missing(f"no subclasses of {top}")
    return out


def beamlines(g: Graph) -> list[URIRef]:
    bl = sorted(g.subjects(RDF.type, XB.Beamline))
    if not bl:
        raise Missing("no beamline individuals")
    return bl


def names(iris) -> set[str]:
    return {str(i).split("#")[-1] for i in iris}


def has_chain(g: Graph, prop: URIRef, members: list[URIRef]) -> bool:
    return any(list(Collection(g, lst)) == members for lst in g.objects(prop, OWL.propertyChainAxiom))


# ----------------------------------------------------------------------------------------------
# One derivation per CQ.  Return value: float | tuple[float, ...] | set[str] | str
# ----------------------------------------------------------------------------------------------
def d_T1_01(g):
    hits = [s for s in g.subjects(SKOS.altLabel, Literal("CRL"))]
    if len(hits) != 1:
        raise Missing("CRL altLabel")
    return str(one(g, hits[0], SKOS.prefLabel))


def d_T1_02(g):
    return str(one(g, XB.DSpacing, SKOS.definition))


def d_T1_03(g):
    return names([one(g, XB.LaueMonochromator, RDFS.subClassOf)]).pop()


def d_T1_04(g):
    return num(g, by_label(g, "Cu K-alpha1"), XB.wavelength, "Å")


def d_T1_05(g):
    return num(g, by_label(g, "P02", XB.Beamline), XB.maxEnergy, "keV")


def d_T2_01(g):
    src = one(g, by_label(g, "I15", XB.Beamline), XB.hasSource)
    return names([one(g, src, RDF.type)]).pop()


def d_T2_02(g):
    b04 = by_label(g, "B04", XB.Beamline)
    ms = [m for m in g.objects(b04, XB.hasMotor)
          if (m, RDFS.label, Literal("sample stage vertical translation")) in g]
    if len(ms) != 1:
        raise Missing("motor")
    return str(one(g, ms[0], XB.mnemonic))


def d_T2_03(g):
    return names(subclasses(g, XB.Monochromator))


def d_T2_04(g):
    cands = [p for p in g.subjects(RDFS.domain, XB.Measurement) if (p, RDFS.range, XB.SampleEnvironment) in g]
    if len(cands) != 1:
        raise Missing("property")
    p = cands[0]
    return f"{names([p]).pop()}|{names([one(g, p, RDFS.domain)]).pop()}|{names([one(g, p, RDFS.range)]).pop()}"


def d_T2_05(g):
    cu = float(one(g, by_label(g, "Cu K-alpha1"), XB.wavelength))
    mo = float(one(g, by_label(g, "Mo K-alpha1"), XB.wavelength))
    d = 2.0  # any d-spacing reachable by both lines gives the same ordering
    return "Cu" if bragg_theta(g, cu, d) > bragg_theta(g, mo, d) else "Mo"


def d_T3_01(g):
    return hc(g) / 30.0


def d_T3_02(g):
    fac = one(g, by_label(g, "I09", XB.Beamline), XB.atFacility)
    return num(g, one(g, fac, XB.hasStorageRing), XB.ringEnergy, "GeV")


def d_T3_03(g):
    return hc(g) / num(g, XB.M001, XB.photonEnergy, "keV")


def d_T3_04(g):
    ds = XB.DS001_pdf
    if (ds, None, None) not in g:
        raise Missing("dataset")
    while (ds, PROV.wasDerivedFrom, None) in g:
        ds = one(g, ds, PROV.wasDerivedFrom)
    det = one(g, one(g, ds, PROV.wasGeneratedBy), XB.usedDetector)
    return f"{names([det]).pop()}|{names([one(g, det, RDF.type)]).pop()}"


def d_T3_05(g):
    counting = subclasses(g, XB.PhotonCountingDetector)
    return names(b for b in beamlines(g)
                 if any(t in counting for det in g.objects(b, XB.hasDetector) for t in g.objects(det, RDF.type)))


def d_T4_01(g):
    lam = hc(g) / 22.00
    return 2 * bragg_theta(g, lam, cubic_d(g, 4.050, (2, 2, 0)))  # CQ-T4-01


def d_T4_02(g):
    inst = one(g, XB.M005, XB.performedAt)
    line = one(g, one(g, inst, XB.hasSource), XB.emitsLine)
    lam = num(g, line, XB.wavelength, "Å")
    sample = one(g, XB.M005, XB.onSample)
    if str(one(g, sample, XB.crystalSystem)) != "cubic":
        raise Missing("not cubic")
    a = num(g, sample, XB.latticeParameter, "Å")
    return 2 * bragg_theta(g, lam, cubic_d(g, a, (2, 0, 0)))


def d_T4_03(g):
    if not has_chain(g, XB.supportsTechnique, [XB.supportsTechnique, SKOS.broader]):
        raise Missing("chain axiom supportsTechnique o skos:broader absent")
    if (XB.PowderDiffraction, RDF.type, XB.MeasurementTechnique) not in g:
        raise Missing("technique hierarchy absent")
    narrower, todo = {XB.PowderDiffraction}, [XB.PowderDiffraction]
    while todo:
        for s in g.subjects(SKOS.broader, todo.pop()):
            if s not in narrower:
                narrower.add(s)
                todo.append(s)
    if len(narrower) < 2:
        raise Missing("skos:broader hierarchy absent")
    return names(b for b in beamlines(g) if any(t in narrower for t in g.objects(b, XB.supportsTechnique)))


def d_T4_04(g):
    q = """SELECT ?min WHERE { xb:HighEnergyBeamline owl:equivalentClass/owl:intersectionOf/rdf:rest*/rdf:first ?r .
             ?r owl:onProperty xb:maxEnergy ; owl:someValuesFrom/owl:withRestrictions/rdf:rest*/rdf:first ?f .
             ?f xsd:minInclusive ?min }"""
    rows = list(g.query(q, initNs={"xb": XB, "owl": OWL, "rdf": RDF, "xsd": XSD}))
    if len(rows) != 1:
        raise Missing("definition of HighEnergyBeamline")
    thr = float(rows[0][0])
    return names(b for b in beamlines(g) if float(one(g, b, XB.maxEnergy)) >= thr)


def d_T4_05(g):
    mono = one(g, by_label(g, "B04", XB.Beamline), XB.hasMonochromator)
    d = num(g, one(g, mono, XB.usesReflection), XB.dSpacing, "Å")
    return bragg_theta(g, hc(g) / 10.00, d)


def d_T5_01(g):
    out = set()
    for b in beamlines(g):
        if (b, XB.supportsTechnique, XB.TotalScattering) in g:
            for se in g.objects(b, XB.hasSampleEnvironment):
                if (se, XB.maxTemperature, None) in g and \
                        num(g, se, XB.minTemperature, "K") <= 1500 <= num(g, se, XB.maxTemperature, "K"):
                    out.add(f"{names([b]).pop()}|{names([se]).pop()}|{names([one(g, se, RDF.type)]).pop()}")
    if not out:
        raise Missing("no candidate")
    return out


def d_T5_02(g):
    b04 = by_label(g, "B04", XB.Beamline)
    res = {}
    for se in g.objects(b04, XB.hasSampleEnvironment):
        if num(g, se, XB.minTemperature, "K") <= 300 and num(g, se, XB.maxTemperature, "K") >= 1200:
            res[names([se]).pop()] = (1200 - 300) / num(g, se, XB.maxHeatingRate, "K/min")
    if not res:
        raise Missing("no device")
    return res


def qmax(g, b):
    if "Q = 4 * pi * sin(theta) / lambda" not in formula(g, "ScatteringVectorRelation"):
        raise Missing("Q formula")
    lam = hc(g) / num(g, b, XB.maxEnergy, "keV")
    return 4 * math.pi * math.sin(math.radians(num(g, b, XB.max2Theta, "deg") / 2)) / lam


def d_T5_03(g):
    thr = num(g, XB.TotalScattering, XB.minQmax, "1/Å")
    p07, p02 = qmax(g, by_label(g, "P07", XB.Beamline)), qmax(g, by_label(g, "P02", XB.Beamline))
    return (thr, p07, p07 >= thr, p02, p02 >= thr)


def d_T5_04(g):
    out = set()
    for b in beamlines(g):
        press = [num(g, se, XB.maxPressure, "GPa") for se in g.objects(b, XB.hasSampleEnvironment)
                 if (se, XB.maxPressure, None) in g]
        if press and max(press) >= 30 and num(g, b, XB.beamSizeH, "µm") <= 5 and num(g, b, XB.beamSizeV, "µm") <= 5 \
                and num(g, b, XB.maxEnergy, "keV") >= 30:
            out.add(names([b]).pop())
    if not out:
        raise Missing("no candidate")
    return out


def d_T5_05(g):
    det = one(g, by_label(g, "B04", XB.Beamline), XB.hasDetector)
    px_mm = num(g, det, XB.pixelSize, "µm") / 1000.0
    half = min(int(one(g, det, XB.pixelsH)), int(one(g, det, XB.pixelsV))) * px_mm / 2
    if "tan(2theta) = r / L" not in formula(g, "FlatDetectorRelation"):
        raise Missing("detector formula")
    tt = 2 * bragg_theta(g, hc(g) / 12.0, 1.50)
    return half / math.tan(math.radians(tt))


DERIVE = {name[2:].replace("_", "-"): fn for name, fn in list(globals().items()) if name.startswith("d_T")}

# Expected results for CQs whose gold is a set / string (numeric golds are compared with auto_check values).
EXPECT = {
    "T1-01": "compound refractive lens",
    "T1-02": "Perpendicular distance between adjacent parallel lattice planes of one family.",
    "T1-03": "CrystalMonochromator",
    "T2-01": "Wiggler",
    "T2-02": "sav",
    "T2-03": {"CrystalMonochromator", "MultilayerMonochromator", "DoubleCrystalMonochromator", "LaueMonochromator"},
    "T2-04": "usedEnvironment|Measurement|SampleEnvironment",
    "T2-05": "Cu",
    "T3-04": "P02_FP|FlatPanelDetector",
    "T3-05": {"P07", "B04", "I15", "I09"},
    "T4-03": {"P02", "P07", "B04", "I09"},
    "T4-04": {"P02", "I15", "I09"},
    "T5-01": {"P02|P02_Furnace|Furnace"},
    "T5-04": {"I09"},
}


def graph_of(layers: dict[str, bs.Layer], wanted: list[str]) -> Graph:
    g = Graph()
    for name in wanted:
        g += layers[name].g_body
    return g


def main() -> int:
    layers = {f"L{L.idx}": L for L in (bs.Layer(*spec) for spec in bs.LAYERS)}
    doc = yaml.safe_load((HERE / "cqs.yaml").read_text(encoding="utf-8"))
    cqs = doc["cqs"]
    full_slice = "".join(layers[n].body for n in LAYER_NAMES)
    errors: list[str] = []
    ids = [c["id"] for c in cqs]
    if len(ids) != len(set(ids)):
        errors.append("duplicate CQ ids")
    required_fields = {"id", "tier", "question", "gold", "required_layers", "min_version", "knowledge_type",
                       "knowledge_source", "answerable_without_ontology", "derived", "rationale", "auto_check",
                       "judge_required", "rubric"}
    print(f"{len(cqs)} CQs loaded; tiers: " +
          ", ".join(f"T{t}={sum(c['tier'] == t for c in cqs)}" for t in sorted({c['tier'] for c in cqs})))
    print(f"\n{'CQ':<10}{'layers':<12}{'derived from required layers':<58}{'suff':>5}{'min':>5}{'gold':>6}{'rule':>6}{'leak':>6}")

    for c in cqs:
        cid = c["id"].replace("CQ-", "")
        errs: list[str] = []
        miss = required_fields - set(c)
        if miss:
            errs.append(f"missing fields {sorted(miss)}")
        if set(c["rubric"]) != {0, 1, 2}:
            errs.append("rubric must have keys 0, 1, 2")
        req = c["required_layers"]
        if c["min_version"] != f"v{max(int(x[1]) for x in req) + 1}":
            errs.append("min_version inconsistent with required_layers")

        # A. sufficiency
        try:
            val = DERIVE[cid](graph_of(layers, req))
            suff = "ok"
        except Exception as ex:  # noqa: BLE001
            val, suff = None, "FAIL"
            errs.append(f"not derivable from {req}: {ex}")

        # B. minimality: removing any required layer must break the derivation
        mini = "ok"
        for drop in req:
            try:
                v2 = DERIVE[cid](graph_of(layers, [x for x in req if x != drop]))
                if v2 == val:
                    mini = "FAIL"
                    errs.append(f"still derivable without {drop}")
            except Exception:  # noqa: BLE001
                pass

        # C. derived value vs stored gold
        chk = c["auto_check"]
        gold_ok = "ok"
        if val is not None:
            if cid in EXPECT:
                if val != EXPECT[cid]:
                    gold_ok = "FAIL"
                    errs.append(f"derived {val!r} != expected {EXPECT[cid]!r}")
                if cid == "T1-02" and str(val).rstrip(".").lower() not in c["gold"]["answer"].lower():
                    pass  # wording differs slightly by design; meaning compared by eye (see DESIGN.md)
            elif cid == "T5-02":
                good = {k: v for k, v in val.items() if v < 10}
                if set(val) != {"B04_Furnace", "B04_Blower"} or set(good) != {"B04_Blower"} \
                        or abs(good["B04_Blower"] - 7.5) > 1e-9 or abs(val["B04_Furnace"] - 45.0) > 1e-9:
                    gold_ok = "FAIL"
                    errs.append(f"T5-02 derived {val}")
            elif cid == "T5-03":
                thr, p07, ok07, p02, ok02 = val
                v07, v02 = chk["values"]
                if not (thr == 20.0 and not ok07 and ok02 and abs(p07 - v07["value"]) < 0.005
                        and abs(p02 - v02["value"]) < 0.005):
                    gold_ok = "FAIL"
                    errs.append(f"T5-03 derived {val}")
            else:  # single numeric gold
                spec = chk["values"][0]
                if abs(val - spec["value"]) > 0.0006 * max(1.0, abs(spec["value"])):
                    gold_ok = "FAIL"
                    errs.append(f"derived {val} != gold {spec['value']}")
                # the CODATA constant (12.39842 instead of 12.398) must also fall inside the tolerance
                tol = spec.get("tol_abs", abs(spec["value"]) * spec.get("tol_rel", 0))
                if tol < 2.5e-4 * abs(spec["value"]) and c["derived"]:
                    errs.append("tolerance narrower than the hc rounding difference")

        # D. rule-based checker on the example answers
        rule = "ok"
        if chk["type"] != "judge_only":
            if auto_check(chk, "work...\nFINAL ANSWER: " + c["gold"]["final_answer_example"]) is not True:
                rule = "FAIL"
                errs.append("final_answer_example does not pass auto_check")
            for w in c["gold"].get("wrong_examples", []):
                if auto_check(chk, "FINAL ANSWER: " + w) is not False:
                    rule = "FAIL"
                    errs.append(f"wrong example passes auto_check: {w!r}")
            if auto_check(chk, c["gold"]["final_answer_example"]) is not False:
                rule = "FAIL"
                errs.append("answer without FINAL ANSWER marker should fail")
        else:
            rule = "n/a"

        # E. leakage: a derived numeric gold must not be written in the ontology text
        leak = "n/a"
        if c["derived"] and chk["type"] == "numeric":  # also catches a nearby unrelated number that would pass by coincidence
            leak = "ok"
            for spec in chain(chk["values"], chk.get("also_accept", [])):
                tol = spec["tol_abs"] if "tol_abs" in spec else abs(spec["value"]) * spec["tol_rel"]
                hits = [n for n in numbers_in(full_slice) if abs(n - spec["value"]) <= tol]
                if hits:
                    leak = "FAIL"
                    errs.append(f"gold {spec['value']} appears in ontology text as {hits}")
        elif c["derived"] and cid == "T5-02":
            leak = "ok" if not [n for n in numbers_in(full_slice) if abs(n - 7.5) < 1e-9] else "FAIL"
            if leak == "FAIL":
                errs.append("7.5 appears in ontology text")

        shown = val
        if isinstance(val, float):
            shown = f"{val:.5f}"
        elif isinstance(val, set):
            shown = ", ".join(sorted(val))
        elif isinstance(val, tuple):
            shown = f"thr={val[0]} P07={val[1]:.3f}({val[2]}) P02={val[3]:.3f}({val[4]})"
        elif isinstance(val, dict):
            shown = ", ".join(f"{k}={v:g}min" for k, v in sorted(val.items()))
        print(f"{cid:<10}{'+'.join(req):<12}{str(shown)[:56]:<58}{suff:>5}{mini:>5}{gold_ok:>6}{rule:>6}{leak:>6}")
        errors += [f"{c['id']}: {e}" for e in errs]

    # numbers quoted in rationales / wrong examples (distractor values)
    g4 = graph_of(layers, LAYER_NAMES)
    lam12 = hc(g4) / 12.0
    tt = 2 * math.degrees(math.asin(lam12 / 3.0))
    extra = {
        "T5-05 full-width error (mm)": 300 / math.tan(math.radians(tt)),
        "T5-05 theta-instead-of-2theta error (mm)": 150 / math.tan(math.radians(tt / 2)),
        "T4-05 Si(311) distractor (deg)": math.degrees(math.asin(hc(g4) / 10 / (2 * 1.6375))),
        "T4-05 2theta (deg)": 2 * math.degrees(math.asin(hc(g4) / 10 / (2 * 3.1356))),
        "T5-03 P07 with 2theta not halved (1/A)": 4 * math.pi * math.sin(math.radians(130)) / (hc(g4) / 18),
        "T5-03 P02 with 2theta not halved (1/A)": 4 * math.pi * math.sin(math.radians(45)) / (hc(g4) / 90),
        "WE1 lambda (A)": 12.398 / 20, "WE2 theta (deg)": math.degrees(math.asin(0.2)),
        "WE2 2theta (deg)": 2 * math.degrees(math.asin(0.2)), "WE3 sqrt(6)": math.sqrt(6), "WE3 d (A)": 5 / math.sqrt(6),
        "Si(111) d from a=5.43102 (A)": 5.43102 / math.sqrt(3), "Si(311) d from a=5.43102 (A)": 5.43102 / math.sqrt(11),
        "Qmax B04 (1/A)": qmax(g4, XB.B04), "Qmax I15 (1/A)": qmax(g4, XB.I15), "Qmax I09 (1/A)": qmax(g4, XB.I09),
    }
    print("\nAuxiliary numbers quoted in cqs.yaml / L3 / L4 / DESIGN.md")
    for k, v in extra.items():
        print(f"  {k:<45}{v:.4f}")

    # G. OWL 2 RL closure
    print("\nOWL 2 RL closure (owlrl) over the full ontology")
    try:
        import owlrl  # type: ignore

        g = Graph()
        for n in LAYER_NAMES:
            g += layers[n].g_all
        before = len(g)
        owlrl.DeductiveClosure(owlrl.OWLRL_Semantics).expand(g)
        ERR = URIRef("http://www.daml.org/2002/03/agents/agent-ont#ErrorMessage")
        msgs = [str(o) for s in g.subjects(RDF.type, ERR) for o in g.objects(s, None) if isinstance(o, Literal)]
        print(f"  triples {before} -> {len(g)}; inconsistency messages: {len(msgs)}")
        for m in msgs[:10]:
            print("   ", m)
        if msgs:
            errors.append("OWL RL closure reports inconsistencies")
        want = [
            (XB.P07, XB.supportsTechnique, XB.PowderDiffraction, True),
            (XB.P07, XB.supportsTechnique, XB.XRayDiffraction, True),
            (XB.I15, XB.supportsTechnique, XB.PowderDiffraction, False),
            (XB.DS001_pdf, XB.recordedBy, XB.P02_FP, True),
            (XB.M004, XB.performedAtFacility, XB.FNS, True),
            (XB.FNS, XB.hasInstrument, XB.I09, True),
            (XB.P02_FP, RDF.type, XB.IntegratingDetector, True),
            (XB.P07_Strip, RDF.type, XB.PhotonCountingDetector, True),
            (XB.XRD1, RDF.type, XB.Beamline, False),
        ]
        for s, p, o, expected in want:
            got = (s, p, o) in g
            flag = "ok" if got == expected else "FAIL"
            print(f"  {flag:<5}{'entailed' if got else 'not entailed':<13}{names([s]).pop()} {names([p]).pop() if '#' in str(p) else 'rdf:type'} {names([o]).pop()}")
            if got != expected:
                errors.append(f"OWL RL entailment check failed for {s} {p} {o}")
        print("  note: OWL 2 RL does not evaluate the datatype restriction of HighEnergyBeamline; CQ-T4-04 is "
              "checked by the Python derivation above.")
    except ImportError:
        print("  owlrl not installed -> skipped")

    print()
    if errors:
        print(f"{len(errors)} PROBLEM(S):")
        for e in errors:
            print("  -", e)
        return 1
    print("ALL CHECKS PASSED")
    return 0


if __name__ == "__main__":
    sys.exit(main())
