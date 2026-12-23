"""Evaluation scorer for energy (and future groups): precision, recall, invented values, false blanks."""

from __future__ import annotations

import json
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path

from beamline_scraper.links import normalise_url
from beamline_scraper.models import BeamlineRecord, EnergyEntry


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


def _energy_key(entry: EnergyEntry) -> tuple[object, ...]:
    def d(v: float | None) -> str | None:
        return str(Decimal(str(v)).normalize()) if v is not None else None

    vals = tuple(sorted(str(Decimal(str(v)).normalize()) for v in entry.values))
    return (entry.kind, d(entry.min), d(entry.max), vals, entry.unit.lower())


def score_energy_records(
    predicted: list[BeamlineRecord],
    gold_by_url: dict[str, BeamlineRecord],
) -> GroupScore:
    """Compare predicted energy entries against hand-labelled gold records."""
    tp = fp = fn = invented = false_blanks = pages = 0
    for pred in predicted:
        gold = gold_by_url.get(normalise_url(pred.source.url))
        if gold is None:
            continue
        pages += 1
        gold_keys = {_energy_key(e) for e in gold.energy.entries}
        pred_keys = {_energy_key(e) for e in pred.energy.entries}
        if gold_keys and pred.energy.status in {"not_stated", "failed"}:
            false_blanks += 1
        tp += len(gold_keys & pred_keys)
        fp += len(pred_keys - gold_keys)
        fn += len(gold_keys - pred_keys)
        for e in pred.energy.entries:
            if not e.evidence.quote.strip():
                invented += 1
    return GroupScore(
        group="energy",
        tp=tp,
        fp=fp,
        fn=fn,
        invented=invented,
        false_blanks=false_blanks,
        pages_scored=pages,
    )


def score_run_dir(run_dir: Path, gold_dir: Path) -> GroupScore:
    """Load beamlines.jsonl from a run directory and score energy against eval/gold/*.json."""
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
    return score_energy_records(predicted, gold_by_url)


def format_score_report(score: GroupScore) -> str:
    """Format counts beside percentages as required by Section 8."""
    return (
        f"Group: {score.group} (pages={score.pages_scored})\n"
        f"  Precision: {score.precision:.1%} ({score.tp}/{score.tp + score.fp})\n"
        f"  Recall:    {score.recall:.1%} ({score.tp}/{score.tp + score.fn})\n"
        f"  Invented:  {score.invented}\n"
        f"  False blanks: {score.false_blanks}"
    )
