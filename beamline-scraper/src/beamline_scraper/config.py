"""Load and validate facility TOML configuration."""

from __future__ import annotations

import tomllib
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field


class OllamaConfig(BaseModel):
    model_config = ConfigDict(frozen=True)

    base_url: str = "http://localhost:11434"
    model: str = "gemma4:e2b"
    temperature: float = 0.0
    seed: int = 42
    num_ctx: int = 8192
    num_predict: int = 1500
    timeout_seconds: float = 120.0
    max_group_chars: int = 12000


class ClassifyConfig(BaseModel):
    model_config = ConfigDict(frozen=True)

    spec_labels: tuple[str, ...] = ()


class RoutingLabelsConfig(BaseModel):
    model_config = ConfigDict(frozen=True)

    energy: tuple[str, ...] = ()
    energy_fallback: tuple[str, ...] = ()
    beam_size: tuple[str, ...] = ()
    detectors: tuple[str, ...] = ()
    techniques: tuple[str, ...] = ()
    techniques_contains: tuple[str, ...] = ()
    sample_environment: tuple[str, ...] = ()


class RoutingContentTermsConfig(BaseModel):
    model_config = ConfigDict(frozen=True)

    detectors: tuple[str, ...] = ()
    sample_environment: tuple[str, ...] = ()


class RoutingConfig(BaseModel):
    model_config = ConfigDict(frozen=True)

    labels: RoutingLabelsConfig = Field(default_factory=RoutingLabelsConfig)
    content_terms: RoutingContentTermsConfig = Field(default_factory=RoutingContentTermsConfig)


class FacilityConfig(BaseModel):
    model_config = ConfigDict(frozen=True)

    facility: str
    allowed_hosts: tuple[str, ...]
    seed_urls: tuple[str, ...] = ()
    directory_url: str
    detectors_url: str
    beamline_link_pattern: str = "beamline"
    max_pages: int = 30
    rate_limit_seconds: float = 2.0
    timeout_seconds: float = 20.0
    user_agent: str = "beamline-scraper/0.1"
    classify_fallback: bool = False
    follow: bool = True
    refresh: bool = False
    ollama: OllamaConfig = Field(default_factory=OllamaConfig)
    classify: ClassifyConfig = Field(default_factory=ClassifyConfig)
    routing: RoutingConfig = Field(default_factory=RoutingConfig)
    detector_families: dict[str, str] = Field(default_factory=dict)


def load_config(path: Path | str) -> FacilityConfig:
    """Read a TOML facility config file into a frozen FacilityConfig."""
    raw = tomllib.loads(Path(path).read_text(encoding="utf-8"))
    return FacilityConfig.model_validate(raw)


def default_chess_config_path() -> Path:
    """Locate config/chess.toml relative to the repository root."""
    here = Path(__file__).resolve()
    for parent in (here.parents[2], Path.cwd()):
        candidate = parent / "config" / "chess.toml"
        if candidate.is_file():
            return candidate
    return here.parents[2] / "config" / "chess.toml"
