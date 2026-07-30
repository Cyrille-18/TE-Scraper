"""HTTP fetcher — single responsibility: talk to the network via `requests`.

This module knows nothing about HTML structure or Highcharts. It only
knows how to retrieve raw text from a URL, using a reused session,
explicit rate limiting, and clean error handling.
"""

import time

import requests

from .logger import get_logger

logger = get_logger(__name__)


class Fetcher:
    """A thin wrapper around a `requests.Session` with built-in rate limiting."""

    def __init__(self, user_agent: str, timeout: int, delay_seconds: int):
        """Initialize the fetcher.

        Parameters
        ----------
        user_agent : str
            User-Agent header sent with every request.
        timeout : int
            Request timeout in seconds.
        delay_seconds : int
            Delay applied after each request, to avoid hammering the target site.
        """
        self.session = requests.Session()
        self.session.headers.update({"User-Agent": user_agent})
        self.timeout = timeout
        self.delay_seconds = delay_seconds

    def get_html(self, url: str) -> str:
        """Fetch the raw HTML of a page.

        Parameters
        ----------
        url : str
            The URL to fetch.

        Returns
        -------
        str
            The raw HTML content of the response.

        Raises
        ------
        requests.HTTPError
            If the response has a non-2xx status code.
        """
        logger.info(f"Fetching {url}")
        response = self.session.get(url, timeout=self.timeout)
        response.raise_for_status()
        time.sleep(self.delay_seconds)
        return response.text