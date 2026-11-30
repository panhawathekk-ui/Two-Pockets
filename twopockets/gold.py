"""Gold prices in the units Cambodian gold shops use.

Gold is quoted worldwide in US dollars per troy ounce (code XAU). In
Cambodia it is weighed in damlung, chi and hun:

    1 damlung = 10 chi = 37.5 g
    1 chi     = 10 hun = 3.75 g
    1 hun              = 0.375 g

The spot price is for pure gold. Jewellery is usually less pure, and
shops add a margin and a making fee, so this is a reference price.
"""

import logging
from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation

import requests

from .providers import CurrencyApiProvider, RateProviderError

log = logging.getLogger(__name__)

GRAMS_PER_TROY_OUNCE = Decimal("31.1034768")

# key: (label, grams). Ordered the way they appear in the drop-down.
UNITS = {
    "chi": ("chi (3.75 g)", Decimal("3.75")),
    "damlung": ("damlung (37.5 g)", Decimal("37.5")),
    "hun": ("hun (0.375 g)", Decimal("0.375")),
    "gram": ("gram", Decimal("1")),
    "ounce": ("troy ounce (31.1 g)", GRAMS_PER_TROY_OUNCE),
    "kilogram": ("kilogram", Decimal("1000")),
}

# key: (label, share of pure gold)
PURITIES = {
    "24k": ("24K, 99.99% pure", Decimal("1")),
    "22k": ("22K, 91.6% pure", Decimal("0.916")),
    "18k": ("18K, 75% pure", Decimal("0.75")),
    "14k": ("14K, 58.5% pure", Decimal("0.585")),
}

# A spot price outside this range means the source sent bad data.
SANE_RANGE = (Decimal("200"), Decimal("50000"))


class GoldError(ValueError):
    """Invalid gold calculation input."""


@dataclass(frozen=True)
class GoldQuote:
    """The spot price of one troy ounce of pure gold.

    Attributes:
        usd_per_ounce: US dollars for one troy ounce.
        source: Name of the source.
        updated_at: When the source last updated it.
        status: ``"live"``, ``"saved"`` or ``"backup"``.
    """

    usd_per_ounce: Decimal
    source: str
    updated_at: datetime
    status: str = "live"

    @property
    def usd_per_gram(self) -> Decimal:
        return self.usd_per_ounce / GRAMS_PER_TROY_OUNCE

    @property
    def xau_rate(self) -> Decimal:
        """Troy ounces that 1 USD buys, the same shape as other rates."""
        return 1 / self.usd_per_ounce

    def value_usd(self, weight: Decimal, unit: str = "chi",
                  purity: str = "24k") -> Decimal:
        """Value in US dollars of ``weight`` of gold.

        Raises:
            GoldError: for an unknown unit or purity, or a negative weight.
        """
        if unit not in UNITS:
            raise GoldError(f"Unknown unit '{unit}'.")
        if purity not in PURITIES:
            raise GoldError(f"Unknown purity '{purity}'.")
        if weight < 0:
            raise GoldError("Weight can't be negative.")
        grams = weight * UNITS[unit][1]
        # Multiply before dividing so 1 ounce comes back as exactly the price.
        return grams * self.usd_per_ounce * PURITIES[purity][1] / GRAMS_PER_TROY_OUNCE


def check_price(price) -> Decimal:
    """Validate a USD-per-ounce price from a source."""
    try:
        price = Decimal(str(price))
    except InvalidOperation:
        raise RateProviderError("Gold price is not a number.") from None
    low, high = SANE_RANGE
    if not price.is_finite() or not low <= price <= high:
        raise RateProviderError(f"Gold price {price} looks wrong.")
    return price


# Sources --------------------------------------------------------------------

class GoldSource(ABC):
    """Somewhere to get the gold spot price from."""

    name = "gold source"

    @abstractmethod
    def fetch(self) -> GoldQuote:
        """Return a live quote or raise :class:`RateProviderError`."""


class CurrencyApiGold(GoldSource):
    """Gold (XAU) from fawazahmed0/exchange-api, which lists metals too."""

    name = CurrencyApiProvider.name

    def fetch(self) -> GoldQuote:
        table = CurrencyApiProvider().fetch()
        if "XAU" not in table.rates:
            raise RateProviderError(f"{self.name}: no gold price")
        return GoldQuote(check_price(1 / table.rates["XAU"]), self.name,
                         table.updated_at)


class XausGold(GoldSource):
    """xaus.com free spot price API. No key needed."""

    name = "xaus.com"
    url = "https://xaus.com/api/v1/spot"

    def fetch(self) -> GoldQuote:
        try:
            response = requests.get(self.url, timeout=6)
            response.raise_for_status()
            payload = response.json()
            price = check_price(payload["spot_usd_oz"])
        except (requests.RequestException, ValueError, KeyError, TypeError) as exc:
            raise RateProviderError(f"{self.name}: {exc}") from exc
        return GoldQuote(price, self.name, datetime.now(timezone.utc))


# Service --------------------------------------------------------------------

class GoldService:
    """Best available gold price, with the same fallbacks as exchange rates.

    Order: the XAU rate already in a live rate table, each gold source,
    the last saved price, then the built-in backup price.
    """

    def __init__(self, sources, database, backup_price, backup_date,
                 ttl=timedelta(hours=1), retry_after=timedelta(minutes=5),
                 clock=lambda: datetime.now(timezone.utc)):
        self.sources = list(sources)
        self.database = database
        self.backup = GoldQuote(Decimal(str(backup_price)),
                                "Built-in backup price", backup_date, "backup")
        self.ttl = ttl
        self.retry_after = retry_after
        self.clock = clock
        self._cached = None
        self._cached_until = None

    def get_quote(self, table=None) -> GoldQuote:
        """Return the best gold quote. ``table`` is the current rate table."""
        now = self.clock()
        if self._cached is not None and now < self._cached_until:
            return self._cached

        quote = None
        if table is not None and table.status == "live" and "XAU" in table.rates:
            try:
                quote = GoldQuote(check_price(1 / table.rates["XAU"]),
                                  table.source, table.updated_at)
            except RateProviderError as exc:
                log.warning("Ignoring gold in rate table: %s", exc)

        for source in ([] if quote else self.sources):
            try:
                quote = source.fetch()
                break
            except RateProviderError as exc:
                log.warning("Gold source failed: %s", exc)

        if quote is not None:
            try:
                self.database.save_gold(quote)
            except Exception:
                log.exception("Could not save gold price")
            return self._remember(quote, now + self.ttl)

        saved = self.database.latest_gold()
        if saved is not None:
            return self._remember(saved, now + self.retry_after)
        return self._remember(self.backup, now + self.retry_after)

    def _remember(self, quote, until):
        self._cached, self._cached_until = quote, until
        return quote
