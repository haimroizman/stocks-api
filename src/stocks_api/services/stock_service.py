"""Stock service: orchestrates Polygon + MarketWatch + DB into a Stock response."""

import asyncio
import logging
from datetime import date
from typing import Any

from stocks_api.models import Stock
from stocks_api.persistence.repository import StockHoldingsRepository
from stocks_api.services.marketwatch import MarketWatchClient, ScrapeBlockedError
from stocks_api.services.polygon import (
    PolygonClient,
    PolygonNotFound,
    PolygonRateLimited,
    PolygonUpstreamError,
)

_LOGGER = logging.getLogger(__name__)


class StockService:
    def __init__(
        self,
        polygon: PolygonClient,
        marketwatch: MarketWatchClient,
        repository: StockHoldingsRepository,
        fallback_days: int,
    ) -> None:
        self._polygon = polygon
        self._marketwatch = marketwatch
        self._repository = repository
        self._fallback_days = fallback_days

    async def get_stock(self, symbol: str) -> Stock:
        """Fetch all sources concurrently and assemble a Stock with hybrid error policy."""
        symbol = symbol.upper()
        today = date.today()

        polygon_task = asyncio.create_task(
            self._polygon.fetch_daily_with_fallback(symbol, today, self._fallback_days)
        )
        marketwatch_task = asyncio.create_task(self._marketwatch.fetch_performance(symbol))
        amount_task = asyncio.create_task(self._repository.get_amount(symbol))

        polygon_payload, marketwatch_result, amount = await asyncio.gather(
            polygon_task, marketwatch_task, amount_task, return_exceptions=True
        )

        # Polygon errors: UpstreamError propagates; RateLimited and NotFound degrade gracefully.
        warnings: list[str] = []
        polygon_data: dict[str, Any] = {}
        if isinstance(polygon_payload, PolygonUpstreamError):
            raise polygon_payload
        if isinstance(polygon_payload, PolygonRateLimited):
            warnings.append(
                f"Polygon: rate limit or quota reached for {symbol} (free-tier API key); "
                f"performance data still shown if available"
            )
        elif isinstance(polygon_payload, PolygonNotFound):
            warnings.append(
                f"Polygon: no data available in last {self._fallback_days + 1} days for {symbol}"
            )
        elif isinstance(polygon_payload, Exception):
            # Defensive: any other unexpected exception is treated as upstream.
            raise polygon_payload
        else:
            polygon_data = polygon_payload

        # MarketWatch errors: always degrade to empty dict + warning.
        performance: dict[str, str] = {}
        if isinstance(marketwatch_result, ScrapeBlockedError):
            warnings.append(f"Could not retrieve performance data for {symbol} (scraping blocked)")
        elif isinstance(marketwatch_result, Exception):
            warnings.append(
                f"Could not retrieve performance data for {symbol}: {marketwatch_result}"
            )
        else:
            performance = marketwatch_result

        # Repository errors are not expected — let them surface to the caller.
        if isinstance(amount, Exception):
            raise amount

        return Stock(
            symbol=symbol,
            **{
                k: polygon_data.get(k)
                for k in (
                    "from",
                    "open",
                    "high",
                    "low",
                    "close",
                    "afterHours",
                    "preMarket",
                    "status",
                    "volume",
                )
            },
            performance=performance,
            amount=amount,
            warnings=warnings,
        )
