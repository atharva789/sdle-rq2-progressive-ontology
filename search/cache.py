"""Search cache + store-and-forward relay for nodes without outbound HTTP.

mode = "live"    : look up (backend, normalized query) in the cache; on a miss call the backend live and append.
mode = "relay"   : cache only.  On a miss, append the query to pending_queries.jsonl and raise PendingSearch;
                   the runner skips that attempt (it is retried on the next resume).  On the box,
                   search/fulfil_pending.py answers the pending queries live and appends them to the cache;
                   upload the cache back and re-run with the same RUN_ID.  At temperature 0 / fixed seed the
                   model re-issues the same query, so each round advances every pending question by one search.
The cache file is JSONL, append-only, flock-protected (two runner processes may share it).
"""
import fcntl
import json
import os
import re

from .backends import SearchResult


class PendingSearch(Exception):
    pass


def norm_query(q):
    return re.sub(r"\s+", " ", q.strip().lower())


class SearchCache(object):
    def __init__(self, path, mode="live", pending_path=None):
        self.path, self.mode = path, mode
        self.pending_path = pending_path or os.path.join(os.path.dirname(path) or ".", "pending_queries.jsonl")
        self.mem = {}
        self._load()

    def _load(self):
        if os.path.isfile(self.path):
            with open(self.path, encoding="utf-8") as f:
                for line in f:
                    line = line.strip()
                    if not line:
                        continue
                    try:
                        d = json.loads(line)
                    except ValueError:
                        continue
                    if not d.get("error"):        # failed live calls are not cached as answers
                        self.mem[(d["backend"], norm_query(d["query"]))] = d

    def _append(self, path, obj):
        with open(path, "a", encoding="utf-8") as f:
            fcntl.flock(f, fcntl.LOCK_EX)
            try:
                f.write(json.dumps(obj, ensure_ascii=False) + "\n")
                f.flush()
            finally:
                fcntl.flock(f, fcntl.LOCK_UN)

    def get(self, backend, query):
        """Returns (SearchResult, cache_hit)."""
        key = (backend.id, norm_query(query))
        if key in self.mem:
            return SearchResult.from_dict(self.mem[key]), True
        if self.mode == "relay":
            self._append(self.pending_path, {"backend": backend.id, "query": query})
            raise PendingSearch("%s: %s" % (backend.id, query))
        res = backend.search(query)
        d = res.to_dict()
        self._append(self.path, d)
        if not res.error:
            self.mem[key] = d
        return res, False
