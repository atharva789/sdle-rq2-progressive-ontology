"""Unit tests (stdlib unittest, no network, no model): parser, loop control, budget, formal verifier.
  python3 -m unittest discover -s tests -v"""
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "client"))
import agent_loop                                    # noqa: E402
from search.backends import SearchResult, fit_budget, format_for_model  # noqa: E402
from search import textproc                          # noqa: E402
from verify import formal                            # noqa: E402


class FakeBackend(object):
    id = "fake"

    def __init__(self):
        self.calls = []

    def search(self, q):
        self.calls.append(q)
        return SearchResult("fake", q, [{"title": "T", "url": "https://x.org/a", "text": "lambda = 12.398/E"}], 0.01)


class FakeCache(object):
    def get(self, backend, q):
        return backend.search(q), False


def scripted(replies):
    it = iter(replies)
    seen = []

    def chat(msgs):
        seen.append([dict(m) for m in msgs])
        return {"content": next(it), "prompt_eval_count": 10, "eval_count": 5, "done_reason": "stop", "latency_s": 0.01}
    return chat, seen


class ParserTests(unittest.TestCase):
    def test_search_line(self):
        p = agent_loop.parse_reply("CONFIDENCE: 30\nSEARCH: Cu K-alpha1 wavelength")
        self.assertEqual((p["action"], p["query"], p["confidence"]), ("search", "Cu K-alpha1 wavelength", 30))

    def test_markdown_and_quotes(self):
        p = agent_loop.parse_reply("**CONFIDENCE:** 20%\n**SEARCH:** \"beamline I15 source\"")
        self.assertEqual((p["action"], p["query"], p["confidence"]), ("search", "beamline I15 source", 20))

    def test_hallucinated_tail_is_cut(self):
        p = agent_loop.parse_reply("CONFIDENCE: 10\nSEARCH: x ray\nSEARCH RESULTS: fake\nFINAL ANSWER: 3")
        self.assertEqual(p["action"], "search")
        self.assertTrue(p["kept_text"].endswith("SEARCH: x ray"))
        self.assertGreater(p["discarded_tail_chars"], 0)

    def test_answer(self):
        p = agent_loop.parse_reply("CONFIDENCE: 95\nlambda = 0.4133 A\nFINAL ANSWER: 0.4133 Å")
        self.assertEqual(p["action"], "answer")

    def test_final_before_search_is_answer(self):
        p = agent_loop.parse_reply("FINAL ANSWER: 1.5406 Å\nSEARCH: confirm")
        self.assertEqual(p["action"], "answer")

    def test_search_results_word_not_a_call(self):
        p = agent_loop.parse_reply("SEARCH RESULTS were unclear\nFINAL ANSWER: UNKNOWN")
        self.assertEqual(p["action"], "answer")


class LoopTests(unittest.TestCase):
    def test_no_search_when_confident(self):
        chat, seen = scripted(["CONFIDENCE: 90\nFINAL ANSWER: 1.5406 Å"])
        b = FakeBackend()
        ans, tr = agent_loop.run_agent(chat, "QUESTION: q", "sys", b, FakeCache())
        self.assertEqual(tr["tool_calls"], 0)
        self.assertEqual(b.calls, [])
        self.assertIn("FINAL ANSWER", ans)

    def test_one_search_then_answer(self):
        chat, seen = scripted(["CONFIDENCE: 20\nSEARCH: energy wavelength", "CONFIDENCE: 90\nFINAL ANSWER: 0.4133 Å"])
        b = FakeBackend()
        ans, tr = agent_loop.run_agent(chat, "QUESTION: q", "sys", b, FakeCache())
        self.assertEqual(tr["tool_calls"], 1)
        self.assertEqual(seen[1][-1]["role"], "user")                # tool result goes back as a user turn
        self.assertTrue(seen[1][-1]["content"].startswith('SEARCH RESULTS for "energy wavelength"'))
        self.assertIn("Searches left: 2", seen[1][-1]["content"])

    def test_search_cap(self):
        chat, seen = scripted(["SEARCH: a", "SEARCH: b", "SEARCH: c", "SEARCH: d", "CONFIDENCE: 5\nFINAL ANSWER: UNKNOWN"])
        b = FakeBackend()
        ans, tr = agent_loop.run_agent(chat, "QUESTION: q", "sys", b, FakeCache(), max_calls=3)
        self.assertEqual(b.calls, ["a", "b", "c"])
        self.assertTrue(tr["limit_hit"])
        self.assertEqual(seen[4][-1]["content"], agent_loop.LIMIT_MSG)
        self.assertIn("UNKNOWN", ans)

    def test_gate_nudge(self):
        chat, seen = scripted(["CONFIDENCE: 10\nFINAL ANSWER: 3 GeV", "CONFIDENCE: 10\nSEARCH: ring energy", "FINAL ANSWER: 3.0 GeV"])
        b = FakeBackend()
        ans, tr = agent_loop.run_agent(chat, "QUESTION: q", "sys", b, FakeCache(), gate_conf=50)
        self.assertEqual(tr["gate_nudges"], 1)
        self.assertEqual(tr["tool_calls"], 1)


    def test_forced_policy(self):
        chat, seen = scripted(["CONFIDENCE: 95\nFINAL ANSWER: 1.54 Å", "CONFIDENCE: 95\nSEARCH: Cu K-alpha1", "FINAL ANSWER: 1.5406 Å"])
        b = FakeBackend()
        ans, tr = agent_loop.run_agent(chat, "QUESTION: q", "sys", b, FakeCache(), policy="forced")
        self.assertEqual(tr["force_reminders"], 1)
        self.assertEqual(seen[1][-1]["content"], agent_loop.FORCE_MSG)
        self.assertEqual(b.calls, ["Cu K-alpha1"])
        self.assertIn("1.5406", ans)


class BudgetTests(unittest.TestCase):
    def test_budget(self):
        items = [{"title": "t%d" % i, "url": "u", "text": "word " * 2000} for i in range(5)]
        out = fit_budget(items, 6000)
        self.assertLessEqual(sum(len(i["text"]) for i in out), 6000 + 3 * 4)
        self.assertLessEqual(len(out), 3)

    def test_format(self):
        r = SearchResult("x", "q", [], 0.0, error="HTTP 403")
        self.assertIn("search failed", format_for_model(r, 1))

    def test_bm25(self):
        ranked = textproc.bm25_rank("bragg angle silicon", ["cats and dogs", "the bragg angle of silicon 111", "angle"])
        self.assertEqual(ranked[0][1], 1)


class FormalTests(unittest.TestCase):
    def v(self, cq, resp):
        return formal.verify(cq, resp)["verdict"]

    def test_numeric_units(self):
        self.assertEqual(self.v("CQ-T3-01", "lambda = 12.398/30.0 = 0.4133 Å\nFINAL ANSWER: 0.4133 Å"), "VERIFIED")
        self.assertEqual(self.v("CQ-T3-01", "FINAL ANSWER: 0.04133 nm"), "VERIFIED")
        self.assertEqual(self.v("CQ-T3-01", "FINAL ANSWER: 0.4133 keV"), "REFUTED")
        self.assertEqual(self.v("CQ-T3-01", "FINAL ANSWER: 4.133 Å"), "REFUTED")

    def test_unsound(self):
        r = "λ = 1.24 nm\nd = 3.1356 Å\nθ = 11.40°\nFINAL ANSWER: 11.40°"
        self.assertEqual(self.v("CQ-T4-05", r), "CORRECT_BUT_UNSOUND")

    def test_sets(self):
        self.assertEqual(self.v("CQ-T4-04", "FINAL ANSWER: P02, I15, I09"), "VERIFIED")
        self.assertEqual(self.v("CQ-T4-04", "FINAL ANSWER: P02, I15, I09, P07"), "REFUTED")
        self.assertEqual(self.v("CQ-T2-03", "FINAL ANSWER: CrystalMonochromator, MultilayerMonochromator, DoubleCrystalMonochromator, LaueMonochromator"), "VERIFIED")
        self.assertEqual(self.v("CQ-T2-03", "FINAL ANSWER: Crystal monochromator, multilayer monochromator, DCM, Laue monochromator"), "VERIFIED")
        self.assertEqual(self.v("CQ-T1-03", "FINAL ANSWER: DoubleCrystalMonochromator"), "REFUTED")
        self.assertEqual(self.v("CQ-T3-04", "FINAL ANSWER: P02_FP"), "PARTIAL")
        self.assertEqual(self.v("CQ-T3-04", "FINAL ANSWER: P02_FP (flat-panel detector)"), "VERIFIED")

    def test_composite_and_choice(self):
        self.assertEqual(self.v("CQ-T5-02", "FINAL ANSWER: Yes, with the hot-air blower B04_Blower, 7.5 min"), "VERIFIED")
        self.assertEqual(self.v("CQ-T5-02", "FINAL ANSWER: Yes, the blower; 7 min 30 s"), "VERIFIED")
        self.assertEqual(self.v("CQ-T2-05", "FINAL ANSWER: Cu K-alpha1, longer wavelength than Mo"), "VERIFIED")
        self.assertEqual(self.v("CQ-T2-05", "FINAL ANSWER: Mo K-alpha1"), "REFUTED")
        self.assertEqual(self.v("CQ-T1-02", "FINAL ANSWER: spacing"), "NOT_VERIFIABLE")
        self.assertEqual(self.v("CQ-T1-01", "FINAL ANSWER: UNKNOWN"), "NO_ANSWER")


if __name__ == "__main__":
    unittest.main()
