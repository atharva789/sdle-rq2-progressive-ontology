"""Atomic run output writer (JSONL records, trace, config, and markdown report)."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable

from pydantic import BaseModel

from beamline_scraper import __version__
from beamline_scraper.config import FacilityConfig
from beamline_scraper.models import CrawlResult


def _write_jsonl(path: Path, items: Iterable[BaseModel]) -> None:
    lines = [item.model_dump_json() for item in items]
    content = ("\n".join(lines) + "\n") if lines else ""
    path.write_text(content, encoding="utf-8")


def _build_report(result: CrawlResult) -> str:
    lines = [
        f"# Beamline Scraper Report ({result.facility})",
        "",
        f"- Start URL: {result.start_url}",
        f"- Beamlines extracted: {len(result.beamlines)}",
        f"- Detectors parsed: {len(result.detectors)}",
        f"- Detector links: {len(result.links)}",
        f"- Skipped pages: {len(result.skipped)}",
        f"- Failed URLs: {len(result.errors)}",
        "",
    ]
    conflicts = [(b.beamline.name, c) for b in result.beamlines for c in b.conflicts]
    if conflicts:
        lines.append("## Conflicts")
        lines.extend(f"- {name} ({c.field}): page={c.page} vs directory={c.directory}" for name, c in conflicts)
        lines.append("")
    if result.links:
        lines.append("## Detector Links")
        lines.extend(f"- {lk.beamline}: {lk.mention} -> {lk.status} ({', '.join(lk.candidate_ids) or 'none'})" for lk in result.links)
        lines.append("")
    if result.errors:
        lines.append("## Failed URLs")
        lines.extend(f"- {e.url}: {e.kind} (status={e.status_code}) — {e.message}" for e in result.errors)
        lines.append("")
    rejected = [(b.beamline.name, r) for b in result.beamlines for r in b.rejected]
    if rejected:
        lines.append("## Rejected Entries")
        lines.extend(f"- {name} [{r.group}]: {'; '.join(r.reasons)}" for name, r in rejected)
        lines.append("")
    return "\n".join(lines)


def write_run(
    result: CrawlResult,
    config: FacilityConfig,
    out_root: Path,
    model_digest: str = "",
    timestamp: str | None = None,
) -> Path:
    """Write all run artifacts into a temp folder and atomically rename into runs/<timestamp>/."""
    out_root.mkdir(parents=True, exist_ok=True)
    ts = timestamp or datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    final_dir = out_root / ts
    tmp_dir = out_root / f".tmp-{ts}"
    tmp_dir.mkdir(parents=True, exist_ok=True)

    _write_jsonl(tmp_dir / "beamlines.jsonl", result.beamlines)
    _write_jsonl(tmp_dir / "detectors.jsonl", result.detectors)
    _write_jsonl(tmp_dir / "links.jsonl", result.links)
    _write_jsonl(tmp_dir / "trace.jsonl", result.traces)
    (tmp_dir / "report.md").write_text(_build_report(result), encoding="utf-8")
    meta = {
        "code_version": __version__,
        "model_digest": model_digest,
        "config": config.model_dump(mode="json"),
    }
    (tmp_dir / "config.json").write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")
    tmp_dir.rename(final_dir)
    return final_dir
