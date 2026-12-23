"""Evaluation scorer for all five field groups with counts beside percentages."""

from __future__ import annotations

import json
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path
from typing import Any

from beamline_scraper.links import normalise_url
from beamline_scraper.models import (
    BeamSizeEntry,
    BeamlineRecord,
    DetectorMentionEntry,
    EnergyEntry,
    SampleEnvironmentEntry,
    TechniqueEntry,
)

GROUPS = ("energy", "beam_size", "detectors", "techniques", "sample_environment")


@dataclass(frozen=True)
class GroupScore:
    group: str
    tp: int
    fp: int
    fn: int
    invented: int
    false_blanks: int
    pages_scored: int

    @property
    def precision(self) -> float:
        return self.tp / (self.tp + self.fp) if (self.tp + self.fp) else 1.0

    @property
    def recall(self) -> float:
        return self.tp / (self.tp + self.fn) if (self.tp + self.fn) else 1.0


def _d(v: float | None) -> str | None:
    return str(Decimal(str(v)).normalize()) if v is not None else None


def _entry_key(group: str, entry: Any) -> tuple[object, ...]:
    if group == "energy":
        e: EnergyEntry = entry
        vals = tuple(sorted(str(Decimal(str(v)).normalize()) for v in e.values))
        return (e.kind, _d(e.min), _d(e.max), vals, e.unit.lower())
    if group == "beam_size":
        b: BeamSizeEntry = entry
        return (b.shape, _d(b.horizontal), (b.horizontal_unit or "").lower(), _d(b.vertical), (b.vertical_unit or "").lower())
    if group == "detectors":
        d_ent: DetectorMentionEntry = entry
        return (d_ent.mention.strip().lower(),)
    if group == "techniques":
        t: TechniqueEntry = entry
        return (t.name.strip().lower(), t.availability)
    s: SampleEnvironmentEntry = entry
    return (s.kind.strip().lower(), _d(s.min), _d(s.max), (s.unit or "").lower())


def score_group(
    group: str,
    predicted: list[BeamlineRecord],
    gold_by_url: dict[str, BeamlineRecord],
) -> GroupScore:
    """Score one field group across matched pages."""
    tp = fp = fn = invented = false_blanks = pages = 0
    for pred in predicted:
        gold = gold_by_url.get(normalise_url(pred.source.url))
        if gold is None:
            continue
        pages += 1
        g_grp = getattr(gold, group)
        p_grp = getattr(pred, group)
        gold_keys = {_entry_key(group, e) for e in g_grp.entries}
        pred_keys = {_entry_key(group, e) for e in p_grp.entries}
        if gold_keys and p_grp.status in {"not_stated", "failed"}:
            false_blanks += 1
        tp += len(gold_keys & pred_keys)
        fp += len(pred_keys - gold_keys)
        fn += len(gold_keys - pred_keys)
        invented += sum(1 for e in p_grp.entries if not e.evidence.quote.strip())
    return GroupScore(group=group, tp=tp, fp=fp, fn=fn, invented=invented, false_blanks=false_blanks, pages_scored=pages)


def score_energy_records(predicted: list[BeamlineRecord], gold_by_url: dict[str, BeamlineRecord]) -> GroupScore:
    return score_group("energy", predicted, gold_by_url)


def score_all_groups(predicted: list[BeamlineRecord], gold_by_url: dict[str, BeamlineRecord]) -> dict[str, GroupScore]:
    return {grp: score_group(grp, predicted, gold_by_url) for grp in GROUPS}


def score_run_dir(run_dir: Path, gold_dir: Path) -> dict[str, GroupScore]:
    """Load beamlines.jsonl from a run directory and score all 5 groups against eval/gold/*.json."""
    gold_by_url: dict[str, BeamlineRecord] = {}
    for p in sorted(gold_dir.glob("*.json")):
        if p.name == "detectors.json":
            continue
        rec = BeamlineRecord.model_validate_json(p.read_text(encoding="utf-8"))
        gold_by_url[normalise_url(rec.source.url)] = rec
    pred_path = run_dir / "beamlines.jsonl"
    predicted = [
        BeamlineRecord.model_validate(json.loads(line))
        for line in pred_path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    return score_all_groups(predicted, gold_by_url)


def format_score_report(score: GroupScore) -> str:
    return (
        f"Group: {score.group} (pages={score.pages_scored})\n"
        f"  Precision: {score.precision:.1%} ({score.tp}/{score.tp + score.fp})\n"
        f"  Recall:    {score.recall:.1%} ({score.tp}/{score.tp + score.fn})\n"
        f"  Invented:  {score.invented}\n"
        f"  False blanks: {score.false_blanks}"
    )


def format_full_report(scores: dict[str, GroupScore]) -> str:
    return "\n\n".join(format_score_report(scores[g]) for g in GROUPS if g in scores)


def format_comparison_report(setups: dict[str, dict[str, GroupScore]]) -> str:
    """Format a markdown comparison table across setups (regex_only, gemma4:e2b, gemma4:e4b)."""
    lines = ["| Setup | Group | Precision | Recall | Invented | False Blanks |", "|---|---|---|---|---|---|"]
    for setup_name, scores in setups.items():
        for grp in GROUPS:
            if grp not in scores:
                continue
            s = scores[grp]
            p_str = f"{s.tp}/{s.tp + s.fp} ({s.precision:.1%})"
            r_str = f"{s.tp}/{s.tp + s.fn} ({s.recall:.1%})"
            lines.append(f"| {setup_name} | {grp} | {p_str} | {r_str} | {s.invented} | {s.false_blanks} |")
    return "\n".join(lines)
