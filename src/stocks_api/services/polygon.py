"""Polygon.io Daily Open/Close client (async)."""

from datetime import date
from typing import Any

import httpx


class PolygonError(Exception):
    """Base class for Polygon errors."""


class PolygonNotFound(PolygonError):
    """Polygon returned status=NOT_FOUND for the requested date (or HTTP 404)."""


class PolygonUpstreamError(PolygonError):
    """Polygon returned 5xx, 429, or a network error."""


_BASE_URL = "https://api.polygon.io/v1/open-close"


class PolygonClient:
    def __init__(self, api_key: str, timeout_seconds: float = 10.0) -> None:
        self._api_key = api_key
        self._client = httpx.AsyncClient(timeout=timeout_seconds)

    async def aclose(self) -> None:
        await self._client.aclose()

    async def fetch_daily(self, symbol: str, on_date: date) -> dict[str, Any]:
        """Fetch the daily open/close payload for `symbol` on `on_date`.

        Raises PolygonNotFound when the data isn't available for that date,
        PolygonUpstreamError for network/server failures.
        """
        url = f"{_BASE_URL}/{symbol}/{on_date.isoformat()}"
        try:
            response = await self._client.get(url, params={"apiKey": self._api_key})
        except httpx.HTTPError as exc:
            raise PolygonUpstreamError(f"Polygon network error: {exc}") from exc

        if response.status_code == 404:
            raise PolygonNotFound(f"Polygon 404 for {symbol} on {on_date}")
        if response.status_code >= 500 or response.status_code == 429:
            raise PolygonUpstreamError(
                f"Polygon {response.status_code} for {symbol}: {response.text[:200]}"
            )

        payload: dict[str, Any] = response.json()
        if payload.get("status") == "NOT_FOUND":
            raise PolygonNotFound(f"Polygon NOT_FOUND for {symbol} on {on_date}")
        return payload
