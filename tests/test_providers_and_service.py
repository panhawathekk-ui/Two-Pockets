from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path

import pytest

from twopockets.providers import (CurrencyApiProvider, OpenERProvider,
                                  RateProviderError, SnapshotProvider)
from twopockets.rate_service import RateService

from .conftest import RATES, FakeProvider, make_table

SNAPSHOT = Path(__file__).resolve().parent.parent / "twopockets" / "snapshot_rates.json"
SAMPLE_RATES = {k: v for k, v in RATES.items()}


def test_open_er_parses_success():
    payload = {"result": "success", "base_code": "USD",
               "time_last_update_unix": 1764460801,
               "rates": {**SAMPLE_RATES, "XAU": Decimal("0.0003")}}
    table = OpenERProvider().parse(payload)
    assert table.rate("KHR") == Decimal("4020")
    assert table.rate("XAU") == Decimal("0.0003")  # gold is kept
    assert table.status == "live"


@pytest.mark.parametrize("payload", [
    {"result": "error", "error-type": "unsupported-code"},
    {"result": "success", "base_code": "EUR", "time_last_update_unix": 1, "rates": SAMPLE_RATES},
    {"result": "success", "base_code": "USD", "rates": SAMPLE_RATES},
    {"result": "success", "base_code": "USD", "time_last_update_unix": 1,
     "rates": {"USD": 1, "KHR": 4000}},
])
def test_open_er_rejects_bad_payloads(payload):
    with pytest.raises(RateProviderError):
        OpenERProvider().parse(payload)


def test_currency_api_parses_and_drops_crypto():
    payload = {"date": "2026-11-30",
               "usd": {**{k.lower(): v for k, v in SAMPLE_RATES.items()},
                       "btc": Decimal("0.00001"), "1inch": Decimal("3")}}
    table = CurrencyApiProvider().parse(payload)
    assert table.rate("khr") == Decimal("4020")
    assert "BTC" not in table.rates and "1INCH" not in table.rates


def test_negative_and_zero_rates_dropped():
    payload = {"date": "2026-11-30",
               "usd": {**{k.lower(): v for k, v in SAMPLE_RATES.items()},
                       "mxn": -3, "brl": 0}}
    table = CurrencyApiProvider().parse(payload)
    assert "MXN" not in table.rates and "BRL" not in table.rates


def test_snapshot_file_loads():
    table = SnapshotProvider(SNAPSHOT).fetch()
    assert table.status == "backup"
    assert 3900 < table.rate("KHR") < 4200


def test_snapshot_missing_file(tmp_path):
    with pytest.raises(RateProviderError):
        SnapshotProvider(tmp_path / "nope.json").fetch()


def test_network_failure_becomes_provider_error(monkeypatch):
    import requests

    def boom(*args, **kwargs):
        raise requests.ConnectionError("offline")

    monkeypatch.setattr(requests, "get", boom)
    with pytest.raises(RateProviderError):
        OpenERProvider().fetch()


# RateService ------------------------------------------------------------

def service(db, providers, now):
    clock = {"now": now}
    svc = RateService(providers, SnapshotProvider(SNAPSHOT), db,
                      clock=lambda: clock["now"])
    return svc, clock


NOW = datetime(2026, 11, 30, 7, tzinfo=timezone.utc)


def test_first_provider_wins_and_is_saved(db):
    first, second = FakeProvider(name="A"), FakeProvider(name="B")
    svc, _ = service(db, [first, second], NOW)
    assert svc.get_table().source == "A"
    assert second.calls == 0
    assert db.latest_rates().source == "A"


def test_falls_through_to_second_provider(db):
    svc, _ = service(db, [FakeProvider(fail=True, name="A"),
                          FakeProvider(name="B")], NOW)
    assert svc.get_table().source == "B"
    assert len(svc.last_errors) == 1


def test_uses_cache_within_ttl(db):
    provider = FakeProvider()
    svc, clock = service(db, [provider], NOW)
    svc.get_table()
    clock["now"] = NOW + timedelta(minutes=30)
    svc.get_table()
    assert provider.calls == 1
    clock["now"] = NOW + timedelta(hours=2)
    svc.get_table()
    assert provider.calls == 2


def test_offline_uses_saved_rates(db):
    db.save_rates(make_table(source="Yesterday"))
    svc, _ = service(db, [FakeProvider(fail=True)], NOW)
    table = svc.get_table()
    assert table.status == "saved"
    assert table.source == "Yesterday"


def test_offline_with_nothing_saved_uses_backup(db):
    svc, _ = service(db, [FakeProvider(fail=True)], NOW)
    assert svc.get_table().status == "backup"


def test_offline_does_not_retry_every_request(db):
    provider = FakeProvider(fail=True)
    svc, clock = service(db, [provider], NOW)
    svc.get_table()
    clock["now"] = NOW + timedelta(minutes=1)
    svc.get_table()
    assert provider.calls == 1
