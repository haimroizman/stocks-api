from pathlib import Path

import httpx
import pytest
import respx
from aiocache import SimpleMemoryCache  # type: ignore[import-untyped]
from pytest import MonkeyPatch

from stocks_api.services.marketwatch import (
    MarketWatchClient,
    ScrapeBlockedError,
)

FIXTURE_HTML = (Path(__file__).parent.parent / "fixtures" / "marketwatch_aapl.html").read_text(
    encoding="utf-8"
)


@respx.mock
async def test_fetch_performance_returns_dict_on_httpx_success() -> None:
    respx.get("https://www.marketwatch.com/investing/stock/aapl").mock(
        return_value=httpx.Response(200, text=FIXTURE_HTML)
    )
    client = MarketWatchClient(timeout_seconds=5)
    result = await client.fetch_performance("AAPL")
    assert isinstance(result, dict)
    assert len(result) > 0
    await client.aclose()


@respx.mock
async def test_fetch_performance_normalises_symbol_to_lowercase_url() -> None:
    route = respx.get("https://www.marketwatch.com/investing/stock/aapl").mock(
        return_value=httpx.Response(200, text=FIXTURE_HTML)
    )
    client = MarketWatchClient(timeout_seconds=5)
    await client.fetch_performance("AAPL")  # uppercase input
    assert route.called  # confirms lowercase URL was hit
    await client.aclose()


@respx.mock
async def test_fetch_performance_treats_challenge_page_as_blocked(
    monkeypatch: MonkeyPatch,
) -> None:
    # 200 OK but HTML doesn't contain the performance structure -> blocked.
    respx.get("https://www.marketwatch.com/investing/stock/aapl").mock(
        return_value=httpx.Response(200, text="<html><body>Just a moment...</body></html>")
    )

    # Patch the curl-cffi fallback so it ALSO returns a challenge — both paths fail.
    async def _fake_curl(self: MarketWatchClient, url: str) -> str:
        return "<html><body>Challenge</body></html>"

    monkeypatch.setattr(MarketWatchClient, "_fetch_with_curl_cffi", _fake_curl)

    client = MarketWatchClient(timeout_seconds=5)
    with pytest.raises(ScrapeBlockedError):
        await client.fetch_performance("AAPL")
    await client.aclose()


@respx.mock
async def test_fetch_performance_uses_cache_on_repeat_call() -> None:
    route = respx.get("https://www.marketwatch.com/investing/stock/aapl").mock(
        return_value=httpx.Response(200, text=FIXTURE_HTML)
    )
    cache = SimpleMemoryCache()
    client = MarketWatchClient(timeout_seconds=5, cache=cache, cache_ttl=60)
    await client.fetch_performance("AAPL")
    await client.fetch_performance("AAPL")
    assert route.call_count == 1
    await client.aclose()
