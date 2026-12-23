"""Deterministic parser for facility detector tables (no LLM required)."""

from __future__ import annotations

import re

from beamline_scraper.classify import normalise_header
from beamline_scraper.models import (
    DetectorRecord,
    HtmlTable,
    PageContent,
    ParsedDimensions,
    ParsedEnergyRange,
    ParsedPixelSize,
    ParsedScalar,
)

_DIM_RE = re.compile(r"^\s*(\d*(?:\.\d+)?)\s*[x×]\s*(\d*(?:\.\d+)?)\s*$", re.I)
_HEX_RE = re.compile(r"^\s*(\d+(?:\.\d+)?)\s*\(\s*([a-zA-Z]+)\s*\)\s*$")
_SCALAR_RE = re.compile(r"^\s*(\d*\.\d+|\d+)\s*([a-zA-Zµμ%]*)\s*$")
_RANGE_RE = re.compile(r"^\s*(\d*\.\d+|\d+)\s*[-–]\s*(\d*\.\d+|\d+)\s*([a-zA-Z]+)\s*$")
_UPPER_RE = re.compile(r"^\s*<\s*(\d*\.\d+|\d+)\s*([a-zA-Z]+)\s*$")
_LOWER_RE = re.compile(r"^\s*>\s*(\d*\.\d+|\d+)\s*([a-zA-Z]+)\s*$")
_SINGLE_E_RE = re.compile(r"^\s*(\d*\.\d+|\d+)\s*([a-zA-Z]+)\s*$")


def _is_dash(raw: str) -> bool:
    return raw.strip() in {"", "-", "—", "–", "N/A", "n/a"}


def parse_dimensions(raw: str, unit: str | None = None) -> ParsedDimensions:
    """Parse WxH dimensions such as '1030x514' or '16.6x14'."""
    if _is_dash(raw):
        return ParsedDimensions(raw=raw, status="not_stated")
    m = _DIM_RE.match(raw)
    if m:
        return ParsedDimensions(raw=raw, width=float(m.group(1)), height=float(m.group(2)), unit=unit, status="parsed")
    return ParsedDimensions(raw=raw, status="needs_review")


def parse_pixel_size(raw: str) -> ParsedPixelSize:
    """Parse pixel sizes such as '75x75' or '60 (hex)' in µm."""
    if _is_dash(raw):
        return ParsedPixelSize(raw=raw, status="not_stated")
    m_dim = _DIM_RE.match(raw)
    if m_dim:
        return ParsedPixelSize(
            raw=raw, width=float(m_dim.group(1)), height=float(m_dim.group(2)), unit="µm", status="parsed"
        )
    m_hex = _HEX_RE.match(raw)
    if m_hex:
        val = float(m_hex.group(1))
        return ParsedPixelSize(
            raw=raw, width=val, height=val, unit="µm", shape=m_hex.group(2).lower(), status="parsed"
        )
    return ParsedPixelSize(raw=raw, status="needs_review")


def parse_scalar(raw: str, default_unit: str | None = None) -> ParsedScalar:
    """Parse numeric scalars such as '30', '.003ms', or '0.72'."""
    if _is_dash(raw):
        return ParsedScalar(raw=raw, status="not_stated")
    m = _SCALAR_RE.match(raw)
    if m:
        unit = m.group(2) or default_unit
        return ParsedScalar(raw=raw, value=float(m.group(1)), unit=unit, status="parsed")
    return ParsedScalar(raw=raw, status="needs_review")


def parse_energy_range(raw: str) -> ParsedEnergyRange:
    """Parse detector energy ranges: '12-120 keV', '<30 keV', '12 keV', 'Visible', or '-'."""
    if _is_dash(raw):
        return ParsedEnergyRange(raw=raw, status="not_stated")
    stripped = raw.strip()
    if stripped.lower() == "visible":
        return ParsedEnergyRange(raw=raw, note="Visible", status="parsed")
    if m := _RANGE_RE.match(stripped):
        return ParsedEnergyRange(raw=raw, min=float(m.group(1)), max=float(m.group(2)), unit=m.group(3), status="parsed")
    if m := _UPPER_RE.match(stripped):
        return ParsedEnergyRange(raw=raw, min=None, max=float(m.group(1)), unit=m.group(2), status="parsed")
    if m := _LOWER_RE.match(stripped):
        return ParsedEnergyRange(raw=raw, min=float(m.group(1)), max=None, unit=m.group(2), status="parsed")
    if m := _SINGLE_E_RE.match(stripped):
        val = float(m.group(1))
        return ParsedEnergyRange(raw=raw, min=val, max=val, unit=m.group(2), status="parsed")
    return ParsedEnergyRange(raw=raw, status="needs_review")


def _find_detector_table(page: PageContent) -> HtmlTable | None:
    for tbl in page.tables:
        headers = [normalise_header(h) for h in tbl.headers]
        if any("pixel size" in h for h in headers) and any("bit-depth" in h for h in headers):
            return tbl
    return None


def _map_columns(headers: tuple[str, ...]) -> dict[str, int]:
    mapping: dict[str, int] = {}
    for idx, raw_h in enumerate(headers):
        h = normalise_header(raw_h)
        if "name" in h:
            mapping["name"] = idx
        elif "pixel size" in h:
            mapping["pixel_size"] = idx
        elif "size" in h:
            mapping["size"] = idx
        elif "res" in h:
            mapping["resolution"] = idx
        elif "frame" in h:
            mapping["framerate"] = idx
        elif "read" in h:
            mapping["readout"] = idx
        elif "bit-depth" in h:
            mapping["bit_depth"] = idx
        elif "energy" in h:
            mapping["energy"] = idx
    return mapping


def _cell(row: tuple[str, ...], cols: dict[str, int], key: str) -> str:
    idx = cols.get(key)
    return row[idx].strip() if idx is not None and idx < len(row) else ""


def parse_detector_table(page: PageContent, facility: str = "CHESS") -> tuple[DetectorRecord, ...]:
    """Parse all rows of the detector table by header name."""
    tbl = _find_detector_table(page)
    if tbl is None:
        return ()
    cols = _map_columns(tbl.headers)
    records: list[DetectorRecord] = []
    for row in tbl.rows:
        if not any(row):
            continue
        name_raw = _cell(row, cols, "name")
        lines = [ln.strip() for ln in name_raw.splitlines() if ln.strip()]
        det_id = lines[0] if lines else ""
        model = " ".join(lines[1:]) if len(lines) > 1 else None
        records.append(
            DetectorRecord(
                facility=facility,
                id=det_id,
                model=model,
                name_and_model_raw=name_raw,
                size=parse_dimensions(_cell(row, cols, "size"), unit=None),
                resolution=parse_dimensions(_cell(row, cols, "resolution"), unit=None),
                pixel_size=parse_pixel_size(_cell(row, cols, "pixel_size")),
                max_framerate=parse_scalar(_cell(row, cols, "framerate"), default_unit="Hz"),
                readout_time=parse_scalar(_cell(row, cols, "readout"), default_unit="ms"),
                bit_depth=parse_scalar(_cell(row, cols, "bit_depth"), default_unit="bit"),
                energy_range=parse_energy_range(_cell(row, cols, "energy")),
                source_url=page.final_url,
            )
        )
    return tuple(records)
