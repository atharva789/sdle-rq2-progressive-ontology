"""Steps 3 & 4: unit tests for classify, links, and detector_table."""

from __future__ import annotations

import json
from pathlib import Path

from beamline_scraper.classify import classify_page, normalise_header
from beamline_scraper.config import default_chess_config_path, load_config
from beamline_scraper.detector_table import (
    parse_detector_table,
    parse_dimensions,
    parse_energy_range,
    parse_pixel_size,
    parse_scalar,
)
from beamline_scraper.html import parse_html
from beamline_scraper.links import beamline_links, parse_directory_rows
from beamline_scraper.models import DetectorRecord, PageType

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "chess"
GOLD_DIR = Path(__file__).resolve().parents[2] / "eval" / "gold"


def test_normalise_header_collapses_bit_depth() -> None:
    assert normalise_header("Bit-\nDepth") == "bit-depth"
    assert normalise_header("bit- depth") == "bit-depth"


def test_all_required_classification_cases() -> None:
    cfg = load_config(default_chess_config_path())
    manifest = json.loads((FIXTURES / "manifest.json").read_text(encoding="utf-8"))
    checked = 0
    for entry in manifest:
        if entry["status"] != 200:
            continue
        html_text = (FIXTURES / entry["name"]).read_text(encoding="utf-8")
        page = parse_html(html_text, entry["final_url"])
        got = classify_page(page, cfg)
        assert got == PageType(entry["expected"]), f"{entry['name']}: got {got}, expected {entry['expected']}"
        checked += 1
    assert checked == 14


def test_directory_links_and_rows() -> None:
    cfg = load_config(default_chess_config_path())
    html_text = (FIXTURES / "directory.html").read_text(encoding="utf-8")
    page = parse_html(html_text, "https://www.chess.cornell.edu/users/beamlines")
    links = beamline_links(page, cfg)
    assert len(links) == 9
    assert "https://www.chess.cornell.edu/users/beamlines" not in links
    assert "https://www.chess.cornell.edu/users/structural-materials-beamline" in links

    rows = parse_directory_rows(page)
    assert len(rows) == 8
    acronyms = {r.acronym for r in rows}
    assert {"SMB", "PIPOXS", "FAST", "FMB", "HMF"} <= acronyms


def test_detector_parsing_edge_cases() -> None:
    d = parse_dimensions("1030x514")
    assert d.width == 1030 and d.height == 514 and d.unit is None and d.status == "parsed"

    rt = parse_scalar(".003ms", default_unit="ms")
    assert rt.value == 0.003 and rt.unit == "ms" and rt.status == "parsed"

    er_lim = parse_energy_range("<30 keV")
    assert er_lim.min is None and er_lim.max == 30.0 and er_lim.unit == "keV"

    px = parse_pixel_size("60 (hex)")
    assert px.width == 60.0 and px.unit == "µm" and px.shape == "hex"

    er_vis = parse_energy_range("Visible")
    assert er_vis.min is None and er_vis.max is None and er_vis.note == "Visible"

    dash = parse_scalar("-", default_unit="Hz")
    assert dash.value is None and dash.status == "not_stated"

    bad = parse_dimensions("weird value")
    assert bad.status == "needs_review" and bad.raw == "weird value"


def test_detector_table_matches_28_gold_rows() -> None:
    html_text = (FIXTURES / "detectors.html").read_text(encoding="utf-8")
    page = parse_html(html_text, "https://www.chess.cornell.edu/users/resources/detectors")
    got = parse_detector_table(page, facility="CHESS")
    gold_raw = json.loads((GOLD_DIR / "detectors.json").read_text(encoding="utf-8"))
    gold = [DetectorRecord.model_validate(r) for r in gold_raw]
    assert len(got) == 28
    assert list(got) == gold
