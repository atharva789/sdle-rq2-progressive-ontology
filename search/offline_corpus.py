#!/usr/bin/env python3
"""Build the frozen offline corpus used by the 'offline' backend (box side, needs internet once).

The seed list is CQ-AGNOSTIC by design: general Wikipedia articles a student would read to learn X-ray
diffraction and synchrotron beamlines.  It was written from the topic list of XRDBL L0/L1 (not from the CQ
gold answers) and contains no article about any specific real beamline, so it cannot leak XRDBL's invented
L4 facts.  The snapshot date and SHA-256 are written to offline_corpus.meta.json.

  python3 -m search.offline_corpus            # writes search/offline_corpus.jsonl (+ .meta.json)
"""
import datetime
import hashlib
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from search.backends import wiki_extract, wiki_url  # noqa: E402

SEED_TITLES = [
    "X-ray crystallography", "X-ray diffraction", "Bragg's law", "Powder diffraction", "Miller index",
    "Crystal structure", "Cubic crystal system", "Lattice constant", "Scattering vector", "Pair distribution function",
    "Synchrotron radiation", "Synchrotron light source", "Storage ring", "Beamline", "Undulator", "Wiggler (synchrotron)",
    "Bending magnet", "Insertion device", "Monochromator", "Double-crystal monochromator", "Multilayer", "X-ray optics",
    "Compound refractive lens", "Kirkpatrick-Baez mirror", "X-ray detector", "Hybrid pixel detector", "Flat-panel detector",
    "Charge-coupled device", "Photon counting", "Diamond anvil cell", "X-ray tube", "Characteristic X-ray",
    "K-alpha", "Photon energy", "Electronvolt", "Wavelength", "Grazing incidence diffraction", "Total scattering",
    "Rietveld refinement", "Calibration", "Provenance", "Ontology (information science)", "Web Ontology Language",
    "Simple Knowledge Organization System",
]


def main():
    out = os.path.join(os.path.dirname(os.path.abspath(__file__)), "offline_corpus.jsonl")
    n, h = 0, hashlib.sha256()
    with open(out, "w", encoding="utf-8") as f:
        for t in SEED_TITLES:
            try:
                title, text = wiki_extract(t)
            except Exception as e:
                print("skip %s: %s" % (t, e))
                continue
            if not text:
                print("empty %s" % t)
                continue
            line = json.dumps({"title": title, "url": wiki_url(title), "text": text}, ensure_ascii=False)
            f.write(line + "\n")
            h.update(line.encode())
            n += 1
    meta = {"built": datetime.datetime.now().astimezone().isoformat(timespec="seconds"), "articles": n,
            "seed_titles": SEED_TITLES, "sha256": h.hexdigest(), "source": "en.wikipedia.org MediaWiki API (CC BY-SA 4.0)"}
    with open(out.replace(".jsonl", ".meta.json"), "w") as f:
        json.dump(meta, f, indent=1)
    print("wrote %s: %d articles, sha256 %s" % (out, n, h.hexdigest()[:16]))


if __name__ == "__main__":
    main()
