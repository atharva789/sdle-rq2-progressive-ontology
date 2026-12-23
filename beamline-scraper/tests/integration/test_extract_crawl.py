"""Step 5 integration tests: fake Ollama client, retries, full CHESS fixture crawl, and eval scoring."""

from __future__ import annotations

import json
from pathlib import Path

from beamline_scraper.config import default_chess_config_path, load_config
from beamline_scraper.crawl import CrawlDeps, crawl
from beamline_scraper.extract import extract_energy_group, regex_extract_energy
from beamline_scraper.html import parse_html
from beamline_scraper.llm import LLMResponse, OllamaError
from beamline_scraper.models import BeamlineRecord, FetchedPage, FetchError

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "chess"
GOLD_DIR = Path(__file__).resolve().parents[2] / "eval" / "gold"


class FakeLLM:
    def __init__(self, responses: list[LLMResponse | Exception]) -> None:
        self._responses = list(responses)
        self.calls: list[tuple[str, str]] = []

    def chat(self, system: str, user: str, json_schema: dict[str, object]) -> LLMResponse:
        self.calls.append((system, user))
        nxt = self._responses.pop(0)
        if isinstance(nxt, Exception):
            raise nxt
        return nxt


def _fast_gold_json() -> str:
    gold = BeamlineRecord.model_validate_json((GOLD_DIR / "fast.json").read_text(encoding="utf-8"))
    return json.dumps({"entries": [e.model_dump() for e in gold.energy.entries]})


def test_extract_energy_retries_bad_json_and_invented_quote() -> None:
    cfg = load_config(default_chess_config_path())
    page = parse_html((FIXTURES / "fast.html").read_text(encoding="utf-8"), "https://www.chess.cornell.edu/users/fast-beamline")
    bad_quote_payload = json.dumps({
        "entries": [{
            "kind": "range", "min": 18, "max": 52, "values": [], "unit": "keV",
            "condition": "Si(111)", "evidence": {"cell": 3, "quote": "99 - 100 keV invented"},
        }]
    })
    llm = FakeLLM([
        LLMResponse(content="NOT JSON", done_reason="stop", duration_seconds=0.1),
        LLMResponse(content=bad_quote_payload, done_reason="stop", duration_seconds=0.1),
        LLMResponse(content=_fast_gold_json(), done_reason="stop", duration_seconds=0.1),
    ])
    group, rejected, traces = extract_energy_group(page, cfg, llm)
    assert group.status == "extracted"
    assert len(group.entries) == 4
    assert len(rejected) == 0
    assert len(traces) == 3
    assert "quote" in llm.calls[2][1].lower()


def test_extract_energy_handles_truncation_failure() -> None:
    cfg = load_config(default_chess_config_path())
    page = parse_html((FIXTURES / "fmb.html").read_text(encoding="utf-8"), "https://www.chess.cornell.edu/users/functional-materials-beamline")
    llm = FakeLLM([
        OllamaError("Response truncated (done_reason=length)"),
        OllamaError("Response truncated (done_reason=length)"),
        OllamaError("Response truncated (done_reason=length)"),
    ])
    group, rejected, traces = extract_energy_group(page, cfg, llm)
    assert group.status == "failed"
    assert len(group.entries) == 0
    assert len(traces) == 3


def test_full_chess_fixture_crawl_finds_8_beamlines_28_detectors_and_1_404() -> None:
    cfg = load_config(default_chess_config_path())
    manifest = json.loads((FIXTURES / "manifest.json").read_text(encoding="utf-8"))
    by_url: dict[str, dict[str, object]] = {m["url"]: m for m in manifest}
    gold_by_url: dict[str, BeamlineRecord] = {}
    for p in GOLD_DIR.glob("*.json"):
        if p.name == "detectors.json":
            continue
        rec = BeamlineRecord.model_validate_json(p.read_text(encoding="utf-8"))
        gold_by_url[rec.source.url] = rec

    def fake_fetch(url: str) -> FetchedPage | FetchError:
        entry = by_url.get(url)
        if entry is None or entry["status"] == 404:
            return FetchError(url=url, status_code=404, kind="http_error", message="HTTP 404")
        html_text = (FIXTURES / str(entry["name"])).read_text(encoding="utf-8")
        return FetchedPage(
            requested_url=url,
            final_url=str(entry["final_url"]),
            status_code=200,
            html=html_text,
            fetched_at="2026-12-23T06:40:00Z",
            sha256="a" * 64,
        )

    class GoldEchoLLM:
        def chat(self, system: str, user: str, json_schema: dict[str, object]) -> LLMResponse:
            for rec in gold_by_url.values():
                if any(e.evidence.quote[:12] in user for e in rec.energy.entries):
                    return LLMResponse(
                        content=json.dumps({"entries": [e.model_dump() for e in rec.energy.entries]}),
                        done_reason="stop",
                        duration_seconds=0.05,
                    )
            return LLMResponse(content='{"entries": []}', done_reason="stop", duration_seconds=0.05)

    res = crawl("https://www.chess.cornell.edu/users/beamlines", cfg, CrawlDeps(fetch=fake_fetch, llm=GoldEchoLLM()))
    assert len(res.beamlines) == 8
    assert len(res.detectors) == 28
    assert len(res.errors) == 1
    assert res.errors[0].status_code == 404
    fast = next(b for b in res.beamlines if "fast" in b.source.url)
    fmb = next(b for b in res.beamlines if "functional-materials" in b.source.url)
    flexx = next(b for b in res.beamlines if "flexx" in b.source.url)
    assert len(fast.energy.entries) == 4
    assert fmb.energy.entries[0].kind == "discrete" and len(fmb.energy.entries[0].values) == 4
    assert len(flexx.conflicts) == 1


def test_regex_baseline_extracts_fast_and_fmb_energy() -> None:
    cfg = load_config(default_chess_config_path())
    fast_page = parse_html((FIXTURES / "fast.html").read_text(encoding="utf-8"), "https://www.chess.cornell.edu/users/fast-beamline")
    fmb_page = parse_html((FIXTURES / "fmb.html").read_text(encoding="utf-8"), "https://www.chess.cornell.edu/users/functional-materials-beamline")
    fast_grp, _ = regex_extract_energy(fast_page, cfg)
    fmb_grp, _ = regex_extract_energy(fmb_page, cfg)
    assert len(fast_grp.entries) == 4
    assert len(fmb_grp.entries) == 1 and len(fmb_grp.entries[0].values) == 4
