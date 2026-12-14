"""Partner FX rate endpoints."""

from fastapi import APIRouter, Depends, Query

from ...schemas.statement_schemas import FxRate, FxRateList
from ..deps import get_current_user

router = APIRouter(tags=["Partner"])

INDICATIVE_RATES: dict[tuple[str, str], float] = {
    ("USD", "EUR"): 0.92,
    ("USD", "GBP"): 0.79,
    ("USD", "ILS"): 3.71,
    ("EUR", "USD"): 1.09,
    ("GBP", "USD"): 1.27,
}

SUPPORTED_CURRENCIES = {"USD", "EUR", "GBP", "ILS"}


@router.get(
    "/fx/rates",
    response_model=FxRateList,
    summary="Indicative FX Rates",
    description="Return indicative FX rates for a base currency.",
)
async def list_fx_rates(
    base: str = Query("USD", pattern="^[A-Z]{3}$"),
    current_user: dict = Depends(get_current_user),
) -> FxRateList:
    """List indicative FX rates for a base currency.

    Args:
        base: ISO 4217 base currency
        current_user: Authenticated user context

    Returns:
        FxRateList: Rates quoted against the base currency
    """
    if base not in SUPPORTED_CURRENCIES:
        return FxRateList(rates=[])

    return FxRateList(
        rates=[FxRate(base=b, quote=q, rate=rate) for (b, q), rate in INDICATIVE_RATES.items() if b == base],
    )
