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
