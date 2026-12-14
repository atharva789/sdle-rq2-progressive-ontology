"""Stdlib text helpers shared by the search backends: HTML -> text, passage splitting, BM25 ranking.

Pure Python 3 stdlib so the same code runs on the box and on the Pioneer Code Server client.
"""
import html
import math
import re
from html.parser import HTMLParser

_SKIP = {"script", "style", "noscript", "svg", "nav", "header", "footer", "form", "button", "iframe",
         "aside", "select", "option", "template", "canvas"}
_BLOCK = {"p", "div", "li", "ul", "ol", "h1", "h2", "h3", "h4", "h5", "h6", "tr", "td", "th", "table",
          "section", "article", "br", "pre", "blockquote", "dd", "dt", "figcaption", "caption", "main"}


class _TextExtractor(HTMLParser):
    def __init__(self):
        HTMLParser.__init__(self, convert_charrefs=True)
        self.parts = []
        self.skip = 0
        self.title = ""
        self._in_title = False

    def handle_starttag(self, tag, attrs):
        if tag in _SKIP:
            self.skip += 1
        elif tag == "title":
            self._in_title = True
        if tag in _BLOCK:
            self.parts.append("\n")

    def handle_endtag(self, tag):
        if tag in _SKIP and self.skip:
            self.skip -= 1
        elif tag == "title":
            self._in_title = False
        if tag in _BLOCK:
            self.parts.append("\n")

    def handle_data(self, data):
        if self._in_title:
            self.title += data
            return
        if not self.skip:
            self.parts.append(data)


def html_to_text(raw):
    """Return (title, text). Drops scripts/styles/nav/header/footer; keeps paragraph breaks."""
    p = _TextExtractor()
    try:
        p.feed(raw)
        p.close()
    except Exception:  # malformed HTML: keep what was parsed
        pass
    text = "".join(p.parts)
    text = re.sub(r"[ \t\r\f\v\xa0]+", " ", text)
    text = re.sub(r"\n\s*\n+", "\n\n", text)
    lines = [ln.strip() for ln in text.split("\n")]
    # drop very short boilerplate lines (menus) but keep numbers/formula lines
    lines = [ln for ln in lines if len(ln) >= 25 or re.search(r"\d", ln)]
    return html.unescape(p.title.strip()), "\n".join(lines).strip()


def strip_markdown(md):
    md = re.sub(r"!\[[^\]]*\]\([^)]*\)", "", md)             # images
    md = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", md)          # links -> text
    md = re.sub(r"^#{1,6}\s*", "", md, flags=re.M)
    md = re.sub(r"[*_]{2,}", "", md)
    md = re.sub(r"\n{3,}", "\n\n", md)
    return md.strip()


def passages(text, size=700, overlap=100):
    """Split text into ~size-char passages on paragraph/sentence boundaries."""
    paras = [p.strip() for p in re.split(r"\n\s*\n|\n", text) if p.strip()]
    out, cur = [], ""
    for p in paras:
        if len(cur) + len(p) + 1 <= size:
            cur = (cur + "\n" + p) if cur else p
            continue
        if cur:
            out.append(cur)
        while len(p) > size:
            cut = p.rfind(". ", 0, size)
            cut = cut + 1 if cut > size // 2 else size
            out.append(p[:cut].strip())
            p = p[max(0, cut - overlap):].strip()
        cur = p
    if cur:
        out.append(cur)
    return out


_TOK = re.compile(r"[a-z0-9\u00c5\u00e5\u03b1-\u03c9]+")
_STOP = set("a an the of in on at to for and or is are was were be by with from as that this what which "
            "how does do did it its into than then there their about can could would should will your my i "
            "we you they he she".split())


def tokens(s):
    return [t for t in _TOK.findall(s.lower()) if t not in _STOP]


def bm25_rank(query, docs, k1=1.5, b=0.75):
    """Return list of (score, index) sorted best-first. docs: list of strings."""
    q = tokens(query)
    if not docs:
        return []
    dt = [tokens(d) for d in docs]
    n = len(docs)
    avg = sum(len(t) for t in dt) / float(n) or 1.0
    df = {}
    for t in dt:
        for w in set(t):
            df[w] = df.get(w, 0) + 1
    out = []
    for i, t in enumerate(dt):
        tf = {}
        for w in t:
            tf[w] = tf.get(w, 0) + 1
        s = 0.0
        for w in set(q):
            if w not in tf:
                continue
            idf = math.log(1 + (n - df[w] + 0.5) / (df[w] + 0.5))
            s += idf * tf[w] * (k1 + 1) / (tf[w] + k1 * (1 - b + b * len(t) / avg))
        out.append((s, i))
    out.sort(key=lambda x: (-x[0], x[1]))
    return out


def best_passages(query, text, k=2, size=700):
    ps = passages(text, size=size)
    ranked = bm25_rank(query, ps)
    keep = sorted(i for s, i in ranked[:k] if s > 0) or ([0] if ps else [])
    return [ps[i] for i in keep]
