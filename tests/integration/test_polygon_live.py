"""Live Polygon integration test. Opt-in via `pytest -m integration`."""

from datetime import date

import pytest

from stocks_api.config import get_settings
from stocks_api.services.polygon import PolygonClient, PolygonNotFound, PolygonUpstreamError

pytestmark = pytest.mark.integration


async def test_real_polygon_returns_data_for_aapl_within_fallback_window() -> None:
    settings = get_settings()
    client = PolygonClient(
        api_key=settings.polygon_api_key, timeout_seconds=settings.polygon_timeout_seconds
    )
    try:
        result = await client.fetch_daily_with_fallback(
            "AAPL", date.today(), fallback_days=settings.polygon_date_fallback_days
        )
        if result.get("status") not in {"OK", None} or "symbol" not in result:
            pytest.skip(f"Polygon returned a non-OK response — {result.get('status')}")
        assert result["symbol"] == "AAPL"
        assert "close" in result
    except PolygonNotFound:
        pytest.skip(
            "Polygon returned NOT_FOUND for the whole fallback window — possibly a long holiday"
        )
    except PolygonUpstreamError as exc:
        pytest.skip(f"Polygon upstream error (rate-limit or auth) — {exc}")
    finally:
        await client.aclose()
