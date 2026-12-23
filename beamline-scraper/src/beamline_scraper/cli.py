"""Command-line interface and exit codes for beamline-scraper."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from beamline_scraper.config import FacilityConfig, default_chess_config_path, load_config
from beamline_scraper.crawl import CrawlDeps, crawl
from beamline_scraper.fetch import Fetcher, validate_url
from beamline_scraper.links import normalise_url
from beamline_scraper.llm import OllamaClient
from beamline_scraper.store import write_run


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="beamline-scraper")
    sub = parser.add_subparsers(dest="command", required=True)

    run_p = sub.add_parser("run", help="Crawl and extract specs from a facility URL")
    run_p.add_argument("url")
    mode = run_p.add_mutually_exclusive_group()
    mode.add_argument("--follow", action="store_true", default=True)
    mode.add_argument("--single", action="store_true", default=False)
    run_p.add_argument("--model", default=None)
    run_p.add_argument("--refresh", action="store_true", default=False)
    run_p.add_argument("--out", default="runs")
    run_p.add_argument("--config", default=None)
    run_p.add_argument("--no-sleep", action="store_true", default=False)

    eval_p = sub.add_parser("eval", help="Score a completed run against eval/gold/")
    eval_p.add_argument("--run", required=True, dest="run_dir")
    eval_p.add_argument("--gold", default=None)
    return parser


def _needs_ollama(url: str, single: bool, config: FacilityConfig) -> bool:
    if single and normalise_url(url) == normalise_url(config.detectors_url):
        return False
    return True


def _cmd_run(args: argparse.Namespace) -> int:
    cfg_path = Path(args.config) if args.config else default_chess_config_path()
    cfg = load_config(cfg_path)
    follow = not args.single
    ollama_cfg = cfg.ollama.model_copy(update={"model": args.model}) if args.model else cfg.ollama
    cfg = cfg.model_copy(update={"follow": follow, "refresh": args.refresh, "ollama": ollama_cfg})

    if err := validate_url(args.url, cfg.allowed_hosts):
        print(f"Error: {err.message}", file=sys.stderr)
        return 2

    llm_client: OllamaClient | None = None
    digest = ""
    if _needs_ollama(args.url, args.single, cfg):
        llm_client = OllamaClient(cfg.ollama)
        ok, msg = llm_client.check_ready()
        if not ok:
            print(f"Error: {msg}", file=sys.stderr)
            llm_client.close()
            return 3
        digest = msg

    sleep_fn = (lambda _: None) if args.no_sleep else None
    out_root = Path(args.out)
    fetcher = Fetcher(cfg, cache_dir=out_root / ".cache", **({"sleep_fn": sleep_fn} if sleep_fn else {}))
    try:
        result = crawl(args.url, cfg, CrawlDeps(fetch=fetcher.fetch, llm=llm_client))
    finally:
        fetcher.close()
        if llm_client is not None:
            llm_client.close()

    start_norm = normalise_url(args.url)
    for err in result.errors:
        if normalise_url(err.url) == start_norm:
            print(f"Start URL failed ({err.kind}, status={err.status_code}): {err.message}", file=sys.stderr)
            return 4

    run_dir = write_run(result, cfg, out_root, model_digest=digest)
    print(f"Run written to {run_dir}")
    return 0


def _cmd_eval(args: argparse.Namespace) -> int:
    from beamline_scraper.eval_score import format_score_report, score_run_dir

    run_dir = Path(args.run_dir)
    gold_dir = Path(args.gold) if args.gold else default_chess_config_path().parents[1] / "eval" / "gold"
    summary = score_run_dir(run_dir, gold_dir)
    print(format_score_report(summary))
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)
    if args.command == "run":
        return _cmd_run(args)
    if args.command == "eval":
        return _cmd_eval(args)
    return 2
