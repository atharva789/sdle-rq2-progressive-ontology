"""Step 6 unit & integration tests: all 5 groups, verification, regex beam_size baseline, full crawl."""

from __future__ import annotations

import json
from pathlib import Path

from beamline_scraper.baselines import regex_extract_beam_size, regex_extract_energy
from beamline_scraper.config import default_chess_config_path, load_config
from beamline_scraper.extract import extract_beamline
from beamline_scraper.html import parse_html
from beamline_scraper.llm import LLMResponse
from beamline_scraper.models import (
    BeamlineRecord,
    DetectorMentionEntry,
    Evidence,
    PageCell,
    SampleEnvironmentEntry,
    SourceInfo,
    TechniqueEntry,
)
from beamline_scraper.prompts import build_group_messages
from beamline_scraper.verify import (
    verify_detector_entries,
    verify_sample_env_entries,
    verify_technique_entries,
)

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "chess"
GOLD_DIR = Path(__file__).resolve().parents[2] / "eval" / "gold"


def test_all_five_group_prompts_use_invented_beamlines_only() -> None:
    cells = (PageCell(index=0, label="Spot size", value="10 µm x 20 µm"),)
    for group in ("energy", "beam_size", "detectors", "techniques", "sample_environment"):
        system, user = build_group_messages(group, cells)
        assert "<cells>" in system and "<cells>" in user
        for forbidden in ("FAST", "PIPOXS", "BioSAXS", "FlexX", "QM2", "CHESS"):
            assert forbidden not in user, f"{forbidden} leaked into {group} prompt"


def test_verify_detectors_techniques_and_sample_env() -> None:
    cells = (
        PageCell(index=2, label="Detectors", value="GE RT-41, Pilatus 100K\nHigh-speed diffraction*\nDisplex cryostat (15 K - 300 K)"),
    )
    d_ok = DetectorMentionEntry(mention="GE RT-41", evidence=Evidence(cell=2, quote="GE RT-41"))
    d_bad = DetectorMentionEntry(mention="Imaginary", evidence=Evidence(cell=2, quote="Not on page"))
    kept_d, rej_d = verify_detector_entries([d_ok, d_bad], cells)
    assert len(kept_d) == 1 and len(rej_d) == 1

    t_ok = TechniqueEntry(name="High-speed diffraction", availability="in_development", evidence=Evidence(cell=2, quote="High-speed diffraction*"))
    t_bad = TechniqueEntry(name="", availability="available", evidence=Evidence(cell=2, quote="High-speed diffraction*"))
    kept_t, rej_t = verify_technique_entries([t_ok, t_bad], cells)
    assert len(kept_t) == 1 and len(rej_t) == 1

    s_ok = SampleEnvironmentEntry(kind="temperature", min=15.0, max=300.0, unit="K", description="Displex cryostat", evidence=Evidence(cell=2, quote="Displex cryostat (15 K - 300 K)"))
    s_bad_order = SampleEnvironmentEntry(kind="temperature", min=300.0, max=15.0, unit="K", description="Bad", evidence=Evidence(cell=2, quote="Displex cryostat (15 K - 300 K)"))
    kept_s, rej_s = verify_sample_env_entries([s_ok, s_bad_order], cells)
    assert len(kept_s) == 1 and len(rej_s) == 1


def test_regex_beam_size_baseline_handles_chess_fixtures() -> None:
    cfg = load_config(default_chess_config_path())
    flexx = parse_html((FIXTURES / "flexx.html").read_text(encoding="utf-8"), "https://www.chess.cornell.edu/macchess/mx/flexx_beamline")
    grp, _ = regex_extract_beam_size(flexx, cfg)
    assert grp.status == "extracted"
    assert len(grp.entries) == 2
    assert any(e.shape == "circular" and e.horizontal == 100.0 for e in grp.entries)
    assert any(e.shape == "rectangular" and e.horizontal == 16.0 and e.vertical == 25.0 for e in grp.entries)

    qm2 = parse_html((FIXTURES / "qm2.html").read_text(encoding="utf-8"), "https://www.chess.cornell.edu/users/qm2-beamline")
    q_grp, _ = regex_extract_beam_size(qm2, cfg)
    assert len(q_grp.entries) == 1
    assert q_grp.entries[0].axes_labelled is False
    assert q_grp.entries[0].horizontal == 200.0 and q_grp.entries[0].vertical == 500.0

    # Also check energy regex baseline still runs on FAST
    fast = parse_html((FIXTURES / "fast.html").read_text(encoding="utf-8"), "https://www.chess.cornell.edu/users/fast-beamline")
    e_grp, _ = regex_extract_energy(fast, cfg)
    assert len(e_grp.entries) == 4


def test_extract_beamline_all_five_groups_with_fake_llm() -> None:
    cfg = load_config(default_chess_config_path())
    gold = BeamlineRecord.model_validate_json((GOLD_DIR / "fast.json").read_text(encoding="utf-8"))
    page = parse_html((FIXTURES / "fast.html").read_text(encoding="utf-8"), gold.source.url)

    class MultiGroupFakeLLM:
        def chat(self, system: str, user: str, json_schema: dict[str, object]) -> LLMResponse:
            task = user.splitlines()[0].lower()
            if "photon energy" in task:
                entries = [e.model_dump() for e in gold.energy.entries]
            elif "beam size" in task:
                entries = [e.model_dump() for e in gold.beam_size.entries]
            elif "detector" in task:
                entries = [e.model_dump() for e in gold.detectors.entries]
            elif "technique" in task:
                entries = [e.model_dump() for e in gold.techniques.entries]
            else:
                entries = [e.model_dump() for e in gold.sample_environment.entries]
            return LLMResponse(content=json.dumps({"entries": entries}), done_reason="stop", duration_seconds=0.01)

    src = SourceInfo(url=gold.source.url, fetched_at="2026-12-23T08:00:00Z", sha256="a" * 64)
    rec, traces = extract_beamline(page, src, cfg, MultiGroupFakeLLM())
    assert rec.energy.status == "extracted" and len(rec.energy.entries) == 4
    assert rec.beam_size.status == "extracted" and len(rec.beam_size.entries) == 1
    assert rec.detectors.status == "extracted" and len(rec.detectors.entries) == 6
    assert rec.techniques.status == "extracted" and len(rec.techniques.entries) == 6
    assert rec.sample_environment.status == "extracted" and len(rec.sample_environment.entries) == 3
    assert len(traces) == 5
