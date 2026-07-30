"""Storage — single responsibility: persist results to disk.

This module does no network requests and no parsing. It takes already
built `ScrapeResult` objects and writes:
- the summary text to data/summaries/{slug}.txt
- the chart PNG (written directly by chart_capture, path returned here
  for convenience)
- a global manifest at data/manifest.csv, giving an at-a-glance view of
  every scraped target (success/failure, file paths, timestamps)
  without having to open each individual output file.
"""

import csv
from pathlib import Path

from .models import ScrapeResult

DATA_DIR = Path("data")
SUMMARIES_DIR = DATA_DIR / "summaries"
CHARTS_DIR = DATA_DIR / "charts"
MANIFEST_PATH = DATA_DIR / "manifest.csv"

MANIFEST_FIELDS = [
    "label",
    "url",
    "slug",
    "summary_ok",
    "chart_status",
    "chart_path",
    "scraped_at",
    "error",
]


def ensure_directories() -> None:
    """Create the output directories if they don't already exist."""
    for d in (SUMMARIES_DIR, CHARTS_DIR):
        d.mkdir(parents=True, exist_ok=True)


def save_summary(slug: str, summary: str) -> Path:
    """Write the summary text to disk.

    Parameters
    ----------
    slug : str
        Filesystem-safe identifier for this target (see Target.slug).
    summary : str
        The summary text to write.

    Returns
    -------
    Path
        The path where the summary was written.
    """
    path = SUMMARIES_DIR / f"{slug}.txt"
    path.write_text(summary, encoding="utf-8")
    return path


def chart_path_for(slug: str) -> Path:
    """Return the expected output path for a target's chart PNG.

    Parameters
    ----------
    slug : str
        Filesystem-safe identifier for this target (see Target.slug).

    Returns
    -------
    Path
        The path where the chart PNG should be (or was) saved.
    """
    return CHARTS_DIR / f"{slug}.png"


def append_to_manifest(result: ScrapeResult) -> None:
    """Append one scraping result as a row in the global manifest CSV.

    Writes the header row automatically if the manifest file doesn't
    exist yet.

    Parameters
    ----------
    result : ScrapeResult
        The result to record.
    """
    file_exists = MANIFEST_PATH.exists()
    with MANIFEST_PATH.open("a", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=MANIFEST_FIELDS)
        if not file_exists:
            writer.writeheader()
        writer.writerow(
            {
                "label": result.label,
                "url": result.url,
                "slug": result.slug,
                "summary_ok": result.summary_ok,
                "chart_status": result.chart_status.value,
                "chart_path": result.chart_path or "",
                "scraped_at": result.scraped_at.isoformat(),
                "error": result.error or "",
            }
        )