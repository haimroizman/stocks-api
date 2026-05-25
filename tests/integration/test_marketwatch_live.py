"""Live MarketWatch integration test. Opt-in via `pytest -m integration`."""

import pytest

from stocks_api.services.marketwatch import MarketWatchClient, ScrapeBlockedError

pytestmark = pytest.mark.integration


async def test_real_marketwatch_returns_performance_for_aapl() -> None:
    client = MarketWatchClient(timeout_seconds=20)
    try:
        result = await client.fetch_performance("AAPL")
        assert isinstance(result, dict)
        assert len(result) > 0
    except ScrapeBlockedError:
        pytest.skip("Both httpx and curl-cffi were blocked — environment-dependent")
    finally:
        await client.aclose()
