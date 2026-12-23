"""Step 1: validate all hand-labelled gold files against Pydantic schemas."""

from __future__ import annotations

import json
from pathlib import Path

from beamline_scraper.models import BeamlineRecord, DetectorRecord

GOLD_DIR = Path(__file__).resolve().parents[2] / "eval" / "gold"
BEAMLINES = ["biosaxs", "flexx", "pipoxs", "fast", "qm2", "hmf", "smb", "fmb"]


def test_eight_gold_beamline_files_validate() -> None:
    for name in BEAMLINES:
        path = GOLD_DIR / f"{name}.json"
        assert path.is_file(), f"Missing gold file: {path}"
        data = json.loads(path.read_text(encoding="utf-8"))
        record = BeamlineRecord.model_validate(data)
        assert record.facility == "CHESS"
        assert record.energy.status == "extracted"
        assert len(record.energy.entries) >= 1


def test_fast_and_fmb_gold_expectations() -> None:
    fast = BeamlineRecord.model_validate_json((GOLD_DIR / "fast.json").read_text(encoding="utf-8"))
    fmb = BeamlineRecord.model_validate_json((GOLD_DIR / "fmb.json").read_text(encoding="utf-8"))
    assert len(fast.energy.entries) == 4
    assert len(fmb.energy.entries) == 1
    assert fmb.energy.entries[0].kind == "discrete"
    assert len(fmb.energy.entries[0].values) == 4


def test_gold_detectors_validate_28_rows() -> None:
    raw = json.loads((GOLD_DIR / "detectors.json").read_text(encoding="utf-8"))
    records = [DetectorRecord.model_validate(item) for item in raw]
    assert len(records) == 28
    maia = next(r for r in records if r.id == "Maia")
    assert maia.model is None
