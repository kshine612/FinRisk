"""Currency conversion helper shared by modules that need prices in one currency."""

import pandas as pd

from app.core.exceptions import UnprocessableError
from app.core.ports import PriceHistorySource


def fx_to_base(history: PriceHistorySource, from_currency: str, to_currency: str) -> pd.Series:
    """Rates giving `to_currency` per 1 unit of `from_currency`.

    Uses the stored pair directly, or the inverse of the opposite pair.
    """
    direct = history.fx_series(from_currency, to_currency)
    if not direct.empty:
        return direct
    inverse = history.fx_series(to_currency, from_currency)
    if not inverse.empty:
        return 1.0 / inverse
    raise UnprocessableError(
        f"No {from_currency}{to_currency} or {to_currency}{from_currency} rates are stored, "
        "so values cannot be converted",
        code="fx_rates_unavailable",
    )
