from collections.abc import AsyncGenerator

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from stocks_api.persistence.db import create_schema, make_engine, make_session_factory
from stocks_api.persistence.repository import StockHoldingsRepository


@pytest.fixture
async def session() -> AsyncGenerator[AsyncSession]:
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
