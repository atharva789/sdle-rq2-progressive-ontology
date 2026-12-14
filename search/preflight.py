#!/usr/bin/env python3
"""READ-ONLY connectivity preflight for the web-search condition.  Fails fast; writes nothing unless --out.

Run it on the machine that will execute the agent loop (on Pioneer: the Code Server CPU session, i.e. the
client; the GPU Ollama nodes never need internet).  Stdlib only; no installs; no settings changed.

  python3 -m search.preflight                  # DNS + HTTPS reachability of every backend host, then 1 live query each
  python3 -m search.preflight --no-query       # reachability only (sends no search queries)
  python3 -m search.preflight --out $ALLOWED_DIR/sdle-rq2/results/preflight.json

Exit code 0 if at least one live backend works, 3 if none does (=> use --search-mode relay or offline)."""
import argparse
import json
import os
import socket
import sys
import time
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from search import backends  # noqa: E402

HOSTS = {"firecrawl": ["api.firecrawl.dev"], "ddg": ["lite.duckduckgo.com"], "wikipedia": ["en.wikipedia.org"],
         "sdle": ["lite.duckduckgo.com", "en.wikipedia.org"], "offline": []}


def probe(host, timeout=6):
    t0 = time.time()
    try:
        socket.getaddrinfo(host, 443)
    except Exception as e:
        return False, "DNS fail: %s" % e
    try:
        req = urllib.request.Request("https://%s/" % host, method="HEAD", headers={"User-Agent": backends.UA})
        urllib.request.urlopen(req, timeout=timeout)
        return True, "HTTPS ok %.1fs" % (time.time() - t0)
    except urllib.error.HTTPError as e:   # any HTTP status proves the TCP/TLS path works
        return True, "HTTPS reachable (HTTP %d) %.1fs" % (e.code, time.time() - t0)
    except Exception as e:
        return False, "HTTPS fail: %s: %s" % (type(e).__name__, str(e)[:100])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--backends", default="firecrawl,ddg,wikipedia,sdle,offline")
    ap.add_argument("--no-query", action="store_true")
    ap.add_argument("--out", default="")
    a = ap.parse_args()
    proxies = {k: ("set" if os.environ.get(k) else "") for k in ("http_proxy", "https_proxy", "HTTP_PROXY", "HTTPS_PROXY", "no_proxy")}
    report = {"host": socket.gethostname(), "time": time.strftime("%Y-%m-%d %H:%M:%S %Z"),
              "proxy_env": {k: v for k, v in proxies.items() if v}, "backends": {}}
    ok_any = False
    for b in [x.strip() for x in a.backends.split(",") if x.strip()]:
        hosts = {h: probe(h) for h in HOSTS.get(b, [])}
        reach = all(v[0] for v in hosts.values())
        entry = {"hosts": {h: v[1] for h, v in hosts.items()}, "reachable": reach}
        if b == "firecrawl":
            entry["key_present"] = bool(backends.firecrawl_key())   # never the key itself
        if reach and not a.no_query:
            ok, detail = backends.make(b).preflight()
            entry["live_query"] = detail
            entry["ok"] = ok
        else:
            entry["ok"] = reach and a.no_query
        ok_any = ok_any or (entry["ok"] and b != "offline")
        report["backends"][b] = entry
        print("%-10s %-5s %s" % (b, "OK" if entry["ok"] else "FAIL", json.dumps(entry)[:300]))
    if a.out:
        with open(a.out, "w") as f:
            json.dump(report, f, indent=1)
    if not ok_any:
        print("NO live web backend works from this machine -> use --search-mode relay (store-and-forward) "
              "or the 'offline' backend; see docs/WEB_SEARCH.md section 6.")
    sys.exit(0 if ok_any else 3)


if __name__ == "__main__":
    main()
