from collections.abc import AsyncGenerator
from unittest.mock import AsyncMock, patch

import pytest
from httpx import ASGITransport, AsyncClient
from pytest import MonkeyPatch

from stocks_api.main import create_app


@pytest.fixture
async def app_client(monkeypatch: MonkeyPatch) -> AsyncGenerator[AsyncClient]:
    # Override the DB URL to an in-memory SQLite so each test gets a fresh DB.
    monkeypatch.setenv("DATABASE_URL", "sqlite+aiosqlite:///:memory:")
    # Wipe the cached Settings singleton so the new env var is picked up.
    from stocks_api.config import get_settings

    get_settings.cache_clear()

    app = create_app()

    # Manually trigger lifespan so the schema is created.
    async with app.router.lifespan_context(app):
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://testserver") as ac:
            yield ac


POLYGON_FIXTURE = {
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


async def test_get_stock_returns_merged_payload(app_client: AsyncClient) -> None:
    with (
        patch(
            "stocks_api.services.polygon.PolygonClient.fetch_daily_with_fallback",
            new=AsyncMock(return_value=POLYGON_FIXTURE),
        ),
        patch(
            "stocks_api.services.marketwatch.MarketWatchClient.fetch_performance",
            new=AsyncMock(return_value={"5 Day": "+1.0%"}),
        ),
    ):
        response = await app_client.get("/stock/AAPL")
    assert response.status_code == 200
    payload = response.json()
    assert payload["symbol"] == "AAPL"
    assert payload["close"] == 130.15
    assert payload["from"] == "2023-01-09"
    assert payload["performance"] == {"5 Day": "+1.0%"}
    assert payload["amount"] == 0
    assert payload["warnings"] == []


async def test_post_stock_returns_201_and_correct_message(app_client: AsyncClient) -> None:
    response = await app_client.post("/stock/AAPL", json={"amount": 5})
    assert response.status_code == 201
    assert response.json() == {"message": "5 units of stock AAPL were added to your stock record"}


async def test_post_stock_accumulates(app_client: AsyncClient) -> None:
    await app_client.post("/stock/AAPL", json={"amount": 3})
    await app_client.post("/stock/AAPL", json={"amount": 4})

    with (
        patch(
            "stocks_api.services.polygon.PolygonClient.fetch_daily_with_fallback",
            new=AsyncMock(return_value=POLYGON_FIXTURE),
        ),
        patch(
            "stocks_api.services.marketwatch.MarketWatchClient.fetch_performance",
            new=AsyncMock(return_value={}),
        ),
    ):
        response = await app_client.get("/stock/AAPL")
    assert response.json()["amount"] == 7


async def test_post_stock_rejects_negative_amount(app_client: AsyncClient) -> None:
    response = await app_client.post("/stock/AAPL", json={"amount": -1})
    assert response.status_code == 422


async def test_post_stock_normalises_symbol_to_uppercase(app_client: AsyncClient) -> None:
    response = await app_client.post("/stock/aapl", json={"amount": 2})
    assert response.status_code == 201
    assert "AAPL" in response.json()["message"]


async def test_get_stock_returns_502_on_polygon_upstream_error(app_client: AsyncClient) -> None:
    from stocks_api.services.polygon import PolygonUpstreamError

    with (
        patch(
            "stocks_api.services.polygon.PolygonClient.fetch_daily_with_fallback",
            new=AsyncMock(side_effect=PolygonUpstreamError("503")),
        ),
        patch(
            "stocks_api.services.marketwatch.MarketWatchClient.fetch_performance",
            new=AsyncMock(return_value={}),
        ),
    ):
        response = await app_client.get("/stock/AAPL")
    assert response.status_code == 502


async def test_get_stock_returns_200_with_warning_on_marketwatch_failure(
    app_client: AsyncClient,
) -> None:
    from stocks_api.services.marketwatch import ScrapeBlockedError

    with (
        patch(
            "stocks_api.services.polygon.PolygonClient.fetch_daily_with_fallback",
            new=AsyncMock(return_value=POLYGON_FIXTURE),
        ),
        patch(
            "stocks_api.services.marketwatch.MarketWatchClient.fetch_performance",
            new=AsyncMock(side_effect=ScrapeBlockedError("blocked")),
        ),
    ):
        response = await app_client.get("/stock/AAPL")
    assert response.status_code == 200
    payload = response.json()
    assert payload["performance"] == {}
    assert len(payload["warnings"]) == 1
