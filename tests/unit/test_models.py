import pytest
from pydantic import ValidationError

from stocks_api.models import PostAmountBody, Stock


def test_stock_uses_from_alias_in_json() -> None:
    """`from` is reserved in Python — must be aliased on the model but appear as 'from' in JSON."""
    stock = Stock(  # type: ignore[call-arg]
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
    """Polygon's response uses 'from' — model must accept that key when splatted via **kwargs."""
    polygon_payload: dict[str, str | float | int] = {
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
    stock = Stock(**polygon_payload, performance={}, amount=0)  # type: ignore[arg-type]
    assert stock.from_ == "2023-01-09"


def test_stock_defaults_amount_to_zero() -> None:
    stock = Stock(symbol="AAPL")
    assert stock.amount == 0
    assert stock.performance == {}
    assert stock.warnings == []
    assert stock.open is None


def test_post_body_rejects_negative_amount() -> None:
    with pytest.raises(ValidationError):
        PostAmountBody(amount=-1)


def test_post_body_accepts_zero_and_positive() -> None:
    assert PostAmountBody(amount=0).amount == 0
    assert PostAmountBody(amount=5).amount == 5


def test_stock_coerces_float_volume_to_int() -> None:
    """Polygon returns volume as a float (sometimes with decimal places); spec requires int."""
    stock = Stock(symbol="AAPL", volume=43670223.711414)  # type: ignore[arg-type]
    assert stock.volume == 43670223
    assert isinstance(stock.volume, int)


def test_stock_accepts_scientific_notation_volume() -> None:
    """PDF example uses scientific-notation float `7.0790813e+07`."""
    stock = Stock(symbol="AAPL", volume=7.0790813e07)  # type: ignore[arg-type]
    assert stock.volume == 70790813
    assert isinstance(stock.volume, int)
