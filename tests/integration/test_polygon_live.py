"""Live Polygon integration test. Opt-in via `pytest -m integration`."""

from datetime import date

import pytest

from stocks_api.config import get_settings
from stocks_api.services.polygon import (
    PolygonClient,
    PolygonNotFound,
    PolygonRateLimited,
    PolygonUpstreamError,
)

pytestmark = pytest.mark.integration


async def test_real_polygon_returns_data_for_aapl_within_fallback_window() -> None:
    settings = get_settings()
    client = PolygonClient(
        api_key=settings.polygon_api_key,
        timeout_seconds=settings.polygon_timeout_seconds,
    )
    try:
        result = await client.fetch_daily_with_fallback(
            "AAPL", date.today(), fallback_days=settings.polygon_date_fallback_days
        )
        assert result["symbol"] == "AAPL"
        assert "close" in result
    except PolygonNotFound:
        pytest.skip("Polygon returned NOT_FOUND for the whole fallback window")
    except PolygonRateLimited as exc:
        pytest.skip(f"Polygon rate-limited / auth issue (likely free-tier key): {exc}")
    except PolygonUpstreamError as exc:
        pytest.skip(f"Polygon returned upstream error: {exc}")
    finally:
        await client.aclose()
