"""Where exchange rates come from.

Every provider returns the same thing: a :class:`RateTable` with USD as
the base, so the rest of the program never cares which source answered.

Providers, in the order the site tries them:

1. :class:`OpenERProvider`      open.er-api.com (ExchangeRate-API, no key)
2. :class:`CurrencyApiProvider` fawazahmed0/exchange-api on jsDelivr
3. :class:`SnapshotProvider`    a JSON file shipped with the code
"""

import json
import logging
from abc import ABC, abstractmethod
from dataclasses import dataclass, field, replace
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from pathlib import Path

import requests

from .currencies import ISO_4217, METALS

log = logging.getLogger(__name__)

BASE = "USD"


class RateProviderError(Exception):
    """A provider could not deliver usable rates."""


class UnknownCurrencyError(KeyError):
    """A currency code is not in the current rate table."""


@dataclass(frozen=True)
class RateTable:
    """Exchange rates against one US dollar.

    Attributes:
        rates: Maps a currency code to how many units 1 USD buys.
        source: Human-readable name of the source.
        source_url: Link to the source, for attribution.
        updated_at: When the source last updated its rates.
        fetched_at: When this program downloaded them.
        status: ``"live"``, ``"saved"`` (from the database) or ``"backup"``.
    """

    rates: dict
    source: str
    source_url: str
    updated_at: datetime
    fetched_at: datetime
    status: str = "live"
    base: str = field(default=BASE)

    def rate(self, code: str) -> Decimal:
        """Units of ``code`` that 1 USD buys."""
        try:
            return self.rates[code.upper()]
        except KeyError:
            raise UnknownCurrencyError(code) from None

    def cross_rate(self, from_code: str, to_code: str) -> Decimal:
        """Units of ``to_code`` that one unit of ``from_code`` buys.

        Every rate is quoted against USD, so A to B is (USD to B) / (USD to A).
        """
        return self.rate(to_code) / self.rate(from_code)

    def with_rate(self, code: str, rate: Decimal) -> "RateTable":
        """Return a copy of this table with one extra or replaced rate."""
        return replace(self, rates={**self.rates, code.upper(): rate})

    def with_status(self, status: str) -> "RateTable":
        """Return a copy of this table marked with a different status."""
        return replace(self, status=status)


def validate_rates(raw: dict) -> dict:
    """Clean a ``{code: number}`` mapping into ``{CODE: Decimal}``.

    Keeps only real ISO 4217 currencies (and gold) with a finite, positive
    rate and checks that USD is exactly 1. Crypto tokens are dropped.

    Raises:
        RateProviderError: if the data is unusable.
    """
    rates = {}
    for code, value in raw.items():
        code = str(code).upper()
        if code not in ISO_4217 and code not in METALS:
            continue
        try:
            number = Decimal(str(value))
        except InvalidOperation:
            continue
        if number.is_finite() and number > 0:
            rates[code] = number
    if rates.get(BASE) != Decimal(1):
        raise RateProviderError("Rates are not based on 1 USD.")
    if len(rates) < 10:
        raise RateProviderError("Too few currencies in response.")
    return rates


class RateProvider(ABC):
    """Base class for a source of exchange rates."""

    name = "provider"
    url = ""
    timeout = 6  # seconds

    def fetch(self) -> RateTable:
        """Download and parse the latest rates.

        Raises:
            RateProviderError: on any network, HTTP or data problem.
        """
        try:
            response = requests.get(self.url, timeout=self.timeout)
            response.raise_for_status()
            # parse_float=Decimal keeps the exact digits the API sent.
            payload = json.loads(response.text, parse_float=Decimal)
        except (requests.RequestException, ValueError) as exc:
            raise RateProviderError(f"{self.name}: {exc}") from exc
        return self.parse(payload)

    @abstractmethod
    def parse(self, payload: dict) -> RateTable:
        """Turn the provider's JSON into a :class:`RateTable`."""


class OpenERProvider(RateProvider):
    """ExchangeRate-API open access endpoint. Free, no key, daily updates.

    Their terms ask for an attribution link, which the site footer shows.
    """

    name = "ExchangeRate-API"
    url = "https://open.er-api.com/v6/latest/USD"
    home = "https://www.exchangerate-api.com"

    def parse(self, payload: dict) -> RateTable:
        if payload.get("result") != "success":
            raise RateProviderError(f"{self.name}: result was not success")
        if payload.get("base_code") != BASE:
            raise RateProviderError(f"{self.name}: unexpected base")
        try:
            updated = datetime.fromtimestamp(
                int(payload["time_last_update_unix"]), tz=timezone.utc)
            rates = validate_rates(payload["rates"])
        except (KeyError, TypeError, ValueError) as exc:
            raise RateProviderError(f"{self.name}: bad data ({exc})") from exc
        return RateTable(rates=rates, source=self.name, source_url=self.home,
                         updated_at=updated,
                         fetched_at=datetime.now(timezone.utc))


class CurrencyApiProvider(RateProvider):
    """fawazahmed0/exchange-api, served from the jsDelivr CDN. Free, no key."""

    name = "Exchange API (jsDelivr)"
    url = ("https://cdn.jsdelivr.net/npm/@fawazahmed0/currency-api@latest"
           "/v1/currencies/usd.json")
    home = "https://github.com/fawazahmed0/exchange-api"

    def parse(self, payload: dict) -> RateTable:
        try:
            updated = datetime.strptime(payload["date"], "%Y-%m-%d").replace(
                tzinfo=timezone.utc)
            rates = validate_rates(payload["usd"])
        except (KeyError, TypeError, ValueError) as exc:
            raise RateProviderError(f"{self.name}: bad data ({exc})") from exc
        return RateTable(rates=rates, source=self.name, source_url=self.home,
                         updated_at=updated,
                         fetched_at=datetime.now(timezone.utc))


class SnapshotProvider(RateProvider):
    """Rates from a JSON file in the project. Always works, never current."""

    name = "Built-in backup rates"

    def __init__(self, path: Path):
        self.path = Path(path)

    def fetch(self) -> RateTable:
        try:
            payload = json.loads(self.path.read_text(encoding="utf-8"),
                                 parse_float=Decimal)
        except (OSError, ValueError) as exc:
            raise RateProviderError(f"{self.name}: {exc}") from exc
        return self.parse(payload)

    def parse(self, payload: dict) -> RateTable:
        try:
            updated = datetime.strptime(payload["as_of"], "%Y-%m-%d").replace(
                tzinfo=timezone.utc)
            rates = validate_rates(payload["rates"])
        except (KeyError, TypeError, ValueError) as exc:
            raise RateProviderError(f"{self.name}: bad data ({exc})") from exc
        return RateTable(rates=rates, source=self.name, source_url="",
                         updated_at=updated,
                         fetched_at=datetime.now(timezone.utc),
                         status="backup")
