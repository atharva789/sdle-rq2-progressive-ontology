"""Live CHESS classification smoke test (manual: pytest -m live)."""

from __future__ import annotations

import pytest

from beamline_scraper.classify import classify_page
from beamline_scraper.config import default_chess_config_path, load_config
from beamline_scraper.fetch import Fetcher
from beamline_scraper.html import parse_html
from beamline_scraper.models import FetchError, PageType


@pytest.mark.live
def test_live_chess_pages_classify() -> None:
    cfg = load_config(default_chess_config_path())
    fetcher = Fetcher(cfg)
    try:
        checks = [
            ("https://www.chess.cornell.edu/users/beamlines", PageType.DIRECTORY),
            ("https://www.chess.cornell.edu/users/resources/detectors", PageType.DETECTORS),
            ("https://www.chess.cornell.edu/users/fast-beamline", PageType.BEAMLINE),
            ("https://www.chess.cornell.edu/", PageType.OTHER),
        ]
        for url, expected in checks:
            fetched = fetcher.fetch(url)
            assert not isinstance(fetched, FetchError), f"Fetch failed: {fetched}"
            page = parse_html(fetched.html, fetched.final_url)
            assert classify_page(page, cfg) == expected
    finally:
        fetcher.close()
