#!/usr/bin/env python3
"""Build and validate the XRDBL layered reference ontology.

Run with:  /workspace/sdle/rq2/.venv/bin/python ontology/build_slices.py [--write-tags]

What it does
  1. Reads the layer files L0..L4 (each split by marker comments into HEADER / BODY / TAGS).
  2. Parses every layer with rdflib; fails loudly on any syntax error.
  3. Checks cumulative composability: every project IRI used in layer k is introduced
     (appears as a subject) in a BODY of layer <= k (no forward references).
  4. Checks (or with --write-tags regenerates) the TAGS section: every IRI that is first
     introduced as a subject in layer k carries `:layer k`.
  5. Sanity-checks rdfs:domain / rdfs:range of asserted instance triples against asserted
     types + subclass closure (reports violations; this is NOT an OWL reasoner).
  6. Writes xrdbl_full.ttl (merged, one ontology header) and xrdbl_full.trig (one named
     graph per layer = the axiom-level layer tag), and verifies both re-parse to exactly
     the union of the layers.
  7. Writes the cumulative prompt slices slices/v0..vN (v0 = empty, vk = BODY of L0..L(k-1))
     with SHA-256, character and token counts, plus slices/manifest.json.

The slice text is the EXACT string to paste into the prompt. Its hash is over the UTF-8 bytes.
Only the standard library, rdflib and (optionally) tiktoken are used. No network access.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

from rdflib import BNode, Dataset, Graph, Literal, Namespace, URIRef
from rdflib.compare import isomorphic
from rdflib.namespace import OWL, RDF, RDFS, SKOS

HERE = Path(__file__).resolve().parent
NS = "https://w3id.org/sdle/xrdbl#"          # placeholder namespace
ONT_BASE = "https://w3id.org/sdle/xrdbl"     # ontology IRI (placeholder)
ONT_VERSION = "0.1.0"
XB = Namespace(NS)
LAYER_PROP = XB.layer

LAYERS = [  # (index, file, short title used in the slice banner)
    (0, "L0_vocabulary.ttl", "vocabulary (terms and definitions)"),
    (1, "L1_taxonomy.ttl", "class taxonomy"),
    (2, "L2_properties.ttl", "properties and units"),
    (3, "L3_axioms.ttl", "axioms, formulas and constants"),
    (4, "L4_instances.ttl", "instances, provenance and worked examples"),
]
MARK_HEADER, MARK_BODY, MARK_TAGS = "# >>> HEADER", "# >>> BODY", "# >>> TAGS"
PREFIX_RE = re.compile(r"^@prefix\s+([A-Za-z0-9_-]*):\s+<([^>]*)>\s*\.\s*$")


def die(msg: str) -> None:
    print(f"ERROR: {msg}", file=sys.stderr)
    sys.exit(1)


def norm(text: str) -> str:
    """Normalise newlines, strip trailing blanks per line and blank lines at both ends."""
    lines = [ln.rstrip() for ln in text.replace("\r\n", "\n").replace("\r", "\n").split("\n")]
    while lines and not lines[0]:
        lines.pop(0)
    while lines and not lines[-1]:
        lines.pop()
    return "\n".join(lines) + ("\n" if lines else "")


class Layer:
    def __init__(self, idx: int, fname: str, title: str):
        self.idx, self.fname, self.title = idx, fname, title
        self.path = HERE / fname
        raw = self.path.read_text(encoding="utf-8")
        for m in (MARK_HEADER, MARK_BODY, MARK_TAGS):
            if raw.count("\n" + m + "\n") + raw.endswith("\n" + m) != 1:
                die(f"{fname}: marker line '{m}' must occur exactly once")
        pre, rest = raw.split("\n" + MARK_HEADER, 1)
        header, rest = rest.split("\n" + MARK_BODY, 1)
        body, tags = rest.split("\n" + MARK_TAGS, 1)
        self.preamble = pre
        self.prefixes: dict[str, str] = {}
        for ln in pre.split("\n"):
            m = PREFIX_RE.match(ln)
            if m:
                self.prefixes[m.group(1)] = m.group(2)
        self.header, self.body, self.tags = norm(header), norm(body), norm(tags)
        self.g_header = self._parse(self.header, "HEADER")
        self.g_body = self._parse(self.body, "BODY")
        self.g_tags = self._parse(self.tags, "TAGS")
        self.g_all = Graph()
        for g in (self.g_header, self.g_body, self.g_tags):
            self.g_all += g
        # whole-file parse as a final syntax check of the file exactly as stored
        try:
            self.g_file = Graph().parse(data=raw, format="turtle")
        except Exception as ex:  # noqa: BLE001
            die(f"{fname}: Turtle syntax error: {ex}")

    def prefix_block(self, used_in: str | None = None) -> str:
        return prefix_block(self.prefixes, used_in)

    def _parse(self, section: str, name: str) -> Graph:
        try:
            return Graph().parse(data=self.prefix_block() + section, format="turtle")
        except Exception as ex:  # noqa: BLE001
            die(f"{self.fname} [{name}]: Turtle syntax error: {ex}")
        raise AssertionError

    def write_tags(self, tags_text: str) -> None:
        raw = self.path.read_text(encoding="utf-8")
        head = raw.split("\n" + MARK_TAGS, 1)[0]
        self.path.write_text(head + "\n" + MARK_TAGS + "\n" + tags_text, encoding="utf-8")


def prefix_block(prefixes: dict[str, str], used_in: str | None = None) -> str:
    out = []
    for p, iri in prefixes.items():
        if used_in is None or re.search(r"(?<![A-Za-z0-9_])" + re.escape(p) + r":", used_in):
            out.append(f"@prefix {p}: <{iri}> .")
    return "\n".join(out) + "\n\n"


def iri_subjects(g: Graph) -> set[URIRef]:
    return {s for s in g.subjects() if isinstance(s, URIRef)}


def project_iris(g: Graph) -> set[URIRef]:
    out = set()
    for t in g:
        for x in t:
            if isinstance(x, URIRef) and str(x).startswith(NS):
                out.add(x)
    return out


def qname(iri: URIRef, prefixes: dict[str, str]) -> str:
    s = str(iri)
    best = None
    for p, ns in prefixes.items():
        if s.startswith(ns) and (best is None or len(ns) > len(best[1])):
            best = (p, ns)
    if best and re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_-]*", s[len(best[1]):]):
        return f"{best[0]}:{s[len(best[1]):]}"
    return f"<{s}>"


def expected_tags(layers: list[Layer]) -> list[dict[URIRef, int]]:
    """IRI -> layer of first introduction (first layer whose BODY has it as a subject)."""
    seen: set[URIRef] = set()
    per_layer = []
    for L in layers:
        new = iri_subjects(L.g_body) - seen
        per_layer.append({iri: L.idx for iri in new})
        seen |= new
    return per_layer


def tags_text(L: Layer, tagmap: dict[URIRef, int]) -> str:
    lines = []
    if L.idx == 0:
        lines.append(
            ':layer a owl:AnnotationProperty ; rdfs:comment "Index (0-4) of the XRDBL layer in which a '
            "resource is first introduced as a subject. The layer of an axiom (triple) is the layer file - "
            'equivalently the named graph in xrdbl_full.trig - that contains it." .'
        )
    for iri in sorted(tagmap, key=lambda i: qname(i, L.prefixes)):
        lines.append(f"{qname(iri, L.prefixes)} :layer {L.idx} .")
    return "\n".join(lines) + "\n"


def count_tokens(text: str) -> tuple[int, str]:
    try:
        import tiktoken  # type: ignore

        enc = tiktoken.get_encoding("cl100k_base")
        return len(enc.encode(text)), "tiktoken cl100k_base (proxy; NOT Gemma's tokenizer)"
    except Exception:  # noqa: BLE001
        return round(len(text) / 3.0), "chars/3.0 heuristic (tiktoken unavailable)"


def stats(g: Graph) -> dict:
    def n_type(t):
        return len({s for s in g.subjects(RDF.type, t) if isinstance(s, URIRef)})

    meta = {OWL.Class, OWL.ObjectProperty, OWL.DatatypeProperty, OWL.AnnotationProperty, OWL.Ontology,
            OWL.FunctionalProperty, OWL.Restriction, OWL.AllDisjointClasses, RDFS.Datatype, SKOS.Concept}
    individuals = {s for s, o in g.subject_objects(RDF.type) if isinstance(s, URIRef) and o not in meta}
    axioms = {
        "rdfs:subClassOf": len(list(g.triples((None, RDFS.subClassOf, None)))),
        "skos:broader": len(list(g.triples((None, SKOS.broader, None)))),
        "rdfs:subPropertyOf": len(list(g.triples((None, RDFS.subPropertyOf, None)))),
        "rdfs:domain": len(list(g.triples((None, RDFS.domain, None)))),
        "rdfs:range": len(list(g.triples((None, RDFS.range, None)))),
        "owl:disjointWith": len(list(g.triples((None, OWL.disjointWith, None)))),
        "owl:AllDisjointClasses": len(list(g.triples((None, RDF.type, OWL.AllDisjointClasses)))),
        "owl:inverseOf": len(list(g.triples((None, OWL.inverseOf, None)))),
        "owl:FunctionalProperty": len(list(g.triples((None, RDF.type, OWL.FunctionalProperty)))),
        "owl:Restriction": len(list(g.triples((None, RDF.type, OWL.Restriction)))),
        "owl:propertyChainAxiom": len(list(g.triples((None, OWL.propertyChainAxiom, None)))),
        "owl:equivalentClass": len(list(g.triples((None, OWL.equivalentClass, None)))),
    }
    return {
        "triples": len(g),
        "skos_concepts": n_type(SKOS.Concept),
        "classes": n_type(OWL.Class),
        "object_properties": n_type(OWL.ObjectProperty),
        "datatype_properties": n_type(OWL.DatatypeProperty),
        "annotation_properties": n_type(OWL.AnnotationProperty),
        "named_individuals": len(individuals),
        "axiom_counts": {k: v for k, v in axioms.items() if v},
    }


def domain_range_check(union: Graph) -> list[str]:
    """Light sanity check of asserted triples against rdfs:domain/range (asserted types + subclass closure)."""
    sup: dict[URIRef, set[URIRef]] = {}

    def supers(c):
        if c not in sup:
            sup[c] = {c}
            for p in union.objects(c, RDFS.subClassOf):
                if isinstance(p, URIRef):
                    sup[c] |= supers(p)
        return sup[c]

    def types(x):
        out = set()
        for t in union.objects(x, RDF.type):
            if isinstance(t, URIRef):
                out |= supers(t)
        return out

    problems = []
    for p in set(union.predicates()):
        doms = [d for d in union.objects(p, RDFS.domain) if isinstance(d, URIRef)]
        rngs = [r for r in union.objects(p, RDFS.range) if isinstance(r, URIRef)]
        if not doms and not rngs:
            continue
        is_obj = (p, RDF.type, OWL.ObjectProperty) in union
        for s, o in union.subject_objects(p):
            if isinstance(s, BNode):
                continue
            for d in doms:
                if d not in types(s):
                    problems.append(f"domain: {s} {p} -> subject is not asserted to be a {d}")
            if is_obj:
                for r in rngs:
                    if isinstance(o, URIRef) and r not in types(o):
                        problems.append(f"range: {s} {p} {o} -> object is not asserted to be a {r}")
            else:
                for r in rngs:
                    if isinstance(o, Literal) and o.datatype is not None and o.datatype != r:
                        problems.append(f"datatype: {s} {p} {o!r} -> expected {r}")
    return sorted(set(problems))


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--write-tags", action="store_true",
                    help="regenerate the TAGS section of every layer file before building")
    args = ap.parse_args()

    layers = [Layer(*spec) for spec in LAYERS]
    exp = expected_tags(layers)

    if args.write_tags:
        for L, tagmap in zip(layers, exp):
            L.write_tags(tags_text(L, tagmap))
        layers = [Layer(*spec) for spec in LAYERS]
        print("TAGS sections regenerated.")

    # ---- validation -------------------------------------------------------------------
    introduced: set[URIRef] = {LAYER_PROP}
    all_prefixes: dict[str, str] = {}
    for L, tagmap in zip(layers, exp):
        for p, iri in L.prefixes.items():
            if all_prefixes.setdefault(p, iri) != iri:
                die(f"{L.fname}: prefix '{p}:' is bound to a different IRI than in an earlier layer")
        introduced |= iri_subjects(L.g_body)
        fwd = sorted(str(i) for i in project_iris(L.g_all) - introduced)
        if fwd:
            die(f"{L.fname}: forward reference(s) to terms not introduced in layers <= L{L.idx}: {fwd}")
        got = {s: int(o) for s, o in L.g_tags.subject_objects(LAYER_PROP)}
        if got != tagmap:
            missing = sorted(str(i) for i in set(tagmap) - set(got))
            extra = sorted(str(i) for i in set(got) - set(tagmap))
            die(f"{L.fname}: TAGS section out of date (missing {missing[:5]}, extra {extra[:5]}); "
                f"run with --write-tags")
        hdr_layer = [int(o) for o in L.g_header.objects(URIRef(f"{ONT_BASE}/L{L.idx}"), LAYER_PROP)]
        if hdr_layer != [L.idx]:
            die(f"{L.fname}: ontology header must carry ':layer {L.idx}'")
        if len(L.g_file) != len(L.g_all):
            die(f"{L.fname}: section graphs ({len(L.g_all)} triples) differ from whole-file parse "
                f"({len(L.g_file)})")
    print("Parse OK; no forward references; layer tags complete and correct.")

    union = Graph()
    for L in layers:
        union += L.g_all
    problems = domain_range_check(union)
    print(f"Domain/range sanity check (asserted types, no reasoner): {len(problems)} problem(s)")
    for p in problems:
        print("   ", p)
    if problems:
        die("domain/range problems found")

    # ---- merged files -----------------------------------------------------------------
    root_header = (
        f"<{ONT_BASE}> a owl:Ontology ;\n"
        f'    dcterms:title "XRDBL - layered reference ontology for X-ray diffraction and synchrotron beamlines (RQ2)" ;\n'
        f'    dcterms:description "Merged union of layers L0-L4. Project namespace {NS} is a placeholder. '
        f'All individuals of layer L4 are fictional. Generated by build_slices.py; do not edit by hand." ;\n'
        f'    owl:versionInfo "{ONT_VERSION}" .\n'
    )
    parts = ["# XRDBL merged reference ontology (generated by build_slices.py -- do not edit).\n"
             "# Union of L0..L4 bodies and layer tags; the per-layer ontology headers are replaced by one header.\n",
             prefix_block(all_prefixes), root_header, "\n"]
    for L in layers:
        parts += [f"# ==== XRDBL layer L{L.idx}: {L.title} ====\n", L.body, "\n"]
    parts.append("# ==== layer tags (resource -> layer of first introduction) ====\n")
    for L in layers:
        parts.append(L.tags)
    full_ttl = "".join(parts)
    (HERE / "xrdbl_full.ttl").write_text(full_ttl, encoding="utf-8")

    g_full = Graph().parse(data=full_ttl, format="turtle")
    g_expect = Graph().parse(data=prefix_block(all_prefixes) + root_header, format="turtle")
    for L in layers:
        g_expect += L.g_body
        g_expect += L.g_tags
    if not isomorphic(g_full, g_expect):
        die("xrdbl_full.ttl does not re-parse to the union of the layer bodies + tags")

    trig = ["# XRDBL merged reference ontology, one named graph per layer (generated -- do not edit).\n",
            prefix_block(all_prefixes)]
    for L in layers:
        trig += [f"<{ONT_BASE}/L{L.idx}> {{\n", L.header, L.body, L.tags, "}\n\n"]
    trig_text = "".join(trig)
    (HERE / "xrdbl_full.trig").write_text(trig_text, encoding="utf-8")
    ds = Dataset()
    ds.parse(data=trig_text, format="trig")
    for L in layers:
        g_named = Graph()
        for t in ds.graph(URIRef(f"{ONT_BASE}/L{L.idx}")):
            g_named.add(t)
        if not isomorphic(g_named, L.g_all):
            die(f"xrdbl_full.trig: named graph L{L.idx} differs from {L.fname}")
    print(f"Wrote xrdbl_full.ttl ({len(g_full)} triples) and xrdbl_full.trig; both verified against the layers.")

    # ---- prompt slices ----------------------------------------------------------------
    slices_dir = HERE / "slices"
    slices_dir.mkdir(exist_ok=True)
    for old in slices_dir.glob("v*"):
        old.unlink()
    manifest = {
        "ontology": "XRDBL", "ontology_version": ONT_VERSION, "namespace": NS,
        "namespace_note": "placeholder IRI, not registered",
        "serialization": "turtle (hand-authored layer BODY text, concatenated; one prefix block)",
        "hash": "SHA-256 over the UTF-8 bytes of the slice file = the exact text inserted into the prompt",
        "layers": [], "versions": [],
    }
    print("\nPer-layer statistics")
    print(f"{'layer':<6}{'triples':>8}{'concepts':>9}{'classes':>8}{'objProp':>8}{'dataProp':>9}"
          f"{'indiv':>7}{'body chars':>11}{'body tok':>9}")
    token_method = ""
    for L in layers:
        st = stats(L.g_body)
        btok, token_method = count_tokens(L.body)
        st.update({"layer": L.idx, "file": L.fname, "title": L.title, "body_chars": len(L.body),
                   "body_tokens_est": btok, "tagged_resources": len(exp[L.idx]),
                   "file_sha256": hashlib.sha256(L.path.read_bytes()).hexdigest()})
        manifest["layers"].append(st)
        print(f"L{L.idx:<5}{st['triples']:>8}{st['skos_concepts']:>9}{st['classes']:>8}"
              f"{st['object_properties']:>8}{st['datatype_properties']:>9}{st['named_individuals']:>7}"
              f"{len(L.body):>11}{btok:>9}")
    manifest["token_method"] = token_method

    print("\nCumulative prompt slices")
    print(f"{'version':<8}{'layers':<16}{'triples':>8}{'chars':>8}{'tokens':>8}  sha256[:16]")
    for k in range(len(layers) + 1):
        inc = layers[:k]
        if k == 0:
            text, fname = "", "v0_none.txt"
        else:
            bodies = "".join(f"# ==== XRDBL layer L{L.idx}: {L.title} ====\n{L.body}\n" for L in inc)
            text = norm(prefix_block(all_prefixes, used_in=bodies) + bodies)
            fname = f"v{k}_L0-L{k - 1}.ttl" if k > 1 else "v1_L0.ttl"
        (slices_dir / fname).write_text(text, encoding="utf-8")
        g_slice = Graph()
        if text:
            g_slice.parse(data=text, format="turtle")
        g_bodies = Graph()
        for L in inc:
            g_bodies += L.g_body
        if not isomorphic(g_slice, g_bodies):
            die(f"slice {fname} does not re-parse to the union of the BODY sections of L0..L{k - 1}")
        sha = hashlib.sha256(text.encode("utf-8")).hexdigest()
        tok, _ = count_tokens(text)
        entry = {
            "ontology_version": f"v{k}",
            "ontology_version_id": f"xrdbl-{ONT_VERSION}/v{k}/ttl/{sha[:12]}",
            "layers": [f"L{L.idx}" for L in inc],
            "file": f"slices/{fname}", "sha256": sha, "chars": len(text),
            "utf8_bytes": len(text.encode("utf-8")), "tokens_est": tok, "triples": len(g_slice),
        }
        manifest["versions"].append(entry)
        print(f"v{k:<7}{'+'.join(entry['layers']) or '(none)':<16}{len(g_slice):>8}{len(text):>8}{tok:>8}  {sha[:16]}")
    (slices_dir / "manifest.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n",
                                              encoding="utf-8")
    print(f"\nToken method: {token_method}")
    print(f"Wrote {len(layers) + 1} slices and manifest.json to {slices_dir}")


if __name__ == "__main__":
    main()
