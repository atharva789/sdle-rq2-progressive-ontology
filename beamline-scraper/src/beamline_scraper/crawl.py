"""Queue-driven crawl loop, detector linking, and immutable result assembly."""

from __future__ import annotations

from collections import deque
from collections.abc import Callable
from dataclasses import dataclass, field

from beamline_scraper.classify import classify_page
from beamline_scraper.config import FacilityConfig
from beamline_scraper.detector_table import parse_detector_table
from beamline_scraper.extract import compute_energy_conflicts, extract_beamline
from beamline_scraper.html import parse_html
from beamline_scraper.link_detectors import link_beamline_detectors
from beamline_scraper.links import beamline_links, normalise_url, parse_directory_rows
from beamline_scraper.llm import LLMProtocol
from beamline_scraper.models import (
    BeamlineIdentity,
    BeamlineRecord,
    CrawlResult,
    DetectorRecord,
    DirectoryRow,
    DirectorySummary,
    FetchedPage,
    FetchError,
    PageType,
    SkippedPage,
    SourceInfo,
    TraceEntry,
)


@dataclass(frozen=True)
class CrawlDeps:
    fetch: Callable[[str], FetchedPage | FetchError]
    llm: LLMProtocol | None = None


@dataclass
class _CrawlState:
    beamlines: list[BeamlineRecord] = field(default_factory=list)
    detectors: list[DetectorRecord] = field(default_factory=list)
    dir_rows: list[DirectoryRow] = field(default_factory=list)
    skipped: list[SkippedPage] = field(default_factory=list)
    errors: list[FetchError] = field(default_factory=list)
    traces: list[TraceEntry] = field(default_factory=list)


def _match_directory_row(record: BeamlineRecord, rows: tuple[DirectoryRow, ...]) -> DirectoryRow | None:
    target = normalise_url(record.source.url)
    for row in rows:
        if row.url and normalise_url(row.url) == target:
            return row
    h1_lower = record.beamline.name.lower().replace("^", "")
    for row in rows:
        if row.acronym and row.acronym.lower().replace("^", "") in h1_lower:
            return row
    return None


def _attach_directory_rows(
    beamlines: list[BeamlineRecord],
    dir_rows: tuple[DirectoryRow, ...],
) -> tuple[BeamlineRecord, ...]:
    enriched: list[BeamlineRecord] = []
    for rec in beamlines:
        row = _match_directory_row(rec, dir_rows)
        if row is None:
            enriched.append(rec)
            continue
        identity = BeamlineIdentity(
            name=rec.beamline.name,
            acronym=row.acronym or rec.beamline.acronym,
            code=row.number or rec.beamline.code,
        )
        summary = DirectorySummary(energy_text=row.energy_text, partner=row.partner)
        conflicts = compute_energy_conflicts(rec.energy.entries, row)
        enriched.append(
            rec.model_copy(update={"beamline": identity, "directory_row": summary, "conflicts": conflicts})
        )
    return tuple(enriched)


def _handle_fetched(
    fetched: FetchedPage,
    config: FacilityConfig,
    deps: CrawlDeps,
    queue: deque[str],
    state: _CrawlState,
) -> None:
    page = parse_html(fetched.html, fetched.final_url)
    page_type = classify_page(page, config)
    if page_type == PageType.DIRECTORY:
        queue.extend(beamline_links(page, config))
        state.dir_rows.extend(parse_directory_rows(page))
    elif page_type == PageType.DETECTORS:
        state.detectors.extend(parse_detector_table(page, facility=config.facility))
    elif page_type == PageType.BEAMLINE:
        if deps.llm is None:
            state.skipped.append(SkippedPage(url=fetched.final_url, reason="no LLM configured"))
            return
        src = SourceInfo(url=fetched.final_url, fetched_at=fetched.fetched_at, sha256=fetched.sha256)
        rec, rec_traces = extract_beamline(page, src, config, deps.llm)
        state.beamlines.append(rec)
        state.traces.extend(rec_traces)
    else:
        state.skipped.append(SkippedPage(url=fetched.final_url, reason="unrecognised page"))


def crawl(start_url: str, config: FacilityConfig, deps: CrawlDeps) -> CrawlResult:
    """Run the deterministic crawl loop from start_url, link detectors, and return CrawlResult."""
    queue: deque[str] = deque([start_url])
    seen: set[str] = set()
    state = _CrawlState()

    while queue and len(seen) < config.max_pages:
        url = normalise_url(queue.popleft())
        if url in seen:
            continue
        seen.add(url)
        fetched = deps.fetch(url)
        if isinstance(fetched, FetchError):
            state.errors.append(fetched)
            continue
        seen.add(normalise_url(fetched.final_url))
        _handle_fetched(fetched, config, deps, queue, state)
        if config.follow:
            queue.extend(config.seed_urls)

    all_dir_rows = tuple(state.dir_rows)
    all_detectors = tuple(state.detectors)
    beamlines = _attach_directory_rows(state.beamlines, all_dir_rows)
    linked_beamlines, links = link_beamline_detectors(beamlines, all_detectors, config)
    return CrawlResult(
        facility=config.facility,
        start_url=start_url,
        beamlines=linked_beamlines,
        detectors=all_detectors,
        directory_rows=all_dir_rows,
        links=links,
        skipped=tuple(state.skipped),
        errors=tuple(state.errors),
        traces=tuple(state.traces),
    )
