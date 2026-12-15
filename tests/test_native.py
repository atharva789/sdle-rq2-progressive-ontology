#!/usr/bin/env python3
"""Unit tests: Gemma 4 tool-call parser, native tool loop (limits, forced, normgate), confidence normalization.
The HF chat-template test runs only where transformers + the google/gemma-4-E2B-it tokenizer are available
(set GEMMA4_TOKENIZER=<repo id or dir>)."""
import math, os, random, statistics, sys, unittest
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
sys.path[:0] = [os.path.join(ROOT, "client"), os.path.join(ROOT, "analysis"), ROOT]
import native_tools as nt                       # noqa: E402
import confidence as cf                          # noqa: E402
from search.backends import SearchResult         # noqa: E402

Q = '<|"|>'


class FakeCache(object):
    def __init__(self):
        self.queries = []

    def get(self, backend, q):
        self.queries.append(q)
        return SearchResult(backend="fake", query=q, items=[{"title": "T", "url": "http://x/" + str(len(self.queries)), "text": "passage"}],
                            latency_s=0.0), False


def scripted(replies):
    it = iter(replies)
    seen = []

    def chat(msgs, tools):
        seen.append([dict(m) for m in msgs])
        r = next(it)
        return {"content": r.get("content", ""), "tool_calls": [dict(c) for c in r.get("calls", [])], "raw": "", "parse_errors": []}
    return chat, seen


def call(q):
    return {"name": "web_search", "arguments": {"query": q}}


class TestParser(unittest.TestCase):
    def test_single_call(self):
        txt = "<|tool_call>call:web_search{query:%sDiamond I15 wavelength%s}<tool_call|><turn|>" % (Q, Q)
        c, calls, err = nt.parse_gemma4_output(txt)
        self.assertEqual(calls, [{"name": "web_search", "arguments": {"query": "Diamond I15 wavelength"}}]); self.assertEqual(err, []); self.assertEqual(c, "")

    def test_nested_and_scalars(self):
        txt = "<|tool_call>call:f{a:%sx, y}%s,n:3,b:true,l:[%sp%s,2],o:{k:%sv%s}}<tool_call|>" % (Q, Q, Q, Q, Q, Q)
        _, calls, err = nt.parse_gemma4_output(txt)
        self.assertEqual(calls[0]["arguments"], {"a": "x, y}", "n": 3, "b": True, "l": ["p", 2], "o": {"k": "v"}})

    def test_answer_and_thought(self):
        c, calls, _ = nt.parse_gemma4_output("<|channel>thought\nhmm<channel|>CONFIDENCE: 80\nFINAL ANSWER: 1.54 A<turn|>")
        self.assertEqual(calls, []); self.assertEqual(c, "CONFIDENCE: 80\nFINAL ANSWER: 1.54 A"); self.assertEqual(nt.last_confidence(c), 80)

    def test_malformed(self):
        _, calls, err = nt.parse_gemma4_output("<|tool_call>call:web_search{query:%sunterminated}<tool_call|>" % Q)
        self.assertEqual(calls, []); self.assertEqual(len(err), 1)
        self.assertTrue(nt.has_call_markers("call:web_search{query"))


class TestLoop(unittest.TestCase):
    def test_gated_no_search(self):
        chat, _ = scripted([{"content": "CONFIDENCE: 90\nFINAL ANSWER: x"}])
        a, tr = nt.run_native_agent(chat, "QUESTION: q", "sys", None, FakeCache())
        self.assertEqual(tr["tool_calls"], 0); self.assertEqual(tr["final_confidence"], 90)

    def test_tool_messages_and_limit(self):
        cache = FakeCache()
        chat, seen = scripted([{"calls": [call("a")]}, {"calls": [call("b"), call("c")]}, {"calls": [call("d")]},
                               {"content": "CONFIDENCE: 40\nFINAL ANSWER: y"}])
        a, tr = nt.run_native_agent(chat, "QUESTION: q", "sys", None, cache, max_calls=3, format_results=lambda r, left: "RES " + r.query)
        self.assertEqual(cache.queries, ["a", "b", "c"]); self.assertTrue(tr["limit_hit"]); self.assertEqual(tr["tool_calls"], 3)
        m = seen[1]
        self.assertEqual(m[2]["role"], "assistant"); self.assertEqual(m[2]["tool_calls"][0]["function"]["name"], "web_search")
        self.assertEqual(m[3]["role"], "tool"); self.assertEqual(m[3]["content"], "RES a"); self.assertEqual(m[3]["tool_call_id"], m[2]["tool_calls"][0]["id"])
        self.assertEqual(seen[3][-1]["content"], nt.LIMIT_TOOL_MSG)

    def test_forced_retry(self):
        chat, seen = scripted([{"content": "CONFIDENCE: 90\nFINAL ANSWER: x"}, {"calls": [call("a")]}, {"content": "CONFIDENCE: 70\nFINAL ANSWER: y"}])
        a, tr = nt.run_native_agent(chat, "QUESTION: q", "sys", None, FakeCache(), policy="forced", format_results=lambda r, l: "R")
        self.assertEqual(tr["force_reminders"], 1); self.assertEqual(tr["tool_calls"], 1); self.assertIn("y", a)
        self.assertEqual(seen[1][-1]["content"], nt.FORCE_MSG)

    def test_normgate(self):
        for conf, trig in ((10, True), (95, False)):
            chat, seen = scripted([{"content": "CONFIDENCE: %d\nFINAL ANSWER: x" % conf}, {"calls": [call("a")]}, {"content": "CONFIDENCE: 70\nFINAL ANSWER: y"}])
            gate = lambda c: (c < 50, {"phi": c / 100.0})
            a, tr = nt.run_native_agent(chat, "QUESTION: q", "sys", None, FakeCache(), policy="normgate", normgate=gate, format_results=lambda r, l: "R")
            self.assertEqual(tr["normgate"]["triggered"], trig); self.assertEqual(tr["tool_calls"], 1 if trig else 0)

    def test_bad_tool(self):
        chat, seen = scripted([{"calls": [{"name": "python", "arguments": {}}]}, {"content": "CONFIDENCE: 5\nFINAL ANSWER: UNKNOWN"}])
        a, tr = nt.run_native_agent(chat, "QUESTION: q", "sys", None, FakeCache())
        self.assertEqual(tr["unknown_tool_calls"], 1); self.assertEqual(tr["tool_calls"], 0)


class TestConfidence(unittest.TestCase):
    def test_welford(self):
        rn = cf.RunningNormal(min_n=1, sd_floor=0.0)
        xs = [random.Random(1).uniform(0, 100) for _ in range(50)]
        for x in xs:
            rn.update("k", x)
        n, m, sd = rn.stats("k")
        self.assertAlmostEqual(m, statistics.mean(xs)); self.assertAlmostEqual(sd, statistics.stdev(xs))

    def test_causal(self):
        rn = cf.RunningNormal(min_n=2)
        self.assertEqual(rn.score_then_update("k", 50), (None, None))
        rn.update("k", 70)
        z, p = rn.score_then_update("k", 100)
        self.assertAlmostEqual(z, (100 - 60) / statistics.stdev([50, 70])); self.assertAlmostEqual(p, cf.phi(z))

    def test_auroc(self):
        self.assertEqual(cf.auroc([1, 2, 3, 4], [0, 0, 1, 1]), 1.0)
        self.assertEqual(cf.auroc([1, 1, 1, 1], [0, 1, 0, 1]), 0.5)
        self.assertAlmostEqual(cf.auroc([1, 3, 2, 4], [0, 0, 1, 1]), 0.75)

    def test_monotone_within_key_no_gain(self):
        r = random.Random(7)
        conf = [r.choice([60, 70, 80, 90, 95]) for _ in range(80)]
        y = [r.random() < c / 100.0 for c in conf]
        off, _ = cf.offline_normalize(conf, ["m"] * len(conf))
        self.assertAlmostEqual(cf.auroc(conf, y), cf.auroc([p for _, p in off], y))

    def test_pooled_drift_can_change(self):
        # model A always ~90, model B ~50; within each, higher = correct.  Pooled raw AUROC is confounded by scale.
        conf = [88, 92, 88, 92, 48, 52, 48, 52]; y = [0, 1, 0, 1, 0, 1, 0, 1]; keys = ["A"] * 4 + ["B"] * 4
        off, _ = cf.offline_normalize(conf, keys)
        self.assertLess(cf.auroc(conf, y), 1.0); self.assertEqual(cf.auroc([p for _, p in off], y), 1.0)

    def test_degeneracy(self):
        d = cf.degeneracy([90] * 9 + [80], [1, 0] * 5)
        self.assertTrue(d["near_constant"]); self.assertTrue(d["heavy_overlap"])
        self.assertLess(abs(cf.ece([0.9, 0.9], [1, 0]) - 0.4), 1e-9)


@unittest.skipUnless(os.environ.get("GEMMA4_TOKENIZER"), "set GEMMA4_TOKENIZER to test the real Gemma 4 chat template")
class TestHFTemplate(unittest.TestCase):
    def test_roundtrip(self):
        from transformers import AutoTokenizer
        tok = AutoTokenizer.from_pretrained(os.environ["GEMMA4_TOKENIZER"])
        msgs = [{"role": "system", "content": nt.system_native(False, 3)}, {"role": "user", "content": "QUESTION: q?"},
                {"role": "assistant", "content": "", "tool_calls": [{"id": "call_0", "type": "function",
                 "function": {"name": "web_search", "arguments": {"query": "Cu K-alpha1 wavelength"}}}]},
                {"role": "tool", "tool_call_id": "call_0", "name": "web_search", "content": "RESULT TEXT 1.5406"}]
        s = tok.apply_chat_template(msgs, tools=[nt.WEB_SEARCH_TOOL], tokenize=False, add_generation_prompt=True, enable_thinking=False)
        self.assertIn("web_search", s.split("QUESTION")[0])              # tool declared before the question
        self.assertIn("RESULT TEXT 1.5406", s)
        self.assertIn("call:web_search{", s)
        gen = "<|tool_call>call:web_search{query:%sCu K-alpha1 wavelength%s}<tool_call|>" % (Q, Q)
        _, calls, err = nt.parse_gemma4_output(gen)
        self.assertEqual(calls[0]["arguments"]["query"], "Cu K-alpha1 wavelength")
        if hasattr(tok, "parse_response"):
            pr = tok.parse_response(gen, prefix=s)
            fn = pr["tool_calls"][0].get("function", pr["tool_calls"][0])
            self.assertEqual(fn["name"], "web_search"); self.assertEqual(fn["arguments"]["query"], "Cu K-alpha1 wavelength")
        print("\n--- rendered template (tail) ---\n" + s[-700:])


if __name__ == "__main__":
    unittest.main(verbosity=1)
