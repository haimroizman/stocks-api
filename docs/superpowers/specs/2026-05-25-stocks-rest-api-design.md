# Stocks REST API — Design Document

**Date:** 2026-05-25
**Author:** Haim Roizman
**Context:** CIAL Dun & Bradstreet Python backend take-home assignment (5-day window). Contact: Ron Levi <ron.levi@cialdnb.com>.

---

## 1. Goal

Build a small, well-engineered REST API in Python that exposes a single resource — `Stock` — populated by merging data from two independent upstream sources (Polygon.io daily open/close API, and a scrape of the MarketWatch stock page). A second endpoint accumulates a per-symbol "purchased amount" supplied by the user. The whole thing ships as a single Docker image runnable with `docker run -p 8000:8000 <image>`.

The non-functional bar is the real deliverable: clean project structure, typed throughout, concurrent where it matters, tested, and resilient to the most likely real-world failure mode (MarketWatch blocking the scrape).

## 2. Assignment Requirements (verbatim from PDF, summarised)

- REST API returning JSON
- Python 3.5+ (we use 3.13)
- Best-practice project structure
- Committed to a git repository
- `Dockerfile`; `docker run` must expose the API on **port 8000**
- Concurrency where needed
- Type hints on all functions/methods
- Unit tests
- `README.md` with run instructions and brief technical overview
- Stock model with the exact field names and types listed below
- Two endpoints: `GET /stock/{stock_symbol}` and `POST /stock/{stock_symbol}`

## 3. Stock Model

| Field | Type | Source | Notes |
|---|---|---|---|
| `afterHours` | `float \| None` | Polygon | Optional under hybrid error policy |
| `close` | `float \| None` | Polygon | |
| `from` | `str \| None` | Polygon | Reserved keyword in Python — aliased via `Field(alias="from")` |
| `high` | `float \| None` | Polygon | |
| `low` | `float \| None` | Polygon | |
| `open` | `float \| None` | Polygon | |
| `preMarket` | `float \| None` | Polygon | |
| `status` | `str \| None` | Polygon | |
| `symbol` | `str` | Polygon / input | Always populated (echoed from path) |
| `volume` | `int \| None` | Polygon | |
| `performance` | `dict[str, str]` | MarketWatch scrape | Empty `{}` if scrape fails |
| `amount` | `int` | User input (DB) | Default `0`; running total across POSTs |
| `warnings` | `list[str]` | Server-generated | Non-empty when any source degraded; field is `[]` on full success |

The `warnings` field is an addition beyond the assignment's listed fields. Rationale: it is an operational signal, not a stock attribute, and the hybrid error policy requires a way to surface partial failures without breaking the 200-OK contract. Will be called out in the README.

Pydantic v2 model with `populate_by_name=True` so callers can use `from_` or `from` on inbound shapes. Outbound JSON uses the spec-mandated `from` key.

## 4. Endpoints

### `GET /stock/{stock_symbol}`

1. Normalise `stock_symbol` to uppercase.
2. Concurrently fire:
   - Polygon Daily Open/Close fetch (with date-fallback logic, §11).
   - MarketWatch scrape via the fallback chain (§10.2).
   - DB lookup for stored `amount` (default `0` if no row).
3. Apply hybrid error policy (§12) to the gathered results.
4. Return assembled `Stock` JSON.

### `POST /stock/{stock_symbol}`

- Path param `stock_symbol` is normalised to uppercase before any DB operation, so `AAPL` and `aapl` resolve to the same row.
- Body: `{"amount": <int>}` validated by Pydantic (must be `int`, must be `>= 0`).
- Behaviour: increments the stored amount for `{stock_symbol}` by `amount` (upsert; default base of `0`).
- Response: status **201 Created**, body `{"message": "{amount} units of stock {stock_symbol} were added to your stock record"}` — `{stock_symbol}` in the message is the normalised (uppercase) form.
- Validation failures → FastAPI's default **422** via Pydantic.

## 5. Architecture & Modules

```
src/stocks_api/
├── main.py              # FastAPI app construction, startup/shutdown wiring
├── config.py            # pydantic-settings: env vars, defaults, secrets
├── models.py            # Stock Pydantic model + POST body + response wrappers
├── api/
│   └── stock.py         # GET + POST /stock/{symbol} route handlers
├── services/
│   ├── polygon.py       # Async Polygon client; date-fallback logic
│   ├── marketwatch.py   # Scraper with httpx -> curl-cffi fallback chain
│   └── stock_service.py # Orchestration: gather sources + DB amount
├── persistence/
│   ├── db.py            # Async SQLAlchemy engine, session factory
│   └── repository.py    # StockHoldingsRepository: get_amount, add_amount
└── cache.py             # aiocache configuration (in-memory; Redis-pluggable)
```

Module responsibilities are designed so each unit answers cleanly: *what does it do, how do you use it, what does it depend on?*

- **`services/polygon.py`** depends only on `httpx`, `config`, `cache`. Pure functional fetch.
- **`services/marketwatch.py`** depends only on `httpx`, `curl-cffi`, `bs4`, `cache`. Two clear sub-units: a fetch chain and a pure HTML parser.
- **`services/stock_service.py`** is the only place that knows about both sources at once, and it's the only consumer of the repository for read-side use.
- **`persistence/repository.py`** is the only module that issues SQL.
- **`api/stock.py`** depends on services and models; no direct DB or HTTP-client code.

## 6. Data Flow — GET happy path

```
GET /stock/AAPL
   │
   ├──> stock_service.get_stock("AAPL")
   │       │
   │       ├── asyncio.gather(
   │       │       polygon.fetch_daily("AAPL", date.today()),   # cached
   │       │       marketwatch.fetch_performance("AAPL"),       # cached, fallback chain
   │       │       repository.get_amount("AAPL"),               # SQLite
   │       │   )
   │       │
   │       └── assemble Stock(model fields...) + warnings[]
   │
   └──> JSON response (200 OK)
```

## 7. Concurrency

- **Within a single GET**: the two external calls + DB lookup run concurrently via `asyncio.gather(..., return_exceptions=True)`. Exceptions are caught per-task so one failure doesn't poison the others (feeds the hybrid error policy).
- **Across requests**: served by `uvicorn` workers. Default to a single worker in the Docker image (state lives in process-local cache + SQLite; multiple workers would multiply cache copies but otherwise work — documented in README).
- **DB writes** on POST run inside a single async session/transaction.

## 8. Persistence

- **SQLAlchemy 2.x async** with `aiosqlite` driver.
- Single table:
  ```sql
  CREATE TABLE stock_holdings (
      symbol TEXT PRIMARY KEY,
      amount INTEGER NOT NULL DEFAULT 0
  );
  ```
- DB file path is configurable (env var); defaults to `/data/stocks.db` inside the container. The `/data` directory is created at image build time. A `VOLUME ["/data"]` declaration in the Dockerfile makes the path mountable, but mounting is **optional** — `docker run` with no volume mount still works (state persists for the life of the container).
- The repository exposes only two operations: `get_amount(symbol) -> int` and `add_amount(symbol, delta) -> int` (returns new total). Upsert is implemented via SQLite's `INSERT ... ON CONFLICT(symbol) DO UPDATE SET amount = amount + :delta`. **SQLite-specific** — if `DATABASE_URL` is ever pointed at Postgres, this statement needs adapting (Postgres uses the same `ON CONFLICT` syntax, so the porting cost is small; MySQL/MariaDB would need `INSERT ... ON DUPLICATE KEY UPDATE`).
- Schema created at startup via `Base.metadata.create_all` — no Alembic; out of scope for this size.

## 9. Caching

- **`aiocache`** with the in-memory backend by default.
- **What is cached:** the two outbound HTTP calls only (`polygon.fetch_daily`, `marketwatch.fetch_performance`). Keyed by `(symbol, date)` and `symbol` respectively. The DB layer is **not** cached (premature optimisation; single-row PK lookup on local SQLite).
- **TTLs (configurable):**
  - Polygon: 5 minutes (data doesn't change intraday; this protects against the 5-req/min rate limit).
  - MarketWatch: 10 minutes (performance numbers move slowly; reduces scrape volume and the chance of Akamai noticing us).
- **Pluggability:** `aiocache` lets us swap backends with a one-line config change. The README documents how to point at Redis if deploying to a multi-instance environment.
- **Cache busting:** restart the container. No invalidation endpoint — out of scope.

## 10. External Sources

### 10.1 Polygon.io

- Endpoint: `GET https://api.polygon.io/v1/open-close/{symbol}/{date}?apiKey={key}`
- API key from env var `POLYGON_API_KEY`; defaults to the key provided in the PDF (`bs1n5Vdqoi_NOvmCZ_85rrcvtFnYN3vm`) — overridable at `docker run` time.
- HTTP client: `httpx.AsyncClient` with sensible timeout (5s connect / 10s total).
- Response handling:
  - `200` + `status: "OK"` → parse into Polygon fields.
  - `200` + `status: "NOT_FOUND"` → trigger date fallback (§11).
  - `404` → ticker doesn't exist → return `404` to caller with a clean message.
  - `429` / `5xx` → propagate as upstream error → `502 Bad Gateway`.
  - Network/timeout error → `502 Bad Gateway`.

### 10.2 MarketWatch — fallback chain

- URL pattern: `https://www.marketwatch.com/investing/stock/{symbol.lower()}`
- **Chain:**
  1. **Primary:** `httpx.AsyncClient` with realistic Chrome `User-Agent`, `Accept`, `Accept-Language` headers.
  2. **Block detection:** *structural*, not status-code-based. After parsing, look for the expected PERFORMANCE section. If absent (or the page looks like a challenge), treat as blocked.
  3. **Fallback:** retry the same URL with `curl-cffi` (browser TLS fingerprint impersonation).
  4. **Both fail:** raise `ScrapeBlockedError` — the orchestrator catches it and degrades to `performance: {}` + warning (§12).
- **Parsing**: a pure function `parse_performance_table(html: str) -> dict[str, str]` that locates the table under the PERFORMANCE header and returns `{row_label: value}` (e.g. `{"5 Day": "-1.23%", "1 Month": "+4.50%", ...}`). Pure → trivially unit-testable from a saved HTML fixture.
- **Observability:** every scrape logs `scrape_path=httpx|curl-cffi|failed` so the reviewer's environment behaviour is visible in logs.

## 11. Date Strategy

- Spec says: use today, `YYYY-MM-DD` format.
- Practical reality: most calls to Polygon for "today" return `NOT_FOUND` (weekends, holidays, before market close, free-tier delay).
- **Behaviour:** call Polygon with `date.today()` first. On `status: "NOT_FOUND"`, retry with each previous calendar day, up to `POLYGON_DATE_FALLBACK_DAYS` additional attempts (default `7`). Total worst-case calls per request: `1 + POLYGON_DATE_FALLBACK_DAYS` = 8 by default.
- If today plus all 7 prior days return `NOT_FOUND`, return Polygon fields as `None` with a warning (`"no Polygon data available for the last 8 days"`). The window is configurable but unlikely to need changing.
- Documented in the README as a deliberate divergence from the literal spec, with the reason.

## 12. Error Handling Policy — Hybrid

| Failure | HTTP status | Body |
|---|---|---|
| Polygon network/5xx/429 | `502 Bad Gateway` | `{"detail": "Upstream Polygon error: ..."}` |
| Polygon `NOT_FOUND` after 7-day fallback | `200 OK` | Stock with `null` Polygon fields, warning string included |
| Polygon `404` (ticker not found) | `404 Not Found` | `{"detail": "Unknown symbol: {symbol}"}` |
| MarketWatch fails (both clients blocked / parse error) | `200 OK` | Stock with `performance: {}`, warning string included |
| DB read error | `500 Internal Server Error` | `{"detail": "Database error"}` (logged with detail) |
| POST validation error | `422 Unprocessable Entity` | FastAPI default |
| POST success | `201 Created` | `{"message": "..."}` |

Rationale: Polygon is essential (the structured source of truth); MarketWatch is best-effort (a fragile scrape). Treating them with equal strictness would be wrong both ways.

## 13. Configuration

All configurable values come from environment variables via `pydantic-settings`:

| Var | Default | Purpose |
|---|---|---|
| `POLYGON_API_KEY` | (PDF-provided key) | Polygon auth |
| `POLYGON_TIMEOUT_SECONDS` | `10` | Total timeout |
| `POLYGON_DATE_FALLBACK_DAYS` | `7` | Max prior days to try |
| `MARKETWATCH_TIMEOUT_SECONDS` | `15` | Total timeout |
| `CACHE_TTL_POLYGON_SECONDS` | `300` | 5 min |
| `CACHE_TTL_MARKETWATCH_SECONDS` | `600` | 10 min |
| `DATABASE_URL` | `sqlite+aiosqlite:////data/stocks.db` | DB connection string |
| `LOG_LEVEL` | `INFO` | stdlib logging level |

## 14. Docker

- **Base:** `python:3.13-slim`.
- **Multi-stage:** builder installs `uv` and syncs deps into a venv; runtime stage copies the venv and source.
- **Runtime command:** `uvicorn stocks_api.main:app --host 0.0.0.0 --port 8000`.
- `EXPOSE 8000`.
- `VOLUME ["/data"]` declared but optional to mount.
- Image size target: under ~250 MB after `curl-cffi`.
- Verified spec literal: *"one should be able to invoke `docker run` and interact with the API locally on port 8000"* — a plain `docker run -p 8000:8000 stocks-api` satisfies this.

## 15. Testing Strategy

- **Framework:** `pytest`, `pytest-asyncio`, `respx` (httpx mocking), `pytest-cov`.
- **Layout:**
  ```
  tests/
  ├── unit/          # default; fast; no network
  ├── integration/   # @pytest.mark.integration; opt-in; hits real upstreams
  └── fixtures/      # JSON + HTML snapshots
  ```
- **Coverage targets per module:**
  - `models.py` — alias handling, `from` round-trip, validation.
  - `services/polygon.py` — happy path, NOT_FOUND, date fallback exhaustion, 5xx, timeout.
  - `services/marketwatch.py` — fetch chain (httpx success / httpx blocked → curl-cffi success / both fail).
  - `parse_performance_table` — against a real saved HTML fixture for AAPL.
  - `services/stock_service.py` — concurrent gather, partial-failure assembly, warnings population.
  - `persistence/repository.py` — upsert semantics, default-zero read, against `sqlite:///:memory:`.
  - `api/stock.py` — GET happy path, GET with degraded scrape, POST 201 contract, POST 422.
- **Integration tests** (skipped unless `pytest -m integration`):
  - `test_polygon_live.py` — real Polygon call for AAPL with the configured key.
  - `test_marketwatch_live.py` — real scrape of AAPL via both clients; pass if either returns a populated dict.
- **Coverage goal:** ~85% on `src/stocks_api`. Not chasing 100%.

## 16. Tooling & Project Layout

| Concern | Choice |
|---|---|
| Layout | `src/` layout, package `stocks_api/` |
| Dep mgr | `uv` + `pyproject.toml`; `requirements.txt` exported for `pip`-only reviewers |
| Lint + format | `ruff` (one tool) |
| Type checking | `mypy --strict` on `src/` |
| Logging | stdlib `logging`, configured once in `main.py` startup |
| API docs | FastAPI built-in `/docs` (Swagger) + `/redoc` |
| Pre-commit | Out of scope for this assignment |

## 17. README Contents Checklist

The README must include:

1. One-paragraph technical overview.
2. **Run with Docker** (the primary, spec-literal path): `docker build -t stocks-api . && docker run -p 8000:8000 stocks-api`, with the spec sentence quoted to show it's respected.
3. **Run locally** (without Docker): `uv sync && uv run uvicorn stocks_api.main:app --reload --port 8000`. Plus `pip install -r requirements.txt` fallback.
4. **API examples** (curl): GET with one of `AAPL`/`MSFT`/`TSLA`; POST with example body; expected 201 message.
5. **Swagger UI** pointer: `http://localhost:8000/docs`.
6. **Configuration** table — env vars with defaults.
7. **Date strategy note** — tries today, falls back up to 7 prior days; rationale.
8. **Caching note** — outbound calls are cached: Polygon for 5 minutes (default), MarketWatch for 10 minutes (default), to respect Polygon's free-tier 5-req/min limit and reduce scraping load; TTLs configurable via `CACHE_TTL_*` env vars; restart container to bust.
9. **Cache backend pluggability** — in-memory by default; one-line swap to Redis via `aiocache` for multi-instance deploys.
10. **Scraping fallback chain** — primary `httpx`, fallback `curl-cffi` on detected blocking; each request logs which path succeeded.
11. **`curl-cffi` Docker image cost** — adds ~20 MB; conscious trade-off for scraping resilience.
12. **Single-container choice** — quote of the spec line, plus rationale for not introducing Redis as a second service.
13. **Tests** — `uv run pytest` (default = unit); `uv run pytest -m integration` for the live-upstream tests.
14. **`warnings` field** explanation — present whenever a source was degraded; clients should not treat its presence as an error.

## 18. Out of Scope

- Authentication / authorisation (none required by spec).
- Rate limiting on inbound API (none required).
- Multi-user identity for `amount` (the spec models a single anonymous "stock record").
- Alembic migrations (single table, `create_all` is fine).
- CI/CD pipelines.
- Production-grade observability (metrics, tracing) — stdlib logging is sufficient.
- Front-end UI (none required; Swagger UI covers reviewer interaction).

## 19. Open Questions

None at time of writing. All decision points raised during brainstorming were resolved with the user.
