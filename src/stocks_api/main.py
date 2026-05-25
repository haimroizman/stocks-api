"""FastAPI application entry point with startup/shutdown lifecycle."""

import logging
from collections.abc import AsyncGenerator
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
async def lifespan(app: FastAPI) -> AsyncGenerator[None]:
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
