"""End-to-end tests: local server crawl (all 5 groups + detector linking), atomic store, CLI exit codes."""

from __future__ import annotations

import json
from pathlib import Path

import httpx
import respx

from beamline_scraper.cli import main
from beamline_scraper.models import BeamlineRecord

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "chess"
GOLD_DIR = Path(__file__).resolve().parents[2] / "eval" / "gold"


def test_cli_exit_code_2_invalid_url(tmp_path: Path) -> None:
    code = main(["run", "https://evil.example/page", "--out", str(tmp_path)])
    assert code == 2


@respx.mock
def test_cli_exit_code_3_ollama_unreachable(tmp_path: Path) -> None:
    respx.get("http://localhost:11434/api/tags").mock(side_effect=httpx.ConnectError("down"))
    code = main(["run", "https://www.chess.cornell.edu/users/fast-beamline", "--single", "--out", str(tmp_path)])
    assert code == 3


@respx.mock
def test_cli_single_detector_skips_ollama_and_writes_outputs(tmp_path: Path) -> None:
    respx.get("https://www.chess.cornell.edu/robots.txt").mock(return_value=httpx.Response(200, text=""))
    respx.get("https://www.chess.cornell.edu/users/resources/detectors").mock(
        return_value=httpx.Response(200, text=(FIXTURES / "detectors.html").read_text(encoding="utf-8"))
    )
    code = main([
        "run", "https://www.chess.cornell.edu/users/resources/detectors",
        "--single", "--out", str(tmp_path),
    ])
    assert code == 0
    run_dirs = [p for p in tmp_path.iterdir() if p.is_dir() and not p.name.startswith(".")]
    assert len(run_dirs) == 1
    det_lines = (run_dirs[0] / "detectors.jsonl").read_text(encoding="utf-8").strip().splitlines()
    assert len(det_lines) == 28
    assert (run_dirs[0] / "report.md").is_file()
    assert (run_dirs[0] / "config.json").is_file()


@respx.mock
def test_cli_exit_code_4_when_start_url_fails(tmp_path: Path) -> None:
    respx.get("https://www.chess.cornell.edu/robots.txt").mock(return_value=httpx.Response(200, text=""))
    respx.get("https://www.chess.cornell.edu/users/resources/detectors").mock(
        return_value=httpx.Response(403, text="Forbidden")
    )
    code = main([
        "run", "https://www.chess.cornell.edu/users/resources/detectors",
        "--single", "--out", str(tmp_path),
    ])
    assert code == 4


@respx.mock
def test_e2e_directory_two_beamlines_detectors_and_404(tmp_path: Path) -> None:
    mini_dir = """
    <html><body><main><h1>Directory</h1>
    <table>
      <tr><th>Beamline</th><th>Beamline Acronym</th><th>Beamline Number</th><th>Photon Energy Range</th><th>Partner</th><th>Research Focus</th></tr>
      <tr><td><a href="/users/fast-beamline">FAST</a></td><td>FAST</td><td>3A</td><td>20-70 keV</td><td>CHEXS</td><td>Metals</td></tr>
      <tr><td><a href="/users/functional-materials-beamline">FMB</a></td><td>FMB</td><td>3B</td><td>9-29 keV</td><td>MSN-C</td><td>Materials</td></tr>
      <tr><td><a href="/users/missing-beamline">MISSING</a></td><td>MISS</td><td>9Z</td><td>10-20 keV</td><td>CHEXS</td><td>None</td></tr>
    </table>
    </main></body></html>
    """
    fast_gold = BeamlineRecord.model_validate_json((GOLD_DIR / "fast.json").read_text(encoding="utf-8"))
    fmb_gold = BeamlineRecord.model_validate_json((GOLD_DIR / "fmb.json").read_text(encoding="utf-8"))

    def fake_ollama(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content.decode("utf-8"))
        usr = body["messages"][1]["content"]
        rec = fast_gold if ("18 - 52 keV" in usr or "RAMS2" in usr or "2.25 mm" in usr) else fmb_gold
        low = usr.lower()
        if "photon energy" in low:
            entries = [e.model_dump() for e in rec.energy.entries]
        elif "beam size" in low:
            entries = [e.model_dump() for e in rec.beam_size.entries]
        elif "detector" in low:
            entries = [e.model_dump() for e in rec.detectors.entries]
        elif "technique" in low:
            entries = [e.model_dump() for e in rec.techniques.entries]
        else:
            entries = [e.model_dump() for e in rec.sample_environment.entries]
        return httpx.Response(200, json={"message": {"content": json.dumps({"entries": entries})}, "done_reason": "stop"})

    respx.get("http://localhost:11434/api/tags").mock(
        return_value=httpx.Response(200, json={"models": [{"name": "gemma4:e2b", "digest": "sha256:test"}]})
    )
    respx.post("http://localhost:11434/api/chat").mock(side_effect=fake_ollama)
    respx.get("https://www.chess.cornell.edu/robots.txt").mock(return_value=httpx.Response(200, text=""))
    respx.get("https://www.chess.cornell.edu/users/beamlines").mock(return_value=httpx.Response(200, text=mini_dir))
    respx.get("https://www.chess.cornell.edu/users/fast-beamline").mock(
        return_value=httpx.Response(200, text=(FIXTURES / "fast.html").read_text(encoding="utf-8"))
    )
    respx.get("https://www.chess.cornell.edu/users/functional-materials-beamline").mock(
        return_value=httpx.Response(200, text=(FIXTURES / "fmb.html").read_text(encoding="utf-8"))
    )
    respx.get("https://www.chess.cornell.edu/users/missing-beamline").mock(return_value=httpx.Response(404, text="Not found"))
    respx.get("https://www.chess.cornell.edu/users/resources/detectors").mock(
        return_value=httpx.Response(200, text=(FIXTURES / "detectors.html").read_text(encoding="utf-8"))
    )

    code = main([
        "run", "https://www.chess.cornell.edu/users/beamlines",
        "--follow", "--out", str(tmp_path), "--no-sleep",
    ])
    assert code == 0
    run_dirs = [p for p in tmp_path.iterdir() if p.is_dir() and not p.name.startswith(".")]
    assert len(run_dirs) == 1
    run_dir = run_dirs[0]
    beamlines = [json.loads(ln) for ln in (run_dir / "beamlines.jsonl").read_text(encoding="utf-8").splitlines() if ln]
    links = [json.loads(ln) for ln in (run_dir / "links.jsonl").read_text(encoding="utf-8").splitlines() if ln]
    assert len(beamlines) == 2
    assert len(links) == 6
    assert "404" in (run_dir / "report.md").read_text(encoding="utf-8")

    eval_code = main(["eval", "--run", str(run_dir)])
    assert eval_code == 0
