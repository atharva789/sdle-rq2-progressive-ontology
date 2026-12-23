"""Step 6 unit tests for link_detectors.py."""

from __future__ import annotations

import json
from pathlib import Path

from beamline_scraper.config import default_chess_config_path, load_config
from beamline_scraper.link_detectors import link_beamline_detectors, link_mention
from beamline_scraper.models import BeamlineRecord, DetectorRecord

GOLD_DIR = Path(__file__).resolve().parents[2] / "eval" / "gold"


def _load_chess_detectors() -> tuple[DetectorRecord, ...]:
    raw = json.loads((GOLD_DIR / "detectors.json").read_text(encoding="utf-8"))
    return tuple(DetectorRecord.model_validate(r) for r in raw)


def test_link_mention_exact_ambiguous_and_unmatched() -> None:
    cfg = load_config(default_chess_config_path())
    dets = _load_chess_detectors()

    assert link_mention("Eiger 1M", dets, cfg.detector_families) == ("exact", ("EIG1",))
    assert link_mention("GE RT-41", dets, cfg.detector_families) == ("exact", ("GE2",))
    assert link_mention("Retiga 4000DC", dets, cfg.detector_families) == ("exact", ("QIMAGE1",))

    st_dex, ids_dex = link_mention("Dual-panel Dexela 2923", dets, cfg.detector_families)
    assert st_dex == "ambiguous" and ids_dex == ("DEX1", "DEX2")

    st_pil, ids_pil = link_mention("Pilatus 100K", dets, cfg.detector_families)
    assert st_pil == "ambiguous" and ids_pil == ("PIL1", "PIL2", "PIL3", "PIL4", "PIL6", "PIL7", "PIL8")

    st_vtx, ids_vtx = link_mention("Four-element Vortex detector", dets, cfg.detector_families)
    assert st_vtx == "ambiguous" and set(ids_vtx) == {"eveXMAP", "vortex1", "vortex2", "walleXMAP (ME4-1)"}

    assert link_mention("Dectris Eiger2 CdTe 4M", dets, cfg.detector_families) == ("unmatched", ())
    assert link_mention("Dectris Eiger2 Si 500k", dets, cfg.detector_families) == ("unmatched", ())
    assert link_mention("CdTe Eiger 500k", dets, cfg.detector_families) == ("unmatched", ())
    assert link_mention("Ion chambers", dets, cfg.detector_families) == ("unmatched", ())


def test_link_beamline_detectors_updates_records_and_builds_links() -> None:
    cfg = load_config(default_chess_config_path())
    dets = _load_chess_detectors()
    fast = BeamlineRecord.model_validate_json((GOLD_DIR / "fast.json").read_text(encoding="utf-8"))
    hmf = BeamlineRecord.model_validate_json((GOLD_DIR / "hmf.json").read_text(encoding="utf-8"))
    pipoxs = BeamlineRecord.model_validate_json((GOLD_DIR / "pipoxs.json").read_text(encoding="utf-8"))

    updated, links = link_beamline_detectors((fast, hmf, pipoxs), dets, cfg)
    assert len(updated) == 3
    assert len(links) == 12
    by_mention = {(lk.beamline, lk.mention): lk for lk in links}
    assert by_mention[("FAST Beamline (ID3A)", "GE RT-41")].status == "exact"
    assert by_mention[("FAST Beamline (ID3A)", "GE RT-41")].candidate_ids == ("GE2",)
    assert by_mention[("HMF Beamline (ID5)", "Dectris Eiger2 CdTe 4M")].status == "unmatched"
    assert by_mention[("PIPOXS Beamline (ID2A)", "Eiger 1M")].status == "exact"
