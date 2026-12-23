"""Frozen Pydantic data models for beamline-scraper."""

from __future__ import annotations

from enum import Enum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class PageType(str, Enum):
    DIRECTORY = "DIRECTORY"
    BEAMLINE = "BEAMLINE"
    DETECTORS = "DETECTORS"
    OTHER = "OTHER"


GroupStatus = Literal["extracted", "not_stated", "partial", "failed"]


class SourceInfo(BaseModel):
    model_config = ConfigDict(frozen=True)

    url: str
    fetched_at: str
    sha256: str


class PageCell(BaseModel):
    model_config = ConfigDict(frozen=True)

    index: int
    label: str
    value: str


class HtmlTable(BaseModel):
    model_config = ConfigDict(frozen=True)

    headers: tuple[str, ...]
    rows: tuple[tuple[str, ...], ...]
    row_links: tuple[tuple[str, ...], ...] = ()


class PageLink(BaseModel):
    model_config = ConfigDict(frozen=True)

    text: str
    href: str


class PageContent(BaseModel):
    model_config = ConfigDict(frozen=True)

    final_url: str
    h1: str
    headings: tuple[str, ...] = ()
    cells: tuple[PageCell, ...] = ()
    tables: tuple[HtmlTable, ...] = ()
    links: tuple[PageLink, ...] = ()


class FetchedPage(BaseModel):
    model_config = ConfigDict(frozen=True)

    requested_url: str
    final_url: str
    status_code: int
    html: str
    fetched_at: str
    sha256: str
    from_cache: bool = False


class FetchError(BaseModel):
    model_config = ConfigDict(frozen=True)

    url: str
    status_code: int | None = None
    kind: Literal["invalid_url", "disallowed_host", "robots_disallowed", "blocked", "http_error", "network_error"]
    message: str


class DirectoryRow(BaseModel):
    model_config = ConfigDict(frozen=True)

    name: str
    acronym: str
    number: str
    energy_text: str
    partner: str
    focus: str
    url: str | None = None


class DirectorySummary(BaseModel):
    model_config = ConfigDict(frozen=True)

    energy_text: str
    partner: str


class BeamlineIdentity(BaseModel):
    model_config = ConfigDict(frozen=True)

    name: str
    acronym: str | None = None
    code: str | None = None


class Evidence(BaseModel):
    model_config = ConfigDict(frozen=True)

    cell: int
    quote: str


class EnergyEntry(BaseModel):
    model_config = ConfigDict(frozen=True)

    kind: Literal["range", "discrete", "limit"]
    min: float | None = None
    max: float | None = None
    values: tuple[float, ...] = ()
    unit: str
    condition: str | None = None
    evidence: Evidence
    flags: tuple[str, ...] = ()


class BeamSizeEntry(BaseModel):
    model_config = ConfigDict(frozen=True)

    horizontal: float | None = None
    horizontal_unit: str | None = None
    vertical: float | None = None
    vertical_unit: str | None = None
    shape: Literal["rectangular", "circular"] = "rectangular"
    axes_labelled: bool = True
    qualifier: str | None = None
    condition: str | None = None
    evidence: Evidence
    flags: tuple[str, ...] = ()


class DetectorMentionEntry(BaseModel):
    model_config = ConfigDict(frozen=True)

    mention: str
    role: str | None = None
    link: Literal["exact", "ambiguous", "unmatched"] = "unmatched"
    candidate_ids: tuple[str, ...] = ()
    evidence: Evidence
    flags: tuple[str, ...] = ()


class TechniqueEntry(BaseModel):
    model_config = ConfigDict(frozen=True)

    name: str
    availability: Literal["available", "in_development", "unclear"] = "unclear"
    evidence: Evidence
    flags: tuple[str, ...] = ()


class SampleEnvironmentEntry(BaseModel):
    model_config = ConfigDict(frozen=True)

    kind: str
    min: float | None = None
    max: float | None = None
    unit: str | None = None
    description: str
    evidence: Evidence
    flags: tuple[str, ...] = ()


class EnergyGroup(BaseModel):
    model_config = ConfigDict(frozen=True)

    status: GroupStatus = "not_stated"
    entries: tuple[EnergyEntry, ...] = ()


class BeamSizeGroup(BaseModel):
    model_config = ConfigDict(frozen=True)

    status: GroupStatus = "not_stated"
    entries: tuple[BeamSizeEntry, ...] = ()


class DetectorsGroup(BaseModel):
    model_config = ConfigDict(frozen=True)

    status: GroupStatus = "not_stated"
    entries: tuple[DetectorMentionEntry, ...] = ()


class TechniquesGroup(BaseModel):
    model_config = ConfigDict(frozen=True)

    status: GroupStatus = "not_stated"
    entries: tuple[TechniqueEntry, ...] = ()


class SampleEnvironmentGroup(BaseModel):
    model_config = ConfigDict(frozen=True)

    status: GroupStatus = "not_stated"
    entries: tuple[SampleEnvironmentEntry, ...] = ()


class RejectedEntry(BaseModel):
    model_config = ConfigDict(frozen=True)

    group: str
    raw_entry: dict[str, object]
    reasons: tuple[str, ...]


class ConflictEntry(BaseModel):
    model_config = ConfigDict(frozen=True)

    field: str
    page: str
    directory: str


class BeamlineRecord(BaseModel):
    model_config = ConfigDict(frozen=True)

    schema_version: str = "1.0"
    facility: str
    beamline: BeamlineIdentity
    source: SourceInfo
    energy: EnergyGroup = Field(default_factory=EnergyGroup)
    beam_size: BeamSizeGroup = Field(default_factory=BeamSizeGroup)
    detectors: DetectorsGroup = Field(default_factory=DetectorsGroup)
    techniques: TechniquesGroup = Field(default_factory=TechniquesGroup)
    sample_environment: SampleEnvironmentGroup = Field(default_factory=SampleEnvironmentGroup)
    directory_row: DirectorySummary | None = None
    conflicts: tuple[ConflictEntry, ...] = ()
    rejected: tuple[RejectedEntry, ...] = ()
    raw_cells: tuple[PageCell, ...] = ()


ParseStatus = Literal["parsed", "not_stated", "needs_review"]


class ParsedDimensions(BaseModel):
    model_config = ConfigDict(frozen=True)

    raw: str
    width: float | None = None
    height: float | None = None
    unit: str | None = None
    status: ParseStatus = "parsed"


class ParsedPixelSize(BaseModel):
    model_config = ConfigDict(frozen=True)

    raw: str
    width: float | None = None
    height: float | None = None
    unit: str | None = None
    shape: str | None = None
    status: ParseStatus = "parsed"


class ParsedScalar(BaseModel):
    model_config = ConfigDict(frozen=True)

    raw: str
    value: float | None = None
    unit: str | None = None
    status: ParseStatus = "parsed"


class ParsedEnergyRange(BaseModel):
    model_config = ConfigDict(frozen=True)

    raw: str
    min: float | None = None
    max: float | None = None
    unit: str | None = None
    note: str | None = None
    status: ParseStatus = "parsed"


class DetectorRecord(BaseModel):
    model_config = ConfigDict(frozen=True)

    schema_version: str = "1.0"
    facility: str
    id: str
    model: str | None = None
    name_and_model_raw: str
    size: ParsedDimensions
    resolution: ParsedDimensions
    pixel_size: ParsedPixelSize
    max_framerate: ParsedScalar
    readout_time: ParsedScalar
    bit_depth: ParsedScalar
    energy_range: ParsedEnergyRange
    source_url: str


class SkippedPage(BaseModel):
    model_config = ConfigDict(frozen=True)

    url: str
    reason: str


class LinkRecord(BaseModel):
    model_config = ConfigDict(frozen=True)

    beamline: str
    mention: str
    candidate_ids: tuple[str, ...] = ()
    status: Literal["exact", "ambiguous", "unmatched"] = "unmatched"


class TraceEntry(BaseModel):
    model_config = ConfigDict(frozen=True)

    url: str
    group: str
    attempt: int
    prompt: str
    response: str
    ok: bool
    errors: tuple[str, ...] = ()
    duration_seconds: float = 0.0
    prompt_tokens: int | None = None
    eval_tokens: int | None = None


class CrawlResult(BaseModel):
    model_config = ConfigDict(frozen=True)

    facility: str
    start_url: str
    beamlines: tuple[BeamlineRecord, ...] = ()
    detectors: tuple[DetectorRecord, ...] = ()
    directory_rows: tuple[DirectoryRow, ...] = ()
    links: tuple[LinkRecord, ...] = ()
    skipped: tuple[SkippedPage, ...] = ()
    errors: tuple[FetchError, ...] = ()
    traces: tuple[TraceEntry, ...] = ()
