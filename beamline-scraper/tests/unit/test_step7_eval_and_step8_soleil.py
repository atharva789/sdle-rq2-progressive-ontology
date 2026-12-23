"""Steps 7 & 8 tests: 5-group eval scorer, comparison report, and SOLEIL second facility."""

from __future__ import annotations

import json
from pathlib import Path

from beamline_scraper.baselines import regex_extract_beam_size, regex_extract_energy
from beamline_scraper.classify import classify_page
from beamline_scraper.config import default_chess_config_path, load_config
from beamline_scraper.eval_score import (
    format_comparison_report,
    format_full_report,
    score_all_groups,
)
from beamline_scraper.html import parse_html
from beamline_scraper.links import normalise_url
from beamline_scraper.models import BeamlineIdentity, BeamlineRecord, PageType, SourceInfo
from beamline_scraper.route import route_cells

REPO_ROOT = Path(__file__).resolve().parents[2]
CHESS_FIX = REPO_ROOT / "tests" / "fixtures" / "chess"
CHESS_GOLD = REPO_ROOT / "eval" / "gold"
SOLEIL_FIX = REPO_ROOT / "tests" / "fixtures" / "soleil"
SOLEIL_GOLD = REPO_ROOT / "eval" / "gold" / "soleil"


def test_step7_score_all_five_groups_and_comparison_report() -> None:
    gold_by_url: dict[str, BeamlineRecord] = {}
    for p in sorted(CHESS_GOLD.glob("*.json")):
        if p.name == "detectors.json":
            continue
        rec = BeamlineRecord.model_validate_json(p.read_text(encoding="utf-8"))
        gold_by_url[normalise_url(rec.source.url)] = rec

    perfect = score_all_groups(list(gold_by_url.values()), gold_by_url)
    assert set(perfect.keys()) == {"energy", "beam_size", "detectors", "techniques", "sample_environment"}
    for sc in perfect.values():
        assert sc.precision == 1.0 and sc.recall == 1.0
        assert sc.invented == 0 and sc.false_blanks == 0

    text = format_full_report(perfect)
    assert "(13/13)" in text
    cmp_text = format_comparison_report({"regex_only": perfect, "gemma4:e2b": perfect})
    assert "regex_only" in cmp_text and "gemma4:e2b" in cmp_text


def test_step8_soleil_gold_validates_and_classifies_five_beamlines() -> None:
    cfg = load_config(REPO_ROOT / "config" / "soleil.toml")
    assert cfg.facility == "SOLEIL"
    manifest = json.loads((SOLEIL_FIX / "manifest.json").read_text(encoding="utf-8"))
    assert len(manifest) == 5

    gold_by_url: dict[str, BeamlineRecord] = {}
    for p in sorted(SOLEIL_GOLD.glob("*.json")):
        rec = BeamlineRecord.model_validate_json(p.read_text(encoding="utf-8"))
        assert rec.facility == "SOLEIL"
        gold_by_url[normalise_url(rec.source.url)] = rec
    assert len(gold_by_url) == 5

    preds: list[BeamlineRecord] = []
    for entry in manifest:
        html_text = (SOLEIL_FIX / entry["name"]).read_text(encoding="utf-8")
        page = parse_html(html_text, entry["final_url"])
        assert classify_page(page, cfg) == PageType.BEAMLINE, f"{entry['name']} failed BEAMLINE classification"
        routed = route_cells(page, cfg)
        assert len(routed["energy"]) >= 1
        e_grp, _ = regex_extract_energy(page, cfg)
        b_grp, _ = regex_extract_beam_size(page, cfg)
        preds.append(
            BeamlineRecord(
                facility="SOLEIL",
                beamline=BeamlineIdentity(name=page.h1),
                source=SourceInfo(url=entry["final_url"], fetched_at="2026-12-23T08:20:00Z", sha256="0" * 64),
                energy=e_grp,
                beam_size=b_grp,
            )
        )
    scores = score_all_groups(preds, gold_by_url)
    assert scores["energy"].recall >= 0.85
