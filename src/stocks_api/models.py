"""Pydantic models for the Stocks API."""

from pydantic import BaseModel, ConfigDict, Field, field_validator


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

    @field_validator("volume", mode="before")
    @classmethod
    def _coerce_volume_to_int(cls, value: object) -> object:
        # Polygon returns volume as a float (e.g. 7.0790813e+07 in their docs,
        # 43670223.711414 in practice). The assignment spec types this as `int`,
        # so we coerce. None passes through unchanged.
        if value is None or isinstance(value, int):
            return value
        if isinstance(value, float):
            return int(value)
        return value


class PostAmountBody(BaseModel):
    """Request body for POST /stock/{symbol}."""

    amount: int = Field(ge=0, description="Units to add (must be >= 0).")


class PostAmountResponse(BaseModel):
    message: str
