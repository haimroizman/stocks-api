# Stocks REST API Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build a FastAPI-based REST API that exposes `GET /stock/{symbol}` (merging Polygon.io + scraped MarketWatch data) and `POST /stock/{symbol}` (accumulating a per-symbol purchased amount in SQLite), shipped as a single Docker container on port 8000.

**Architecture:** FastAPI + async I/O throughout. The route handlers delegate to a `stock_service` that runs Polygon, MarketWatch, and DB-read calls concurrently via `asyncio.gather`. MarketWatch scraping uses a fallback chain (httpx → curl-cffi) with structural block detection. State persists in SQLite via async SQLAlchemy. External calls are cached in-memory via `aiocache` (Redis-pluggable). Errors follow a hybrid policy: Polygon failures are hard errors; MarketWatch failures degrade to an empty `performance` dict plus a `warnings` array on the response.

**Tech Stack:** Python 3.13, FastAPI, Uvicorn, Pydantic v2, pydantic-settings, SQLAlchemy 2.x async + aiosqlite, httpx, BeautifulSoup4, curl-cffi, aiocache, pytest + pytest-asyncio + respx + pytest-cov, ruff, mypy, uv, Docker.

**Reference spec:** `docs/superpowers/specs/2026-05-25-stocks-rest-api-design.md`

---

## File Map

```
StockProject/
├── pyproject.toml                              # uv-managed, all tooling config
├── .python-version                             # 3.13
├── .gitignore                                  # (exists)
├── .dockerignore
├── Dockerfile
├── README.md
├── docs/superpowers/specs/2026-05-25-stocks-rest-api-design.md   # (exists)
├── docs/superpowers/plans/2026-05-25-stocks-rest-api-implementation.md  # (this file)
├── src/stocks_api/
│   ├── __init__.py
│   ├── main.py                                 # FastAPI app, startup, router wiring
│   ├── config.py                               # pydantic-settings Settings
│   ├── models.py                               # Stock Pydantic model + PostBody + response wrappers
│   ├── cache.py                                # aiocache configuration
│   ├── api/
│   │   ├── __init__.py
│   │   └── stock.py                            # GET + POST /stock/{symbol}
│   ├── services/
│   │   ├── __init__.py
│   │   ├── polygon.py                          # Polygon client + date-fallback
│   │   ├── marketwatch.py                      # Scraper: fetch chain + pure parser
│   │   └── stock_service.py                    # Orchestrator: gather + assemble
│   └── persistence/
│       ├── __init__.py
│       ├── db.py                               # SQLAlchemy engine, session factory, Base
│       └── repository.py                       # get_amount, add_amount
└── tests/
    ├── __init__.py
    ├── conftest.py                             # shared fixtures: in-memory DB, async client
    ├── unit/
    │   ├── __init__.py
    │   ├── test_models.py
    │   ├── test_repository.py
    │   ├── test_polygon.py
    │   ├── test_marketwatch_parser.py
    │   ├── test_marketwatch_fetch.py
    │   ├── test_stock_service.py
    │   └── test_api_routes.py
    ├── integration/
    │   ├── __init__.py
    │   ├── test_polygon_live.py
    │   └── test_marketwatch_live.py
    └── fixtures/
        ├── polygon_aapl.json
        └── marketwatch_aapl.html
```

---

## Task 1: Project Scaffolding & Hello-World Server

**Files:**
- Create: `pyproject.toml`
- Create: `.python-version`
- Create: `src/stocks_api/__init__.py`
- Create: `src/stocks_api/main.py`
- Create: `tests/__init__.py`
- Create: `tests/conftest.py`

- [ ] **Step 1: Verify `uv` is installed**

Run: `uv --version`
Expected: prints a version like `uv 0.5.x` or newer. If missing, install with `curl -LsSf https://astral.sh/uv/install.sh | sh`.

- [ ] **Step 2: Create `.python-version`**

```
3.13
```

- [ ] **Step 3: Create `pyproject.toml`**

```toml
[project]
name = "stocks-api"
version = "0.1.0"
description = "Stocks REST API — CIAL D&B take-home assignment"
requires-python = ">=3.13"
dependencies = [
    "fastapi>=0.115",
    "uvicorn[standard]>=0.32",
    "pydantic>=2.9",
    "pydantic-settings>=2.6",
    "httpx>=0.28",
    "beautifulsoup4>=4.12",
    "curl-cffi>=0.7",
    "sqlalchemy[asyncio]>=2.0",
    "aiosqlite>=0.20",
    "aiocache>=0.12",
]

[dependency-groups]
dev = [
    "pytest>=8",
    "pytest-asyncio>=0.24",
    "pytest-cov>=6",
    "respx>=0.21",
    "ruff>=0.8",
    "mypy>=1.13",
    "types-beautifulsoup4",
]

[build-system]
requires = ["hatchling"]
build-backend = "hatchling.build"

[tool.hatch.build.targets.wheel]
packages = ["src/stocks_api"]

[tool.pytest.ini_options]
asyncio_mode = "auto"
testpaths = ["tests"]
markers = [
    "integration: hits real upstream services (Polygon, MarketWatch); opt-in via `-m integration`",
]
addopts = "-m 'not integration'"

[tool.ruff]
line-length = 100
src = ["src", "tests"]

[tool.ruff.lint]
select = ["E", "F", "I", "B", "UP", "SIM", "RUF"]

[tool.mypy]
python_version = "3.13"
strict = true
packages = ["stocks_api"]
mypy_path = "src"
```

- [ ] **Step 4: Sync dependencies**

Run: `uv sync`
Expected: creates `.venv/`, installs all dependencies, generates `uv.lock`.

- [ ] **Step 5: Create `src/stocks_api/__init__.py`**

```python
"""Stocks REST API — CIAL D&B take-home assignment."""

__version__ = "0.1.0"
```

- [ ] **Step 6: Create `src/stocks_api/main.py` with a health endpoint**

```python
"""FastAPI application entry point."""

from fastapi import FastAPI


def create_app() -> FastAPI:
    """Application factory — kept separate from module-level `app` for testability."""
    application = FastAPI(
        title="Stocks REST API",
        version="0.1.0",
        description="CIAL D&B Python backend assignment.",
    )

    @application.get("/health")
    async def health() -> dict[str, str]:
        return {"status": "ok"}

    return application


app = create_app()
```

- [ ] **Step 7: Create `tests/__init__.py` and `tests/conftest.py`**

`tests/__init__.py`:
```python
```

`tests/conftest.py`:
```python
"""Shared pytest fixtures."""

import pytest
from httpx import ASGITransport, AsyncClient

from stocks_api.main import create_app


@pytest.fixture
async def client() -> AsyncClient:
    """Async HTTP client bound to the FastAPI app via ASGI transport (no network)."""
    app = create_app()
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://testserver") as ac:
        yield ac
```

- [ ] **Step 8: Write a failing test for `/health`**

Create `tests/unit/__init__.py` (empty) and `tests/unit/test_health.py`:
```python
from httpx import AsyncClient


async def test_health_returns_ok(client: AsyncClient) -> None:
    response = await client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
```

- [ ] **Step 9: Run the test**

Run: `uv run pytest tests/unit/test_health.py -v`
Expected: PASS.

- [ ] **Step 10: Start the server locally and confirm**

Run (in a separate terminal): `uv run uvicorn stocks_api.main:app --port 8000`
Then run: `curl -s http://localhost:8000/health`
Expected: `{"status":"ok"}`
Then kill the server (Ctrl-C).

- [ ] **Step 11: Commit**

```bash
git add pyproject.toml uv.lock .python-version src/ tests/
git commit -m "chore: scaffold FastAPI project with uv and health endpoint"
```

---

## Task 2: Configuration Module

**Files:**
- Create: `src/stocks_api/config.py`
- Create: `tests/unit/test_config.py`

- [ ] **Step 1: Write the failing test**

`tests/unit/test_config.py`:
```python
import os
from unittest.mock import patch

from stocks_api.config import Settings


def test_settings_defaults_use_pdf_polygon_key() -> None:
    """When no env var is set, fall back to the PDF-provided Polygon key."""
    with patch.dict(os.environ, {}, clear=True):
        settings = Settings()
    assert settings.polygon_api_key == "bs1n5Vdqoi_NOvmCZ_85rrcvtFnYN3vm"
    assert settings.polygon_date_fallback_days == 7
    assert settings.cache_ttl_polygon_seconds == 300
    assert settings.cache_ttl_marketwatch_seconds == 600


def test_settings_env_var_overrides() -> None:
    with patch.dict(os.environ, {"POLYGON_API_KEY": "test-key-123"}, clear=True):
        settings = Settings()
    assert settings.polygon_api_key == "test-key-123"
```

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest tests/unit/test_config.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'stocks_api.config'`.

- [ ] **Step 3: Implement `config.py`**

```python
"""Application configuration via environment variables."""

from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """All configurable values. Loaded from env vars; defaults shown."""

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    polygon_api_key: str = Field(
        default="bs1n5Vdqoi_NOvmCZ_85rrcvtFnYN3vm",
        description="Polygon.io API key. Default is the key provided in the assignment PDF.",
    )
    polygon_timeout_seconds: float = 10.0
    polygon_date_fallback_days: int = 7

    marketwatch_timeout_seconds: float = 15.0

    cache_ttl_polygon_seconds: int = 300
    cache_ttl_marketwatch_seconds: int = 600

    database_url: str = "sqlite+aiosqlite:////data/stocks.db"
    log_level: str = "INFO"


@lru_cache
def get_settings() -> Settings:
    """Singleton accessor used by route dependencies."""
    return Settings()
```

- [ ] **Step 4: Run test to verify it passes**

Run: `uv run pytest tests/unit/test_config.py -v`
Expected: PASS (both tests).

- [ ] **Step 5: Commit**

```bash
git add src/stocks_api/config.py tests/unit/test_config.py
git commit -m "feat: add Settings with env-var configuration"
```

---

## Task 3: Database Layer & Repository

**Files:**
- Create: `src/stocks_api/persistence/__init__.py`
- Create: `src/stocks_api/persistence/db.py`
- Create: `src/stocks_api/persistence/repository.py`
- Create: `tests/unit/test_repository.py`

- [ ] **Step 1: Create `src/stocks_api/persistence/__init__.py`** (empty file)

- [ ] **Step 2: Create `src/stocks_api/persistence/db.py`**

```python
"""Async SQLAlchemy engine, session factory, and ORM Base."""

from collections.abc import AsyncIterator

from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    """Declarative base for ORM models."""


class StockHolding(Base):
    __tablename__ = "stock_holdings"

    symbol: Mapped[str] = mapped_column(primary_key=True)
    amount: Mapped[int] = mapped_column(default=0, nullable=False)


def make_engine(database_url: str) -> AsyncEngine:
    return create_async_engine(database_url, echo=False, future=True)


def make_session_factory(engine: AsyncEngine) -> async_sessionmaker[AsyncSession]:
    return async_sessionmaker(engine, expire_on_commit=False)


async def create_schema(engine: AsyncEngine) -> None:
    """Create tables — called once at app startup."""
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)


async def session_dependency(
    factory: async_sessionmaker[AsyncSession],
) -> AsyncIterator[AsyncSession]:
    """FastAPI dependency yielding a transactional session."""
    async with factory() as session:
        yield session
```

- [ ] **Step 3: Write the failing test for the repository**

`tests/unit/test_repository.py`:
```python
import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from stocks_api.persistence.db import create_schema, make_engine, make_session_factory
from stocks_api.persistence.repository import StockHoldingsRepository


@pytest.fixture
async def session() -> AsyncSession:
    engine = make_engine("sqlite+aiosqlite:///:memory:")
    await create_schema(engine)
    factory = make_session_factory(engine)
    async with factory() as s:
        yield s
    await engine.dispose()


async def test_get_amount_returns_zero_for_unknown_symbol(session: AsyncSession) -> None:
    repo = StockHoldingsRepository(session)
    assert await repo.get_amount("AAPL") == 0


async def test_add_amount_creates_row(session: AsyncSession) -> None:
    repo = StockHoldingsRepository(session)
    total = await repo.add_amount("AAPL", 5)
    assert total == 5
    assert await repo.get_amount("AAPL") == 5


async def test_add_amount_accumulates(session: AsyncSession) -> None:
    repo = StockHoldingsRepository(session)
    await repo.add_amount("AAPL", 3)
    total = await repo.add_amount("AAPL", 4)
    assert total == 7


async def test_amounts_are_per_symbol(session: AsyncSession) -> None:
    repo = StockHoldingsRepository(session)
    await repo.add_amount("AAPL", 2)
    await repo.add_amount("MSFT", 9)
    assert await repo.get_amount("AAPL") == 2
    assert await repo.get_amount("MSFT") == 9
```

- [ ] **Step 4: Run test to verify it fails**

Run: `uv run pytest tests/unit/test_repository.py -v`
Expected: FAIL with `ModuleNotFoundError: stocks_api.persistence.repository`.

- [ ] **Step 5: Implement the repository**

`src/stocks_api/persistence/repository.py`:
```python
"""Repository for `stock_holdings` — single source of SQL for this table."""

from sqlalchemy import select
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.ext.asyncio import AsyncSession

from stocks_api.persistence.db import StockHolding


class StockHoldingsRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get_amount(self, symbol: str) -> int:
        result = await self._session.execute(
            select(StockHolding.amount).where(StockHolding.symbol == symbol)
        )
        amount = result.scalar_one_or_none()
        return amount if amount is not None else 0

    async def add_amount(self, symbol: str, delta: int) -> int:
        """Upsert: insert row with `delta` or add `delta` to existing amount. Returns new total."""
        stmt = sqlite_insert(StockHolding).values(symbol=symbol, amount=delta)
        stmt = stmt.on_conflict_do_update(
            index_elements=[StockHolding.symbol],
            set_={"amount": StockHolding.amount + delta},
        )
        await self._session.execute(stmt)
        await self._session.commit()
        return await self.get_amount(symbol)
```

- [ ] **Step 6: Run test to verify it passes**

Run: `uv run pytest tests/unit/test_repository.py -v`
Expected: PASS (all 4 tests).

- [ ] **Step 7: Commit**

```bash
git add src/stocks_api/persistence/ tests/unit/test_repository.py
git commit -m "feat: add async SQLAlchemy persistence with StockHoldingsRepository"
```

---

## Task 4: Stock Pydantic Model

**Files:**
- Create: `src/stocks_api/models.py`
- Create: `tests/unit/test_models.py`

- [ ] **Step 1: Write the failing test**

`tests/unit/test_models.py`:
```python
from stocks_api.models import PostAmountBody, Stock


def test_stock_uses_from_alias_in_json() -> None:
    """`from` is reserved in Python — must be aliased on the model but appear as 'from' in JSON."""
    stock = Stock(
        symbol="AAPL",
        from_="2023-01-09",
        open=130.465,
        close=130.15,
        high=133.41,
        low=129.89,
        afterHours=129.85,
        preMarket=129.6,
        status="OK",
        volume=70790813,
        performance={"5 Day": "-1.23%"},
        amount=5,
    )
    payload = stock.model_dump(by_alias=True)
    assert payload["from"] == "2023-01-09"
    assert "from_" not in payload


def test_stock_can_be_built_with_alias_input() -> None:
    """Polygon's response uses 'from' — model must accept that key directly."""
    polygon_payload = {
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
    stock = Stock(**polygon_payload, performance={}, amount=0)
    assert stock.from_ == "2023-01-09"


def test_stock_defaults_amount_to_zero() -> None:
    stock = Stock(symbol="AAPL")
    assert stock.amount == 0
    assert stock.performance == {}
    assert stock.warnings == []
    assert stock.open is None


def test_post_body_rejects_negative_amount() -> None:
    import pytest
    from pydantic import ValidationError

    with pytest.raises(ValidationError):
        PostAmountBody(amount=-1)


def test_post_body_accepts_zero_and_positive() -> None:
    assert PostAmountBody(amount=0).amount == 0
    assert PostAmountBody(amount=5).amount == 5
```

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest tests/unit/test_models.py -v`
Expected: FAIL with `ModuleNotFoundError`.

- [ ] **Step 3: Implement the models**

`src/stocks_api/models.py`:
```python
"""Pydantic models for the Stocks API."""

from pydantic import BaseModel, ConfigDict, Field


class Stock(BaseModel):
    """Stock resource as defined in the assignment.

    Field types match the assignment spec. Polygon-sourced fields are
    Optional to support the hybrid error policy (Polygon failure -> nulls + warning).
    The `from` keyword is aliased because it is reserved in Python.
    """

    model_config = ConfigDict(populate_by_name=True)

    symbol: str
    from_: str | None = Field(default=None, alias="from")
    open: float | None = None
    high: float | None = None
    low: float | None = None
    close: float | None = None
    afterHours: float | None = None
    preMarket: float | None = None
    status: str | None = None
    volume: int | None = None
    performance: dict[str, str] = Field(default_factory=dict)
    amount: int = 0
    warnings: list[str] = Field(default_factory=list)


class PostAmountBody(BaseModel):
    """Request body for POST /stock/{symbol}."""

    amount: int = Field(ge=0, description="Units to add (must be >= 0).")


class PostAmountResponse(BaseModel):
    message: str
```

- [ ] **Step 4: Run test to verify it passes**

Run: `uv run pytest tests/unit/test_models.py -v`
Expected: PASS (all 5 tests).

- [ ] **Step 5: Commit**

```bash
git add src/stocks_api/models.py tests/unit/test_models.py
git commit -m "feat: add Stock Pydantic model with from-alias and warnings field"
```

---

## Task 5: Polygon Client — Happy Path

**Files:**
- Create: `src/stocks_api/services/__init__.py`
- Create: `src/stocks_api/services/polygon.py`
- Create: `tests/fixtures/polygon_aapl.json`
- Create: `tests/unit/test_polygon.py`

- [ ] **Step 1: Create `src/stocks_api/services/__init__.py`** (empty file)

- [ ] **Step 2: Create the Polygon JSON fixture**

`tests/fixtures/polygon_aapl.json` — copy verbatim from the assignment PDF:
```json
{
    "status": "OK",
    "from": "2023-01-09",
    "symbol": "AAPL",
    "open": 130.465,
    "high": 133.41,
    "low": 129.89,
    "close": 130.15,
    "volume": 70790813,
    "afterHours": 129.85,
    "preMarket": 129.6
}
```

- [ ] **Step 3: Write the failing happy-path test**

`tests/fixtures/__init__.py`: (empty file, also create)

`tests/unit/test_polygon.py`:
```python
import json
from datetime import date
from pathlib import Path

import httpx
import pytest
import respx

from stocks_api.services.polygon import PolygonClient, PolygonNotFound, PolygonUpstreamError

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
```

- [ ] **Step 4: Run test to verify it fails**

Run: `uv run pytest tests/unit/test_polygon.py -v`
Expected: FAIL with `ModuleNotFoundError`.

- [ ] **Step 5: Implement the core Polygon client**

`src/stocks_api/services/polygon.py`:
```python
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
```

- [ ] **Step 6: Run test to verify it passes**

Run: `uv run pytest tests/unit/test_polygon.py -v`
Expected: PASS (both tests).

- [ ] **Step 7: Commit**

```bash
git add src/stocks_api/services/ tests/fixtures/polygon_aapl.json tests/unit/test_polygon.py
git commit -m "feat: add Polygon client with happy-path fetch and error taxonomy"
```

---

## Task 6: Polygon Date-Fallback Logic

**Files:**
- Modify: `src/stocks_api/services/polygon.py`
- Modify: `tests/unit/test_polygon.py`

- [ ] **Step 1: Add failing tests for fallback behaviour**

Append to `tests/unit/test_polygon.py`:
```python
from datetime import timedelta


@respx.mock
async def test_fetch_daily_with_fallback_uses_today_when_available() -> None:
    today = date(2024, 6, 17)  # arbitrary Monday
    respx.get(f"https://api.polygon.io/v1/open-close/AAPL/{today}").mock(
        return_value=httpx.Response(200, json=FIXTURE)
    )
    client = PolygonClient(api_key="k", timeout_seconds=5)
    result = await client.fetch_daily_with_fallback("AAPL", today, fallback_days=3)
    assert result["status"] == "OK"
    await client.aclose()


@respx.mock
async def test_fetch_daily_with_fallback_walks_back_on_not_found() -> None:
    today = date(2024, 6, 17)
    not_found_body = {"status": "NOT_FOUND"}
    respx.get(f"https://api.polygon.io/v1/open-close/AAPL/{today}").mock(
        return_value=httpx.Response(200, json=not_found_body)
    )
    respx.get(f"https://api.polygon.io/v1/open-close/AAPL/{today - timedelta(days=1)}").mock(
        return_value=httpx.Response(200, json=not_found_body)
    )
    respx.get(f"https://api.polygon.io/v1/open-close/AAPL/{today - timedelta(days=2)}").mock(
        return_value=httpx.Response(200, json=FIXTURE)
    )
    client = PolygonClient(api_key="k", timeout_seconds=5)
    result = await client.fetch_daily_with_fallback("AAPL", today, fallback_days=7)
    assert result["status"] == "OK"
    await client.aclose()


@respx.mock
async def test_fetch_daily_with_fallback_raises_when_window_exhausted() -> None:
    today = date(2024, 6, 17)
    not_found_body = {"status": "NOT_FOUND"}
    for delta in range(0, 4):  # today + 3 prior = 4 calls
        respx.get(
            f"https://api.polygon.io/v1/open-close/AAPL/{today - timedelta(days=delta)}"
        ).mock(return_value=httpx.Response(200, json=not_found_body))
    client = PolygonClient(api_key="k", timeout_seconds=5)
    with pytest.raises(PolygonNotFound):
        await client.fetch_daily_with_fallback("AAPL", today, fallback_days=3)
    await client.aclose()


@respx.mock
async def test_fetch_daily_with_fallback_propagates_upstream_error() -> None:
    today = date(2024, 6, 17)
    respx.get(f"https://api.polygon.io/v1/open-close/AAPL/{today}").mock(
        return_value=httpx.Response(503)
    )
    client = PolygonClient(api_key="k", timeout_seconds=5)
    with pytest.raises(PolygonUpstreamError):
        await client.fetch_daily_with_fallback("AAPL", today, fallback_days=3)
    await client.aclose()
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `uv run pytest tests/unit/test_polygon.py -v`
Expected: FAIL with `AttributeError: 'PolygonClient' object has no attribute 'fetch_daily_with_fallback'`.

- [ ] **Step 3: Add the fallback method to `PolygonClient`**

In `src/stocks_api/services/polygon.py`, add this method to the class (inside, after `fetch_daily`):
```python
    async def fetch_daily_with_fallback(
        self, symbol: str, start_date: date, fallback_days: int
    ) -> dict[str, Any]:
        """Try `start_date` then each prior calendar day up to `fallback_days` more attempts.

        Total worst-case calls: 1 + fallback_days. Raises PolygonNotFound if every
        attempt returns NOT_FOUND; propagates PolygonUpstreamError immediately.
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
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `uv run pytest tests/unit/test_polygon.py -v`
Expected: PASS (all 6 tests).

- [ ] **Step 5: Commit**

```bash
git add src/stocks_api/services/polygon.py tests/unit/test_polygon.py
git commit -m "feat: add Polygon date-fallback loop (today + N prior days)"
```

---

## Task 7: MarketWatch HTML Parser

**Files:**
- Create: `tests/fixtures/marketwatch_aapl.html`
- Create: `tests/unit/test_marketwatch_parser.py`
- Create: `src/stocks_api/services/marketwatch.py` (parser only at this stage)

- [ ] **Step 1: Fetch and save a real MarketWatch HTML fixture**

Run:
```bash
curl -s -A "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36" \
  -H "Accept: text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8" \
  -H "Accept-Language: en-US,en;q=0.9" \
  "https://www.marketwatch.com/investing/stock/aapl" \
  -o tests/fixtures/marketwatch_aapl.html
```

Verify the file contains a real page (look for `PERFORMANCE` somewhere):
```bash
grep -c "PERFORMANCE\|Performance" tests/fixtures/marketwatch_aapl.html
```
Expected: a number greater than 0. If it's 0, the curl was challenged — re-run from a different network or proceed and the fetch tests in Task 9 will catch it.

- [ ] **Step 2: Inspect the page structure to confirm the table shape**

Open the file and search for the `Performance` heading. The table typically has rows with labels like `5 Day`, `1 Month`, `3 Month`, `YTD`, `1 Year` and percentage values like `-1.23%` or `4.50%`. Note the surrounding HTML — the parser will key off of it. Common pattern: a `<div class="element element--table performance">` containing `<table>` with `<tbody><tr><td class="table__cell">Label</td><td class="table__cell">Value</td></tr>...</tbody>`.

- [ ] **Step 3: Write the failing parser test**

`tests/unit/test_marketwatch_parser.py`:
```python
from pathlib import Path

from stocks_api.services.marketwatch import parse_performance_table

FIXTURE_HTML = (
    Path(__file__).parent.parent / "fixtures" / "marketwatch_aapl.html"
).read_text(encoding="utf-8")


def test_parse_performance_returns_non_empty_dict() -> None:
    result = parse_performance_table(FIXTURE_HTML)
    assert isinstance(result, dict)
    assert len(result) > 0


def test_parse_performance_keys_look_like_time_periods() -> None:
    result = parse_performance_table(FIXTURE_HTML)
    # At least one of the expected MarketWatch period labels should be present.
    expected_labels = {"5 Day", "1 Month", "3 Month", "YTD", "1 Year"}
    assert expected_labels & set(result.keys()), (
        f"None of {expected_labels} present in {list(result.keys())}"
    )


def test_parse_performance_values_look_like_percentages() -> None:
    result = parse_performance_table(FIXTURE_HTML)
    for value in result.values():
        assert "%" in value, f"Expected '%' in value, got {value!r}"


def test_parse_performance_on_blocked_page_returns_empty_dict() -> None:
    blocked_html = "<html><body>Access denied (Akamai challenge)</body></html>"
    assert parse_performance_table(blocked_html) == {}
```

- [ ] **Step 4: Run tests to verify they fail**

Run: `uv run pytest tests/unit/test_marketwatch_parser.py -v`
Expected: FAIL with `ModuleNotFoundError`.

- [ ] **Step 5: Implement the parser**

`src/stocks_api/services/marketwatch.py`:
```python
"""MarketWatch performance scraper: pure HTML parser + (later) fetch chain."""

from bs4 import BeautifulSoup, Tag


def parse_performance_table(html: str) -> dict[str, str]:
    """Extract the PERFORMANCE table from a MarketWatch stock page.

    Returns a `{label: value}` dict like `{"5 Day": "-1.23%", "1 Month": "+4.50%"}`.
    Returns an empty dict when the expected structure is absent (likely a blocked /
    challenged response, or a page format change).
    """
    soup = BeautifulSoup(html, "html.parser")

    # Locate the performance section. MarketWatch wraps it in a div with
    # 'performance' in its class. Fall back to searching for the heading text.
    perf_container = soup.find(
        "div", class_=lambda c: c is not None and "performance" in c.lower()
    )
    if perf_container is None:
        heading = soup.find(
            lambda tag: tag.name in ("h2", "h3", "header")
            and tag.get_text(strip=True).lower() == "performance"
        )
        if heading is None:
            return {}
        perf_container = heading.find_parent(["div", "section"])
        if perf_container is None:
            return {}

    table = perf_container.find("table") if isinstance(perf_container, Tag) else None
    if table is None:
        return {}

    result: dict[str, str] = {}
    for row in table.find_all("tr"):
        cells = row.find_all(["td", "th"])
        if len(cells) < 2:
            continue
        label = cells[0].get_text(strip=True)
        value = cells[-1].get_text(strip=True)
        if label and value:
            result[label] = value
    return result
```

- [ ] **Step 6: Run tests to verify they pass**

Run: `uv run pytest tests/unit/test_marketwatch_parser.py -v`
Expected: PASS (all 4 tests). If the first three fail because the saved fixture doesn't have the expected structure, inspect the HTML directly and adjust the selector logic — the parser is allowed to know the page's actual structure.

- [ ] **Step 7: Commit**

```bash
git add src/stocks_api/services/marketwatch.py tests/fixtures/marketwatch_aapl.html tests/unit/test_marketwatch_parser.py
git commit -m "feat: add MarketWatch performance-table parser with real-page fixture"
```

---

## Task 8: MarketWatch Fetch Chain (httpx primary)

**Files:**
- Modify: `src/stocks_api/services/marketwatch.py`
- Create: `tests/unit/test_marketwatch_fetch.py`

- [ ] **Step 1: Write the failing tests for the httpx fetch path**

`tests/unit/test_marketwatch_fetch.py`:
```python
from pathlib import Path

import httpx
import pytest
import respx

from stocks_api.services.marketwatch import (
    MarketWatchClient,
    ScrapeBlockedError,
)

FIXTURE_HTML = (
    Path(__file__).parent.parent / "fixtures" / "marketwatch_aapl.html"
).read_text(encoding="utf-8")


@respx.mock
async def test_fetch_performance_returns_dict_on_httpx_success() -> None:
    respx.get("https://www.marketwatch.com/investing/stock/aapl").mock(
        return_value=httpx.Response(200, text=FIXTURE_HTML)
    )
    client = MarketWatchClient(timeout_seconds=5)
    result = await client.fetch_performance("AAPL")
    assert isinstance(result, dict)
    assert len(result) > 0
    await client.aclose()


@respx.mock
async def test_fetch_performance_normalises_symbol_to_lowercase_url() -> None:
    route = respx.get("https://www.marketwatch.com/investing/stock/aapl").mock(
        return_value=httpx.Response(200, text=FIXTURE_HTML)
    )
    client = MarketWatchClient(timeout_seconds=5)
    await client.fetch_performance("AAPL")  # uppercase input
    assert route.called  # confirms lowercase URL was hit
    await client.aclose()


@respx.mock
async def test_fetch_performance_treats_challenge_page_as_blocked(monkeypatch) -> None:
    # 200 OK but HTML doesn't contain the performance structure -> blocked.
    respx.get("https://www.marketwatch.com/investing/stock/aapl").mock(
        return_value=httpx.Response(200, text="<html><body>Just a moment...</body></html>")
    )
    # Patch the curl-cffi fallback so it ALSO returns a challenge — both paths fail.
    async def _fake_curl(self, url: str) -> str:  # noqa: ANN001
        return "<html><body>Challenge</body></html>"

    monkeypatch.setattr(MarketWatchClient, "_fetch_with_curl_cffi", _fake_curl)

    client = MarketWatchClient(timeout_seconds=5)
    with pytest.raises(ScrapeBlockedError):
        await client.fetch_performance("AAPL")
    await client.aclose()
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `uv run pytest tests/unit/test_marketwatch_fetch.py -v`
Expected: FAIL with `ImportError: cannot import name 'MarketWatchClient' from 'stocks_api.services.marketwatch'`.

- [ ] **Step 3: Add the fetch chain to `marketwatch.py`**

Append to `src/stocks_api/services/marketwatch.py`:
```python
import asyncio
import logging

import httpx

_LOGGER = logging.getLogger(__name__)

_USER_AGENT = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
)
_DEFAULT_HEADERS = {
    "User-Agent": _USER_AGENT,
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9",
}


class ScrapeBlockedError(Exception):
    """Both fetch attempts (httpx and curl-cffi) failed to return a parseable page."""


class MarketWatchClient:
    """Fetches the MarketWatch stock page using httpx, with curl-cffi as a fallback.

    The chain logs `scrape_path=httpx|curl-cffi|failed` for every request so behaviour
    in different environments (reviewer's machine vs. ours) is observable.
    """

    def __init__(self, timeout_seconds: float = 15.0) -> None:
        self._timeout = timeout_seconds
        self._httpx = httpx.AsyncClient(timeout=timeout_seconds, headers=_DEFAULT_HEADERS)

    async def aclose(self) -> None:
        await self._httpx.aclose()

    async def fetch_performance(self, symbol: str) -> dict[str, str]:
        url = f"https://www.marketwatch.com/investing/stock/{symbol.lower()}"

        # 1) Primary: httpx
        try:
            response = await self._httpx.get(url)
            if response.status_code == 200:
                parsed = parse_performance_table(response.text)
                if parsed:
                    _LOGGER.info("marketwatch_fetch symbol=%s scrape_path=httpx", symbol)
                    return parsed
        except httpx.HTTPError as exc:
            _LOGGER.warning("marketwatch_fetch httpx error symbol=%s err=%s", symbol, exc)

        # 2) Fallback: curl-cffi
        try:
            html = await self._fetch_with_curl_cffi(url)
            parsed = parse_performance_table(html)
            if parsed:
                _LOGGER.info("marketwatch_fetch symbol=%s scrape_path=curl-cffi", symbol)
                return parsed
        except Exception as exc:
            _LOGGER.warning("marketwatch_fetch curl-cffi error symbol=%s err=%s", symbol, exc)

        _LOGGER.warning("marketwatch_fetch symbol=%s scrape_path=failed", symbol)
        raise ScrapeBlockedError(f"Could not scrape MarketWatch for {symbol}")

    async def _fetch_with_curl_cffi(self, url: str) -> str:
        """Fallback fetch using curl-cffi to defeat TLS/JA3 fingerprint blocks.

        curl-cffi's async interface is `AsyncSession`. We run it inside the async
        event loop directly.
        """
        from curl_cffi.requests import AsyncSession

        async with AsyncSession() as session:
            response = await session.get(
                url, headers=_DEFAULT_HEADERS, impersonate="chrome120", timeout=self._timeout
            )
            return str(response.text)
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `uv run pytest tests/unit/test_marketwatch_fetch.py -v`
Expected: PASS (all 3 tests).

- [ ] **Step 5: Commit**

```bash
git add src/stocks_api/services/marketwatch.py tests/unit/test_marketwatch_fetch.py
git commit -m "feat: add MarketWatch fetch chain (httpx primary, curl-cffi fallback)"
```

---

## Task 9: Cache Layer

**Files:**
- Create: `src/stocks_api/cache.py`
- Create: `tests/unit/test_cache.py`

- [ ] **Step 1: Write the failing test**

`tests/unit/test_cache.py`:
```python
import asyncio

from stocks_api.cache import get_cache


async def test_get_cache_returns_singleton_in_memory_cache() -> None:
    cache_a = get_cache()
    cache_b = get_cache()
    assert cache_a is cache_b


async def test_cache_set_and_get_round_trip() -> None:
    cache = get_cache()
    await cache.set("test:k1", {"hello": "world"}, ttl=60)
    assert await cache.get("test:k1") == {"hello": "world"}
    await cache.delete("test:k1")


async def test_cache_returns_none_for_missing_key() -> None:
    cache = get_cache()
    assert await cache.get("test:missing-key-xyz") is None
```

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest tests/unit/test_cache.py -v`
Expected: FAIL with `ModuleNotFoundError`.

- [ ] **Step 3: Implement the cache module**

`src/stocks_api/cache.py`:
```python
"""Process-local in-memory cache for outbound HTTP calls.

The backend is `aiocache.SimpleMemoryCache` — swap for `RedisCache` in a
multi-instance deployment by changing this module only.
"""

from functools import lru_cache

from aiocache import BaseCache, SimpleMemoryCache


@lru_cache
def get_cache() -> BaseCache:
    return SimpleMemoryCache()
```

- [ ] **Step 4: Run test to verify it passes**

Run: `uv run pytest tests/unit/test_cache.py -v`
Expected: PASS (all 3 tests).

- [ ] **Step 5: Commit**

```bash
git add src/stocks_api/cache.py tests/unit/test_cache.py
git commit -m "feat: add aiocache-based singleton cache (in-memory; Redis-pluggable)"
```

---

## Task 10: Stock Service Orchestration

**Files:**
- Create: `src/stocks_api/services/stock_service.py`
- Create: `tests/unit/test_stock_service.py`

- [ ] **Step 1: Write the failing tests**

`tests/unit/test_stock_service.py`:
```python
from datetime import date
from unittest.mock import AsyncMock

import pytest

from stocks_api.services.marketwatch import ScrapeBlockedError
from stocks_api.services.polygon import PolygonNotFound, PolygonUpstreamError
from stocks_api.services.stock_service import StockService

POLYGON_OK = {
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
    polygon_result=POLYGON_OK,
    polygon_exc: Exception | None = None,
    marketwatch_result: dict | None = None,
    marketwatch_exc: Exception | None = None,
    amount: int = 0,
):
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

    return StockService(
        polygon=polygon, marketwatch=marketwatch, repository=repo, fallback_days=7
    )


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


async def test_symbol_is_uppercased_before_calls() -> None:
    service = _make_service()
    await service.get_stock("aapl")
    service._polygon.fetch_daily_with_fallback.assert_awaited_once()
    args, _ = service._polygon.fetch_daily_with_fallback.call_args
    assert args[0] == "AAPL"
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `uv run pytest tests/unit/test_stock_service.py -v`
Expected: FAIL with `ModuleNotFoundError`.

- [ ] **Step 3: Implement the service**

`src/stocks_api/services/stock_service.py`:
```python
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

        # Polygon errors: NOT_FOUND degrades, UpstreamError propagates.
        warnings: list[str] = []
        polygon_data: dict[str, Any] = {}
        if isinstance(polygon_payload, PolygonUpstreamError):
            raise polygon_payload
        if isinstance(polygon_payload, PolygonNotFound):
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
```

Note: the unpacking above uses `**{"from": ...}` which requires `populate_by_name=True` and a `from` alias on the model — both already in place from Task 4.

- [ ] **Step 4: Run tests to verify they pass**

Run: `uv run pytest tests/unit/test_stock_service.py -v`
Expected: PASS (all 5 tests).

- [ ] **Step 5: Commit**

```bash
git add src/stocks_api/services/stock_service.py tests/unit/test_stock_service.py
git commit -m "feat: add StockService orchestrator with hybrid error policy"
```

---

## Task 11: Cache-Wrap Polygon and MarketWatch Clients

**Files:**
- Modify: `src/stocks_api/services/polygon.py`
- Modify: `src/stocks_api/services/marketwatch.py`
- Modify: `tests/unit/test_polygon.py` (add cache-hit test)
- Modify: `tests/unit/test_marketwatch_fetch.py` (add cache-hit test)

- [ ] **Step 1: Add a cache-hit test for Polygon**

Append to `tests/unit/test_polygon.py`:
```python
@respx.mock
async def test_fetch_daily_uses_cache_on_repeat_call() -> None:
    from aiocache import SimpleMemoryCache

    today = date(2024, 6, 17)
    route = respx.get(f"https://api.polygon.io/v1/open-close/AAPL/{today}").mock(
        return_value=httpx.Response(200, json=FIXTURE)
    )
    cache = SimpleMemoryCache()
    client = PolygonClient(api_key="k", timeout_seconds=5, cache=cache, cache_ttl=60)
    await client.fetch_daily("AAPL", today)
    await client.fetch_daily("AAPL", today)  # should be cached
    assert route.call_count == 1
    await client.aclose()
```

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest tests/unit/test_polygon.py::test_fetch_daily_uses_cache_on_repeat_call -v`
Expected: FAIL — `PolygonClient.__init__` doesn't accept `cache` or `cache_ttl`.

- [ ] **Step 3: Wire the cache into `PolygonClient`**

In `src/stocks_api/services/polygon.py`, update the imports and the class:
```python
from aiocache import BaseCache
```

Update `__init__` and `fetch_daily`:
```python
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

    async def fetch_daily(self, symbol: str, on_date: date) -> dict[str, Any]:
        cache_key = f"polygon:{symbol}:{on_date.isoformat()}"
        if self._cache is not None:
            cached = await self._cache.get(cache_key)
            if cached is not None:
                return cached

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

        if self._cache is not None:
            await self._cache.set(cache_key, payload, ttl=self._cache_ttl)
        return payload
```

- [ ] **Step 4: Run all Polygon tests**

Run: `uv run pytest tests/unit/test_polygon.py -v`
Expected: all PASS (existing tests should still work because `cache` defaults to `None`).

- [ ] **Step 5: Add a cache-hit test for MarketWatch**

Append to `tests/unit/test_marketwatch_fetch.py`:
```python
@respx.mock
async def test_fetch_performance_uses_cache_on_repeat_call() -> None:
    from aiocache import SimpleMemoryCache

    route = respx.get("https://www.marketwatch.com/investing/stock/aapl").mock(
        return_value=httpx.Response(200, text=FIXTURE_HTML)
    )
    cache = SimpleMemoryCache()
    client = MarketWatchClient(timeout_seconds=5, cache=cache, cache_ttl=60)
    await client.fetch_performance("AAPL")
    await client.fetch_performance("AAPL")
    assert route.call_count == 1
    await client.aclose()
```

- [ ] **Step 6: Run the failing test**

Run: `uv run pytest tests/unit/test_marketwatch_fetch.py::test_fetch_performance_uses_cache_on_repeat_call -v`
Expected: FAIL — `MarketWatchClient.__init__` doesn't accept `cache`.

- [ ] **Step 7: Wire the cache into `MarketWatchClient`**

Update `MarketWatchClient.__init__` and `fetch_performance` in `src/stocks_api/services/marketwatch.py`:
```python
from aiocache import BaseCache


class MarketWatchClient:
    def __init__(
        self,
        timeout_seconds: float = 15.0,
        cache: BaseCache | None = None,
        cache_ttl: int = 600,
    ) -> None:
        self._timeout = timeout_seconds
        self._httpx = httpx.AsyncClient(timeout=timeout_seconds, headers=_DEFAULT_HEADERS)
        self._cache = cache
        self._cache_ttl = cache_ttl

    async def fetch_performance(self, symbol: str) -> dict[str, str]:
        symbol = symbol.upper()
        cache_key = f"marketwatch:{symbol}"
        if self._cache is not None:
            cached = await self._cache.get(cache_key)
            if cached is not None:
                return cached

        url = f"https://www.marketwatch.com/investing/stock/{symbol.lower()}"

        # 1) Primary: httpx
        try:
            response = await self._httpx.get(url)
            if response.status_code == 200:
                parsed = parse_performance_table(response.text)
                if parsed:
                    _LOGGER.info("marketwatch_fetch symbol=%s scrape_path=httpx", symbol)
                    if self._cache is not None:
                        await self._cache.set(cache_key, parsed, ttl=self._cache_ttl)
                    return parsed
        except httpx.HTTPError as exc:
            _LOGGER.warning("marketwatch_fetch httpx error symbol=%s err=%s", symbol, exc)

        # 2) Fallback: curl-cffi
        try:
            html = await self._fetch_with_curl_cffi(url)
            parsed = parse_performance_table(html)
            if parsed:
                _LOGGER.info("marketwatch_fetch symbol=%s scrape_path=curl-cffi", symbol)
                if self._cache is not None:
                    await self._cache.set(cache_key, parsed, ttl=self._cache_ttl)
                return parsed
        except Exception as exc:
            _LOGGER.warning("marketwatch_fetch curl-cffi error symbol=%s err=%s", symbol, exc)

        _LOGGER.warning("marketwatch_fetch symbol=%s scrape_path=failed", symbol)
        raise ScrapeBlockedError(f"Could not scrape MarketWatch for {symbol}")
```

- [ ] **Step 8: Run all MarketWatch tests**

Run: `uv run pytest tests/unit/test_marketwatch_fetch.py -v`
Expected: all PASS.

- [ ] **Step 9: Commit**

```bash
git add src/stocks_api/services/polygon.py src/stocks_api/services/marketwatch.py tests/unit/test_polygon.py tests/unit/test_marketwatch_fetch.py
git commit -m "feat: cache Polygon and MarketWatch responses via aiocache"
```

---

## Task 12: API Routes (GET + POST) and Wire-up

**Files:**
- Create: `src/stocks_api/api/__init__.py`
- Create: `src/stocks_api/api/stock.py`
- Modify: `src/stocks_api/main.py`
- Create: `tests/unit/test_api_routes.py`

- [ ] **Step 1: Create `src/stocks_api/api/__init__.py`** (empty file)

- [ ] **Step 2: Write the failing API route tests**

`tests/unit/test_api_routes.py`:
```python
from unittest.mock import AsyncMock, patch

import pytest
from httpx import ASGITransport, AsyncClient

from stocks_api.main import create_app


@pytest.fixture
async def app_client(monkeypatch):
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


async def test_get_stock_returns_merged_payload(app_client) -> None:
    with patch(
        "stocks_api.services.polygon.PolygonClient.fetch_daily_with_fallback",
        new=AsyncMock(return_value=POLYGON_FIXTURE),
    ), patch(
        "stocks_api.services.marketwatch.MarketWatchClient.fetch_performance",
        new=AsyncMock(return_value={"5 Day": "+1.0%"}),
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


async def test_post_stock_returns_201_and_correct_message(app_client) -> None:
    response = await app_client.post("/stock/AAPL", json={"amount": 5})
    assert response.status_code == 201
    assert response.json() == {
        "message": "5 units of stock AAPL were added to your stock record"
    }


async def test_post_stock_accumulates(app_client) -> None:
    await app_client.post("/stock/AAPL", json={"amount": 3})
    await app_client.post("/stock/AAPL", json={"amount": 4})

    with patch(
        "stocks_api.services.polygon.PolygonClient.fetch_daily_with_fallback",
        new=AsyncMock(return_value=POLYGON_FIXTURE),
    ), patch(
        "stocks_api.services.marketwatch.MarketWatchClient.fetch_performance",
        new=AsyncMock(return_value={}),
    ):
        response = await app_client.get("/stock/AAPL")
    assert response.json()["amount"] == 7


async def test_post_stock_rejects_negative_amount(app_client) -> None:
    response = await app_client.post("/stock/AAPL", json={"amount": -1})
    assert response.status_code == 422


async def test_post_stock_normalises_symbol_to_uppercase(app_client) -> None:
    response = await app_client.post("/stock/aapl", json={"amount": 2})
    assert response.status_code == 201
    assert "AAPL" in response.json()["message"]


async def test_get_stock_returns_502_on_polygon_upstream_error(app_client) -> None:
    from stocks_api.services.polygon import PolygonUpstreamError

    with patch(
        "stocks_api.services.polygon.PolygonClient.fetch_daily_with_fallback",
        new=AsyncMock(side_effect=PolygonUpstreamError("503")),
    ), patch(
        "stocks_api.services.marketwatch.MarketWatchClient.fetch_performance",
        new=AsyncMock(return_value={}),
    ):
        response = await app_client.get("/stock/AAPL")
    assert response.status_code == 502


async def test_get_stock_returns_200_with_warning_on_marketwatch_failure(app_client) -> None:
    from stocks_api.services.marketwatch import ScrapeBlockedError

    with patch(
        "stocks_api.services.polygon.PolygonClient.fetch_daily_with_fallback",
        new=AsyncMock(return_value=POLYGON_FIXTURE),
    ), patch(
        "stocks_api.services.marketwatch.MarketWatchClient.fetch_performance",
        new=AsyncMock(side_effect=ScrapeBlockedError("blocked")),
    ):
        response = await app_client.get("/stock/AAPL")
    assert response.status_code == 200
    payload = response.json()
    assert payload["performance"] == {}
    assert len(payload["warnings"]) == 1
```

- [ ] **Step 3: Run tests to verify they fail**

Run: `uv run pytest tests/unit/test_api_routes.py -v`
Expected: FAIL because the routes don't exist yet.

- [ ] **Step 4: Implement the routes**

`src/stocks_api/api/stock.py`:
```python
"""GET + POST /stock/{stock_symbol} routes."""

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from stocks_api.config import Settings, get_settings
from stocks_api.models import PostAmountBody, PostAmountResponse, Stock
from stocks_api.persistence.repository import StockHoldingsRepository
from stocks_api.services.polygon import PolygonUpstreamError
from stocks_api.services.stock_service import StockService

router = APIRouter(prefix="/stock", tags=["stock"])


async def _get_session(request: Request) -> AsyncSession:
    factory = request.app.state.session_factory
    async with factory() as session:
        yield session


@router.get("/{stock_symbol}", response_model=Stock)
async def get_stock(
    stock_symbol: str,
    request: Request,
    settings: Settings = Depends(get_settings),
    session: AsyncSession = Depends(_get_session),
) -> Stock:
    repo = StockHoldingsRepository(session)
    service = StockService(
        polygon=request.app.state.polygon_client,
        marketwatch=request.app.state.marketwatch_client,
        repository=repo,
        fallback_days=settings.polygon_date_fallback_days,
    )
    try:
        return await service.get_stock(stock_symbol)
    except PolygonUpstreamError as exc:
        raise HTTPException(status_code=502, detail=f"Upstream Polygon error: {exc}") from exc


@router.post(
    "/{stock_symbol}",
    response_model=PostAmountResponse,
    status_code=status.HTTP_201_CREATED,
)
async def add_amount(
    stock_symbol: str,
    body: PostAmountBody,
    session: AsyncSession = Depends(_get_session),
) -> PostAmountResponse:
    symbol = stock_symbol.upper()
    repo = StockHoldingsRepository(session)
    await repo.add_amount(symbol, body.amount)
    return PostAmountResponse(
        message=f"{body.amount} units of stock {symbol} were added to your stock record"
    )
```

- [ ] **Step 5: Wire everything into `main.py`**

Replace `src/stocks_api/main.py` entirely:
```python
"""FastAPI application entry point with startup/shutdown lifecycle."""

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI

from stocks_api.api.stock import router as stock_router
from stocks_api.cache import get_cache
from stocks_api.config import get_settings
from stocks_api.persistence.db import create_schema, make_engine, make_session_factory
from stocks_api.services.marketwatch import MarketWatchClient
from stocks_api.services.polygon import PolygonClient


def _configure_logging(level: str) -> None:
    logging.basicConfig(
        level=level,
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
    )


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    _configure_logging(settings.log_level)
    cache = get_cache()

    engine = make_engine(settings.database_url)
    await create_schema(engine)
    app.state.session_factory = make_session_factory(engine)

    app.state.polygon_client = PolygonClient(
        api_key=settings.polygon_api_key,
        timeout_seconds=settings.polygon_timeout_seconds,
        cache=cache,
        cache_ttl=settings.cache_ttl_polygon_seconds,
    )
    app.state.marketwatch_client = MarketWatchClient(
        timeout_seconds=settings.marketwatch_timeout_seconds,
        cache=cache,
        cache_ttl=settings.cache_ttl_marketwatch_seconds,
    )

    try:
        yield
    finally:
        await app.state.polygon_client.aclose()
        await app.state.marketwatch_client.aclose()
        await engine.dispose()


def create_app() -> FastAPI:
    application = FastAPI(
        title="Stocks REST API",
        version="0.1.0",
        description="CIAL D&B Python backend assignment.",
        lifespan=lifespan,
    )

    @application.get("/health")
    async def health() -> dict[str, str]:
        return {"status": "ok"}

    application.include_router(stock_router)
    return application


app = create_app()
```

- [ ] **Step 6: Run all tests**

Run: `uv run pytest -v`
Expected: all PASS.

- [ ] **Step 7: Smoke-test the server**

Run (separate terminal): `DATABASE_URL=sqlite+aiosqlite:///./local.db uv run uvicorn stocks_api.main:app --port 8000`

Then:
```bash
curl -s http://localhost:8000/stock/AAPL | python -m json.tool
curl -s -X POST http://localhost:8000/stock/AAPL -H "Content-Type: application/json" -d '{"amount": 5}'
curl -s http://localhost:8000/stock/AAPL | python -m json.tool   # amount should now be 5
```

Expected: first GET returns a stock JSON (possibly with warnings if Polygon/MarketWatch are unhappy in your environment); POST returns 201 with the required message; second GET shows `amount: 5`.

Kill the server (Ctrl-C) and delete `local.db`.

- [ ] **Step 8: Commit**

```bash
git add src/stocks_api/api/ src/stocks_api/main.py tests/unit/test_api_routes.py
git commit -m "feat: wire GET + POST /stock/{symbol} routes with app lifespan"
```

---

## Task 13: Type Check, Lint, and Full Test Run

**Files:** (no new files — verification only)

- [ ] **Step 1: Run `ruff` on the whole project**

Run: `uv run ruff check src/ tests/`
Expected: no errors. If there are any, run `uv run ruff check --fix src/ tests/` and inspect what was changed.

- [ ] **Step 2: Run `ruff format`**

Run: `uv run ruff format src/ tests/`
Expected: files are formatted in place (or no changes needed).

- [ ] **Step 3: Run `mypy --strict`**

Run: `uv run mypy src/`
Expected: `Success: no issues found`. If errors appear, fix them — common fixes: add return type annotations, use `Sequence` instead of `list` for positional args, narrow `Any` returns.

- [ ] **Step 4: Run the full unit test suite with coverage**

Run: `uv run pytest --cov=stocks_api --cov-report=term-missing`
Expected: all tests PASS, coverage on `src/stocks_api` should be ~85% or higher.

- [ ] **Step 5: Commit any formatting/typing fixes**

```bash
git add -u
git commit -m "chore: ruff format + mypy strict cleanup" || echo "nothing to commit"
```

---

## Task 14: Integration Tests (Opt-in)

**Files:**
- Create: `tests/integration/__init__.py`
- Create: `tests/integration/test_polygon_live.py`
- Create: `tests/integration/test_marketwatch_live.py`

- [ ] **Step 1: Create `tests/integration/__init__.py`** (empty file)

- [ ] **Step 2: Create the Polygon live test**

`tests/integration/test_polygon_live.py`:
```python
"""Live Polygon integration test. Opt-in via `pytest -m integration`."""

from datetime import date

import pytest

from stocks_api.config import get_settings
from stocks_api.services.polygon import PolygonClient, PolygonNotFound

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
        assert result["symbol"] == "AAPL"
        assert "close" in result
    except PolygonNotFound:
        pytest.skip("Polygon returned NOT_FOUND for the whole fallback window — possibly a long holiday")
    finally:
        await client.aclose()
```

- [ ] **Step 3: Create the MarketWatch live test**

`tests/integration/test_marketwatch_live.py`:
```python
"""Live MarketWatch integration test. Opt-in via `pytest -m integration`."""

import pytest

from stocks_api.services.marketwatch import MarketWatchClient, ScrapeBlockedError

pytestmark = pytest.mark.integration


async def test_real_marketwatch_returns_performance_for_aapl() -> None:
    client = MarketWatchClient(timeout_seconds=20)
    try:
        result = await client.fetch_performance("AAPL")
        assert isinstance(result, dict)
        assert len(result) > 0
    except ScrapeBlockedError:
        pytest.skip("Both httpx and curl-cffi were blocked — environment-dependent")
    finally:
        await client.aclose()
```

- [ ] **Step 4: Run them explicitly**

Run: `uv run pytest -m integration -v`
Expected: both PASS (or one skips with a clear reason). Either outcome is acceptable — these are signal, not gates.

- [ ] **Step 5: Confirm they are skipped by default**

Run: `uv run pytest -v`
Expected: integration tests are not collected (because of `addopts = "-m 'not integration'"` in `pyproject.toml`).

- [ ] **Step 6: Commit**

```bash
git add tests/integration/
git commit -m "test: add opt-in integration tests for Polygon and MarketWatch"
```

---

## Task 15: Dockerfile

**Files:**
- Create: `Dockerfile`
- Create: `.dockerignore`

- [ ] **Step 1: Create `.dockerignore`**

```
.venv
.git
.gitignore
.idea
.vscode
.mypy_cache
.pytest_cache
.ruff_cache
__pycache__
*.pyc
tests/
docs/
README.md
*.md
local.db
*.sqlite*
```

(Note: `tests/` and `docs/` are excluded to keep the image small. The tests don't ship to production.)

- [ ] **Step 2: Create `Dockerfile`**

```dockerfile
# syntax=docker/dockerfile:1.7

# ---- Stage 1: builder ----
FROM python:3.13-slim AS builder

# Install uv
COPY --from=ghcr.io/astral-sh/uv:latest /uv /uvx /bin/

WORKDIR /app

# Copy dependency manifests first for build-cache friendliness
COPY pyproject.toml uv.lock ./

# Sync production dependencies into a project venv
RUN uv sync --frozen --no-dev --no-install-project

# Copy source and install the project itself
COPY src/ ./src/
RUN uv sync --frozen --no-dev

# ---- Stage 2: runtime ----
FROM python:3.13-slim AS runtime

# curl-cffi needs libcurl at runtime
RUN apt-get update && apt-get install -y --no-install-recommends \
    libcurl4 \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Copy the venv and source from the builder
COPY --from=builder /app/.venv /app/.venv
COPY --from=builder /app/src /app/src

# Persistent volume for SQLite
RUN mkdir -p /data
VOLUME ["/data"]

ENV PATH="/app/.venv/bin:$PATH" \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    DATABASE_URL="sqlite+aiosqlite:////data/stocks.db"

EXPOSE 8000

CMD ["uvicorn", "stocks_api.main:app", "--host", "0.0.0.0", "--port", "8000"]
```

- [ ] **Step 3: Build the image**

Run: `docker build -t stocks-api .`
Expected: build succeeds, final image roughly 200–250 MB.

- [ ] **Step 4: Run the container**

Run: `docker run --rm -p 8000:8000 stocks-api`
Expected: server logs appear; `uvicorn` reports listening on `0.0.0.0:8000`.

- [ ] **Step 5: Smoke-test against the container**

In another terminal:
```bash
curl -s http://localhost:8000/health
curl -s http://localhost:8000/stock/AAPL | python -m json.tool
curl -s -X POST http://localhost:8000/stock/AAPL \
  -H "Content-Type: application/json" -d '{"amount": 5}'
```
Expected: `{"status":"ok"}`; valid Stock JSON; 201 message. Stop the container (Ctrl-C in the first terminal).

- [ ] **Step 6: Commit**

```bash
git add Dockerfile .dockerignore
git commit -m "feat: add multi-stage Dockerfile (python:3.13-slim, port 8000)"
```

---

## Task 16: README

**Files:**
- Create: `README.md`

- [ ] **Step 1: Create the README**

```markdown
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
| `DATABASE_URL` | `sqlite+aiosqlite:////data/stocks.db` | Persistence layer |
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

**Trade-off:** `curl-cffi` adds about 20 MB to the Docker image (it bundles a customised libcurl). This is a conscious cost — the alternative was a much higher chance of an empty `performance` dict for the reviewer.

### Single-container choice

The assignment requires that `docker run` work standalone on port 8000. Adding Redis as a second container would have required `docker-compose` and broken that contract. Both the cache and the database therefore live inside the application container. The `cache.py` module is structured so swapping to a Redis backend is a one-line change for a multi-instance production deployment.

### `warnings` field

The `Stock` response includes a `warnings: []` field. It is populated when one of the upstream sources degraded (e.g. Polygon NOT_FOUND across the full fallback window, MarketWatch scrape blocked). Clients should not treat its presence as an error — the response is still `200 OK` and any successfully-fetched fields are populated. The field is empty (`[]`) on full success.

This is a small addition beyond the assignment's listed Stock fields — it's an operational signal, not a stock attribute, included because the hybrid error policy needs a way to surface partial failures without breaking the contract.

### Error handling summary

| Failure | HTTP status | Body |
|---|---|---|
| Polygon network / 5xx / 429 | `502` | `{"detail": "Upstream Polygon error: ..."}` |
| Polygon NOT_FOUND across full window | `200` | Stock with `null` Polygon fields + warning |
| Polygon `404` (ticker not found) | `404` | `{"detail": "Unknown symbol: ..."}` |
| MarketWatch fails | `200` | Stock with `performance: {}` + warning |
| POST validation error | `422` | FastAPI default |
| POST success | `201` | `{"message": "..."}` |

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
```

- [ ] **Step 2: Export `requirements.txt` for pip-only reviewers**

Run: `uv export --no-dev --format requirements-txt > requirements.txt`
Expected: file created with hashed dependencies.

- [ ] **Step 3: Commit**

```bash
git add README.md requirements.txt
git commit -m "docs: add README and pip-compatible requirements.txt"
```

---

## Task 17: Final End-to-End Verification

**Files:** (verification only)

- [ ] **Step 1: Run the full test suite one final time**

Run: `uv run pytest --cov=stocks_api --cov-report=term-missing`
Expected: all pass, coverage report displayed.

- [ ] **Step 2: Rebuild the Docker image clean**

Run: `docker build --no-cache -t stocks-api .`
Expected: clean build succeeds.

- [ ] **Step 3: Run the container and verify all endpoints**

Run: `docker run --rm -d -p 8000:8000 --name stocks-api stocks-api`

Then:
```bash
# Health
curl -s http://localhost:8000/health
# GET stock
curl -s http://localhost:8000/stock/AAPL | python -m json.tool
# POST amount
curl -s -X POST http://localhost:8000/stock/AAPL \
  -H "Content-Type: application/json" -d '{"amount": 5}'
# GET again — amount should be 5
curl -s http://localhost:8000/stock/AAPL | python -m json.tool
# Validation error
curl -s -i -X POST http://localhost:8000/stock/AAPL \
  -H "Content-Type: application/json" -d '{"amount": -1}'
# Swagger UI
curl -s -o /dev/null -w "%{http_code}\n" http://localhost:8000/docs
```

Expected:
- `/health` → `{"status":"ok"}`
- First GET → valid JSON (possibly with warnings depending on env)
- POST → 201 with required message
- Second GET → `amount: 5`
- Negative POST → 422
- `/docs` → 200

- [ ] **Step 4: Stop the container**

Run: `docker stop stocks-api`
Expected: container stops.

- [ ] **Step 5: Push to GitHub**

Run:
```bash
git log --oneline
# Confirm a clean linear history of feature commits.

# Create the GitHub repo (using gh CLI, if available):
gh repo create stocks-api --public --source=. --remote=origin --push
# OR manually: create the repo on github.com, then:
# git remote add origin git@github.com:<you>/stocks-api.git
# git push -u origin main
```

- [ ] **Step 6: Email Ron with the link**

Send `ron.levi@cialdnb.com` a short email with the GitHub URL and a one-paragraph summary of what the project does and how to run it. Reference the README for everything else.

---

## Self-Review Notes

- **Spec coverage:** Every section of the spec (`docs/superpowers/specs/2026-05-25-stocks-rest-api-design.md`) maps to a task above:
  - Stock model with `from` alias + warnings → Task 4
  - Two endpoints with exact 201 message wording → Task 12
  - Polygon client + date fallback → Tasks 5, 6, 11
  - MarketWatch parser + fallback chain → Tasks 7, 8, 11
  - Persistence + repository upsert → Task 3
  - Hybrid error policy → Tasks 10, 12
  - Caching with pluggable backend → Tasks 9, 11
  - Configuration via env vars → Task 2
  - Dockerfile on port 8000 → Task 15
  - Unit tests with respx, integration tests opt-in → Tasks 5–12, 14
  - README with all 14 callouts → Task 16
  - Typing + ruff + mypy gates → Task 13
- **Placeholders:** none — every code block is complete.
- **Type consistency:** `StockService` constructor, `PolygonClient.fetch_daily_with_fallback`, `MarketWatchClient.fetch_performance`, and the repository signatures are used consistently across tasks.
