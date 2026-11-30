"""Parsing and formatting money amounts.

All money in this project is a :class:`decimal.Decimal`, never a float.
Floats cannot store most decimal fractions exactly (0.1 + 0.2 is
0.30000000000000004), which is not acceptable for money.
"""

from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

from .currencies import get_currency

MAX_AMOUNT = Decimal("1000000000000")  # one trillion
_STRIP = str.maketrans("", "", ", _$៛ ")


class AmountError(ValueError):
    """Raised when a user-entered amount cannot be used."""


def parse_amount(text, *, allow_zero=True) -> Decimal:
    """Turn user input like ``"1,250.50"`` or ``"$20"`` into a Decimal.

    Args:
        text: The raw value from a form field. ``None`` and ``""`` count as 0.
        allow_zero: If False, zero is rejected.

    Raises:
        AmountError: if the text is not a finite, non-negative number
            no larger than :data:`MAX_AMOUNT`.
    """
    if text is None or str(text).strip() == "":
        value = Decimal(0)
    else:
        cleaned = str(text).strip().translate(_STRIP)
        try:
            value = Decimal(cleaned)
        except InvalidOperation:
            raise AmountError(f"'{text}' is not a number.") from None
    if not value.is_finite():
        raise AmountError("Please enter a normal number.")
    if value < 0:
        raise AmountError("Amounts can't be negative.")
    if value == 0 and not allow_zero:
        raise AmountError("Enter an amount above zero.")
    if value > MAX_AMOUNT:
        raise AmountError("That amount is too large to convert.")
    return value


def round_money(value: Decimal, code: str) -> Decimal:
    """Round ``value`` to the decimal places normally used for ``code``."""
    places = get_currency(code).decimals
    value = value if isinstance(value, Decimal) else Decimal(str(value))
    return value.quantize(Decimal(1).scaleb(-places), rounding=ROUND_HALF_UP)


def format_money(value: Decimal, code: str) -> str:
    """Format an amount with thousands separators, e.g. ``40,250``."""
    places = get_currency(code).decimals
    return f"{round_money(value, code):,.{places}f}"


def format_rate(rate: Decimal) -> str:
    """Format an exchange rate with sensible precision.

    Large rates (4,020 riel) get 2 decimals; small ones (0.000249) keep
    four significant figures so they never show as 0.00.
    """
    if rate >= 100:
        places = 2
    elif rate >= 1:
        places = 4
    else:
        # adjusted() is the exponent of the first significant digit.
        places = -rate.adjusted() + 3
    text = f"{rate:,.{places}f}"
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    return text
