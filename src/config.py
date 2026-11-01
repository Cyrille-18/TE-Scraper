"""Loading and validation of the project's YAML configuration.

All scraping targets and runtime settings (timeouts, viewport size)
live in config/targets.yaml. This module's only job is to load that
file and validate it with Pydantic, so a malformed YAML value fails
loudly here rather than causing a confusing error deep in scraping.
"""

from pathlib import Path

import yaml
from pydantic import BaseModel, model_validator


class RequestConfig(BaseModel):
    """Settings for the plain HTTP fetcher (used to grab the summary)."""

    timeout: int
    delay_seconds: int
    user_agent: str


class PlaywrightConfig(BaseModel):
    """Settings for the headless browser used to capture the chart."""

    timeout_ms: int
    viewport_width: int
    viewport_height: int
    chart_container_selector: str


class TranslationConfig(BaseModel):
    """Global settings for translating all Word summaries."""

    enabled: bool = True
    language: str = "fr"
    email: str | None = None


class AnalysisConfig(BaseModel):
    """Settings for context-aware summary analysis through Gemini."""

    enabled: bool = False
    model: str = "gemini-3.1-flash"
    fallback_model: str | None = "gemini-2.5-flash"
    retry_attempts: int = 2
    timeout_seconds: int = 30


class Target(BaseModel):
    """One scraping target: a single country + indicator combination."""

    country: str
    indicator: str
    label: str
    section: str = "autres"

    @property
    def url(self) -> str:
        """Build the TradingEconomics URL for this target."""
        return f"https://tradingeconomics.com/{self.country}/{self.indicator}"

    @property
    def slug(self) -> str:
        """Build a filesystem-safe identifier for this target's output files."""
        return f"{self.country}_{self.indicator}".replace("/", "-")


class Settings(BaseModel):
    """Top-level settings loaded from config/targets.yaml."""

    targets: list[Target]
    request: RequestConfig
    playwright: PlaywrightConfig
    translation: TranslationConfig = TranslationConfig()
    analysis: AnalysisConfig = AnalysisConfig()

    @model_validator(mode="before")
    @classmethod
    def expand_indicator_lists(cls, data):
        """Expand any target that declares multiple indicators into separate targets."""
        if not isinstance(data, dict):
            return data

        raw_targets = data.get("targets")
        if not isinstance(raw_targets, list):
            return data

        expanded_targets = []
        for raw_target in raw_targets:
            if not isinstance(raw_target, dict):
                expanded_targets.append(raw_target)
                continue

            sections = raw_target.get("sections")
            if isinstance(sections, dict):
                for section, indicators in sections.items():
                    if not isinstance(indicators, list):
                        indicators = [indicators]
                    for indicator in indicators:
                        expanded_target = dict(raw_target)
                        expanded_target.pop("sections", None)
                        expanded_target["section"] = section
                        expanded_target["indicator"] = indicator
                        expanded_targets.append(expanded_target)
                continue

            indicators = raw_target.get("indicator")
            if isinstance(indicators, list):
                for indicator in indicators:
                    expanded_target = dict(raw_target)
                    expanded_target["indicator"] = indicator
                    expanded_targets.append(expanded_target)
            else:
                expanded_targets.append(raw_target)

        expanded_data = dict(data)
        expanded_data["targets"] = expanded_targets
        return expanded_data


def load_settings(path: str = "config/targets.yaml") -> Settings:
    
    """Load and validate the project configuration from a YAML file.

    Parameters
    ----------
    path : str, optional
        Path to the YAML config file, by default "config/targets.yaml".

    Returns
    -------
    Settings
        The validated configuration object.

    Raises
    ------
    FileNotFoundError
        If the config file does not exist at the given path.
    pydantic.ValidationError
        If the YAML content does not match the expected schema.
    """

    config_path = Path(path)
    if not config_path.exists():
        raise FileNotFoundError(f"Config file not found: {config_path.resolve()}")
    with config_path.open(encoding="utf-8") as f:
        raw = yaml.safe_load(f)
    return Settings(**raw)