"""HTML parser — single responsibility: extract the summary text.

This module makes no network requests and writes no files. It takes
HTML as input and returns text, which makes it trivially testable with
a fixed HTML snippet, without ever hitting TradingEconomics in tests.

Confirmed selector on TradingEconomics' actual page structure:
    <h2 id="description">...summary text...<span class="source-present">
        source: <a class="source-name">...</a>
    </span></h2>
"""

from bs4 import BeautifulSoup

SUMMARY_SELECTOR = "h2#description"


def parse_summary(html: str) -> str | None:
    """Extract the summary text from a TradingEconomics indicator page.

    The trailing "source: ..." mention is stripped out before extracting
    the text, so the returned summary is clean prose only.

    Parameters
    ----------
    html : str
        Raw HTML of the page.

    Returns
    -------
    str or None
        The summary text, or None if the expected element was not found.
    """
    soup = BeautifulSoup(html, "html.parser")
    element = soup.select_one(SUMMARY_SELECTOR)
    if element is None:
        return None

    for source_span in element.select(".source-present"):
        source_span.decompose()

    text = element.get_text(strip=True)
    return text or None