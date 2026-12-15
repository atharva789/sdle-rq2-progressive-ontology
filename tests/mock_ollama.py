#!/usr/bin/env python3
"""Tiny stdlib mock of the Ollama endpoints the runners use (/api/version, /api/tags, /api/chat, /api/generate).
Used by tests/test_runner_e2e.sh to test client/run_rq2_web.py end to end WITHOUT a model.
Subject behaviour: web prompt + no results yet -> 'SEARCH: <first words of the question>' (plus a hallucinated
tail that the loop must cut); after results -> an answer; plain prompt -> 'FINAL ANSWER: UNKNOWN'.
Judge requests (with 'format') -> {"score": 0}.
  python3 tests/mock_ollama.py 11599"""
import json
import sys
from http.server import BaseHTTPRequestHandler, HTTPServer

MODELS = ["hf.co/unsloth/gemma-3-4b-it-GGUF:Q4_K_M", "mistral-small3.2:24b"]


class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _send(self, obj):
        b = json.dumps(obj).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)

    def do_GET(self):
        if self.path == "/api/version":
            return self._send({"version": "0.13.5-mock"})
        if self.path == "/api/tags":
            return self._send({"models": [{"name": m, "model": m, "digest": "mock"} for m in MODELS]})
        self.send_error(404)

    def do_POST(self):
        d = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        if self.path == "/api/generate":
            return self._send({"done": True})
        msgs = d.get("messages", [])
        if d.get("tools"):     # native tool calling: call web_search once, then answer
            if not any(m.get("role") == "tool" for m in msgs):
                q = msgs[1]["content"].replace("QUESTION:", "").split("?")[0].split()[-6:]
                return self._send({"message": {"role": "assistant", "content": "", "tool_calls": [
                    {"id": "call_mock", "function": {"name": "web_search", "arguments": {"query": " ".join(q)}}}]},
                    "prompt_eval_count": 60, "eval_count": 12, "eval_duration": 10 ** 8, "done_reason": "stop", "done": True})
            assert all(m.get("tool_name") == "web_search" for m in msgs if m.get("role") == "tool")
            content = "Using the tool result.\nCONFIDENCE: %d\nFINAL ANSWER: UNKNOWN" % (40 + 7 * len(msgs))
        elif d.get("format"):
            content = json.dumps({"score": 0, "reason": "mock judge"})
        elif "web search tool" in msgs[0]["content"]:
            if not any(m["content"].startswith("SEARCH RESULTS") for m in msgs if m["role"] == "user"):
                q = msgs[-1]["content"].replace("QUESTION:", "").split("?")[0].split()[-6:]
                content = "CONFIDENCE: 20\nSEARCH: %s\nSEARCH RESULTS for fake: hallucinated" % " ".join(q)
            else:
                content = "CONFIDENCE: 70\nUsing the results.\nFINAL ANSWER: UNKNOWN"
        else:
            conf = "CONFIDENCE: %d\n" % (30 + len(msgs[1]["content"]) % 50) if "CONFIDENCE:" in msgs[0]["content"] else ""
            content = "I am not sure.\n" + conf + "FINAL ANSWER: UNKNOWN"
        self._send({"message": {"role": "assistant", "content": content}, "prompt_eval_count": 50, "eval_count": 10,
                    "done_reason": "stop", "done": True})


if __name__ == "__main__":
    HTTPServer(("127.0.0.1", int(sys.argv[1]) if len(sys.argv) > 1 else 11599), H).serve_forever()
