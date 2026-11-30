"""Work out change the way shops in Cambodia give it.

In Phnom Penh a bill can be priced in dollars or riel and paid with a mix
of both. Shops use their own round rate (often 4,000 riel to the dollar),
give whole dollars back as dollar notes, and give the rest in riel. The
smallest riel note in daily use is 100, so riel change is rounded to 100.

Example: a $7.35 coffee paid with a $10 note at 4,000 riel per dollar.
The shop owes $2.65, which is handed back as $2 and 2,600 riel.
"""

from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal

USD_NOTES = (100, 50, 20, 10, 5, 1)
KHR_NOTES = (100_000, 50_000, 20_000, 10_000, 5_000, 2_000, 1_000, 500, 200, 100)
RIEL_STEP = 100
MIN_SHOP_RATE, MAX_SHOP_RATE = 1_000, 10_000


class ChangeError(ValueError):
    """The change calculation cannot be done with these inputs."""


class NotEnoughPaid(ChangeError):
    """The customer paid less than the price."""

    def __init__(self, short_khr: Decimal, shop_rate: int):
        self.short_khr = short_khr
        self.short_usd = short_khr / shop_rate
        super().__init__("The payment is less than the price.")


def _round_to_step(value: Decimal, step: int = RIEL_STEP) -> int:
    """Round ``value`` to the nearest multiple of ``step`` (half up)."""
    return int((value / step).quantize(Decimal(1), rounding=ROUND_HALF_UP)) * step


def break_into_notes(amount: int, notes) -> list:
    """Split ``amount`` into the fewest notes, largest first.

    Returns a list of ``(note, count)`` pairs. A greedy choice gives the
    fewest notes for both the dollar and the riel note sets used here.

    Raises:
        ChangeError: if ``amount`` cannot be made from ``notes`` exactly.
    """
    if amount < 0:
        raise ChangeError("Amount must not be negative.")
    result = []
    remaining = amount
    for note in notes:
        count, remaining = divmod(remaining, note)
        if count:
            result.append((note, count))
    if remaining:
        raise ChangeError(f"{amount} can't be made from these notes.")
    return result


@dataclass(frozen=True)
class ChangeResult:
    """Change owed back to the customer.

    Attributes:
        shop_rate: Riel per dollar the shop uses.
        price_khr: The price, in riel at the shop rate.
        paid_khr: Everything paid, in riel at the shop rate.
        owed_khr: Exact change owed, in riel at the shop rate.
        dollars: Whole dollars handed back.
        riel: Riel handed back, a multiple of 100.
        dollar_notes: ``[(note, count), ...]`` for the dollars.
        riel_notes: ``[(note, count), ...]`` for the riel.
        rounding_khr: Riel gained (+) or lost (-) to rounding to 100.
        market_rate: Market riel per dollar, if known.
        market_difference_khr: How many riel less (+) or more (-) the
            change is worth than if the shop used the market rate.
    """

    shop_rate: int
    price_khr: Decimal
    paid_khr: Decimal
    owed_khr: Decimal
    dollars: int
    riel: int
    dollar_notes: list
    riel_notes: list
    rounding_khr: int
    market_rate: Decimal = None
    market_difference_khr: int = None

    @property
    def owed_usd(self) -> Decimal:
        """Exact change owed, in dollars at the shop rate."""
        return self.owed_khr / self.shop_rate

    @property
    def is_exact_payment(self) -> bool:
        return self.dollars == 0 and self.riel == 0


class ChangeCalculator:
    """Calculates mixed dollar and riel change at a shop's rate.

    Args:
        shop_rate: Whole riel per dollar, between 1,000 and 10,000.
    """

    def __init__(self, shop_rate: int = 4_000):
        try:
            rate = Decimal(str(shop_rate))
        except Exception:
            raise ChangeError("The shop rate must be a number.") from None
        if not rate.is_finite() or rate != rate.to_integral_value():
            raise ChangeError("The shop rate must be a whole number of riel.")
        if not MIN_SHOP_RATE <= rate <= MAX_SHOP_RATE:
            raise ChangeError(
                f"The shop rate should be between {MIN_SHOP_RATE:,} "
                f"and {MAX_SHOP_RATE:,} riel per dollar.")
        self.shop_rate = int(rate)

    def to_riel(self, amount: Decimal, currency: str) -> Decimal:
        """Express a USD or KHR amount in riel at the shop rate."""
        currency = currency.upper()
        if currency == "USD":
            return amount * self.shop_rate
        if currency == "KHR":
            return amount
        raise ChangeError("Shops price in USD or KHR only.")

    def calculate(self, price: Decimal, price_currency: str,
                  paid_usd: Decimal, paid_khr: Decimal,
                  mode: str = "mixed", market_rate: Decimal = None) -> ChangeResult:
        """Work out the change.

        Args:
            price: The bill total.
            price_currency: ``"USD"`` or ``"KHR"``.
            paid_usd: Dollars handed over.
            paid_khr: Riel handed over.
            mode: ``"mixed"`` (dollars plus riel) or ``"riel"`` (all riel).
            market_rate: Optional market riel per dollar for comparison.

        Raises:
            NotEnoughPaid: if the payment is short.
            ChangeError: for any other invalid input.
        """
        if mode not in ("mixed", "riel"):
            raise ChangeError("Mode must be 'mixed' or 'riel'.")
        if price <= 0:
            raise ChangeError("Enter a price above zero.")

        rate = self.shop_rate
        price_khr = self.to_riel(price, price_currency)
        paid_khr_total = paid_usd * rate + paid_khr
        owed = paid_khr_total - price_khr
        if owed < 0:
            raise NotEnoughPaid(-owed, rate)

        if mode == "mixed":
            dollars = int(owed // rate)
            riel = _round_to_step(owed - dollars * rate)
            # 3,980 riel rounds to 4,000, which is really one more dollar.
            if riel >= rate and rate % RIEL_STEP == 0:
                dollars += 1
                riel -= rate
        else:
            dollars = 0
            riel = _round_to_step(owed)

        handed_back = Decimal(dollars * rate + riel)
        rounding = int((handed_back - owed).quantize(Decimal(1), ROUND_HALF_UP))

        difference = None
        if market_rate:
            difference = self._market_difference(
                price, price_currency, paid_usd, paid_khr, dollars, riel,
                Decimal(market_rate))

        return ChangeResult(
            shop_rate=rate, price_khr=price_khr, paid_khr=paid_khr_total,
            owed_khr=owed, dollars=dollars, riel=riel,
            dollar_notes=break_into_notes(dollars, USD_NOTES),
            riel_notes=break_into_notes(riel, KHR_NOTES),
            rounding_khr=rounding, market_rate=Decimal(market_rate) if market_rate else None,
            market_difference_khr=difference)

    @staticmethod
    def _market_difference(price, price_currency, paid_usd, paid_khr,
                           dollars, riel, market) -> int:
        """Riel the customer misses (+) or gains (-) versus the market rate.

        Values the whole deal at the market rate: what should come back,
        minus what actually came back.
        """
        price_usd = price if price_currency.upper() == "USD" else price / market
        fair_usd = paid_usd + paid_khr / market - price_usd
        received_usd = dollars + Decimal(riel) / market
        return int(((fair_usd - received_usd) * market).quantize(
            Decimal(1), ROUND_HALF_UP))
