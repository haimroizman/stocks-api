import json
from datetime import date, timedelta
from pathlib import Path

import httpx
import pytest
import respx
from aiocache import SimpleMemoryCache  # type: ignore[import-untyped]

from stocks_api.services.polygon import PolygonClient, PolygonNotFound, PolygonUpstreamError

FIXTURE = json.loads((Path(__file__).parent.parent / "fixtures" / "polygon_aapl.json").read_text())


@respx.mock
async def test_fetch_daily_returns_parsed_payload() -> None:
    respx.get("https://api.polygon.io/v1/open-close/AAPL/2023-01-09").mock(
        return_value=httpx.Response(200, json=FIXTURE)
    )
    client = PolygonClient(api_key="testkey", timeout_seconds=5)
    result = await client.fetch_daily("AAPL", date(2023, 1, 9))
    assert result["status"] == "OK"
    assert result["symbol"] == "AAPL"
    assert result["close"] == 130.15
    await client.aclose()


@respx.mock
async def test_fetch_daily_passes_api_key_as_query_param() -> None:
    route = respx.get("https://api.polygon.io/v1/open-close/AAPL/2023-01-09").mock(
        return_value=httpx.Response(200, json=FIXTURE)
    )
    client = PolygonClient(api_key="my-secret-key", timeout_seconds=5)
    await client.fetch_daily("AAPL", date(2023, 1, 9))
    assert "apiKey=my-secret-key" in str(route.calls.last.request.url)
    await client.aclose()


@respx.mock
async def test_fetch_daily_with_fallback_uses_today_when_available() -> None:
    today = date(2024, 6, 17)  # arbitrary Monday
    respx.get(f"https://api.polygon.io/v1/open-close/AAPL/{today}").mock(
        return_value=httpx.Response(200, json=FIXTURE)
    )
    client = PolygonClient(api_key="k", timeout_seconds=5)
    result = await client.fetch_daily_with_fallback("AAPL", today, fallback_days=3)
    assert result["status"] == "OK"
    await client.aclose()


@respx.mock
async def test_fetch_daily_with_fallback_walks_back_on_not_found() -> None:
    today = date(2024, 6, 17)
    not_found_body = {"status": "NOT_FOUND"}
    respx.get(f"https://api.polygon.io/v1/open-close/AAPL/{today}").mock(
        return_value=httpx.Response(200, json=not_found_body)
    )
    respx.get(f"https://api.polygon.io/v1/open-close/AAPL/{today - timedelta(days=1)}").mock(
        return_value=httpx.Response(200, json=not_found_body)
    )
    respx.get(f"https://api.polygon.io/v1/open-close/AAPL/{today - timedelta(days=2)}").mock(
        return_value=httpx.Response(200, json=FIXTURE)
    )
    client = PolygonClient(api_key="k", timeout_seconds=5)
    result = await client.fetch_daily_with_fallback("AAPL", today, fallback_days=7)
    assert result["status"] == "OK"
    await client.aclose()


@respx.mock
async def test_fetch_daily_with_fallback_raises_when_window_exhausted() -> None:
    today = date(2024, 6, 17)
    not_found_body = {"status": "NOT_FOUND"}
    for delta in range(0, 4):  # today + 3 prior = 4 calls
        respx.get(
            f"https://api.polygon.io/v1/open-close/AAPL/{today - timedelta(days=delta)}"
        ).mock(return_value=httpx.Response(200, json=not_found_body))
    client = PolygonClient(api_key="k", timeout_seconds=5)
    with pytest.raises(PolygonNotFound):
        await client.fetch_daily_with_fallback("AAPL", today, fallback_days=3)
    await client.aclose()


@respx.mock
async def test_fetch_daily_with_fallback_propagates_upstream_error() -> None:
    today = date(2024, 6, 17)
    respx.get(f"https://api.polygon.io/v1/open-close/AAPL/{today}").mock(
        return_value=httpx.Response(503)
    )
    client = PolygonClient(api_key="k", timeout_seconds=5)
    with pytest.raises(PolygonUpstreamError):
        await client.fetch_daily_with_fallback("AAPL", today, fallback_days=3)
    await client.aclose()


@respx.mock
async def test_fetch_daily_uses_cache_on_repeat_call() -> None:
    today = date(2024, 6, 17)
    route = respx.get(f"https://api.polygon.io/v1/open-close/AAPL/{today}").mock(
        return_value=httpx.Response(200, json=FIXTURE)
    )
    cache = SimpleMemoryCache()
    client = PolygonClient(api_key="k", timeout_seconds=5, cache=cache, cache_ttl=60)
    await client.fetch_daily("AAPL", today)
    await client.fetch_daily("AAPL", today)  # should be cached
    assert route.call_count == 1
    await client.aclose()


@respx.mock
async def test_fetch_daily_raises_not_found_on_403_so_loop_walks_back() -> None:
    """403 is the free-tier 'today before EOD' block — walk-back-eligible, not a hard fail."""
    today = date(2024, 6, 17)
    respx.get(f"https://api.polygon.io/v1/open-close/AAPL/{today}").mock(
        return_value=httpx.Response(403, text="Forbidden")
    )
    client = PolygonClient(api_key="bad-key", timeout_seconds=5)

    with pytest.raises(PolygonNotFound):
        await client.fetch_daily("AAPL", today)
    await client.aclose()


@respx.mock
async def test_fetch_daily_raises_not_found_on_payload_not_authorized() -> None:
    """Payload status NOT_AUTHORIZED is the same free-tier today-block signal as HTTP 403."""
    today = date(2024, 6, 17)
    respx.get(f"https://api.polygon.io/v1/open-close/AAPL/{today}").mock(
        return_value=httpx.Response(200, json={"status": "NOT_AUTHORIZED"})
    )
    client = PolygonClient(api_key="bad-key", timeout_seconds=5)

    with pytest.raises(PolygonNotFound):
        await client.fetch_daily("AAPL", today)
    await client.aclose()


@respx.mock
async def test_fetch_daily_raises_rate_limited_on_429() -> None:
    """429 still hard-fails — walking back would burn more quota."""
    today = date(2024, 6, 17)
    respx.get(f"https://api.polygon.io/v1/open-close/AAPL/{today}").mock(
        return_value=httpx.Response(429, text="Too many requests")
    )
    client = PolygonClient(api_key="k", timeout_seconds=5)
    from stocks_api.services.polygon import PolygonRateLimited

    with pytest.raises(PolygonRateLimited):
        await client.fetch_daily("AAPL", today)
    await client.aclose()


@respx.mock
async def test_fetch_daily_with_fallback_walks_back_through_403() -> None:
    """Today returns 403, yesterday returns 200 OK — loop should succeed on day 1."""
    from datetime import timedelta

    today = date(2024, 6, 17)
    respx.get(f"https://api.polygon.io/v1/open-close/AAPL/{today}").mock(
        return_value=httpx.Response(403, text="Today blocked")
    )
    respx.get(f"https://api.polygon.io/v1/open-close/AAPL/{today - timedelta(days=1)}").mock(
        return_value=httpx.Response(200, json=FIXTURE)
    )
    client = PolygonClient(api_key="k", timeout_seconds=5)
    result = await client.fetch_daily_with_fallback("AAPL", today, fallback_days=3)
    assert result["status"] == "OK"
    await client.aclose()
