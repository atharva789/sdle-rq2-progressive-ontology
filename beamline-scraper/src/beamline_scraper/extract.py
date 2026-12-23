"""Group extraction with verification, retry loop, regex baseline, and conflict detection."""

from __future__ import annotations

import json
import re

from pydantic import ValidationError

from beamline_scraper.config import FacilityConfig
from beamline_scraper.llm import LLMProtocol, OllamaError, split_cells_for_prompt
from beamline_scraper.models import (
    BeamlineIdentity,
    BeamlineRecord,
    ConflictEntry,
    DirectoryRow,
    DirectorySummary,
    EnergyEntry,
    EnergyGroup,
    Evidence,
    PageContent,
    RejectedEntry,
    SourceInfo,
    TraceEntry,
)
from beamline_scraper.prompts import EnergyResponseSchema, build_energy_messages, energy_json_schema
from beamline_scraper.route import route_cells
from beamline_scraper.verify import verify_energy_entries

_RANGE_LINE_RE = re.compile(
    r"(\d*\.\d+|\d+)\s*(?:keV\s*)?(?:[-–—>]|\bto\b)\s*(\d*\.\d+|\d+)\s*(keV|eV|MeV)\b",
    re.I,
)
_DISCRETE_RE = re.compile(
    r"((?:\d*\.\d+|\d+)(?:\s*,\s*(?:\d*\.\d+|\d+))+(?:\s*(?:,|and)\s*(?:\d*\.\d+|\d+))?)\s*(keV|eV|MeV)\b",
    re.I,
)
_NUM_RE = re.compile(r"\d*\.\d+|\d+")


def _extract_energy_chunk(
    url: str,
    cells: tuple,
    chunk_text: str,
    llm: LLMProtocol,
) -> tuple[tuple[EnergyEntry, ...], tuple[RejectedEntry, ...], list[TraceEntry], bool]:
    traces: list[TraceEntry] = []
    retry_errors: tuple[str, ...] = ()
    last_kept: tuple[EnergyEntry, ...] = ()
    last_rejected: tuple[RejectedEntry, ...] = ()
    schema = energy_json_schema()

    for attempt in range(1, 4):
        system, user = build_energy_messages(cells, cells_text=chunk_text, retry_errors=retry_errors)
        try:
            resp = llm.chat(system, user, schema)
        except OllamaError as exc:
            traces.append(TraceEntry(url=url, group="energy", attempt=attempt, prompt=user, response="", ok=False, errors=(str(exc),)))
            retry_errors = (str(exc),)
            continue

        try:
            parsed = EnergyResponseSchema.model_validate(json.loads(resp.content))
        except (ValueError, ValidationError) as exc:
            err = f"Invalid JSON/schema: {exc}"
            traces.append(TraceEntry(url=url, group="energy", attempt=attempt, prompt=user, response=resp.content, ok=False, errors=(err,), duration_seconds=resp.duration_seconds, prompt_tokens=resp.prompt_tokens, eval_tokens=resp.eval_tokens))
            retry_errors = (err,)
            continue

        kept, rejected, _ = verify_energy_entries(parsed.entries, cells)
        errs = tuple(r for rej in rejected for r in rej.reasons)
        ok = len(rejected) == 0
        traces.append(TraceEntry(url=url, group="energy", attempt=attempt, prompt=user, response=resp.content, ok=ok, errors=errs, duration_seconds=resp.duration_seconds, prompt_tokens=resp.prompt_tokens, eval_tokens=resp.eval_tokens))
        last_kept, last_rejected = kept, rejected
        if ok:
            return kept, (), traces, True
        retry_errors = errs

    return last_kept, last_rejected, traces, bool(last_kept)


def extract_energy_group(
    page: PageContent,
    config: FacilityConfig,
    llm: LLMProtocol,
) -> tuple[EnergyGroup, tuple[RejectedEntry, ...], tuple[TraceEntry, ...]]:
    """Extract and verify the energy group for a beamline page."""
    cells = route_cells(page, config)["energy"]
    if not cells:
        return EnergyGroup(status="not_stated", entries=()), (), ()

    chunks = split_cells_for_prompt(cells, max_chars=config.ollama.max_group_chars)
    all_kept: list[EnergyEntry] = []
    all_rejected: list[RejectedEntry] = []
    all_traces: list[TraceEntry] = []
    any_ok = False

    for chunk in chunks:
        kept, rejected, traces, ok = _extract_energy_chunk(page.final_url, cells, chunk, llm)
        all_kept.extend(kept)
        all_rejected.extend(rejected)
        all_traces.extend(traces)
        any_ok = any_ok or ok

    if all_kept and not all_rejected:
        status = "extracted"
    elif all_kept and all_rejected:
        status = "partial"
    elif any_ok:
        status = "extracted"
    else:
        status = "failed"
    return EnergyGroup(status=status, entries=tuple(all_kept)), tuple(all_rejected), tuple(all_traces)


def regex_extract_energy(page: PageContent, config: FacilityConfig) -> tuple[EnergyGroup, tuple[RejectedEntry, ...]]:
    """Deterministic regex-only baseline for energy extraction (Section 8 comparison)."""
    cells = route_cells(page, config)["energy"]
    if not cells:
        return EnergyGroup(status="not_stated", entries=()), ()
    candidates: list[EnergyEntry] = []
    for cell in cells:
        for m in _DISCRETE_RE.finditer(cell.value):
            vals = tuple(float(n) for n in _NUM_RE.findall(m.group(1)))
            candidates.append(EnergyEntry(kind="discrete", values=vals, unit=m.group(2), evidence=Evidence(cell=cell.index, quote=m.group(0))))
        for m in _RANGE_LINE_RE.finditer(cell.value):
            candidates.append(EnergyEntry(kind="range", min=float(m.group(1)), max=float(m.group(2)), unit=m.group(3), evidence=Evidence(cell=cell.index, quote=m.group(0))))
    kept, rejected, _ = verify_energy_entries(candidates, cells)
    status = "extracted" if kept else "not_stated"
    return EnergyGroup(status=status, entries=kept), rejected


def _overall_span(entries: tuple[EnergyEntry, ...]) -> tuple[float, float] | None:
    vals = [v for e in entries for v in (e.min, e.max, *e.values) if v is not None]
    return (min(vals), max(vals)) if vals else None


def _dir_energy_span(text: str) -> tuple[float, float] | None:
    nums: list[float] = []
    for m in _RANGE_LINE_RE.finditer(text):
        nums.extend([float(m.group(1)), float(m.group(2))])
    return (min(nums), max(nums)) if nums else None


def _fmt_num(v: float) -> str:
    return str(int(v)) if v.is_integer() else f"{v:g}"


def compute_energy_conflicts(entries: tuple[EnergyEntry, ...], dir_row: DirectoryRow | None) -> tuple[ConflictEntry, ...]:
    """Compare overall energy span on the beamline page vs the directory row."""
    if dir_row is None:
        return ()
    p_span = _overall_span(entries)
    d_span = _dir_energy_span(dir_row.energy_text)
    if p_span is None or d_span is None or p_span == d_span:
        return ()
    return (
        ConflictEntry(
            field="energy",
            page=f"{_fmt_num(p_span[0])}-{_fmt_num(p_span[1])} keV",
            directory=f"{_fmt_num(d_span[0])}-{_fmt_num(d_span[1])} keV",
        ),
    )


def extract_beamline(
    page: PageContent,
    source: SourceInfo,
    config: FacilityConfig,
    llm: LLMProtocol,
    dir_row: DirectoryRow | None = None,
) -> tuple[BeamlineRecord, tuple[TraceEntry, ...]]:
    """Build a BeamlineRecord for Step 5 (identity, energy group, conflicts, raw_cells)."""
    energy_grp, rejected, traces = extract_energy_group(page, config, llm)
    identity = BeamlineIdentity(
        name=page.h1 or (dir_row.name if dir_row else page.final_url),
        acronym=dir_row.acronym if dir_row else None,
        code=dir_row.number if dir_row else None,
    )
    summary = DirectorySummary(energy_text=dir_row.energy_text, partner=dir_row.partner) if dir_row else None
    record = BeamlineRecord(
        facility=config.facility,
        beamline=identity,
        source=source,
        energy=energy_grp,
        directory_row=summary,
        conflicts=compute_energy_conflicts(energy_grp.entries, dir_row),
        rejected=rejected,
        raw_cells=page.cells,
    )
    return record, traces
