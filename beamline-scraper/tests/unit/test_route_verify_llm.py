"""Step 5 unit tests: route.py, verify.py, prompts.py, and llm.py."""

from __future__ import annotations

from pathlib import Path

import httpx
import pytest
import respx

from beamline_scraper.config import default_chess_config_path, load_config
from beamline_scraper.html import parse_html
from beamline_scraper.llm import OllamaClient, OllamaError, split_cells_for_prompt
from beamline_scraper.models import BeamSizeEntry, EnergyEntry, Evidence, PageCell
from beamline_scraper.prompts import build_energy_messages
from beamline_scraper.route import route_cells
from beamline_scraper.verify import verify_beam_size_entries, verify_energy_entries

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "chess"


def test_route_pipoxs_uses_monochromators_fallback_for_energy() -> None:
    cfg = load_config(default_chess_config_path())
    page = parse_html((FIXTURES / "pipoxs.html").read_text(encoding="utf-8"), "https://www.chess.cornell.edu/users/pipoxs-beamline")
    routed = route_cells(page, cfg)
    assert len(routed["energy"]) == 1
    assert "monochromator" in routed["energy"][0].label.lower()
    assert len(routed["detectors"]) >= 1
    assert len(routed["sample_environment"]) >= 1


def test_route_fast_routes_capabilities_to_detectors_and_techniques() -> None:
    cfg = load_config(default_chess_config_path())
    page = parse_html((FIXTURES / "fast.html").read_text(encoding="utf-8"), "https://www.chess.cornell.edu/users/fast-beamline")
    routed = route_cells(page, cfg)
    assert any("photon energy range" in c.label.lower() for c in routed["energy"])
    assert any("capabilities" in c.label.lower() for c in routed["detectors"])
    assert any("capabilities" in c.label.lower() for c in routed["techniques"])


def test_prompts_use_invented_beamline_not_chess() -> None:
    cells = (PageCell(index=0, label="Photon Energy Range", value="10 - 20 keV"),)
    system, user = build_energy_messages(cells)
    assert "<cells>" in system and "<cells>" in user
    for chess_name in ("FAST", "PIPOXS", "BioSAXS", "FlexX", "QM2", "CHESS"):
        assert chess_name not in user


def test_verify_energy_checks_1_to_6() -> None:
    cells = (
        PageCell(index=3, label="Photon Energy Range", value="18 – 52 keV for Si(111); 600 - 700 keV extra"),
    )
    good = EnergyEntry(
        kind="range", min=18.0, max=52.0, unit="keV",
        condition="Si(111)", evidence=Evidence(cell=3, quote="18 - 52 keV for Si(111)"),
    )
    implausible = EnergyEntry(
        kind="range", min=600.0, max=700.0, unit="keV",
        evidence=Evidence(cell=3, quote="600 - 700 keV"),
    )
    bad_quote = EnergyEntry(
        kind="range", min=10.0, max=20.0, unit="keV",
        evidence=Evidence(cell=3, quote="10 - 20 keV invented"),
    )
    bad_order = EnergyEntry(
        kind="range", min=52.0, max=18.0, unit="keV",
        evidence=Evidence(cell=3, quote="18 - 52 keV for Si(111)"),
    )
    bad_num = EnergyEntry(
        kind="range", min=19.0, max=52.0, unit="keV",
        evidence=Evidence(cell=3, quote="18 - 52 keV for Si(111)"),
    )
    bad_unit = EnergyEntry(
        kind="range", min=18.0, max=52.0, unit="MeV",
        evidence=Evidence(cell=3, quote="18 - 52 keV for Si(111)"),
    )

    kept, rejected, cov_flags = verify_energy_entries([good, implausible, bad_quote, bad_order, bad_num, bad_unit], cells)
    assert len(kept) == 2
    assert kept[0].flags == ()
    assert any("plausible" in f for f in kept[1].flags)
    assert len(rejected) == 4
    assert cov_flags == ()


def test_verify_energy_coverage_flags_leftover_numbers() -> None:
    cells = (PageCell(index=0, label="Energy Range", value="10 - 20 keV; 30 - 40 keV"),)
    only_one = EnergyEntry(
        kind="range", min=10.0, max=20.0, unit="keV",
        evidence=Evidence(cell=0, quote="10 - 20 keV"),
    )
    kept, rejected, cov_flags = verify_energy_entries([only_one], cells)
    assert len(kept) == 1 and len(rejected) == 0
    assert any("uncovered" in f for f in cov_flags)


def test_verify_beam_size_unit_normalisation() -> None:
    cells = (PageCell(index=5, label="Spot size", value="200 microns x 500 um"),)
    entry = BeamSizeEntry(
        horizontal=200.0, horizontal_unit="micron", vertical=500.0, vertical_unit="um",
        axes_labelled=False, evidence=Evidence(cell=5, quote="200 microns x 500 um"),
    )
    kept, rejected, _ = verify_beam_size_entries([entry], cells)
    assert len(kept) == 1 and len(rejected) == 0
    assert kept[0].horizontal_unit == "µm" and kept[0].vertical_unit == "µm"


def test_split_cells_for_prompt_respects_limit() -> None:
    big = (
        PageCell(index=0, label="A", value="x" * 7000),
        PageCell(index=1, label="B", value=("line\n" * 2000)),
    )
    chunks = split_cells_for_prompt(big, max_chars=8000)
    assert len(chunks) >= 2
    assert all(len(ch) <= 8000 for ch in chunks)


@respx.mock
def test_ollama_client_payload_truncation_and_ready_check() -> None:
    cfg = load_config(default_chess_config_path()).ollama
    respx.get("http://localhost:11434/api/tags").mock(
        return_value=httpx.Response(200, json={"models": [{"name": "gemma4:e2b", "digest": "sha256:abc"}]})
    )
    chat_route = respx.post("http://localhost:11434/api/chat").mock(
        side_effect=[
            httpx.Response(200, json={"message": {"content": "{\"entries\": []}"}, "done_reason": "stop", "prompt_eval_count": 100, "eval_count": 20}),
            httpx.Response(200, json={"message": {"content": "{"}, "done_reason": "length"}),
        ]
    )
    client = OllamaClient(cfg)
    ok, digest = client.check_ready()
    assert ok and digest == "sha256:abc"

    resp = client.chat("sys", "usr", {"type": "object"})
    sent = chat_route.calls[0].request.content.decode("utf-8")
    assert '"num_ctx":8192' in sent or '"num_ctx": 8192' in sent
    assert '"think":false' in sent or '"think": false' in sent
    assert resp.content == '{"entries": []}'

    with pytest.raises(OllamaError, match="length"):
        client.chat("sys", "usr", {"type": "object"})
