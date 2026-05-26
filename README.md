# Stocks REST API

A small REST API in Python that exposes stock data merged from two sources:

- **Polygon.io** Daily Open/Close endpoint for structured OHLC fields.
- **MarketWatch.com** stock page (scraped) for the `PERFORMANCE` table.

Built with **FastAPI**, fully async, with concurrency where it matters and a resilient scraping fallback chain.

Submitted as the CIAL D&B Python backend take-home assignment.

## Endpoints

### `GET /stock/{stock_symbol}`

Returns a JSON `Stock` object merging Polygon and MarketWatch data plus the running `amount` from the local DB.

Example: `curl -s http://localhost:8000/stock/AAPL | python -m json.tool`

### `POST /stock/{stock_symbol}`

Accumulates a per-symbol "purchased amount" in the local DB.

Body: `{"amount": <int>}`  (int ≥ 0)
Response: `201 Created` with `{"message": "{amount} units of stock {SYMBOL} were added to your stock record"}`.

Example:
```bash
curl -X POST http://localhost:8000/stock/AAPL \
  -H "Content-Type: application/json" -d '{"amount": 5}'
```

### Interactive docs

Once the server is running, Swagger UI is at **http://localhost:8000/docs** and ReDoc at **http://localhost:8000/redoc**.

## Run with Docker (primary)

Quoting the assignment: *"one should be able to invoke `docker run` and interact with the API locally on port 8000."*

```bash
docker build -t stocks-api .
docker run --rm -p 8000:8000 stocks-api
```

Optional: mount a host directory for persistent SQLite state across container restarts.
```bash
docker run --rm -p 8000:8000 -v "$(pwd)/data:/data" stocks-api
```

## Run locally (without Docker)

Requires Python 3.13.

With **uv** (recommended):
```bash
uv sync
uv run uvicorn stocks_api.main:app --reload --port 8000
```

With plain **pip**:
```bash
pip install -r requirements.txt   # exported from uv.lock; see below
uvicorn stocks_api.main:app --reload --port 8000
```

To regenerate `requirements.txt`: `uv export --no-dev --format requirements-txt > requirements.txt`.

## Run tests

Unit tests (fast, deterministic, no network):
```bash
uv run pytest
```

Coverage:
```bash
uv run pytest --cov=stocks_api --cov-report=term-missing
```

Opt-in integration tests (hit real Polygon + real MarketWatch):
```bash
uv run pytest -m integration
```

Lint and type-check:
```bash
uv run ruff check src/ tests/
uv run mypy src/
```

## Configuration (env vars)

All values have sensible defaults; override at `docker run` time with `-e KEY=value`.

| Variable | Default | Purpose |
|---|---|---|
| `POLYGON_API_KEY` | (PDF-provided key) | Polygon authentication |
| `POLYGON_TIMEOUT_SECONDS` | `10` | HTTP timeout to Polygon |
| `POLYGON_DATE_FALLBACK_DAYS` | `7` | See "Date strategy" below |
| `MARKETWATCH_TIMEOUT_SECONDS` | `15` | HTTP timeout to MarketWatch |
| `CACHE_TTL_POLYGON_SECONDS` | `300` | Polygon response cache TTL |
| `CACHE_TTL_MARKETWATCH_SECONDS` | `600` | MarketWatch response cache TTL |
| `DATABASE_URL` | `sqlite+aiosqlite:///./stocks.db` (local) — the Dockerfile overrides this to `sqlite+aiosqlite:////data/stocks.db` so the SQLite file lives on the `/data` volume inside the container | Persistence layer |
| `LOG_LEVEL` | `INFO` | stdlib logging level |

## Design notes

### Date strategy

The assignment says to use today's date. In practice, Polygon's Daily Open/Close returns `NOT_FOUND` for weekends, holidays, the period before market close, and on the free-tier delay window. The API tries **today first, then up to `POLYGON_DATE_FALLBACK_DAYS` (default 7) prior calendar days**. If all attempts return `NOT_FOUND`, the response is `200 OK` with Polygon fields set to `null` and a string in the `warnings` array.

### Caching

The two outbound HTTP calls are cached in process memory (default TTLs: **Polygon = 5 minutes, MarketWatch = 10 minutes**). This protects the demo against Polygon's free-tier rate limit (5 requests/minute) and reduces scraping load. **Restart the container to bust the cache.** The DB layer is not cached — single-PK SQLite lookups are already trivially fast.

The cache backend is **pluggable**: `src/stocks_api/cache.py` uses `aiocache`; swap `SimpleMemoryCache` for `RedisCache` (one line) to share state across multiple instances.

### Scraping resilience

MarketWatch sits behind Akamai bot protection. Behaviour varies by IP, time of day, and TLS fingerprint — the same code can succeed on one machine and fail on another. The scraping module therefore implements a **fallback chain**:

1. Primary: `httpx` with realistic browser headers.
2. Block detection: structural — if the parsed HTML doesn't contain the expected PERFORMANCE table, the response is treated as blocked (Akamai often returns `200 OK` with a JavaScript challenge body).
3. Fallback: `curl-cffi` with full Chrome TLS impersonation.
4. If both fail, the API returns `200 OK` with `performance: {}` and a warning string.

Each scrape logs `scrape_path=httpx|curl-cffi|failed` so the reviewer can see which path worked in their environment.

**Trade-off:** `curl-cffi` adds about 20 MB (in practice ~80 MB once `libcurl4`'s Debian dependency chain is included) to the Docker image. This is a conscious cost — the alternative was a much higher chance of an empty `performance` dict for the reviewer.

### Single-container choice

The assignment requires that `docker run` work standalone on port 8000. Adding Redis as a second container would have required `docker-compose` and broken that contract. Both the cache and the database therefore live inside the application container. The `cache.py` module is structured so swapping to a Redis backend is a one-line change for a multi-instance production deployment.

### `warnings` field

The `Stock` response includes a `warnings: []` field. It is populated when one of the upstream sources degraded — for example, when the free Polygon API key is rate-limited or out of quota, or when the MarketWatch scrape is blocked. Clients should not treat its presence as an error — the response is still `200 OK` and any successfully-fetched fields are populated. The field is empty (`[]`) on full success.

This is a small addition beyond the assignment's listed Stock fields — it's an operational signal, not a stock attribute, included because the hybrid error policy needs a way to surface partial failures without breaking the contract.

**Expected demo behaviour with the PDF-provided free-tier Polygon key:** Polygon's free tier returns `HTTP 403 NOT_AUTHORIZED` with the message *"Attempted to request today's data before end of day."* That is a **date-specific** block, not a key-wide failure, so the date-fallback loop treats it like `NOT_FOUND` and walks back. Historical data is allowed on the free tier, so the first prior trading day usually succeeds and the response comes back fully populated. If Polygon's 5-req/min cap is hit while walking back, the API returns `200 OK` with `null` Polygon fields, a warning like *"Polygon: rate limit reached..."*, and a populated `performance` dict from MarketWatch — the hybrid policy doing its job. Supply your own paid Polygon key via `POLYGON_API_KEY=...` for unrestricted access.

**A note on back-to-back GETs:** the response cache stores entries per `(symbol, date)` and only on successful 200-OK responses. A cold-cache GET typically walks back ~5 calendar days to find the most recent trading day with data — consuming most or all of the free key's 5-req/min budget. The successful date is cached, but the dead dates (today's 403, weekend 404s) are not, so a second GET in the same minute walks back from today again and is likely to hit `HTTP 429` on the very first call → degrades to the rate-limit warning. After the 60-second rate-limit window resets, the next GET works again. Two clean workarounds exist (cache the walk-back's final result under today's key; cache negative responses too) — both are small one-shot improvements, deliberately deferred for this submission as scope-vs-value calls.

### Error handling summary

| Failure | HTTP status | Body |
|---|---|---|
| Polygon network / 5xx | `502` | `{"detail": "Upstream Polygon error: ..."}` |
| Polygon `401` (bad key) or `429` (rate-limit) | `200` | Stock with `null` Polygon fields + rate-limit warning |
| Polygon `404` / payload `NOT_FOUND` / `403` (free-tier today-only) / payload `NOT_AUTHORIZED` | walked back; if data found on a prior trading day within the window → `200` with full data; if window exhausted → `200` + null + "no data in N days" warning |
| MarketWatch fails | `200` | Stock with `performance: {}` + warning |
| POST validation error | `422` | FastAPI default |
| POST success | `201` | `{"message": "..."}` |

## Limitations

- A bogus ticker (e.g. `XXXXXX`) does not return `404 Not Found` — it returns `200 OK` with all Polygon fields `null` and a warning. The current `PolygonNotFound` exception conflates "unknown ticker" with "no data in the fallback window". Distinguishing them would require introspecting Polygon's `404` response body (which sometimes carries `status: NOT_FOUND`) versus a clean `200 OK` with `status: NOT_FOUND`. Out of scope for this assignment but a one-class change away.

- The Polygon cache only stores per-date successful responses; negative responses (404 / 403 / NOT_FOUND) are not cached, and the walk-back loop is not memoised under today's key. Practical effect: a cold-cache GET burns ~5 of the free key's 5-req/min budget walking back to the most recent trading day, so a second GET in the same minute typically degrades with a rate-limit warning until the 60-second window resets. Two clean fixes exist (cache the walk-back's final result under today's key; or cache negative responses too) — both are small one-shot improvements deliberately deferred for this submission.

## Project layout

```
src/stocks_api/
  main.py              — FastAPI app + lifespan
  config.py            — pydantic-settings (env vars)
  models.py            — Stock / PostAmountBody (Pydantic v2)
  cache.py             — aiocache singleton (in-memory; Redis-pluggable)
  api/stock.py         — GET + POST routes
  services/
    polygon.py         — Polygon client + date-fallback
    marketwatch.py     — Scraper: parser + httpx -> curl-cffi chain
    stock_service.py   — Orchestrator (asyncio.gather, hybrid errors)
  persistence/
    db.py              — Async engine / session
    repository.py      — StockHoldingsRepository (upsert)

tests/
  unit/                — fast, deterministic
  integration/         — opt-in, real upstream calls
  fixtures/            — Polygon JSON, MarketWatch HTML
```

## Tech stack

Python 3.13 · FastAPI · Pydantic v2 · SQLAlchemy 2.x async + aiosqlite · httpx · BeautifulSoup4 · curl-cffi · aiocache · pytest + respx · ruff · mypy · uv · Docker (`python:3.13-slim`).
