"""GET + POST /stock/{stock_symbol} routes."""

from collections.abc import AsyncGenerator

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from stocks_api.config import Settings, get_settings
from stocks_api.models import PostAmountBody, PostAmountResponse, Stock
from stocks_api.persistence.repository import StockHoldingsRepository
from stocks_api.services.polygon import PolygonUpstreamError
from stocks_api.services.stock_service import StockService

router = APIRouter(prefix="/stock", tags=["stock"])


async def _get_session(request: Request) -> AsyncGenerator[AsyncSession]:
    factory = request.app.state.session_factory
    async with factory() as session:
        yield session


@router.get("/{stock_symbol}", response_model=Stock)
async def get_stock(
    stock_symbol: str,
    request: Request,
    settings: Settings = Depends(get_settings),  # noqa: B008
    session: AsyncSession = Depends(_get_session),  # noqa: B008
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
    session: AsyncSession = Depends(_get_session),  # noqa: B008
) -> PostAmountResponse:
    symbol = stock_symbol.upper()
    repo = StockHoldingsRepository(session)
    await repo.add_amount(symbol, body.amount)
    return PostAmountResponse(
        message=f"{body.amount} units of stock {symbol} were added to your stock record"
    )
