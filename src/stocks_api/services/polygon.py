"""Polygon.io Daily Open/Close client (async)."""

from datetime import date
from typing import Any

import httpx
from aiocache import BaseCache  # type: ignore[import-untyped]


class PolygonError(Exception):
    """Base class for Polygon errors."""


class PolygonNotFound(PolygonError):
    """Polygon returned no data for this specific date — caller should walk back.

    Raised on:
      * HTTP 404
      * 200 OK with payload `status: "NOT_FOUND"`
      * HTTP 403 / payload `status: "NOT_AUTHORIZED"` — the free tier blocks today's
        data before end-of-day; historical dates work. Walking back fixes it.
    """


class PolygonRateLimited(PolygonError):
    """Polygon rejected the request and walking back won't help.

    Raised on HTTP 401 (bad key) or HTTP 429 (rate-limit exceeded). Caller should
    degrade with a warning rather than burn the remaining quota walking back days.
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
        if response.status_code == 403:
            # Free tier: "Attempted to request today's data before end of day."
            # Date-specific block — walking back to a prior trading day usually works.
            raise PolygonNotFound(f"Polygon 403 for {symbol} on {on_date}: {response.text[:200]}")
        if response.status_code in (401, 429):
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
            # Same reasoning as HTTP 403 above — free-tier today-only block.
            raise PolygonNotFound(
                f"Polygon NOT_AUTHORIZED for {symbol} on {on_date}: {response.text[:200]}"
            )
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
