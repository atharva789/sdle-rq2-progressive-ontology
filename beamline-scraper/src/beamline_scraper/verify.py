"""Evidence, numeric, unit, ordering, plausibility, and coverage verification."""

from __future__ import annotations

import re
from decimal import Decimal, InvalidOperation

from beamline_scraper.models import (
    BeamSizeEntry,
    DetectorMentionEntry,
    EnergyEntry,
    PageCell,
    RejectedEntry,
    SampleEnvironmentEntry,
    TechniqueEntry,
)

_WS_RE = re.compile(r"\s+")
_NUM_RE = re.compile(r"\d*\.\d+|\d+")
_ENERGY_UNIT_ALIASES = {"ev": "eV", "kev": "keV", "mev": "MeV"}
_SIZE_UNIT_ALIASES = {
    "nm": "nm",
    "um": "µm",
    "µm": "µm",
    "μm": "µm",
    "micron": "µm",
    "microns": "µm",
    "mm": "mm",
    "cm": "cm",
}
_SIZE_UNIT_QUOTE_TOKENS = {
    "nm": ("nm",),
    "µm": ("µm", "um", "micron", "microns"),
    "mm": ("mm",),
    "cm": ("cm",),
}
_ENERGY_COV_RE = re.compile(r"(\d*\.\d+|\d+)\s*(?:[-–—>]\s*(\d*\.\d+|\d+)\s*)?(keV|eV|MeV)\b", re.I)
_SIZE_COV_RE = re.compile(r"(\d*\.\d+|\d+)\s*(nm|µm|μm|um|microns?|mm|cm)\b", re.I)


def normalise_text_for_quote(text: str) -> str:
    """Normalise whitespace, dashes, multiplication signs, and micro signs for quote checks."""
    out = text.replace("–", "-").replace("—", "-").replace("×", "x").replace("μ", "µ")
    return _WS_RE.sub(" ", out).strip().lower()


def _extract_decimals(text: str) -> set[Decimal]:
    nums: set[Decimal] = set()
    for match in _NUM_RE.findall(text):
        try:
            nums.add(Decimal(match).normalize())
        except InvalidOperation:
            continue
    return nums


def _to_dec(val: float) -> Decimal:
    return Decimal(str(val)).normalize()


def normalise_energy_unit(unit: str) -> str | None:
    return _ENERGY_UNIT_ALIASES.get(unit.strip().lower())


def normalise_size_unit(unit: str | None) -> str | None:
    if unit is None:
        return None
    return _SIZE_UNIT_ALIASES.get(unit.strip().lower())


def _energy_to_kev(val: float, unit: str) -> float:
    return val / 1000.0 if unit == "eV" else (val * 1000.0 if unit == "MeV" else val)


def _size_to_mm(val: float, unit: str) -> float:
    return val * {"nm": 1e-6, "µm": 1e-3, "mm": 1.0, "cm": 10.0}[unit]


def _check_quote_in_cell(cell_map: dict[int, PageCell], cell_idx: int, quote: str) -> str | None:
    cell = cell_map.get(cell_idx)
    if cell is None:
        return f"Cell index {cell_idx} does not exist"
    if not quote.strip():
        return "Empty quote"
    haystack = normalise_text_for_quote(f"{cell.label}\n{cell.value}")
    if normalise_text_for_quote(quote) not in haystack:
        return f"Quote {quote!r} not found in cell {cell_idx}"
    return None


def _unit_in_quote(norm_unit: str, quote: str) -> bool:
    norm_q = normalise_text_for_quote(quote)
    tokens = _SIZE_UNIT_QUOTE_TOKENS.get(norm_unit, (norm_unit.lower(),))
    return any(tok in norm_q for tok in tokens)


def _check_energy_entry(entry: EnergyEntry, cell_map: dict[int, PageCell]) -> tuple[EnergyEntry | None, list[str]]:
    errors: list[str] = []
    if err := _check_quote_in_cell(cell_map, entry.evidence.cell, entry.evidence.quote):
        errors.append(err)
    norm_unit = normalise_energy_unit(entry.unit)
    if norm_unit is None:
        errors.append(f"Disallowed energy unit {entry.unit!r}")
    elif norm_unit.lower() not in normalise_text_for_quote(entry.evidence.quote):
        errors.append(f"Unit {norm_unit!r} does not appear in quote")
    nums = [n for n in (entry.min, entry.max, *entry.values) if n is not None]
    if not nums:
        errors.append("Entry has no numeric values")
    quote_decs = _extract_decimals(entry.evidence.quote)
    for num in nums:
        if _to_dec(num) not in quote_decs:
            errors.append(f"Number {num} not found in quote {entry.evidence.quote!r}")
    if entry.min is not None and entry.max is not None and entry.min > entry.max:
        errors.append(f"min ({entry.min}) > max ({entry.max})")
    if errors:
        return None, errors
    assert norm_unit is not None
    flags = list(entry.flags)
    for num in nums:
        kev = _energy_to_kev(num, norm_unit)
        if kev < 0.001 or kev > 500.0:
            flags.append(f"outside_plausible_range:{num} {norm_unit}")
            break
    return entry.model_copy(update={"unit": norm_unit, "flags": tuple(flags)}), []


def verify_energy_entries(
    entries: list[EnergyEntry],
    cells: tuple[PageCell, ...],
) -> tuple[tuple[EnergyEntry, ...], tuple[RejectedEntry, ...], tuple[str, ...]]:
    """Run checks 1-6 on energy entries."""
    cell_map = {c.index: c for c in cells}
    kept: list[EnergyEntry] = []
    rejected: list[RejectedEntry] = []
    used_decs: set[Decimal] = set()
    for entry in entries:
        verified, errs = _check_energy_entry(entry, cell_map)
        if verified is not None:
            kept.append(verified)
            for num in (verified.min, verified.max, *verified.values):
                if num is not None:
                    used_decs.add(_to_dec(num))
        else:
            rejected.append(RejectedEntry(group="energy", raw_entry=entry.model_dump(), reasons=tuple(errs)))
    cov_flags = [
        f"uncovered_energy:{grp} {m.group(3)}"
        for cell in cells
        for m in _ENERGY_COV_RE.finditer(cell.value)
        for grp in (m.group(1), m.group(2))
        if grp and Decimal(grp).normalize() not in used_decs
    ]
    return tuple(kept), tuple(rejected), tuple(cov_flags)


def _check_beam_size_entry(entry: BeamSizeEntry, cell_map: dict[int, PageCell]) -> tuple[BeamSizeEntry | None, list[str]]:
    errors: list[str] = []
    if err := _check_quote_in_cell(cell_map, entry.evidence.cell, entry.evidence.quote):
        errors.append(err)
    h_unit = normalise_size_unit(entry.horizontal_unit)
    v_unit = normalise_size_unit(entry.vertical_unit)
    if entry.horizontal is not None and h_unit is None:
        errors.append(f"Disallowed horizontal unit {entry.horizontal_unit!r}")
    elif h_unit is not None and not _unit_in_quote(h_unit, entry.evidence.quote):
        errors.append(f"Horizontal unit {h_unit!r} not in quote")
    if entry.vertical is not None and v_unit is None:
        errors.append(f"Disallowed vertical unit {entry.vertical_unit!r}")
    elif v_unit is not None and not _unit_in_quote(v_unit, entry.evidence.quote):
        errors.append(f"Vertical unit {v_unit!r} not in quote")
    quote_decs = _extract_decimals(entry.evidence.quote)
    for num in (entry.horizontal, entry.vertical):
        if num is not None and num <= 0:
            errors.append(f"Non-positive beam size {num}")
        elif num is not None and _to_dec(num) not in quote_decs:
            errors.append(f"Number {num} not found in quote")
    if errors:
        return None, errors
    flags = list(entry.flags)
    for val, unit in ((entry.horizontal, h_unit), (entry.vertical, v_unit)):
        if val is not None and unit is not None:
            mm = _size_to_mm(val, unit)
            if mm < 1e-6 or mm > 200.0:
                flags.append(f"outside_plausible_range:{val} {unit}")
    return entry.model_copy(update={"horizontal_unit": h_unit, "vertical_unit": v_unit, "flags": tuple(flags)}), []


def verify_beam_size_entries(
    entries: list[BeamSizeEntry],
    cells: tuple[PageCell, ...],
) -> tuple[tuple[BeamSizeEntry, ...], tuple[RejectedEntry, ...], tuple[str, ...]]:
    """Run checks 1-6 on beam_size entries."""
    cell_map = {c.index: c for c in cells}
    kept: list[BeamSizeEntry] = []
    rejected: list[RejectedEntry] = []
    used_decs: set[Decimal] = set()
    for entry in entries:
        verified, errs = _check_beam_size_entry(entry, cell_map)
        if verified is not None:
            kept.append(verified)
            for val in (verified.horizontal, verified.vertical):
                if val is not None:
                    used_decs.add(_to_dec(val))
        else:
            rejected.append(RejectedEntry(group="beam_size", raw_entry=entry.model_dump(), reasons=tuple(errs)))
    cov_flags = [
        f"uncovered_size:{m.group(1)} {m.group(2)}"
        for cell in cells
        for m in _SIZE_COV_RE.finditer(cell.value)
        if Decimal(m.group(1)).normalize() not in used_decs
    ]
    return tuple(kept), tuple(rejected), tuple(cov_flags)


def verify_detector_entries(
    entries: list[DetectorMentionEntry],
    cells: tuple[PageCell, ...],
) -> tuple[tuple[DetectorMentionEntry, ...], tuple[RejectedEntry, ...]]:
    """Verify detector mention quotes against routed cells."""
    cell_map = {c.index: c for c in cells}
    kept: list[DetectorMentionEntry] = []
    rejected: list[RejectedEntry] = []
    for entry in entries:
        errors: list[str] = []
        if not entry.mention.strip():
            errors.append("Empty detector mention")
        if err := _check_quote_in_cell(cell_map, entry.evidence.cell, entry.evidence.quote):
            errors.append(err)
        if errors:
            rejected.append(RejectedEntry(group="detectors", raw_entry=entry.model_dump(), reasons=tuple(errors)))
        else:
            kept.append(entry)
    return tuple(kept), tuple(rejected)


def verify_technique_entries(
    entries: list[TechniqueEntry],
    cells: tuple[PageCell, ...],
) -> tuple[tuple[TechniqueEntry, ...], tuple[RejectedEntry, ...]]:
    """Verify technique names and quotes against routed cells."""
    cell_map = {c.index: c for c in cells}
    kept: list[TechniqueEntry] = []
    rejected: list[RejectedEntry] = []
    for entry in entries:
        errors: list[str] = []
        if not entry.name.strip():
            errors.append("Empty technique name")
        if err := _check_quote_in_cell(cell_map, entry.evidence.cell, entry.evidence.quote):
            errors.append(err)
        if errors:
            rejected.append(RejectedEntry(group="techniques", raw_entry=entry.model_dump(), reasons=tuple(errors)))
        else:
            kept.append(entry)
    return tuple(kept), tuple(rejected)


def verify_sample_env_entries(
    entries: list[SampleEnvironmentEntry],
    cells: tuple[PageCell, ...],
) -> tuple[tuple[SampleEnvironmentEntry, ...], tuple[RejectedEntry, ...]]:
    """Verify sample environment quotes, numbers, and min <= max ordering."""
    cell_map = {c.index: c for c in cells}
    kept: list[SampleEnvironmentEntry] = []
    rejected: list[RejectedEntry] = []
    for entry in entries:
        errors: list[str] = []
        if not entry.kind.strip() or not entry.description.strip():
            errors.append("Empty kind or description")
        if err := _check_quote_in_cell(cell_map, entry.evidence.cell, entry.evidence.quote):
            errors.append(err)
        quote_decs = _extract_decimals(entry.evidence.quote)
        for num in (entry.min, entry.max):
            if num is not None and _to_dec(num) not in quote_decs:
                errors.append(f"Number {num} not found in quote")
        if entry.min is not None and entry.max is not None and entry.min > entry.max:
            errors.append(f"min ({entry.min}) > max ({entry.max})")
        if errors:
            rejected.append(RejectedEntry(group="sample_environment", raw_entry=entry.model_dump(), reasons=tuple(errors)))
        else:
            kept.append(entry)
    return tuple(kept), tuple(rejected)
