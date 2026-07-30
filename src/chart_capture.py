"""Chart capture — retrieve the TradingEconomics chart as PNG bytes via Playwright.

The chart is an SVG rendered dynamically by Highcharts, entirely on the
client side. `requests` + BeautifulSoup cannot see it, since no JS is
executed. A real (headless) browser is required.

The chart is exported with the Highcharts API first, then read back as
PNG bytes and discarded from disk immediately. That keeps the pipeline
in-memory so the only persisted deliverables are the generated Word
documents.

A few anti-bot-detection measures are applied (disabling the
`AutomationControlled` flag, hiding `navigator.webdriver`) since
TradingEconomics can behave differently for automated browsers.
"""

from pathlib import Path
from tempfile import TemporaryDirectory

from playwright.sync_api import sync_playwright

from .config import PlaywrightConfig
from .logger import get_logger

logger = get_logger(__name__)


def capture_chart(url: str, cfg: PlaywrightConfig) -> bytes | None:
    """Capture the chart for a given TradingEconomics indicator page.

    Parameters
    ----------
    url : str
        The URL of the indicator page containing the chart.
    cfg : PlaywrightConfig
        Playwright-related settings (timeouts, viewport size, selectors).

    Returns
    -------
    bytes or None
        PNG bytes for the chart, or None if the chart could not be captured.
    """
    with sync_playwright() as p:
        browser = p.chromium.launch(
            headless=True,
            args=["--disable-blink-features=AutomationControlled"],
        )

        context = browser.new_context(
            user_agent=(
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                "(KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36"
            ),
            viewport={"width": cfg.viewport_width, "height": cfg.viewport_height},
        )

        page = context.new_page()
        page.add_init_script(
            "Object.defineProperty(navigator, 'webdriver', {get: () => undefined})"
        )

        try:
            last_error: Exception | None = None
            for attempt in range(1, 4):
                try:
                    page.goto(url, timeout=cfg.timeout_ms, wait_until="domcontentloaded")
                    last_error = None
                    break
                except Exception as e:
                    last_error = e
                    logger.warning(f"Page load attempt {attempt} failed for {url}: {e}")

            if last_error is not None:
                logger.error(f"Failed to load page {url}: {last_error}")
                browser.close()
                return None
        except Exception as e:
            logger.error(f"Failed to load page {url}: {e}")
            browser.close()
            return None

        image_bytes = _capture_chart_bytes(page, cfg)
        browser.close()
        return image_bytes


def _capture_chart_bytes(page, cfg: PlaywrightConfig) -> bytes | None:
    """Export the chart with Highcharts and return PNG bytes."""
    try:
        page.wait_for_function(
            """
            () => {
                const charts = window.Highcharts && Highcharts.charts ? Highcharts.charts : [];
                return charts.some(chart => chart && chart.series && chart.series.length > 0);
            }
            """,
            timeout=cfg.timeout_ms,
        )

        for attempt in range(1, 4):
            chart_exported = _try_highcharts_export(page, cfg)
            if chart_exported:
                logger.info(f"Chart exported via Highcharts API on attempt {attempt}")
                return chart_exported
            logger.warning(f"Highcharts export attempt {attempt} did not produce an image")
            page.wait_for_timeout(750)

        logger.error("Highcharts export did not produce an image after retries")
    except Exception as e:
        logger.error(f"Chart export failed: {e}")

    return None


def _try_highcharts_export(page, cfg: PlaywrightConfig) -> bytes | None:
    """Export the first available Highcharts chart to PNG bytes."""
    try:
        with TemporaryDirectory() as temp_dir:
            temp_path = Path(temp_dir) / "chart.png"

            with page.expect_download(timeout=cfg.timeout_ms) as download_info:
                page.evaluate(
                    """
                    () => {
                        const chart = Highcharts.charts.find(c => c !== undefined);
                        if (!chart) {
                            return;
                        }

                        if (typeof chart.exportChartLocal === 'function') {
                            chart.exportChartLocal({ type: 'image/png' });
                            return;
                        }

                        if (typeof chart.exportChart === 'function') {
                            chart.exportChart({ type: 'image/png' });
                        }
                    }
                    """
                )

            download = download_info.value
            download.save_as(str(temp_path))
            return temp_path.read_bytes()
    except Exception as e:
        logger.warning(f"Highcharts export failed: {e}")
        return None