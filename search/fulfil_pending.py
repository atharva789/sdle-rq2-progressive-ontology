#!/usr/bin/env python3
"""BOX-SIDE half of the store-and-forward relay (see search/cache.py).

  python3 -m search.fulfil_pending --pending results/<RUN>/pending_queries.jsonl --cache results/<RUN>/search_cache.jsonl

Answers every pending (backend, query) live from a machine WITH internet and appends it to the cache.
Then copy the cache back to the HPC run directory (OnDemand Files > Upload) and resume the run."""
import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from search.backends import make            # noqa: E402
from search.cache import SearchCache, norm_query  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pending", required=True)
    ap.add_argument("--cache", required=True)
    a = ap.parse_args()
    cache = SearchCache(a.cache, mode="live")
    todo, seen = [], set()
    with open(a.pending, encoding="utf-8") as f:
        for line in f:
            d = json.loads(line)
            k = (d["backend"], norm_query(d["query"]))
            if k not in seen and k not in cache.mem:
                seen.add(k)
                todo.append(d)
    print("pending unique queries: %d" % len(todo))
    for d in todo:
        res, hit = cache.get(make(d["backend"]), d["query"])
        print("%-10s %-60s -> %s" % (d["backend"], d["query"][:60], res.error or "%d results" % len(res.items)))


if __name__ == "__main__":
    main()
