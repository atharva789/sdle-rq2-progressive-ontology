"""Ollama chat client with deterministic settings, schema enforcement, and chunking."""

from __future__ import annotations

import time
from typing import Protocol

import httpx
from pydantic import BaseModel, ConfigDict

from beamline_scraper.config import OllamaConfig
from beamline_scraper.models import PageCell


class OllamaError(RuntimeError):
    """Raised when Ollama is unreachable, errors, or truncates output."""


class LLMResponse(BaseModel):
    model_config = ConfigDict(frozen=True)

    content: str
    done_reason: str = "stop"
    duration_seconds: float = 0.0
    prompt_tokens: int | None = None
    eval_tokens: int | None = None


class LLMProtocol(Protocol):
    def chat(self, system: str, user: str, json_schema: dict[str, object]) -> LLMResponse: ...


def format_cell_block(cell: PageCell) -> str:
    """Format a single cell with its index and label for prompt injection."""
    return f"[{cell.index}] {cell.label}\n{cell.value}"


def _split_long_block(block: str, max_chars: int) -> list[str]:
    lines = block.splitlines()
    parts: list[str] = []
    buf: list[str] = []
    cur = 0
    for line in lines:
        add_len = len(line) + (1 if buf else 0)
        if buf and cur + add_len > max_chars:
            parts.append("\n".join(buf))
            buf = [line[:max_chars]]
            cur = len(buf[0])
        else:
            chunk = line[:max_chars]
            buf.append(chunk)
            cur += len(chunk) + (1 if len(buf) > 1 else 0)
    if buf:
        parts.append("\n".join(buf))
    return parts


def split_cells_for_prompt(cells: tuple[PageCell, ...], max_chars: int = 12000) -> tuple[str, ...]:
    """Split formatted cells into <= max_chars chunks at cell boundaries, then newlines."""
    chunks: list[str] = []
    current: list[str] = []
    cur_len = 0
    for cell in cells:
        block = format_cell_block(cell)
        if len(block) > max_chars:
            if current:
                chunks.append("\n\n".join(current))
                current, cur_len = [], 0
            chunks.extend(_split_long_block(block, max_chars))
            continue
        sep = 2 if current else 0
        if current and cur_len + sep + len(block) > max_chars:
            chunks.append("\n\n".join(current))
            current = [block]
            cur_len = len(block)
        else:
            current.append(block)
            cur_len += sep + len(block)
    if current:
        chunks.append("\n\n".join(current))
    return tuple(chunks)


class OllamaClient:
    """Thin HTTP client for Ollama /api/chat and /api/tags."""

    def __init__(self, config: OllamaConfig, client: httpx.Client | None = None) -> None:
        self._config = config
        self._client = client or httpx.Client(timeout=config.timeout_seconds)

    def close(self) -> None:
        self._client.close()

    def check_ready(self) -> tuple[bool, str]:
        """Return (is_ready, model_digest_or_error_message)."""
        url = f"{self._config.base_url.rstrip('/')}/api/tags"
        try:
            resp = self._client.get(url, timeout=10.0)
            resp.raise_for_status()
            models = resp.json().get("models", [])
        except (httpx.HTTPError, ValueError) as exc:
            return False, f"Ollama unreachable at {self._config.base_url}: {exc}"

        target = self._config.model
        for item in models:
            name = str(item.get("name", ""))
            if name == target or name == f"{target}:latest" or name.split(":")[0] == target:
                return True, str(item.get("digest", ""))
        return False, f"Model {target!r} not found. Run: ollama pull {target}"

    def chat(self, system: str, user: str, json_schema: dict[str, object]) -> LLMResponse:
        """Send a single deterministic structured chat request to Ollama."""
        url = f"{self._config.base_url.rstrip('/')}/api/chat"
        payload = {
            "model": self._config.model,
            "stream": False,
            "think": False,
            "format": json_schema,
            "options": {
                "temperature": self._config.temperature,
                "seed": self._config.seed,
                "num_ctx": self._config.num_ctx,
                "num_predict": self._config.num_predict,
            },
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
        }
        t0 = time.monotonic()
        try:
            resp = self._client.post(url, json=payload)
            resp.raise_for_status()
            data = resp.json()
        except (httpx.HTTPError, ValueError) as exc:
            raise OllamaError(f"Ollama request failed: {exc}") from exc
        dur = time.monotonic() - t0
        done_reason = str(data.get("done_reason", "stop"))
        if done_reason == "length":
            raise OllamaError("Response truncated (done_reason=length)")
        content = str(data.get("message", {}).get("content", ""))
        return LLMResponse(
            content=content,
            done_reason=done_reason,
            duration_seconds=round(dur, 4),
            prompt_tokens=data.get("prompt_eval_count"),
            eval_tokens=data.get("eval_count"),
        )
