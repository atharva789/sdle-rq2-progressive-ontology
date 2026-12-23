"""Link beamline detector mentions to deterministic detector table rows."""

from __future__ import annotations

import re
from typing import Literal

from beamline_scraper.config import FacilityConfig
from beamline_scraper.models import BeamlineRecord, DetectorRecord, LinkRecord

_TOKEN_RE = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)?", re.I)
_SIZE_RE = re.compile(r"^\d+(?:k|m)$", re.I)
_GEN_RE = re.compile(r"^(eiger|pilatus)(\d+)$", re.I)
_STOPWORDS = {
    "detector", "detectors", "dual", "panel", "dualpanel", "scintillator", "coupled", "scintillatorcoupled", "fourelement", "dectris",
    "four", "element", "for", "optical", "dic", "cdte", "si", "sensor", "pointgrey",
    "point", "grey", "area", "camera", "ion", "chambers", "with", "nitrogen", "argon",
}


def _normalise_tokens(text: str, include_parts: bool = False) -> set[str]:
    tokens: set[str] = set()
    for raw in _TOKEN_RE.findall(text.lower()):
        compact = raw.replace("-", "")
        tokens.add(compact)
        if include_parts and "-" in raw:
            for part in raw.split("-"):
                if part:
                    tokens.add(part)
    return tokens


def _extract_sizes(tokens: set[str]) -> set[str]:
    return {t for t in tokens if _SIZE_RE.match(t)}


def _extract_generations(tokens: set[str]) -> dict[str, str]:
    gens: dict[str, str] = {}
    for t in tokens:
        if m := _GEN_RE.match(t):
            gens[m.group(1)] = m.group(2)
    return gens


def _candidate_tokens(det: DetectorRecord, families: dict[str, str]) -> set[str]:
    tokens = _normalise_tokens(f"{det.id} {det.model or ''}", include_parts=True)
    for prefix, family in families.items():
        if det.id.upper().startswith(prefix.upper()):
            tokens.add(family.lower())
    return tokens


def _matches_detector(mention_tokens: set[str], cand_tokens: set[str]) -> bool:
    m_gens = _extract_generations(mention_tokens)
    c_gens = _extract_generations(cand_tokens)
    for fam, gen in m_gens.items():
        if c_gens.get(fam) != gen:
            return False

    m_sizes = _extract_sizes(mention_tokens)
    c_sizes = _extract_sizes(cand_tokens)
    if m_sizes and not (m_sizes <= c_sizes):
        return False

    core = {t for t in mention_tokens if t not in _STOPWORDS and len(t) >= 2}
    if not core:
        return False
    return core <= cand_tokens


def link_mention(
    mention: str,
    detectors: tuple[DetectorRecord, ...],
    families: dict[str, str],
) -> tuple[Literal["exact", "ambiguous", "unmatched"], tuple[str, ...]]:
    """Match a detector mention against table rows, requiring size and generation agreement."""
    m_tokens = _normalise_tokens(mention)
    matches = [det.id for det in detectors if _matches_detector(m_tokens, _candidate_tokens(det, families))]
    if len(matches) == 1:
        return "exact", (matches[0],)
    if len(matches) > 1:
        return "ambiguous", tuple(matches)
    return "unmatched", ()


def link_beamline_detectors(
    beamlines: tuple[BeamlineRecord, ...],
    detectors: tuple[DetectorRecord, ...],
    config: FacilityConfig,
) -> tuple[tuple[BeamlineRecord, ...], tuple[LinkRecord, ...]]:
    """Update every beamline's detector mentions with link status and candidate IDs."""
    updated_beamlines: list[BeamlineRecord] = []
    links: list[LinkRecord] = []
    for bl in beamlines:
        new_entries = []
        for entry in bl.detectors.entries:
            status, cand_ids = link_mention(entry.mention, detectors, config.detector_families)
            new_entries.append(entry.model_copy(update={"link": status, "candidate_ids": cand_ids}))
            links.append(
                LinkRecord(
                    beamline=bl.beamline.name,
                    mention=entry.mention,
                    candidate_ids=cand_ids,
                    status=status,
                )
            )
        new_grp = bl.detectors.model_copy(update={"entries": tuple(new_entries)})
        updated_beamlines.append(bl.model_copy(update={"detectors": new_grp}))
    return tuple(updated_beamlines), tuple(links)
