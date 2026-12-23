"""CLI entrypoint wrapper for eval/score.py."""

from __future__ import annotations

import sys
from pathlib import Path

from beamline_scraper.eval_score import format_score_report, score_run_dir


def main() -> int:
    if len(sys.argv) < 2:
        print("Usage: uv run python eval/score.py <run_dir> [gold_dir]", file=sys.stderr)
        return 2
    run_dir = Path(sys.argv[1])
    gold_dir = Path(sys.argv[2]) if len(sys.argv) > 2 else Path(__file__).resolve().parent / "gold"
    print(format_score_report(score_run_dir(run_dir, gold_dir)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
