"""Shared pytest fixtures."""

from collections.abc import AsyncGenerator

import pytest
from httpx import ASGITransport, AsyncClient

from stocks_api.main import create_app


@pytest.fixture
async def client() -> AsyncGenerator[AsyncClient]:
    """Async HTTP client bound to the FastAPI app via ASGI transport (no network)."""
    app = create_app()
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://testserver") as ac:
        yield ac
