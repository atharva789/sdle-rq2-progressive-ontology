"""Rule-based page classifier with optional model fallback."""

from __future__ import annotations

import re
from collections.abc import Callable

from beamline_scraper.config import FacilityConfig
from beamline_scraper.links import beamline_links
from beamline_scraper.models import PageContent, PageType

_WS_RE = re.compile(r"\s+")


def normalise_header(text: str) -> str:
    """Lowercase and collapse whitespace and hyphenated line breaks like 'bit- depth'."""
    collapsed = _WS_RE.sub(" ", text.strip().lower())
    return re.sub(r"-\s+", "-", collapsed)


def normalise_label(text: str) -> str:
    """Lowercase, strip colons, and collapse spaces for spec label matching."""
    cleaned = text.replace(":", " ").strip().lower()
    return _WS_RE.sub(" ", cleaned)


def _is_detectors_page(page: PageContent) -> bool:
    for tbl in page.tables:
        headers = [normalise_header(h) for h in tbl.headers]
        has_pixel = any("pixel size" in h for h in headers)
        has_bit = any("bit-depth" in h for h in headers)
        if has_pixel and has_bit:
            return True
    return False


def _is_directory_page(page: PageContent, config: FacilityConfig) -> bool:
    has_dir_table = False
    for tbl in page.tables:
        headers = [normalise_header(h) for h in tbl.headers]
        if any("beamline" in h for h in headers) and any("energy range" in h for h in headers):
            has_dir_table = True
            break
    if not has_dir_table:
        return False
    return len(beamline_links(page, config)) >= 3


def _is_beamline_page(page: PageContent, config: FacilityConfig) -> bool:
    allowed = {normalise_label(lbl) for lbl in config.classify.spec_labels}
    matched = {normalise_label(cell.label) for cell in page.cells if normalise_label(cell.label) in allowed}
    return len(matched) >= 2


def classify_page(
    page: PageContent,
    config: FacilityConfig,
    fallback_fn: Callable[[PageContent], PageType] | None = None,
) -> PageType:
    """Classify a parsed page in strict priority order: DETECTORS, DIRECTORY, BEAMLINE, OTHER."""
    if _is_detectors_page(page):
        return PageType.DETECTORS
    if _is_directory_page(page, config):
        return PageType.DIRECTORY
    if _is_beamline_page(page, config):
        return PageType.BEAMLINE
    if config.classify_fallback and fallback_fn is not None:
        return fallback_fn(page)
    return PageType.OTHER
