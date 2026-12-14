"""Parallel web-search backends for the RQ2 web-search condition.  Pure Python 3 stdlib.

Every backend implements  search(query) -> SearchResult  and returns at most MAX_RESULTS results whose
combined text is at most budget_chars characters (default 6000 chars, ~1.5k Gemma tokens).  The model never
learns which backend produced the results (blind condition); the backend id is logged in the CSV/trace.

Backends (ids are what --backends accepts):
  firecrawl  Firecrawl /v2/search with scrapeOptions markdown (hosted search + scrape service, API key).
  ddg        DuckDuckGo Lite HTML SERP: title, URL and DuckDuckGo's snippet only (standard, no key).
  wikipedia  MediaWiki search API + plain-text page extracts, BM25-ranked passages (standard, no key).
  sdle       Our own pipeline: DDG Lite + Wikipedia candidates -> fetch pages -> HTML-to-text -> BM25
             passage ranking over all fetched pages (no key, no third-party answer engine).
  offline    Local BM25 index over a frozen, CQ-agnostic Wikipedia corpus built on the box
             (search/offline_corpus.py).  NOT web search: a fallback for nodes without outbound HTTP.

Secrets: the Firecrawl key is read from $FIRECRAWL_API_KEY, else from the file named by
$FIRECRAWL_API_KEY_FILE, else from $ALLOWED_DIR/secrets/firecrawl_api_key.  It is never logged.
"""
import json
import os
import re
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor

from . import textproc

UA = "Mozilla/5.0 (X11; Linux x86_64) SDLE-RQ2-research/0.2 (academic study; github.com/atharva789)"
MAX_RESULTS = 3
DEFAULT_BUDGET = 6000          # chars of retrieved text per search call
PER_RESULT = 2200              # chars per result before the budget split
FETCH_MAX_BYTES = 1500000
ALLOWED_DIR = os.environ.get("ALLOWED_DIR", "/home/axg1395/CSE_MSE_RXF131/cradle-members/mds3/axg1395")


class SearchError(Exception):
    pass


class SearchResult(object):
    def __init__(self, backend, query, items, latency_s, raw_count=0, error=None, meta=None):
        self.backend, self.query, self.items = backend, query, items   # items: [{title,url,text}]
        self.latency_s, self.raw_count, self.error, self.meta = latency_s, raw_count, error, meta or {}

    def to_dict(self):
        return {"backend": self.backend, "query": self.query, "items": self.items,
                "latency_s": round(self.latency_s, 2), "raw_count": self.raw_count, "error": self.error,
                "meta": self.meta}

    @classmethod
    def from_dict(cls, d):
        return cls(d["backend"], d["query"], d["items"], d.get("latency_s", 0), d.get("raw_count", 0),
                   d.get("error"), d.get("meta"))


def _http(url, data=None, headers=None, timeout=20, max_bytes=FETCH_MAX_BYTES):
    h = {"User-Agent": UA, "Accept-Language": "en"}
    h.update(headers or {})
    req = urllib.request.Request(url, data=data, headers=h)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            body = r.read(max_bytes)
            return r.status, r.headers.get("Content-Type", ""), body, r.geturl()
    except urllib.error.HTTPError as e:
        raise SearchError("HTTP %d from %s" % (e.code, urllib.parse.urlsplit(url).netloc))
    except Exception as e:
        raise SearchError("%s: %s (%s)" % (type(e).__name__, e, urllib.parse.urlsplit(url).netloc))


def fit_budget(items, budget):
    """Trim item texts so the sum of len(text) <= budget; keep order; drop empties."""
    out, left = [], budget
    for it in items[:MAX_RESULTS]:
        t = (it.get("text") or "").strip()
        if left <= 80:
            break
        share = min(PER_RESULT, left)
        if len(t) > share:
            t = t[:share].rsplit(" ", 1)[0] + " ..."
        out.append({"title": (it.get("title") or "").strip()[:200], "url": it.get("url", ""), "text": t})
        left -= len(t)
    return out


class _RateLimiter(object):
    def __init__(self, min_interval):
        self.min_interval, self.last, self.lock = min_interval, 0.0, threading.Lock()

    def wait(self):
        with self.lock:
            d = self.min_interval - (time.time() - self.last)
            if d > 0:
                time.sleep(d)
            self.last = time.time()


class Backend(object):
    id = "base"
    kind = ""

    def __init__(self, budget=DEFAULT_BUDGET, timeout=25):
        self.budget, self.timeout = budget, timeout

    def search(self, query):
        t0 = time.time()
        try:
            items, raw, meta = self._search(query)
            return SearchResult(self.id, query, fit_budget(items, self.budget), time.time() - t0, raw, None, meta)
        except SearchError as e:
            return SearchResult(self.id, query, [], time.time() - t0, 0, str(e))
        except Exception as e:  # never crash the agent loop
            return SearchResult(self.id, query, [], time.time() - t0, 0, "%s: %s" % (type(e).__name__, e))

    def preflight(self):
        """Cheap read-only reachability check. Returns (ok, detail)."""
        r = self.search("Bragg's law")
        return (not r.error and bool(r.items)), (r.error or "%d results in %.1fs" % (len(r.items), r.latency_s))


# ------------------------------------------------------------------ Firecrawl (hosted service)
def firecrawl_key():
    k = os.environ.get("FIRECRAWL_API_KEY", "").strip()
    if k:
        return k
    for p in [os.environ.get("FIRECRAWL_API_KEY_FILE", ""), os.path.join(ALLOWED_DIR, "secrets", "firecrawl_api_key")]:
        if p and os.path.isfile(p):
            with open(p) as f:
                return f.read().strip()
    return ""


class Firecrawl(Backend):
    id = "firecrawl"
    kind = "hosted search+scrape service (API key)"
    URL = "https://api.firecrawl.dev/v2/search"

    def __init__(self, scrape=True, **kw):
        Backend.__init__(self, **kw)
        self.scrape = scrape

    def _search(self, query):
        key = firecrawl_key()
        if not key:
            raise SearchError("no Firecrawl API key (FIRECRAWL_API_KEY / FIRECRAWL_API_KEY_FILE)")
        body = {"query": query, "limit": MAX_RESULTS, "sources": ["web"]}
        if self.scrape:
            body["scrapeOptions"] = {"formats": ["markdown"], "onlyMainContent": True}
        st, ct, raw, _ = _http(self.URL, json.dumps(body).encode(), {"Authorization": "Bearer " + key,
                               "Content-Type": "application/json"}, timeout=max(self.timeout, 60))
        d = json.loads(raw.decode("utf-8", "replace"))
        if not d.get("success", True):
            raise SearchError("firecrawl: %s" % str(d.get("error"))[:200])
        web = (d.get("data") or {}).get("web", []) if isinstance(d.get("data"), dict) else (d.get("data") or [])
        items = []
        for w in web:
            md = w.get("markdown") or ""
            if md:
                txt = "\n".join(textproc.best_passages(query, textproc.strip_markdown(md), k=2))
                if w.get("description"):
                    txt = w["description"].strip() + "\n" + txt
            else:
                txt = w.get("description") or ""
            items.append({"title": w.get("title", ""), "url": w.get("url", ""), "text": txt})
        return items, len(web), {"scraped": self.scrape, "credits_used": d.get("creditsUsed")}


# ------------------------------------------------------------------ DuckDuckGo Lite (standard SERP)
_DDG_LIMIT = _RateLimiter(2.0)
_LINK = re.compile(r"<a[^>]+href=\"([^\"]+)\"[^>]*class=['\"]result-link['\"][^>]*>(.*?)</a>", re.S)
_SNIP = re.compile(r"<td class=['\"]result-snippet['\"]>(.*?)</td>", re.S)


def _clean_html(s):
    return textproc.html.unescape(re.sub(r"<[^>]+>", "", s)).strip()


def ddg_lite_serp(query, timeout=20, n=MAX_RESULTS, attempts=3):
    """DuckDuckGo Lite answers HTTP 202 with an empty page when it rate-limits; back off 4 s, 8 s and retry."""
    st = None
    for i in range(attempts):
        _DDG_LIMIT.wait()
        st, ct, raw, _ = _http("https://lite.duckduckgo.com/lite/?" + urllib.parse.urlencode({"q": query}), timeout=timeout)
        if st == 200:
            break
        if i < attempts - 1:
            time.sleep(4 * 2 ** i)
    if st != 200:
        raise SearchError("ddg lite HTTP %s after %d attempts (rate limit / bot check)" % (st, attempts))
    page = raw.decode("utf-8", "replace")
    links, snips = _LINK.findall(page), _SNIP.findall(page)
    if not links and ("anomaly" in page.lower() or "captcha" in page.lower()):
        raise SearchError("ddg lite returned a bot-check page")
    out = []
    for i, (href, title) in enumerate(links):
        if "duckduckgo.com/l/?" in href:   # redirect wrapper
            q = urllib.parse.parse_qs(urllib.parse.urlsplit(href).query)
            href = q.get("uddg", [href])[0]
        if href.startswith("//"):
            href = "https:" + href
        if "duckduckgo.com/y.js" in href or "/ad_" in href:  # ads
            continue
        out.append({"title": _clean_html(title), "url": href, "text": _clean_html(snips[i]) if i < len(snips) else ""})
        if len(out) >= n:
            break
    return out


class DuckDuckGo(Backend):
    id = "ddg"
    kind = "standard SERP scrape (DuckDuckGo Lite), snippets only, no key"

    def _search(self, query):
        items = ddg_lite_serp(query, self.timeout)
        return items, len(items), {}


# ------------------------------------------------------------------ Wikipedia (standard API)
_WIKI_API = "https://en.wikipedia.org/w/api.php"


def wiki_search(query, n=3, timeout=20):
    st, ct, raw, _ = _http(_WIKI_API + "?" + urllib.parse.urlencode(
        {"action": "query", "list": "search", "srsearch": query, "srlimit": n, "format": "json",
         "srprop": "snippet"}), timeout=timeout)
    return [h["title"] for h in json.loads(raw.decode())["query"]["search"]]


def wiki_extract(title, timeout=20):
    st, ct, raw, _ = _http(_WIKI_API + "?" + urllib.parse.urlencode(
        {"action": "query", "prop": "extracts", "explaintext": 1, "titles": title, "format": "json",
         "redirects": 1}), timeout=timeout)
    pages = json.loads(raw.decode())["query"]["pages"]
    for p in pages.values():
        return p.get("title", title), p.get("extract", "") or ""
    return title, ""


def wiki_url(title):
    return "https://en.wikipedia.org/wiki/" + urllib.parse.quote(title.replace(" ", "_"))


class Wikipedia(Backend):
    id = "wikipedia"
    kind = "standard API (MediaWiki search + extracts), no key"

    def _search(self, query):
        """MediaWiki (CirrusSearch) full-text search ANDs every word, so natural-language queries often return
        nothing.  Fallback: OR the content words, take 6 titles and keep the 3 pages whose best passage
        has the highest BM25 score for the original query."""
        titles, fallback = wiki_search(query, MAX_RESULTS, self.timeout), False
        if not titles:
            words = [w for w in textproc.tokens(query) if len(w) > 1][:8]
            if words:
                titles, fallback = wiki_search(" OR ".join(words), 6, self.timeout), True
        pages = []
        for t in titles:
            title, ext = wiki_extract(t, self.timeout)
            ps = textproc.passages(ext, size=700)
            ranked = textproc.bm25_rank(query, ps)
            best = ranked[0][0] if ranked else 0.0
            keep = sorted(i for sc, i in ranked[:2] if sc > 0) or ([0] if ps else [])
            pages.append((best, {"title": title + " - Wikipedia", "url": wiki_url(title),
                                 "text": "\n".join(ps[i] for i in keep)}))
        if fallback:
            pages.sort(key=lambda x: -x[0])
        return [p for _, p in pages[:MAX_RESULTS]], len(titles), {"or_fallback": fallback}


# ------------------------------------------------------------------ our own pipeline
def fetch_text(url, timeout=12):
    st, ct, raw, final = _http(url, timeout=timeout)
    ct = (ct or "").lower()
    if "pdf" in ct or url.lower().endswith(".pdf"):
        raise SearchError("pdf skipped")
    if ct and "html" not in ct and "text" not in ct and "xml" not in ct:
        raise SearchError("non-text content-type %s" % ct[:40])
    m = re.search(r"charset=([\w-]+)", ct)
    title, text = textproc.html_to_text(raw.decode(m.group(1) if m else "utf-8", "replace"))
    return title, text


class SdlePipeline(Backend):
    id = "sdle"
    kind = "own pipeline: DDG Lite + Wikipedia candidates, fetch, HTML-to-text, BM25 passages, no key"

    def _search(self, query):
        cands, errs = [], []
        try:
            cands += [dict(c, src="ddg") for c in ddg_lite_serp(query, self.timeout, n=5)]
        except SearchError as e:
            errs.append("ddg: %s" % e)
        try:
            cands += [{"title": t, "url": wiki_url(t), "text": "", "src": "wikipedia"} for t in wiki_search(query, 2, self.timeout)]
        except SearchError as e:
            errs.append("wikipedia: %s" % e)
        seen, uniq = set(), []
        for c in cands:
            key = c["url"].split("#")[0].rstrip("/")
            if key not in seen:
                seen.add(key)
                uniq.append(c)
        uniq = uniq[:6]
        if not uniq:
            raise SearchError("no candidates (%s)" % "; ".join(errs))

        def get(c):
            try:
                if c["src"] == "wikipedia" or "en.wikipedia.org/wiki/" in c["url"]:
                    t, txt = wiki_extract(urllib.parse.unquote(c["url"].rsplit("/", 1)[-1]).replace("_", " "), self.timeout)
                else:
                    t, txt = fetch_text(c["url"], timeout=8)
                return c, (t or c["title"]), txt, None
            except Exception as e:
                return c, c["title"], c.get("text", ""), str(e)[:120]   # fall back to the SERP snippet

        with ThreadPoolExecutor(max_workers=4) as ex:
            fetched = list(ex.map(get, uniq))
        pool = []   # (passage, doc_index)
        for di, (c, t, txt, err) in enumerate(fetched):
            for p in textproc.passages(txt or c.get("text", ""), size=700):
                pool.append((p, di))
        ranked = textproc.bm25_rank(query, [p for p, _ in pool])
        per_doc, picked = {}, []
        for s, i in ranked:
            p, di = pool[i]
            if s <= 0 or per_doc.get(di, 0) >= 2:
                continue
            per_doc[di] = per_doc.get(di, 0) + 1
            picked.append((di, p))
            if len(picked) >= 5:
                break
        items, order = [], []
        for di, p in picked:
            if di not in order:
                order.append(di)
        for di in order[:MAX_RESULTS]:
            c, t, _, _ = fetched[di]
            items.append({"title": t, "url": c["url"], "text": "\n".join(p for d, p in picked if d == di)})
        return items, len(uniq), {"candidates": len(uniq), "fetch_errors": [e for _, _, _, e in fetched if e],
                                  "serp_errors": errs}


# ------------------------------------------------------------------ offline local corpus (fallback)
class OfflineCorpus(Backend):
    id = "offline"
    kind = "LOCAL frozen Wikipedia corpus + BM25 (fallback, not live web)"

    def __init__(self, path=None, **kw):
        Backend.__init__(self, **kw)
        self.path = path or os.path.join(os.path.dirname(os.path.abspath(__file__)), "offline_corpus.jsonl")
        self.docs = None

    def _load(self):
        if self.docs is None:
            if not os.path.isfile(self.path):
                raise SearchError("offline corpus missing: %s" % self.path)
            self.docs = []
            with open(self.path, encoding="utf-8") as f:
                for line in f:
                    d = json.loads(line)
                    for p in textproc.passages(d["text"], size=700):
                        self.docs.append((d["title"], d["url"], p))

    def _search(self, query):
        self._load()
        ranked = textproc.bm25_rank(query, [p for _, _, p in self.docs])
        by_doc, order = {}, []
        for s, i in ranked[:40]:
            if s <= 0:
                break
            t, u, p = self.docs[i]
            if u not in by_doc:
                if len(order) >= MAX_RESULTS:
                    continue
                order.append(u)
                by_doc[u] = (t, [])
            if len(by_doc[u][1]) < 2:
                by_doc[u][1].append(p)
        return [{"title": by_doc[u][0] + " (offline snapshot)", "url": u, "text": "\n".join(by_doc[u][1])} for u in order], len(order), {}


REGISTRY = {"firecrawl": Firecrawl, "ddg": DuckDuckGo, "wikipedia": Wikipedia, "sdle": SdlePipeline,
            "offline": OfflineCorpus}


def make(backend_id, **kw):
    if backend_id not in REGISTRY:
        raise ValueError("unknown backend %r (choose from %s)" % (backend_id, ", ".join(REGISTRY)))
    return REGISTRY[backend_id](**kw)


def format_for_model(result, searches_left):
    """The exact text block the subject model receives (role=user; Gemma's template has no tool role)."""
    lines = ['SEARCH RESULTS for "%s":' % result.query]
    if result.error and not result.items:
        lines.append("(The search failed; no results are available.)")
    elif not result.items:
        lines.append("(No results.)")
    for i, it in enumerate(result.items, 1):
        lines.append("[%d] %s" % (i, it["title"] or "(untitled)"))
        lines.append("URL: %s" % it["url"])
        lines.append(it["text"])
        lines.append("")
    lines.append("END OF SEARCH RESULTS. Searches left: %d. Reply in the required format "
                 "(CONFIDENCE line, then either one SEARCH line or your answer ending with FINAL ANSWER)." % searches_left)
    return "\n".join(lines)
