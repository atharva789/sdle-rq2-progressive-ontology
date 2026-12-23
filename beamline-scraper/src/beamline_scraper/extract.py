"""Group extraction with verification, 2x retry loop, and energy conflict detection."""

from __future__ import annotations

import json
import re
from typing import Any

from pydantic import ValidationError

from beamline_scraper.baselines import regex_extract_energy  # noqa: F401
from beamline_scraper.config import FacilityConfig
from beamline_scraper.llm import LLMProtocol, OllamaError, split_cells_for_prompt
from beamline_scraper.models import (
    BeamSizeGroup,
    BeamlineIdentity,
    BeamlineRecord,
    ConflictEntry,
    DetectorsGroup,
    DirectoryRow,
    DirectorySummary,
    EnergyEntry,
    EnergyGroup,
    PageCell,
    PageContent,
    RejectedEntry,
    SampleEnvironmentGroup,
    SourceInfo,
    TechniquesGroup,
    TraceEntry,
)
from beamline_scraper.prompts import GROUP_SCHEMAS, build_group_messages, group_json_schema
from beamline_scraper.route import route_cells
from beamline_scraper.verify import (
    verify_beam_size_entries,
    verify_detector_entries,
    verify_energy_entries,
    verify_sample_env_entries,
    verify_technique_entries,
)

_RANGE_LINE_RE = re.compile(
    r"(\d*\.\d+|\d+)\s*(?:keV\s*)?(?:[-–—>]|\bto\b)\s*(\d*\.\d+|\d+)\s*(keV|eV|MeV)\b",
    re.I,
)


def _verify_group(group: str, entries: list[Any], cells: tuple[PageCell, ...]) -> tuple[tuple[Any, ...], tuple[RejectedEntry, ...]]:
    if group == "energy":
        kept, rej, _ = verify_energy_entries(entries, cells)
        return kept, rej
    if group == "beam_size":
        kept, rej, _ = verify_beam_size_entries(entries, cells)
        return kept, rej
    if group == "detectors":
        return verify_detector_entries(entries, cells)
    if group == "techniques":
        return verify_technique_entries(entries, cells)
    return verify_sample_env_entries(entries, cells)


def _extract_group_chunk(
    group: str,
    url: str,
    cells: tuple[PageCell, ...],
    chunk_text: str,
    llm: LLMProtocol,
) -> tuple[tuple[Any, ...], tuple[RejectedEntry, ...], list[TraceEntry], bool]:
    traces: list[TraceEntry] = []
    retry_errors: tuple[str, ...] = ()
    last_kept: tuple[Any, ...] = ()
    last_rejected: tuple[RejectedEntry, ...] = ()
    schema = group_json_schema(group)
    model_cls = GROUP_SCHEMAS[group]

    for attempt in range(1, 4):
        system, user = build_group_messages(group, cells, cells_text=chunk_text, retry_errors=retry_errors)
        try:
            resp = llm.chat(system, user, schema)
        except OllamaError as exc:
            traces.append(TraceEntry(url=url, group=group, attempt=attempt, prompt=user, response="", ok=False, errors=(str(exc),)))
            retry_errors = (str(exc),)
            continue

        try:
            parsed = model_cls.model_validate(json.loads(resp.content))
        except (ValueError, ValidationError) as exc:
            err = f"Invalid JSON/schema: {exc}"
            traces.append(TraceEntry(url=url, group=group, attempt=attempt, prompt=user, response=resp.content, ok=False, errors=(err,), duration_seconds=resp.duration_seconds, prompt_tokens=resp.prompt_tokens, eval_tokens=resp.eval_tokens))
            retry_errors = (err,)
            continue

        kept, rejected = _verify_group(group, getattr(parsed, "entries"), cells)
        errs = tuple(r for rej in rejected for r in rej.reasons)
        ok = len(rejected) == 0
        traces.append(TraceEntry(url=url, group=group, attempt=attempt, prompt=user, response=resp.content, ok=ok, errors=errs, duration_seconds=resp.duration_seconds, prompt_tokens=resp.prompt_tokens, eval_tokens=resp.eval_tokens))
        last_kept, last_rejected = kept, rejected
        if ok:
            return kept, (), traces, True
        retry_errors = errs

    return last_kept, last_rejected, traces, bool(last_kept)


def extract_group(
    group: str,
    page: PageContent,
    config: FacilityConfig,
    llm: LLMProtocol,
) -> tuple[str, tuple[Any, ...], tuple[RejectedEntry, ...], tuple[TraceEntry, ...]]:
    """Extract and verify a single field group; skips model call when no cells route to it."""
    cells = route_cells(page, config)[group]
    if not cells:
        return "not_stated", (), (), ()

    chunks = split_cells_for_prompt(cells, max_chars=config.ollama.max_group_chars)
    all_kept: list[Any] = []
    all_rejected: list[RejectedEntry] = []
    all_traces: list[TraceEntry] = []
    any_ok = False

    for chunk in chunks:
        kept, rejected, traces, ok = _extract_group_chunk(group, page.final_url, cells, chunk, llm)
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
    return status, tuple(all_kept), tuple(all_rejected), tuple(all_traces)


def extract_energy_group(
    page: PageContent,
    config: FacilityConfig,
    llm: LLMProtocol,
) -> tuple[EnergyGroup, tuple[RejectedEntry, ...], tuple[TraceEntry, ...]]:
    status, entries, rejected, traces = extract_group("energy", page, config, llm)
    return EnergyGroup(status=status, entries=entries), rejected, traces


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
    """Build a complete BeamlineRecord across all five field groups."""
    e_st, e_ent, e_rej, e_tr = extract_group("energy", page, config, llm)
    b_st, b_ent, b_rej, b_tr = extract_group("beam_size", page, config, llm)
    d_st, d_ent, d_rej, d_tr = extract_group("detectors", page, config, llm)
    t_st, t_ent, t_rej, t_tr = extract_group("techniques", page, config, llm)
    s_st, s_ent, s_rej, s_tr = extract_group("sample_environment", page, config, llm)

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
        energy=EnergyGroup(status=e_st, entries=e_ent),
        beam_size=BeamSizeGroup(status=b_st, entries=b_ent),
        detectors=DetectorsGroup(status=d_st, entries=d_ent),
        techniques=TechniquesGroup(status=t_st, entries=t_ent),
        sample_environment=SampleEnvironmentGroup(status=s_st, entries=s_ent),
        directory_row=summary,
        conflicts=compute_energy_conflicts(e_ent, dir_row),
        rejected=(*e_rej, *b_rej, *d_rej, *t_rej, *s_rej),
        raw_cells=page.cells,
    )
    return record, (*e_tr, *b_tr, *d_tr, *t_tr, *s_tr)
