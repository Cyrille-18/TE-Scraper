"""Project entry point — orchestration only.

Usage
-----
    python main.py
"""

from datetime import datetime

from src.chart_capture import capture_chart
from src.config import Target, load_settings
from src.fetcher import Fetcher
from src.logger import get_logger
from src.models import ChartStatus, ScrapeResult
from src.parser import parse_summary
from src.storage import build_country_documents, ensure_directories

logger = get_logger(__name__)


def scrape_target(target: Target, fetcher: Fetcher, playwright_cfg) -> ScrapeResult:
    """Scrape a single target: fetch its summary and capture its chart.

    Each step (summary, chart) fails independently — a chart failure
    does not prevent the summary from being saved, and vice versa.

    Parameters
    ----------
    target : Target
        The country + indicator combination to scrape.
    fetcher : Fetcher
        The HTTP fetcher used to retrieve the summary page.
    playwright_cfg : PlaywrightConfig
        Settings passed through to the chart capture step.

    Returns
    -------
    ScrapeResult
        The outcome of scraping this target, including any errors.
    """
    result = ScrapeResult(label=target.label, url=target.url, slug=target.slug, scraped_at=datetime.now())

    try:
        html = fetcher.get_html(target.url)
        summary = parse_summary(html)
        if summary:
            result.summary = summary
            result.summary_ok = True
        else:
            logger.warning(f"[{target.label}] summary not found")
    except Exception as e:
        result.error = f"summary: {e}"
        logger.error(f"[{target.label}] summary failed: {e}")

    try:
        image_bytes = capture_chart(target.url, playwright_cfg)
        if image_bytes:
            result.chart_bytes = image_bytes
            result.chart_status = ChartStatus.OK_SCREENSHOT
        else:
            result.chart_status = ChartStatus.FAILED
    except Exception as e:
        result.chart_status = ChartStatus.FAILED
        result.error = f"{result.error or ''}; chart: {e}"
        logger.error(f"[{target.label}] chart failed: {e}")

    return result


def run() -> list[ScrapeResult]:
    """Run the full scraping pipeline for every target in the configuration.

    Loads settings, ensures output directories exist, scrapes each
    target in turn, and appends each result to the manifest.

    Returns
    -------
    list[ScrapeResult]
        The results for every target, in the order they were scraped.
    """
    settings = load_settings()
    fetcher = Fetcher(**settings.request.model_dump())
    ensure_directories()

    results = []
    for target in settings.targets:
        logger.info(f"--- {target.label} ---")
        result = scrape_target(target, fetcher, settings.playwright)
        results.append(result)

    ok_s = sum(r.summary_ok for r in results)
    ok_c = sum(r.chart_status != ChartStatus.FAILED for r in results)
    logger.info(f"{ok_s}/{len(results)} summaries OK, {ok_c}/{len(results)} charts OK")

    settings = load_settings()
    doc_paths = build_country_documents(
        settings.targets,
        results,
        translation=settings.translation,
        analysis=settings.analysis,
    )
    logger.info(f"Created {len(doc_paths)} Word document(s)")
    return results


if __name__ == "__main__":
    run()