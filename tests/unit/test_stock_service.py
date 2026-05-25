from typing import Any
from unittest.mock import AsyncMock

import pytest

from stocks_api.services.marketwatch import ScrapeBlockedError
from stocks_api.services.polygon import PolygonNotFound, PolygonRateLimited, PolygonUpstreamError
from stocks_api.services.stock_service import StockService

POLYGON_OK: dict[str, Any] = {
    "status": "OK",
    "from": "2023-01-09",
    "symbol": "AAPL",
    "open": 130.465,
    "high": 133.41,
    "low": 129.89,
    "close": 130.15,
    "volume": 70790813,
    "afterHours": 129.85,
    "preMarket": 129.6,
}


def _make_service(
    polygon_result: dict[str, Any] = POLYGON_OK,
    polygon_exc: Exception | None = None,
    marketwatch_result: dict[str, str] | None = None,
    marketwatch_exc: Exception | None = None,
    amount: int = 0,
) -> StockService:
    polygon = AsyncMock()
    if polygon_exc:
        polygon.fetch_daily_with_fallback.side_effect = polygon_exc
    else:
        polygon.fetch_daily_with_fallback.return_value = polygon_result

    marketwatch = AsyncMock()
    if marketwatch_exc:
        marketwatch.fetch_performance.side_effect = marketwatch_exc
    else:
        marketwatch.fetch_performance.return_value = marketwatch_result or {"5 Day": "+1.0%"}

    repo = AsyncMock()
    repo.get_amount.return_value = amount

    return StockService(polygon=polygon, marketwatch=marketwatch, repository=repo, fallback_days=7)


async def test_happy_path_returns_fully_populated_stock() -> None:
    service = _make_service(amount=3)
    stock = await service.get_stock("AAPL")
    assert stock.symbol == "AAPL"
    assert stock.close == 130.15
    assert stock.from_ == "2023-01-09"
    assert stock.performance == {"5 Day": "+1.0%"}
    assert stock.amount == 3
    assert stock.warnings == []


async def test_marketwatch_failure_degrades_to_empty_performance_with_warning() -> None:
    service = _make_service(marketwatch_exc=ScrapeBlockedError("blocked"))
    stock = await service.get_stock("AAPL")
    assert stock.close == 130.15  # Polygon data intact
    assert stock.performance == {}
    assert len(stock.warnings) == 1
    assert "performance" in stock.warnings[0].lower()


async def test_polygon_not_found_returns_null_polygon_fields_with_warning() -> None:
    service = _make_service(polygon_exc=PolygonNotFound("no data 7 days"))
    stock = await service.get_stock("AAPL")
    assert stock.close is None
    assert stock.from_ is None
    assert stock.performance == {"5 Day": "+1.0%"}  # MW still worked
    assert any("polygon" in w.lower() for w in stock.warnings)


async def test_polygon_upstream_error_propagates() -> None:
    service = _make_service(polygon_exc=PolygonUpstreamError("503"))
    with pytest.raises(PolygonUpstreamError):
        await service.get_stock("AAPL")


async def test_polygon_rate_limited_degrades_with_warning() -> None:
    service = _make_service(polygon_exc=PolygonRateLimited("403"))
    stock = await service.get_stock("AAPL")
    assert stock.close is None
    assert stock.from_ is None
    assert stock.performance == {"5 Day": "+1.0%"}
    assert any("rate limit" in w.lower() or "quota" in w.lower() for w in stock.warnings)


async def test_symbol_is_uppercased_before_calls() -> None:
    service = _make_service()
    await service.get_stock("aapl")
    service._polygon.fetch_daily_with_fallback.assert_awaited_once()  # type: ignore[attr-defined]
    args, _ = service._polygon.fetch_daily_with_fallback.call_args  # type: ignore[attr-defined]
    assert args[0] == "AAPL"
