"""Step 2: unit tests for config, frozen models, html.py, and fetch.py."""

from __future__ import annotations

from pathlib import Path

import httpx
import pytest
import respx
from pydantic import ValidationError

from beamline_scraper.config import default_chess_config_path, load_config
from beamline_scraper.fetch import Fetcher
from beamline_scraper.html import parse_html
from beamline_scraper.models import FetchError, PageCell

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "chess"


def test_load_chess_config_and_frozen() -> None:
    cfg = load_config(default_chess_config_path())
    assert cfg.facility == "CHESS"
    assert "www.chess.cornell.edu" in cfg.allowed_hosts
    assert cfg.ollama.num_ctx == 8192
    with pytest.raises(ValidationError):
        cfg.max_pages = 99  # type: ignore[misc]


def test_models_are_frozen() -> None:
    cell = PageCell(index=0, label="Spot size", value="10 µm")
    with pytest.raises(ValidationError):
        cell.value = "20 µm"  # type: ignore[misc]


def test_html_strips_chrome_converts_sup_and_keeps_symbols() -> None:
    raw = """
    <html><head><style>.x{}</style></head><body>
    <header><nav><a href="/nav">Nav</a></nav></header>
    <main>
      <h1>Test Beamline</h1>
      <script>alert(1)</script>
      <table>
        <tr><th>Flux:</th><td>&gt;10<sup>13</sup> ph/s &amp; 200 &micro;m &times; 100 &Aring;<sup>-1</sup></td></tr>
        <tr><th>Notes:</th><td><p>Line 1</p><ul><li>Item A</li><li>Item B<br/>Part 2</li></ul></td></tr>
      </table>
    </main>
    <footer>Footer text</footer>
    </body></html>
    """
    page = parse_html(raw, "https://www.chess.cornell.edu/users/test")
    assert page.h1 == "Test Beamline"
    assert len(page.cells) == 2
    assert "10^13" in page.cells[0].value
    assert "µm" in page.cells[0].value
    assert "×" in page.cells[0].value
    assert "Å^-1" in page.cells[0].value
    assert "Line 1\nItem A\nItem B\nPart 2" == page.cells[1].value
    assert not any(lk.href == "/nav" for lk in page.links)


def test_html_pipoxs_fixture_superscripts_and_cells() -> None:
    html_text = (FIXTURES / "pipoxs.html").read_text(encoding="utf-8")
    page = parse_html(html_text, "https://www.chess.cornell.edu/users/pipoxs-beamline")
    flux = next(c for c in page.cells if "flux" in c.label.lower())
    assert "10^13" in flux.value
    assert "10^12" in flux.value
    mono = next(c for c in page.cells if "monochromator" in c.label.lower())
    assert "4.0 - 30 keV" in mono.value


@respx.mock
def test_fetch_rejects_http_and_disallowed_host(tmp_path: Path) -> None:
    cfg = load_config(default_chess_config_path())
    fetcher = Fetcher(cfg, cache_dir=tmp_path / "cache", sleep_fn=lambda _: None)
    err1 = fetcher.fetch("http://www.chess.cornell.edu/users/beamlines")
    assert isinstance(err1, FetchError) and err1.kind == "invalid_url"
    err2 = fetcher.fetch("https://example.com/beamlines")
    assert isinstance(err2, FetchError) and err2.kind == "disallowed_host"


@respx.mock
def test_fetch_robots_cache_refresh_and_retries(tmp_path: Path) -> None:
    cfg = load_config(default_chess_config_path())
    respx.get("https://www.chess.cornell.edu/robots.txt").mock(
        return_value=httpx.Response(200, text="User-agent: *\nDisallow: /private/\n")
    )
    route = respx.get("https://www.chess.cornell.edu/users/fast-beamline").mock(
        side_effect=[
            httpx.Response(429, headers={"Retry-After": "0"}),
            httpx.Response(200, text="<main><h1>FAST</h1></main>"),
            httpx.Response(200, text="<main><h1>FAST v2</h1></main>"),
        ]
    )
    sleeps: list[float] = []
    fetcher = Fetcher(cfg, cache_dir=tmp_path / "cache", sleep_fn=sleeps.append)

    disallowed = fetcher.fetch("https://www.chess.cornell.edu/private/secret")
    assert isinstance(disallowed, FetchError) and disallowed.kind == "robots_disallowed"

    page1 = fetcher.fetch("https://www.chess.cornell.edu/users/fast-beamline")
    assert not isinstance(page1, FetchError)
    assert not page1.from_cache
    assert route.call_count == 2

    page2 = fetcher.fetch("https://www.chess.cornell.edu/users/fast-beamline")
    assert not isinstance(page2, FetchError)
    assert page2.from_cache
    assert route.call_count == 2

    refresher = Fetcher(cfg.model_copy(update={"refresh": True}), cache_dir=tmp_path / "cache", sleep_fn=sleeps.append)
    page3 = refresher.fetch("https://www.chess.cornell.edu/users/fast-beamline")
    assert not isinstance(page3, FetchError)
    assert "FAST v2" in page3.html


@respx.mock
def test_fetch_403_and_404_not_retried_and_redirect_host_checked(tmp_path: Path) -> None:
    cfg = load_config(default_chess_config_path())
    respx.get("https://www.chess.cornell.edu/robots.txt").mock(return_value=httpx.Response(200, text=""))
    r403 = respx.get("https://www.chess.cornell.edu/blocked").mock(return_value=httpx.Response(403, text="Forbidden"))
    r404 = respx.get("https://www.chess.cornell.edu/missing").mock(return_value=httpx.Response(404, text="Not found"))
    respx.get("https://www.chess.cornell.edu/bounce").mock(
        return_value=httpx.Response(302, headers={"Location": "https://evil.example/out"})
    )

    fetcher = Fetcher(cfg, cache_dir=tmp_path / "cache", sleep_fn=lambda _: None)
    e403 = fetcher.fetch("https://www.chess.cornell.edu/blocked")
    assert isinstance(e403, FetchError) and e403.kind == "blocked" and r403.call_count == 1
    e404 = fetcher.fetch("https://www.chess.cornell.edu/missing")
    assert isinstance(e404, FetchError) and e404.kind == "http_error" and e404.status_code == 404 and r404.call_count == 1
    ebounce = fetcher.fetch("https://www.chess.cornell.edu/bounce")
    assert isinstance(ebounce, FetchError) and ebounce.kind == "disallowed_host"
