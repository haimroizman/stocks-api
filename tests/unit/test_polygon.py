import json
from datetime import date
from pathlib import Path

import httpx
import respx

from stocks_api.services.polygon import PolygonClient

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
