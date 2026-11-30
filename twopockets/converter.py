"""Exact currency conversion."""

from dataclasses import dataclass
from decimal import Decimal

from .money import round_money
from .providers import RateTable


@dataclass(frozen=True)
class Conversion:
    """The result of converting one amount.

    Attributes:
        amount: What the user entered.
        from_code: Currency of ``amount``.
        to_code: Currency converted into.
        rate: Units of ``to_code`` per one ``from_code``, unrounded.
        exact: ``amount * rate`` with full precision.
        result: ``exact`` rounded the way ``to_code`` is normally written.
    """

    amount: Decimal
    from_code: str
    to_code: str
    rate: Decimal
    exact: Decimal
    result: Decimal

    @property
    def inverse_rate(self) -> Decimal:
        """Units of ``from_code`` per one ``to_code``."""
        return 1 / self.rate


def convert(amount: Decimal, from_code: str, to_code: str,
            table: RateTable) -> Conversion:
    """Convert ``amount`` from one currency to another using ``table``.

    Rounding happens once, at the very end, so no precision is lost
    in the middle of the calculation.

    Raises:
        UnknownCurrencyError: if either code is missing from ``table``.
    """
    from_code, to_code = from_code.upper(), to_code.upper()
    rate = Decimal(1) if from_code == to_code else table.cross_rate(from_code, to_code)
    exact = amount * rate
    return Conversion(amount=amount, from_code=from_code, to_code=to_code,
                      rate=rate, exact=exact, result=round_money(exact, to_code))
