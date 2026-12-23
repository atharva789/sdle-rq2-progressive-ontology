"""Polite HTTP fetcher with allowlist, robots.txt, rate limit, retries, and disk cache."""

from __future__ import annotations

import hashlib
import json
import time
from collections.abc import Callable
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urljoin, urlparse
from urllib.robotparser import RobotFileParser

import httpx

from beamline_scraper.config import FacilityConfig
from beamline_scraper.models import FetchedPage, FetchError

_BOT_MARKERS = ("captcha", "cloudflare", "cf-browser-verification", "access denied")
_RETRYABLE_STATUSES = {429, 500, 502, 503, 504}


def validate_url(url: str, allowed_hosts: tuple[str, ...]) -> FetchError | None:
    """Validate that a URL is HTTPS and its host is allowlisted."""
    parsed = urlparse(url)
    if parsed.scheme != "https" or not parsed.netloc:
        return FetchError(url=url, kind="invalid_url", message="URL must use https:// with a host")
    if parsed.hostname not in allowed_hosts:
        return FetchError(
            url=url,
            kind="disallowed_host",
            message=f"Host {parsed.hostname!r} is not in allowed_hosts",
        )
    return None


def _is_bot_challenge(status_code: int, body: str) -> bool:
    if status_code == 403:
        return True
    lower = body[:4000].lower()
    return any(marker in lower for marker in _BOT_MARKERS) and status_code in {403, 429, 503}


class Fetcher:
    """Sequential HTTPS fetcher honoring robots.txt, rate limits, and raw HTML caching."""

    def __init__(
        self,
        config: FacilityConfig,
        cache_dir: Path | None = None,
        client: httpx.Client | None = None,
        sleep_fn: Callable[[float], None] = time.sleep,
        clock_fn: Callable[[], float] = time.monotonic,
    ) -> None:
        self._config = config
        self._cache_dir = cache_dir
        self._client = client or httpx.Client(
            timeout=config.timeout_seconds,
            headers={"User-Agent": config.user_agent},
            follow_redirects=False,
        )
        self._sleep = sleep_fn
        self._clock = clock_fn
        self._last_request_at: float | None = None
        self._robots: dict[str, RobotFileParser] = {}

    def close(self) -> None:
        self._client.close()

    def _wait_rate_limit(self) -> None:
        if self._last_request_at is None:
            return
        elapsed = self._clock() - self._last_request_at
        remaining = self._config.rate_limit_seconds - elapsed
        if remaining > 0:
            self._sleep(remaining)

    def _check_robots(self, url: str) -> bool:
        parsed = urlparse(url)
        origin = f"{parsed.scheme}://{parsed.netloc}"
        rp = self._robots.get(origin)
        if rp is None:
            rp = RobotFileParser()
            robots_url = f"{origin}/robots.txt"
            try:
                self._wait_rate_limit()
                resp = self._client.get(robots_url)
                self._last_request_at = self._clock()
                rp.parse(resp.text.splitlines() if resp.status_code == 200 else [])
            except httpx.HTTPError:
                rp.parse([])
            self._robots[origin] = rp
        return rp.can_fetch(self._config.user_agent, url)

    def _cache_paths(self, url: str) -> tuple[Path, Path] | None:
        if self._cache_dir is None:
            return None
        key = hashlib.sha256(url.encode("utf-8")).hexdigest()
        return self._cache_dir / f"{key}.html", self._cache_dir / f"{key}.json"

    def _read_cache(self, url: str) -> FetchedPage | None:
        if self._config.refresh:
            return None
        paths = self._cache_paths(url)
        if paths is None or not (paths[0].is_file() and paths[1].is_file()):
            return None
        meta = json.loads(paths[1].read_text(encoding="utf-8"))
        html_text = paths[0].read_text(encoding="utf-8")
        return FetchedPage(
            requested_url=url,
            final_url=meta["final_url"],
            status_code=meta["status_code"],
            html=html_text,
            fetched_at=meta["fetched_at"],
            sha256=meta["sha256"],
            from_cache=True,
        )

    def _write_cache(self, page: FetchedPage) -> None:
        paths = self._cache_paths(page.requested_url)
        if paths is None:
            return
        assert self._cache_dir is not None
        self._cache_dir.mkdir(parents=True, exist_ok=True)
        paths[0].write_text(page.html, encoding="utf-8")
        meta = {
            "requested_url": page.requested_url,
            "final_url": page.final_url,
            "status_code": page.status_code,
            "fetched_at": page.fetched_at,
            "sha256": page.sha256,
        }
        paths[1].write_text(json.dumps(meta, indent=2), encoding="utf-8")

    def _request_with_redirects(self, url: str) -> httpx.Response | FetchError:
        current = url
        for _ in range(6):
            err = validate_url(current, self._config.allowed_hosts)
            if err is not None:
                return err
            self._wait_rate_limit()
            resp = self._client.get(current)
            self._last_request_at = self._clock()
            if resp.status_code in {301, 302, 303, 307, 308} and "location" in resp.headers:
                current = urljoin(current, resp.headers["location"])
                continue
            return resp
        return FetchError(url=url, kind="http_error", message="Too many redirects")

    def fetch(self, url: str) -> FetchedPage | FetchError:
        """Fetch a URL politely, using cache unless --refresh is set."""
        err = validate_url(url, self._config.allowed_hosts)
        if err is not None:
            return err
        cached = self._read_cache(url)
        if cached is not None:
            return cached
        if not self._check_robots(url):
            return FetchError(url=url, kind="robots_disallowed", message="Disallowed by robots.txt")
        return self._fetch_with_retries(url)

    def _fetch_with_retries(self, url: str) -> FetchedPage | FetchError:
        for attempt in range(3):
            try:
                result = self._request_with_redirects(url)
            except httpx.TimeoutException as exc:
                if attempt < 2:
                    self._sleep(float(2**attempt))
                    continue
                return FetchError(url=url, kind="network_error", message=f"Timeout: {exc}")
            except httpx.HTTPError as exc:
                return FetchError(url=url, kind="network_error", message=str(exc))

            if isinstance(result, FetchError):
                return result
            if result.status_code == 200:
                return self._build_and_cache_page(url, result)
            if _is_bot_challenge(result.status_code, result.text):
                return FetchError(
                    url=url,
                    status_code=result.status_code,
                    kind="blocked",
                    message=f"Blocked with HTTP {result.status_code}",
                )
            if result.status_code in _RETRYABLE_STATUSES and attempt < 2:
                retry_after = result.headers.get("Retry-After")
                delay = float(retry_after) if retry_after and retry_after.isdigit() else float(2**attempt)
                self._sleep(delay)
                continue
            return FetchError(
                url=url,
                status_code=result.status_code,
                kind="http_error",
                message=f"HTTP {result.status_code}",
            )
        return FetchError(url=url, kind="network_error", message="Exhausted retries")

    def _build_and_cache_page(self, requested_url: str, resp: httpx.Response) -> FetchedPage:
        html_text = resp.text
        page = FetchedPage(
            requested_url=requested_url,
            final_url=str(resp.url),
            status_code=resp.status_code,
            html=html_text,
            fetched_at=datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
            sha256=hashlib.sha256(html_text.encode("utf-8")).hexdigest(),
            from_cache=False,
        )
        self._write_cache(page)
        return page
