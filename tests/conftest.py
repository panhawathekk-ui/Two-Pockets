"""Shared test fixtures. No test touches the internet."""

from datetime import datetime, timezone
from decimal import Decimal

import pytest

from twopockets.gold import GoldQuote, GoldSource
from twopockets.providers import RateProvider, RateProviderError, RateTable
from twopockets.storage import Database
from twopockets.web import create_app

RATES = {
    "USD": Decimal("1"), "KHR": Decimal("4020"), "THB": Decimal("33.62"),
    "EUR": Decimal("0.8955"), "JPY": Decimal("155.5"), "VND": Decimal("25602"),
    "GBP": Decimal("0.7492"), "SGD": Decimal("1.2818"), "CNY": Decimal("6.6706"),
    "AUD": Decimal("1.4555"), "INR": Decimal("93.9351"),
}


def make_table(rates=None, source="Fake", status="live",
               updated=datetime(2026, 11, 30, tzinfo=timezone.utc)):
    return RateTable(rates=dict(rates or RATES), source=source, source_url="",
                     updated_at=updated, fetched_at=updated, status=status)


class FakeProvider(RateProvider):
    """Returns a fixed table, or fails, and counts calls."""

    def __init__(self, table=None, fail=False, name="Fake"):
        self.table = table or make_table(source=name)
        self.fail = fail
        self.name = name
        self.calls = 0

    def fetch(self):
        self.calls += 1
        if self.fail:
            raise RateProviderError(f"{self.name} is down")
        return self.table

    def parse(self, payload):  # not used
        raise NotImplementedError


@pytest.fixture
def table():
    return make_table()


@pytest.fixture
def db(tmp_path):
    return Database(tmp_path / "test.db")


class FakeGold(GoldSource):
    """Gold at a round $4,000 an ounce, or failing."""

    def __init__(self, price="4000", fail=False, name="Fake gold"):
        self.price, self.fail, self.name, self.calls = Decimal(price), fail, name, 0

    def fetch(self):
        self.calls += 1
        if self.fail:
            raise RateProviderError(f"{self.name} is down")
        return GoldQuote(self.price, self.name,
                         datetime(2026, 11, 30, tzinfo=timezone.utc))


@pytest.fixture
def client(tmp_path):
    app = create_app({"DB_PATH": tmp_path / "web.db",
                      "PROVIDERS": [FakeProvider()],
                      "GOLD_SOURCES": [FakeGold()], "TESTING": True})
    return app.test_client()
