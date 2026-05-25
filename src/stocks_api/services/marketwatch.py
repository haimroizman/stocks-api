"""MarketWatch performance scraper: pure HTML parser + fetch chain."""

import logging

import httpx
from aiocache import BaseCache  # type: ignore[import-untyped]
from bs4 import BeautifulSoup, Tag

_LOGGER = logging.getLogger(__name__)

_USER_AGENT = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
)
_DEFAULT_HEADERS = {
    "User-Agent": _USER_AGENT,
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9",
}


def parse_performance_table(html: str) -> dict[str, str]:
    """Extract the PERFORMANCE table from a MarketWatch stock page.

    Returns a `{label: value}` dict like `{"5 Day": "-1.23%", "1 Month": "+4.50%"}`.
    Returns an empty dict when the expected structure is absent (likely a blocked /
    challenged response, or a page format change).
    """
    soup = BeautifulSoup(html, "html.parser")

    # Locate the performance section. MarketWatch wraps it in a div with
    # 'performance' in its class. Fall back to searching for the heading text.
    perf_container = soup.find("div", class_=lambda c: c is not None and "performance" in c.lower())
    if perf_container is None:
        heading = soup.find(
            lambda tag: (
                tag.name in ("h2", "h3", "header")
                and tag.get_text(strip=True).lower() == "performance"
            )
        )
        if heading is None:
            return {}
        perf_container = heading.find_parent(["div", "section"])
        if perf_container is None:
            return {}

    table = perf_container.find("table") if isinstance(perf_container, Tag) else None
    if not isinstance(table, Tag):
        return {}

    result: dict[str, str] = {}
    for row in table.find_all("tr"):
        cells = row.find_all(["td", "th"])
        if len(cells) < 2:
            continue
        label = cells[0].get_text(strip=True)
        value = cells[-1].get_text(strip=True)
        if label and value:
            result[label] = value
    return result


class ScrapeBlockedError(Exception):
    """Both fetch attempts (httpx and curl-cffi) failed to return a parseable page."""


class MarketWatchClient:
    """Fetches the MarketWatch stock page using httpx, with curl-cffi as a fallback.

    The chain logs `scrape_path=httpx|curl-cffi|failed` for every request so behaviour
    in different environments (reviewer's machine vs. ours) is observable.
    """

    def __init__(
        self,
        timeout_seconds: float = 15.0,
        cache: BaseCache | None = None,
        cache_ttl: int = 600,
    ) -> None:
        self._timeout = timeout_seconds
        self._httpx = httpx.AsyncClient(timeout=timeout_seconds, headers=_DEFAULT_HEADERS)
        self._cache = cache
        self._cache_ttl = cache_ttl

    async def aclose(self) -> None:
        await self._httpx.aclose()

    async def fetch_performance(self, symbol: str) -> dict[str, str]:
        symbol = symbol.upper()
        cache_key = f"marketwatch:{symbol}"
        if self._cache is not None:
            cached: dict[str, str] | None = await self._cache.get(cache_key)
            if cached is not None:
                return cached

        url = f"https://www.marketwatch.com/investing/stock/{symbol.lower()}"

        # 1) Primary: httpx
        try:
            response = await self._httpx.get(url)
            if response.status_code == 200:
                parsed = parse_performance_table(response.text)
                if parsed:
                    _LOGGER.info("marketwatch_fetch symbol=%s scrape_path=httpx", symbol)
                    if self._cache is not None:
                        await self._cache.set(cache_key, parsed, ttl=self._cache_ttl)
                    return parsed
        except httpx.HTTPError as exc:
            _LOGGER.warning("marketwatch_fetch httpx error symbol=%s err=%s", symbol, exc)

        # 2) Fallback: curl-cffi
        try:
            html = await self._fetch_with_curl_cffi(url)
            parsed = parse_performance_table(html)
            if parsed:
                _LOGGER.info("marketwatch_fetch symbol=%s scrape_path=curl-cffi", symbol)
                if self._cache is not None:
                    await self._cache.set(cache_key, parsed, ttl=self._cache_ttl)
                return parsed
        except Exception as exc:  # broad catch: fall through if curl path raises anything
            _LOGGER.warning("marketwatch_fetch curl-cffi error symbol=%s err=%s", symbol, exc)

        _LOGGER.warning("marketwatch_fetch symbol=%s scrape_path=failed", symbol)
        raise ScrapeBlockedError(f"Could not scrape MarketWatch for {symbol}")

    async def _fetch_with_curl_cffi(self, url: str) -> str:
        """Fallback fetch using curl-cffi to defeat TLS/JA3 fingerprint blocks.

        curl-cffi's async interface is `AsyncSession`. We run it inside the async
        event loop directly.
        """
        from curl_cffi.requests import AsyncSession

        async with AsyncSession() as session:
            response = await session.get(
                url, headers=_DEFAULT_HEADERS, impersonate="chrome120", timeout=self._timeout
            )
            return str(response.text)
