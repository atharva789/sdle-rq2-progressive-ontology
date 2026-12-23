"""Deterministic regex-only baselines for energy and beam_size (Section 8 comparison)."""

from __future__ import annotations

import re

from beamline_scraper.config import FacilityConfig
from beamline_scraper.models import (
    BeamSizeEntry,
    BeamSizeGroup,
    EnergyEntry,
    EnergyGroup,
    Evidence,
    PageContent,
    RejectedEntry,
)
from beamline_scraper.route import route_cells
from beamline_scraper.verify import verify_beam_size_entries, verify_energy_entries

_NUM = r"(\d*\.\d+|\d+)"
_E_UNIT = r"(keV|eV|MeV)"
_S_UNIT = r"(nm|µm|μm|um|microns?|mm|cm)"

_ENERGY_RANGE_RE = re.compile(
    rf"~?{_NUM}\s*(?:{_E_UNIT}\s*)?(?:[-–—>]|\bto\b|\band\b|\bet\b)\s*~?{_NUM}\s*{_E_UNIT}\b",
    re.I,
)
_ENERGY_DISCRETE_RE = re.compile(
    rf"((?:{_NUM})(?:\s*,\s*{_NUM})+(?:\s*(?:,|and)\s*{_NUM})?)\s*{_E_UNIT}\b",
    re.I,
)
_NUM_RE = re.compile(_NUM)

_RECT_BOTH_UNITS_RE = re.compile(
    rf"{_NUM}\s*{_S_UNIT}\s*(?:\(([hv])\))?\s*[x×]\s*{_NUM}\s*{_S_UNIT}\s*(?:\(([hv])\))?",
    re.I,
)
_RECT_TRAILING_UNIT_RE = re.compile(
    rf"{_NUM}\s*[x×]\s*{_NUM}\s*{_S_UNIT}(?:\^?2|²)?",
    re.I,
)
_VH_WORDS_RE = re.compile(
    rf"{_NUM}\s*{_S_UNIT}\s*(vertical|horizontal)\s*(?:and|,)\s*{_NUM}\s*{_S_UNIT}\s*(vertical|horizontal)",
    re.I,
)
_CIRCULAR_RE = re.compile(rf"{_NUM}\s*{_S_UNIT}\s*(?:circular\s*)?diameter", re.I)


def regex_extract_energy(page: PageContent, config: FacilityConfig) -> tuple[EnergyGroup, tuple[RejectedEntry, ...]]:
    """Deterministic regex-only baseline for energy extraction."""
    cells = route_cells(page, config)["energy"]
    if not cells:
        return EnergyGroup(status="not_stated", entries=()), ()
    candidates: list[EnergyEntry] = []
    for cell in cells:
        disc_spans: list[tuple[int, int]] = []
        for m in _ENERGY_DISCRETE_RE.finditer(cell.value):
            disc_spans.append(m.span())
            vals = tuple(float(n) for n in _NUM_RE.findall(m.group(1)))
            candidates.append(
                EnergyEntry(kind="discrete", values=vals, unit=m.group(5), evidence=Evidence(cell=cell.index, quote=m.group(0)))
            )
        for m in _ENERGY_RANGE_RE.finditer(cell.value):
            if any(not (m.end() <= a or m.start() >= b) for a, b in disc_spans):
                continue
            candidates.append(
                EnergyEntry(
                    kind="range",
                    min=float(m.group(1)),
                    max=float(m.group(3)),
                    unit=m.group(4),
                    evidence=Evidence(cell=cell.index, quote=m.group(0)),
                )
            )
    kept, rejected, _ = verify_energy_entries(candidates, cells)
    return EnergyGroup(status="extracted" if kept else "not_stated", entries=kept), rejected


def _match_vh_words(cell_idx: int, text: str, spans: list[tuple[int, int]]) -> list[BeamSizeEntry]:
    out: list[BeamSizeEntry] = []
    for m in _VH_WORDS_RE.finditer(text):
        spans.append(m.span())
        v1, u1, ax1, v2, u2 = float(m.group(1)), m.group(2), m.group(3).lower(), float(m.group(4)), m.group(5)
        h_val, h_u = (v1, u1) if ax1 == "horizontal" else (v2, u2)
        v_val, v_u = (v1, u1) if ax1 == "vertical" else (v2, u2)
        out.append(BeamSizeEntry(horizontal=h_val, horizontal_unit=h_u, vertical=v_val, vertical_unit=v_u, axes_labelled=True, evidence=Evidence(cell=cell_idx, quote=m.group(0))))
    return out


def _extract_beam_size_from_cell(cell_idx: int, text: str) -> list[BeamSizeEntry]:
    spans: list[tuple[int, int]] = []
    entries = _match_vh_words(cell_idx, text, spans)

    def overlaps(s: int, e: int) -> bool:
        return any(not (e <= a or s >= b) for a, b in spans)

    for m in _RECT_BOTH_UNITS_RE.finditer(text):
        if overlaps(*m.span()):
            continue
        spans.append(m.span())
        labelled = bool(m.group(3) or m.group(6))
        entries.append(
            BeamSizeEntry(
                horizontal=float(m.group(1)), horizontal_unit=m.group(2),
                vertical=float(m.group(4)), vertical_unit=m.group(5),
                axes_labelled=labelled, evidence=Evidence(cell=cell_idx, quote=m.group(0)),
            )
        )

    for m in _RECT_TRAILING_UNIT_RE.finditer(text):
        if overlaps(*m.span()):
            continue
        spans.append(m.span())
        entries.append(
            BeamSizeEntry(
                horizontal=float(m.group(1)), horizontal_unit=m.group(3),
                vertical=float(m.group(2)), vertical_unit=m.group(3),
                axes_labelled=False, evidence=Evidence(cell=cell_idx, quote=m.group(0)),
            )
        )

    for m in _CIRCULAR_RE.finditer(text):
        if overlaps(*m.span()):
            continue
        spans.append(m.span())
        entries.append(
            BeamSizeEntry(
                horizontal=float(m.group(1)), horizontal_unit=m.group(2),
                shape="circular", axes_labelled=True, evidence=Evidence(cell=cell_idx, quote=m.group(0)),
            )
        )
    return entries


def regex_extract_beam_size(page: PageContent, config: FacilityConfig) -> tuple[BeamSizeGroup, tuple[RejectedEntry, ...]]:
    """Deterministic regex-only baseline for beam_size extraction."""
    cells = route_cells(page, config)["beam_size"]
    if not cells:
        return BeamSizeGroup(status="not_stated", entries=()), ()
    candidates = [e for cell in cells for e in _extract_beam_size_from_cell(cell.index, cell.value)]
    kept, rejected, _ = verify_beam_size_entries(candidates, cells)
    return BeamSizeGroup(status="extracted" if kept else "not_stated", entries=kept), rejected
