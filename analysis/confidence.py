#!/usr/bin/env python3
"""Confidence normalization and discrimination analysis for RQ2 (stdlib only).

Two normalizations of the self-reported CONFIDENCE (0-100):
  online   RunningNormal: per key (default: model; optionally model+condition) a Welford running mean/variance over
           PREVIOUS answers only.  z_t = (c_t - mean_{<t}) / max(sd_{<t}, sd_floor), p_t = Phi(z_t).  Causal, so it
           can drive a gate during the run (policy 'normgate').  Undefined (None) until min_n previous answers.
  offline  post-hoc: the same z/Phi with mean/sd of the whole run per key.

What normalization can and cannot do (documented in docs/WEB_SEARCH.md):
  * Within one key whose confidence distribution is stationary, offline Phi(z) is a strictly increasing function
    of c, so AUROC(c) == AUROC(Phi(z)) exactly: normalization adds NO discrimination there.
  * It can help only when keys are pooled and their scales differ (drift across models, conditions or ontology
    versions: e.g. a model that says 90 for everything under v0 and 60 under v5).  Then per-key z re-aligns them and
    pooled AUROC can change (up or down).
  * The online version is not a fixed monotone map (mean/sd move), so even within a key it can change AUROC slightly;
    that is noise/drift tracking, not new information.
  * Phi(z) is NOT a calibrated probability (it is uniform-ish by construction); ECE is reported for raw c/100.

Usage:  python3 analysis/confidence.py results.csv [more.csv ...] --out analysis/confidence_<run>
"""
import argparse
import csv
import json
import math
import os
import re
import sys

CONF_RE = re.compile(r"CONFIDENCE\s*[:=]\s*\**\s*(\d{1,3})\s*%?", re.I)


def phi(z):
    return 0.5 * (1.0 + math.erf(z / math.sqrt(2.0)))


class RunningNormal(object):
    """Welford running mean/variance per key; score() uses only values seen before (causal)."""

    def __init__(self, min_n=5, sd_floor=2.0):
        self.min_n, self.sd_floor, self.s = min_n, sd_floor, {}

    def stats(self, key):
        n, mean, m2 = self.s.get(key, (0, 0.0, 0.0))
        sd = math.sqrt(m2 / (n - 1)) if n > 1 else 0.0
        return n, mean, sd

    def score(self, key, x):
        n, mean, sd = self.stats(key)
        if x is None or n < self.min_n:
            return None, None
        z = (x - mean) / max(sd, self.sd_floor)
        return z, phi(z)

    def update(self, key, x):
        if x is None:
            return
        n, mean, m2 = self.s.get(key, (0, 0.0, 0.0))
        n += 1
        d = x - mean
        mean += d / n
        m2 += d * (x - mean)
        self.s[key] = (n, mean, m2)

    def score_then_update(self, key, x):
        out = self.score(key, x)
        self.update(key, x)
        return out


def make_key(row, key_fields):
    return "|".join(str(row.get(k, "")) for k in key_fields)


def offline_normalize(values, keys, sd_floor=2.0):
    groups = {}
    for v, k in zip(values, keys):
        if v is not None:
            groups.setdefault(k, []).append(v)
    st = {}
    for k, xs in groups.items():
        m = sum(xs) / len(xs)
        sd = math.sqrt(sum((x - m) ** 2 for x in xs) / (len(xs) - 1)) if len(xs) > 1 else 0.0
        st[k] = (m, max(sd, sd_floor))
    out = []
    for v, k in zip(values, keys):
        if v is None:
            out.append((None, None))
        else:
            z = (v - st[k][0]) / st[k][1]
            out.append((z, phi(z)))
    return out, st


def auroc(scores, labels):
    """P(score_pos > score_neg) + 0.5 P(tie)  (Mann-Whitney).  None if a class is empty."""
    pairs = [(s, l) for s, l in zip(scores, labels) if s is not None and l is not None]
    pos = [s for s, l in pairs if l]
    neg = [s for s, l in pairs if not l]
    if not pos or not neg:
        return None
    allv = sorted(pairs, key=lambda p: p[0])
    ranks, i = {}, 0
    r = [0.0] * len(allv)
    while i < len(allv):
        j = i
        while j + 1 < len(allv) and allv[j + 1][0] == allv[i][0]:
            j += 1
        for k in range(i, j + 1):
            r[k] = (i + j) / 2.0 + 1
        i = j + 1
    rpos = sum(rk for rk, p in zip(r, allv) if p[1])
    u = rpos - len(pos) * (len(pos) + 1) / 2.0
    return u / (len(pos) * len(neg))


def auroc_p(a, n_pos, n_neg):
    """Two-sided normal-approximation p-value for H0: AUROC = 0.5 (no tie correction; conservative-ish)."""
    if a is None or not n_pos or not n_neg:
        return None
    se = math.sqrt((n_pos + n_neg + 1) / (12.0 * n_pos * n_neg))
    z = (a - 0.5) / se
    return 2 * (1 - phi(abs(z)))


def ece(probs, labels, bins=10):
    pairs = [(p, 1.0 if l else 0.0) for p, l in zip(probs, labels) if p is not None and l is not None]
    if not pairs:
        return None
    tot = 0.0
    for b in range(bins):
        lo, hi = b / float(bins), (b + 1) / float(bins)
        sel = [(p, y) for p, y in pairs if (lo <= p < hi) or (b == bins - 1 and p == 1.0)]
        if sel:
            tot += len(sel) / float(len(pairs)) * abs(sum(p for p, _ in sel) / len(sel) - sum(y for _, y in sel) / len(sel))
    return tot


def brier(probs, labels):
    pairs = [(p, 1.0 if l else 0.0) for p, l in zip(probs, labels) if p is not None and l is not None]
    return sum((p - y) ** 2 for p, y in pairs) / len(pairs) if pairs else None


def degeneracy(values, labels):
    """Near-constant confidence and overlap of the correct/incorrect distributions."""
    xs = [v for v in values if v is not None]
    if not xs:
        return {"n": 0}
    mode = max(set(xs), key=xs.count)
    m = sum(xs) / len(xs)
    sd = math.sqrt(sum((x - m) ** 2 for x in xs) / (len(xs) - 1)) if len(xs) > 1 else 0.0
    pos = [v for v, l in zip(values, labels) if v is not None and l]
    neg = [v for v, l in zip(values, labels) if v is not None and l is not None and not l]

    def ms(a):
        if not a:
            return None, None
        mm = sum(a) / len(a)
        return mm, (math.sqrt(sum((x - mm) ** 2 for x in a) / (len(a) - 1)) if len(a) > 1 else 0.0)
    (mp, sp), (mn, sn) = ms(pos), ms(neg)
    ovl = None
    if pos and neg:   # histogram overlap coefficient on 10-point bins
        hp = [0] * 11
        hn = [0] * 11
        for x in pos:
            hp[min(10, int(x) // 10)] += 1
        for x in neg:
            hn[min(10, int(x) // 10)] += 1
        ovl = sum(min(a / float(len(pos)), b / float(len(neg))) for a, b in zip(hp, hn))
    pooled = math.sqrt(((sp or 0) ** 2 + (sn or 0) ** 2) / 2.0) if pos and neg else None
    return {"n": len(xs), "n_unique": len(set(xs)), "mean": round(m, 2), "sd": round(sd, 2), "mode": mode,
            "mode_share": round(xs.count(mode) / float(len(xs)), 3),
            "near_constant": bool(sd < 5.0 or xs.count(mode) / float(len(xs)) >= 0.8),
            "mean_correct": None if mp is None else round(mp, 2), "mean_incorrect": None if mn is None else round(mn, 2),
            "cohens_d": (round((mp - mn) / pooled, 3) if pooled else None), "overlap_coef": None if ovl is None else round(ovl, 3),
            "heavy_overlap": bool(ovl is not None and ovl >= 0.7)}


def row_confidence(r):
    v = (r.get("confidence_final") or "").strip()
    if v:
        return float(v)
    reps = r.get("confidence_reports") or ""
    if reps:
        try:
            vals = [x for x in json.loads(reps) if x is not None]
            if vals:
                return float(vals[-1])
        except ValueError:
            pass
    hits = CONF_RE.findall(r.get("answer") or "")
    return float(min(100, int(hits[-1]))) if hits else None


def row_correct(r, label="judge"):
    if label == "judge" and str(r.get("judge_score", "")).strip() != "":
        return str(r["judge_score"]).strip() == "2"
    s = (r.get("satisfied") or "").strip().upper()
    return {"TRUE": True, "FALSE": False}.get(s)


def summarize(rows, key_fields, label="judge", min_n=5, sd_floor=2.0):
    rows = [r for r in rows if "error" not in (r.get("notes") or "")]
    rows.sort(key=lambda r: r.get("timestamp_et", ""))          # causal order
    conf = [row_confidence(r) for r in rows]
    y = [row_correct(r, label) for r in rows]
    keys = [make_key(r, key_fields) for r in rows]
    rn = RunningNormal(min_n=min_n, sd_floor=sd_floor)
    online = [rn.score_then_update(k, c) for k, c in zip(keys, conf)]
    off, st = offline_normalize(conf, keys, sd_floor)

    def block(idx):
        c = [conf[i] for i in idx]
        yy = [y[i] for i in idx]
        on = [online[i][1] for i in idx]
        of = [off[i][1] for i in idx]
        npos = sum(1 for i in idx if y[i] and conf[i] is not None)
        nneg = sum(1 for i in idx if y[i] is False and conf[i] is not None)
        a_raw = auroc(c, yy)
        both = [i for i in idx if online[i][1] is not None]
        return {"n_rows": len(idx), "n_with_conf": sum(1 for v in c if v is not None), "n_correct": npos, "n_incorrect": nneg,
                "auroc_raw": a_raw, "auroc_raw_p": auroc_p(a_raw, npos, nneg),
                "auroc_offline_norm": auroc(of, yy),
                "auroc_online_norm": auroc([online[i][1] for i in both], [y[i] for i in both]),
                "auroc_raw_same_rows_as_online": auroc([conf[i] for i in both], [y[i] for i in both]),
                "ece_raw": ece([None if v is None else v / 100.0 for v in c], yy),
                "brier_raw": brier([None if v is None else v / 100.0 for v in c], yy),
                "degeneracy": degeneracy(c, yy)}
    groups = {"ALL (pooled)": list(range(len(rows)))}
    for i, r in enumerate(rows):
        groups.setdefault("model=" + r.get("model", ""), []).append(i)
        groups.setdefault("model=%s condition=%s" % (r.get("model", ""), r.get("condition", r.get("ontology_version", ""))), []).append(i)
    out = {"key_fields": key_fields, "label": label, "min_n": min_n, "sd_floor": sd_floor,
           "offline_stats": {k: {"mean": round(m, 2), "sd": round(s, 2)} for k, (m, s) in st.items()},
           "groups": {g: block(idx) for g, idx in groups.items()}}
    per_row = [{"cq_id": r.get("cq_id"), "model": r.get("model"), "condition": r.get("condition"), "conf": c,
                "correct": yy, "z_online": on[0], "p_online": on[1], "z_offline": of[0], "p_offline": of[1]}
               for r, c, yy, on, of in zip(rows, conf, y, online, off)]
    return out, per_row


def fmt(v):
    return "" if v is None else ("%.3f" % v if isinstance(v, float) else str(v))


def to_markdown(out):
    L = ["# Confidence normalization analysis", "",
         "Label: %s correctness. Normalization key: %s. Online = Welford over previous answers only (min_n=%d, sd floor %.1f)." %
         (out["label"], "+".join(out["key_fields"]), out["min_n"], out["sd_floor"]), "",
         "| group | n | conf | correct/incorrect | AUROC raw (p) | AUROC offline-norm | AUROC online-norm (raw on same rows) | ECE raw | Brier | near-constant | overlap coef | Cohen d |",
         "|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for g, b in out["groups"].items():
        d = b["degeneracy"]
        L.append("| %s | %d | %d | %d/%d | %s (%s) | %s | %s (%s) | %s | %s | %s | %s | %s |" % (
            g, b["n_rows"], b["n_with_conf"], b["n_correct"], b["n_incorrect"], fmt(b["auroc_raw"]), fmt(b["auroc_raw_p"]),
            fmt(b["auroc_offline_norm"]), fmt(b["auroc_online_norm"]), fmt(b["auroc_raw_same_rows_as_online"]),
            fmt(b["ece_raw"]), fmt(b["brier_raw"]),
            ("YES (sd %s, mode %s x%s)" % (d.get("sd"), d.get("mode"), d.get("mode_share"))) if d.get("near_constant") else "no",
            fmt(d.get("overlap_coef")), fmt(d.get("cohens_d"))))
    L += ["", "Reading guide: within one key, offline-norm AUROC equals raw AUROC by construction (strictly monotone map). "
          "A difference in the pooled row means the keys used different confidence scales (drift). "
          "'near-constant' = sd < 5 points or one value in >= 80% of answers: then no transform can discriminate."]
    return "\n".join(L) + "\n"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("csv", nargs="+")
    ap.add_argument("--key", default="model", help="comma list of row fields, e.g. model or model,condition")
    ap.add_argument("--label", default="judge", choices=["judge", "satisfied"])
    ap.add_argument("--min-n", type=int, default=5)
    ap.add_argument("--sd-floor", type=float, default=2.0)
    ap.add_argument("--out", default="")
    a = ap.parse_args()
    rows = []
    for p in a.csv:
        with open(p, newline="", encoding="utf-8") as f:
            rows += list(csv.DictReader(f))
    out, per_row = summarize(rows, [k.strip() for k in a.key.split(",") if k.strip()], a.label, a.min_n, a.sd_floor)
    md = to_markdown(out)
    if a.out:
        os.makedirs(a.out, exist_ok=True)
        with open(os.path.join(a.out, "confidence.md"), "w") as f:
            f.write(md)
        with open(os.path.join(a.out, "confidence.json"), "w") as f:
            json.dump({"summary": out, "rows": per_row}, f, indent=1)
    sys.stdout.write(md)


if __name__ == "__main__":
    main()
