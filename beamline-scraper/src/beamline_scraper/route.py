"""Route parsed two-column page cells into structured field groups."""

from __future__ import annotations

import re

from beamline_scraper.classify import normalise_label
from beamline_scraper.config import FacilityConfig
from beamline_scraper.models import PageCell, PageContent

_KELVIN_RE = re.compile(r"\b\d+(?:\.\d+)?\s*K\b")


def _matches_any(text: str, terms: tuple[str, ...]) -> bool:
    lower = text.lower()
    return any(term in lower for term in terms)


def route_cells(page: PageContent, config: FacilityConfig) -> dict[str, tuple[PageCell, ...]]:
    """Map page cells to each extraction group according to label and content rules."""
    lbl_cfg = config.routing.labels
    term_cfg = config.routing.content_terms

    energy: list[PageCell] = []
    energy_fb: list[PageCell] = []
    beam_size: list[PageCell] = []
    detectors: list[PageCell] = []
    techniques: list[PageCell] = []
    sample_env: list[PageCell] = []

    for cell in page.cells:
        lbl = normalise_label(cell.label)
        val = cell.value

        if lbl in lbl_cfg.energy:
            energy.append(cell)
        elif lbl in lbl_cfg.energy_fallback:
            energy_fb.append(cell)

        if lbl in lbl_cfg.beam_size:
            beam_size.append(cell)

        if lbl in lbl_cfg.detectors or _matches_any(val, term_cfg.detectors):
            detectors.append(cell)

        if lbl in lbl_cfg.techniques or any(sub in lbl for sub in lbl_cfg.techniques_contains):
            techniques.append(cell)

        if (
            lbl in lbl_cfg.sample_environment
            or _matches_any(val, term_cfg.sample_environment)
            or bool(_KELVIN_RE.search(val))
        ):
            sample_env.append(cell)

    return {
        "energy": tuple(energy if energy else energy_fb),
        "beam_size": tuple(beam_size),
        "detectors": tuple(detectors),
        "techniques": tuple(techniques),
        "sample_environment": tuple(sample_env),
    }
