"""Polygon.io Daily Open/Close client (async)."""

from datetime import date
from typing import Any

import httpx
from aiocache import BaseCache  # type: ignore[import-untyped]


class PolygonError(Exception):
    """Base class for Polygon errors."""


class PolygonNotFound(PolygonError):
    """Polygon returned status=NOT_FOUND for the requested date (or HTTP 404)."""


class PolygonRateLimited(PolygonError):
    """Polygon rejected the request due to auth, quota, or rate-limit.

    Raised on HTTP 401/403/429 or payload status NOT_AUTHORIZED.
    Distinct from PolygonUpstreamError (which signals a real server outage and maps to 502)
    and from PolygonNotFound (no data for this date). Callers may choose to degrade
    (return partial response with a warning) rather than fail hard.
    """


class PolygonUpstreamError(PolygonError):
    """Polygon returned 5xx or other unexpected error."""


_BASE_URL = "https://api.polygon.io/v1/open-close"


class PolygonClient:
    def __init__(
        self,
        api_key: str,
        timeout_seconds: float = 10.0,
        cache: BaseCache | None = None,
        cache_ttl: int = 300,
    ) -> None:
        self._api_key = api_key
        self._client = httpx.AsyncClient(timeout=timeout_seconds)
        self._cache = cache
        self._cache_ttl = cache_ttl

    async def aclose(self) -> None:
        await self._client.aclose()

    async def fetch_daily(self, symbol: str, on_date: date) -> dict[str, Any]:
        """Fetch the daily open/close payload for `symbol` on `on_date`.

        Raises PolygonNotFound when the data isn't available for that date,
        PolygonUpstreamError for network/server failures.
        """
        cache_key = f"polygon:{symbol}:{on_date.isoformat()}"
        if self._cache is not None:
            cached: dict[str, Any] | None = await self._cache.get(cache_key)
            if cached is not None:
                return cached

        url = f"{_BASE_URL}/{symbol}/{on_date.isoformat()}"
        try:
            response = await self._client.get(url, params={"apiKey": self._api_key})
        except httpx.HTTPError as exc:
            raise PolygonUpstreamError(f"Polygon network error: {exc}") from exc

        if response.status_code == 404:
            raise PolygonNotFound(f"Polygon 404 for {symbol} on {on_date}")
        if response.status_code in (401, 403, 429):
            raise PolygonRateLimited(
                f"Polygon {response.status_code} for {symbol}: {response.text[:200]}"
            )
        if response.status_code >= 400:
            raise PolygonUpstreamError(
                f"Polygon {response.status_code} for {symbol}: {response.text[:200]}"
            )

        payload: dict[str, Any] = response.json()
        status_value = payload.get("status")
        if status_value == "NOT_FOUND":
            raise PolygonNotFound(f"Polygon NOT_FOUND for {symbol} on {on_date}")
        if status_value == "NOT_AUTHORIZED":
            raise PolygonRateLimited(f"Polygon NOT_AUTHORIZED for {symbol}: {response.text[:200]}")
        if status_value is not None and status_value != "OK":
            raise PolygonUpstreamError(
                f"Polygon status={status_value} for {symbol}: {response.text[:200]}"
            )

        if self._cache is not None:
            await self._cache.set(cache_key, payload, ttl=self._cache_ttl)
        return payload

    async def fetch_daily_with_fallback(
        self, symbol: str, start_date: date, fallback_days: int
    ) -> dict[str, Any]:
        """Try `start_date` then each prior calendar day up to `fallback_days` more attempts.

        Total worst-case calls: 1 + fallback_days. Raises PolygonNotFound if every
        attempt returns NOT_FOUND; propagates PolygonUpstreamError immediately.
        PolygonRateLimited also propagates immediately — walking back days cannot fix an
        auth/quota/rate-limit issue and would waste fallback_days extra API calls.
        """
        from datetime import timedelta

        for offset in range(fallback_days + 1):
            attempt_date = start_date - timedelta(days=offset)
            try:
                return await self.fetch_daily(symbol, attempt_date)
            except PolygonNotFound:
                continue
        raise PolygonNotFound(
            f"No Polygon data for {symbol} in window "
            f"{start_date - timedelta(days=fallback_days)}..{start_date}"
        )
