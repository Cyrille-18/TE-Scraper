"""Chart capture — retrieve the TradingEconomics chart as a PNG via Playwright.

The chart is an SVG rendered dynamically by Highcharts, entirely on the
client side. `requests` + BeautifulSoup cannot see it, since no JS is
executed. A real (headless) browser is required.

Two strategies are used, in order:
1. HIGHCHARTS EXPORT API — call `chart.exportChartLocal()` (or the older
   `exportChart()`) directly via JS evaluation. This is more robust than
   clicking UI buttons, since it depends only on Highcharts' public API
   rather than CSS selectors that might change.
2. FALLBACK SCREENSHOT — if the export API is unavailable for any reason,
   take a direct screenshot of the #chart element instead.

A few anti-bot-detection measures are applied (disabling the
`AutomationControlled` flag, hiding `navigator.webdriver`) since
TradingEconomics can behave differently for automated browsers.
"""

from playwright.sync_api import sync_playwright

from .config import PlaywrightConfig
from .logger import get_logger
from .models import ChartStatus

logger = get_logger(__name__)


def capture_chart(url: str, dest_path: str, cfg: PlaywrightConfig) -> ChartStatus:
    """Capture the chart for a given TradingEconomics indicator page.

    Parameters
    ----------
    url : str
        The URL of the indicator page containing the chart.
    dest_path : str
        Local file path where the resulting PNG should be saved.
    cfg : PlaywrightConfig
        Playwright-related settings (timeouts, viewport size, selectors).

    Returns
    -------
    ChartStatus
        OK_EXPORT if the Highcharts export API succeeded, OK_SCREENSHOT
        if the fallback screenshot succeeded, or FAILED if both failed.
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
            page.goto(url, timeout=cfg.timeout_ms, wait_until="networkidle")
        except Exception as e:
            logger.error(f"Failed to load page {url}: {e}")
            browser.close()
            return ChartStatus.FAILED

        status = _try_highcharts_export(page, dest_path, cfg)
        if status == ChartStatus.OK_EXPORT:
            browser.close()
            return status

        status = _try_fallback_screenshot(page, dest_path, cfg)
        browser.close()
        return status


def _try_highcharts_export(page, dest_path: str, cfg: PlaywrightConfig) -> ChartStatus:
    """Attempt to export the chart via the Highcharts JS API.

    Waits for the chart's data series to actually be rendered in the
    DOM before triggering the export, so the exported PNG reflects the
    fully drawn chart rather than a half-rendered state.

    Parameters
    ----------
    page : playwright.sync_api.Page
        The Playwright page object, already navigated to the target URL.
    dest_path : str
        Local file path where the resulting PNG should be saved.
    cfg : PlaywrightConfig
        Playwright-related settings.

    Returns
    -------
    ChartStatus
        OK_EXPORT on success, FAILED if the export could not be triggered
        or the download did not complete.
    """
    try:
        page.wait_for_selector(
            ".highcharts-graph, .highcharts-series-group",
            timeout=cfg.timeout_ms,
        )
        page.wait_for_timeout(1000)

        with page.expect_download(timeout=cfg.timeout_ms) as download_info:
            page.evaluate(
                """
                () => {
                    const chart = Highcharts.charts.find(c => c !== undefined);
                    if (chart) {
                        if (typeof chart.exportChartLocal === 'function') {
                            chart.exportChartLocal({ type: 'image/png' });
                        } else if (typeof chart.exportChart === 'function') {
                            chart.exportChart({ type: 'image/png' });
                        }
                    }
                }
                """
            )

        download_info.value.save_as(dest_path)
        logger.info(f"PNG exported via Highcharts API → {dest_path}")
        return ChartStatus.OK_EXPORT
    except Exception as e:
        logger.warning(f"Highcharts export API unavailable ({e}), falling back to screenshot")
        return ChartStatus.FAILED


def _try_fallback_screenshot(page, dest_path: str, cfg: PlaywrightConfig) -> ChartStatus:
    """Take a plain screenshot of the chart container as a last resort.

    Parameters
    ----------
    page : playwright.sync_api.Page
        The Playwright page object, already navigated to the target URL.
    dest_path : str
        Local file path where the resulting PNG should be saved.
    cfg : PlaywrightConfig
        Playwright-related settings.

    Returns
    -------
    ChartStatus
        OK_SCREENSHOT on success, FAILED if the screenshot could not be taken.
    """
    try:
        page.locator(cfg.chart_container_selector).first.screenshot(path=dest_path)
        logger.info(f"Chart captured via fallback screenshot → {dest_path}")
        return ChartStatus.OK_SCREENSHOT
    except Exception as e:
        logger.error(f"Fallback screenshot also failed: {e}")
        return ChartStatus.FAILED