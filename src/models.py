"""Data models for the scraper, validated with Pydantic.

Keeping the data shape isolated here (rather than passing raw dicts
around) means any malformed data is caught immediately at construction
time, with a clear error, instead of causing confusing failures later
in parsing, storage, or reporting.
"""
from datetime import datetime
from enum import Enum
from pydantic import BaseModel


class ChartStatus(str, Enum):
    """Outcome of attempting to retrieve a chart image for one target."""
    OK_EXPORT = "ok_export"
    OK_SCREENSHOT = "ok_screenshot"
    FAILED = "failed"
    SKIPPED = "skipped"


class ScrapeResult(BaseModel):
    """Full result of scraping one target (a country + indicator pair).

    Instances of this model are what get written to the manifest file,
    so every field here should be something worth auditing after a run.
    """
    label: str
    url: str
    slug: str
    summary: str | None = None
    summary_ok: bool = False
    chart_bytes: bytes | None = None
    chart_path: str | None = None
    chart_status: ChartStatus = ChartStatus.SKIPPED
    scraped_at: datetime = datetime.now()
    error: str | None = None