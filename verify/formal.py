"""Stdlib formal / mechanical verifier for RQ2 answers (runs on the box and on Pioneer).

Input : the CQ id, the model's full response, and inputs/formal_facts.json (certified answers derived from the
        XRDBL graph by verify/build_facts.py with SPARQL + exact arithmetic, cross-checked against cqs.yaml).
Output: verdict + details.  Verdicts
  VERIFIED             the FINAL ANSWER matches the certified answer (numbers within tolerance after unit
                       conversion with the right physical dimension; entity sets EXACTLY equal, extras count as errors)
                       and no stated intermediate quantity contradicts physics or the certified chain.
  CORRECT_BUT_UNSOUND  final answer matches, but the shown derivation is inconsistent (e.g. lambda*E != 12.398,
                       2 d sin(theta) != lambda, 2theta != 2*theta, or a stated lambda/d/theta conflicts with
                       the certified chain).  = 'right answer for the wrong reason'.
  PARTIAL              required parts are missing (e.g. detector given without its type).
  REFUTED              the final answer contradicts the certified answer (wrong value / wrong dimension / wrong set).
  NO_ANSWER            no FINAL ANSWER line, or FINAL ANSWER: UNKNOWN.
  NOT_VERIFIABLE       no mechanical check exists (free-text definition).
formal_pass = verdict in {VERIFIED, CORRECT_BUT_UNSOUND} (outcome correct).
"""
import json
import math
import os
import re

HERE = os.path.dirname(os.path.abspath(__file__))
FACTS_PATH = os.path.join(os.path.dirname(HERE), "inputs", "formal_facts.json")
FINAL_RE = re.compile(r"FINAL ANSWER\s*:\s*(.*)", re.I)
NUM = r"[-+]?\d+(?:[.,]\d+)?(?:\s*[×x*]\s*10\s*\^\s*\(?[-+]?\d+\)?|[eE][-+]?\d+)?"

UNITS = {
    "length_A": [(r"Å|Å|angstr[oö]ms?|ångstr[oö]ms?|\bA\b(?!\s*\^?-|⁻)", 1.0), (r"nm\b(?!\s*\^?-|⁻)", 10.0), (r"pm\b", 0.01)],
    "length_mm": [(r"mm\b", 1.0), (r"cm\b", 10.0), (r"(?:µm|μm|um)\b", 0.001), (r"m\b", 1000.0)],
    "angle_deg": [(r"°|deg(?:rees?)?\b|degrees?", 1.0), (r"rad(?:ians?)?\b", 180.0 / math.pi)],
    "energy_keV": [(r"keV", 1.0), (r"MeV", 1000.0), (r"(?<![kMG])eV", 0.001)],
    "energy_GeV": [(r"GeV", 1.0), (r"MeV", 0.001)],
    "invlength_A": [(r"(?:1\s*/\s*(?:Å|Å|A)|(?:Å|Å|A)\s*(?:\^?\s*-\s*1|⁻¹|\^\{-1\}))", 1.0),
                    (r"(?:1\s*/\s*nm|nm\s*(?:\^?\s*-\s*1|⁻¹|\^\{-1\}))", 0.1)],
    "time_min": [(r"min(?:utes?)?\b", 1.0), (r"(?:s|sec(?:onds?)?)\b", 1.0 / 60), (r"(?:h|hours?)\b", 60.0)],
}
OTHER_DIM_UNITS = r"keV|GeV|eV|Å|nm|mm|°|deg|K\b|GPa|min|1/Å"

ALIASES = {"DoubleCrystalMonochromator": [r"\bDCM\b"], "CompoundRefractiveLens": [r"\bCRL\b"],
           "KBMirror": [r"\bKB[ -]?mirror"], "BendingMagnet": [r"bending[ -]?magnet"]}

_FACTS = None


def facts(path=None):
    global _FACTS
    if _FACTS is None or path:
        with open(path or FACTS_PATH, encoding="utf-8") as f:
            _FACTS = json.load(f)
    return _FACTS


def final_line(resp):
    hits = FINAL_RE.findall(resp or "")
    return hits[-1].strip() if hits else None


def _num(s):
    s = s.replace(",", ".").replace(" ", "")
    m = re.match(r"([-+]?\d+(?:\.\d+)?)(?:[×x*]10\^\(?([-+]?\d+)\)?|[eE]([-+]?\d+))?$", s)
    if not m:
        return None
    v = float(m.group(1))
    exp = m.group(2) or m.group(3)
    return v * 10 ** int(exp) if exp else v


def quantities(text, dim):
    """[(value_in_target_unit, unit_status)] for every number in text. unit_status: ok|missing|other."""
    out = []
    if dim == "time_min":
        for m in re.finditer(r"(\d+)\s*min(?:utes?)?\s*(?:and\s*)?(\d+(?:\.\d+)?)\s*s(?:ec(?:onds?)?)?\b", text):
            out.append((int(m.group(1)) + float(m.group(2)) / 60.0, "ok"))
    for m in re.finditer(r"(?<![A-Za-z_\d.])(" + NUM + r")\s*", text):
        v = _num(m.group(1))
        if v is None:
            continue
        rest = text[m.end():m.end() + 14]
        status, conv = "missing", 1.0
        for pat, f in UNITS[dim]:
            if re.match(pat, rest):
                status, conv = "ok", f
                break
        else:
            if re.match(OTHER_DIM_UNITS, rest):
                status = "other"
        out.append((v * conv, status))
    return out


def _tol(spec, v):
    return spec.get("tol_abs", abs(v) * spec.get("tol_rel", 0.0)) + 1e-9


def check_numeric(spec, line):
    qs = quantities(line, spec["dim"])
    res, all_ok = [], True
    for v in spec["values"]:
        hit = [s for q, s in qs if abs(q - v) <= _tol(spec, v) and s != "other"]
        if not hit:
            all_ok = False
            res.append("value %.4g not found" % v)
        else:
            res.append("value %.4g ok (unit %s)" % (v, "ok" if "ok" in hit else "missing"))
    return all_ok, res


def _name_pattern(name):
    if re.match(r"^[A-Z]\d{2}(_\w+)?$", name) or re.match(r"^[A-Z]{2,4}\d", name):   # P02, P02_FP, XRD1
        parts = name.split("_")
        return r"(?<![A-Za-z0-9])" + r"[_ -]?".join(re.escape(p) for p in parts) + r"(?![0-9A-Za-z_])"
    if name.islower():                                                         # motor mnemonics
        return r"(?<![A-Za-z0-9_])" + re.escape(name) + r"(?![A-Za-z0-9_])"
    words = re.findall(r"[A-Z]+(?![a-z])|[A-Z]?[a-z]+|\d+", name)            # CamelCase -> words
    return r"(?<![A-Za-z])" + r"[ _-]?".join(re.escape(w) for w in words) + r"(?:e?s)?(?![A-Za-z])"


def entities_in(line, universe, ignore=()):
    """Exact set of universe names mentioned in line (longest names consume their span first)."""
    found, s = set(), line
    for name in sorted(universe, key=len, reverse=True):
        pats = [_name_pattern(name)] + ALIASES.get(name, [])
        for p in pats:
            if re.search(p, s, re.I):
                found.add(name)
                s = re.sub(p, " ", s, flags=re.I)
    return found - set(ignore)


def check_set(spec, line, F):
    uni = spec["universe"]
    uni = F["universes"][uni] if isinstance(uni, str) else uni
    got = entities_in(line, uni, spec.get("ignore", []))
    want = set(spec["expect"])
    missing, extra = sorted(want - got), sorted(got - want)
    det = ["got=%s" % sorted(got)]
    if missing:
        det.append("missing=%s" % missing)
    if extra:
        det.append("extra=%s" % extra)
    ok = not missing and not extra
    partial = False
    for grp in spec.get("also_require", []):
        if not any(re.search(p, line, re.I) for p in grp):
            partial = True
            det.append("missing required mention %s" % grp)
    for t in spec.get("type_expect", []):
        pats = spec.get("type_patterns", {}).get(t)
        if pats and not any(re.search(p, line, re.I) for p in pats):
            partial = True
            det.append("missing type %s" % t)
    return ok, partial, det


# ------------------------------------------------------------ derivation audit (physics consistency)
_SYM = {
    "lambda_A": r"(?:λ|\\lambda|lambda|wavelength)(?:_\w+|\s*\([^)=]{0,12}\))?",
    "E_keV": r"(?:\bE(?:_\w+)?|photon energy|energy)(?:\s*\([^)=]{0,12}\))?",
    "d_A": r"(?:\bd(?:[_ ]?\{?\(?\s*\d\s*\d\s*\d\s*\)?\}?|_\w+)?|d-spacing)",
    "two_theta_deg": r"2\s*(?:θ|\\theta|theta)(?:_\w+)?",
    "theta_deg": r"(?<![2a-zA-Z\\(])(?<!sin\s)(?<!sin)(?<!sin\()(?:θ|\\theta|theta)(?:_\w+)?",
}


def _prep(resp):
    resp = re.sub(r"<sup>\s*([-+−]?\d+)\s*</sup>", r"^\1", resp or "")
    resp = resp.replace("−", "-").replace("\\cdot", "x").replace("·", "x")
    return re.sub(r"\\(?:text|mathrm)\{([^}]*)\}", r"\1", resp)


_LEN_CONV = [(r"\s*(?:Å|Å|A\b|angstr)", 1.0), (r"\s*nm\b", 10.0), (r"\s*pm\b", 0.01), (r"\s*m\b", 1e10)]


def stated(resp, sym):
    """Values the response assigns to a symbol: 'sym = ... = <value>' -> last '='-segment's first number."""
    resp = _prep(resp)
    vals = []
    for m in re.finditer(_SYM[sym] + r"\s*(?:=|≈|≅|~|:)\s*([^\n;]*)", resp, re.I):
        if sym == "theta_deg" and re.search(r"2\s*[*x×]?\s*$", resp[max(0, m.start() - 4):m.start()]):
            continue                                       # '2 * theta = ...' is a 2theta statement
        seg = re.split(r"=|≈|≅", m.group(1))[-1]
        n = re.search(r"(?<![A-Za-z_])(" + NUM + r")", seg.replace("$", ""))
        if not n:
            continue
        v = _num(n.group(1))
        if v is None:
            continue
        after = seg.replace("$", "")[n.end():]
        if sym in ("lambda_A", "d_A"):
            for pat, f in _LEN_CONV:
                if re.match(pat, after):
                    v *= f
                    break
        if sym == "E_keV":
            if re.match(r"\s*keV", after):
                pass
            elif re.match(r"\s*eV", after):
                v /= 1000.0
            else:
                continue                                   # only explicit energies count
        vals.append(v)
    return vals


def audit(resp, spec, hc):
    issues, notes = [], []
    lam, E, d, th, tth = (stated(resp, s) for s in ("lambda_A", "E_keV", "d_A", "theta_deg", "two_theta_deg"))
    E = [e for e in E if 1 <= e <= 200]       # keV range; drop stray numbers
    if lam and E:
        if not any(abs(l * e - hc) / hc < 0.01 for l in lam for e in E):
            issues.append("lambda*E inconsistent (lambda=%s, E=%s, hc=%.3f)" % (lam[-1], E[-1], hc))
    if lam and d and th:
        l, dd, t = lam[-1], d[-1], th[-1]
        if dd > 0 and abs(2 * dd * math.sin(math.radians(t)) - l) / max(l, 1e-9) > 0.02:
            issues.append("Bragg inconsistent: 2*%.4g*sin(%.4g deg)=%.4g vs lambda=%.4g" % (dd, t, 2 * dd * math.sin(math.radians(t)), l))
    if th and tth and not any(abs(b - 2 * a) <= 0.06 for a in th for b in tth):
        issues.append("2theta != 2*theta (%s vs %s)" % (tth[-1], th[-1]))
    chain = spec.get("chain", {})
    for sym, vals in (("lambda_A", lam), ("d_A", d), ("theta_deg", th), ("two_theta_deg", tth)):
        if sym in chain and vals:
            ref = chain[sym]
            tol = 0.06 if "deg" in sym else 0.006 * abs(ref)
            if not any(abs(v - ref) <= tol for v in vals):
                issues.append("stated %s=%s conflicts with certified %.4f" % (sym, vals[-1], ref))
            else:
                notes.append("%s ok" % sym)
    return issues, notes


def verify(cq_id, response, F=None):
    F = F or facts()
    spec = F["cqs"].get(cq_id)
    if spec is None or spec["kind"] == "not_verifiable":
        return {"verdict": "NOT_VERIFIABLE", "formal_pass": None,
                "detail": (spec or {}).get("why", "no spec"), "kind": (spec or {}).get("kind", "")}
    line = final_line(response)
    if line is None or re.fullmatch(r"\W*UNKNOWN\W*", line, re.I):
        return {"verdict": "NO_ANSWER", "formal_pass": False, "detail": "no FINAL ANSWER line" if line is None else "UNKNOWN",
                "kind": spec["kind"]}
    kind, det, partial = spec["kind"], [], False
    if kind == "numeric":
        ok, det = check_numeric(spec, line)
    elif kind == "set":
        ok, partial, det = check_set(spec, line, F)
    elif kind == "lexical":
        pat = r"[ -]?".join(re.escape(w) for w in spec["expect"].split()) + r"(?:es|s)?"
        ok = bool(re.search(pat, line, re.I))
        det = ["expects '%s'" % spec["expect"]]
    elif kind == "choice":
        pos = {k: min([m.start() for p in pats for m in re.finditer(p, line, re.I)] or [10 ** 6]) for k, pats in spec["options"].items()}
        chosen = min(pos, key=pos.get) if min(pos.values()) < 10 ** 6 else None
        ok = chosen == spec["expect"]
        det = ["chosen=%s expected=%s" % (chosen, spec["expect"])]
    elif kind == "composite":
        ok = True
        for part in spec["parts"]:
            if part["kind"] == "regex":
                pk = any(re.search(p, line, re.I) for p in part["patterns"])
            else:
                pk, d2 = check_numeric(part, line)
                det += d2
            det.append("%s: %s" % (part["what"], "ok" if pk else "FAIL"))
            ok = ok and pk
    else:
        return {"verdict": "NOT_VERIFIABLE", "formal_pass": None, "detail": "unknown kind", "kind": kind}
    issues, notes = audit(response, spec, F.get("hc_keV_A", 12.398)) if kind in ("numeric", "choice", "composite") else ([], [])
    if ok and partial:
        verdict = "PARTIAL"
    elif ok and issues:
        verdict = "CORRECT_BUT_UNSOUND"
    elif ok:
        verdict = "VERIFIED"
    else:
        verdict = "REFUTED"
    return {"verdict": verdict, "formal_pass": verdict in ("VERIFIED", "CORRECT_BUT_UNSOUND"), "kind": kind,
            "detail": "; ".join(det + ["AUDIT: " + x for x in issues] + notes)[:600]}
