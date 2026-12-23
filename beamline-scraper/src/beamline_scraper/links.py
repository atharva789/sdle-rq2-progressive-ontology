"""URL normalisation, directory link extraction, and directory table parsing."""

from __future__ import annotations

import re
from urllib.parse import urljoin, urlparse, urlunparse

from beamline_scraper.config import FacilityConfig
from beamline_scraper.models import DirectoryRow, PageContent

_WS_RE = re.compile(r"\s+")


def normalise_url(url: str) -> str:
    """Drop fragment and trailing slash (except root path)."""
    parsed = urlparse(url.strip())
    path = parsed.path.rstrip("/") or "/"
    return urlunparse((parsed.scheme.lower(), parsed.netloc.lower(), path, "", parsed.query, ""))


def beamline_links(page: PageContent, config: FacilityConfig) -> tuple[str, ...]:
    """Return deduplicated allowlisted beamline links from <main>, excluding the directory itself."""
    pattern = re.compile(config.beamline_link_pattern, flags=re.IGNORECASE)
    self_url = normalise_url(page.final_url)
    dir_url = normalise_url(config.directory_url)
    seen: list[str] = []
    seen_set: set[str] = set()
    for link in page.links:
        resolved = normalise_url(urljoin(page.final_url, link.href))
        parsed = urlparse(resolved)
        if parsed.scheme != "https" or parsed.hostname not in config.allowed_hosts:
            continue
        if resolved in {self_url, dir_url}:
            continue
        if not pattern.search(parsed.path):
            continue
        if resolved not in seen_set:
            seen_set.add(resolved)
            seen.append(resolved)
    return tuple(seen)


def _norm_col(text: str) -> str:
    return _WS_RE.sub(" ", text.strip().lower())


def parse_directory_rows(page: PageContent) -> tuple[DirectoryRow, ...]:
    """Parse the beamline directory table into immutable DirectoryRow records."""
    for tbl in page.tables:
        headers = [_norm_col(h) for h in tbl.headers]
        if not (any("beamline" in h for h in headers) and any("energy range" in h for h in headers)):
            continue
        col_map = {h: idx for idx, h in enumerate(headers)}
        rows: list[DirectoryRow] = []
        for idx, row in enumerate(tbl.rows):
            if not any(row):
                continue
            links = tbl.row_links[idx] if idx < len(tbl.row_links) else ()
            row_url = normalise_url(urljoin(page.final_url, links[0])) if links else None
            rows.append(
                DirectoryRow(
                    name=_get_col(row, col_map, "beamline"),
                    acronym=_get_col(row, col_map, "beamline acronym"),
                    number=_get_col(row, col_map, "beamline number"),
                    energy_text=_get_col(row, col_map, "photon energy range", "energy range"),
                    partner=_get_col(row, col_map, "partner"),
                    focus=_get_col(row, col_map, "research focus", "focus"),
                    url=row_url,
                )
            )
        return tuple(rows)
    return ()


def _get_col(row: tuple[str, ...], col_map: dict[str, int], *names: str) -> str:
    for name in names:
        idx = col_map.get(name)
        if idx is not None and idx < len(row):
            return row[idx].strip()
    return ""
