from datetime import datetime, timedelta, timezone
from decimal import Decimal as D

import pytest

from twopockets.gold import (GRAMS_PER_TROY_OUNCE, GoldError, GoldQuote,
                             GoldService, check_price)
from twopockets.providers import RateProviderError

from .conftest import FakeGold, make_table

NOW = datetime(2026, 11, 30, 7, tzinfo=timezone.utc)
QUOTE = GoldQuote(D("4000"), "Test", NOW)


def test_one_ounce_is_the_spot_price():
    assert QUOTE.value_usd(D(1), "ounce") == D("4000")


def test_one_chi_is_3_75_grams():
    expected = D("3.75") / GRAMS_PER_TROY_OUNCE * 4000
    assert QUOTE.value_usd(D(1), "chi") == expected
    assert round(QUOTE.value_usd(D(1), "chi"), 2) == D("482.26")


def test_damlung_is_ten_chi_and_chi_is_ten_hun():
    assert QUOTE.value_usd(D(1), "damlung") == QUOTE.value_usd(D(10), "chi")
    assert QUOTE.value_usd(D(1), "chi") == QUOTE.value_usd(D(10), "hun")


def test_purity_scales_value():
    pure = QUOTE.value_usd(D(1), "gram")
    assert abs(QUOTE.value_usd(D(1), "gram", "18k") - pure * D("0.75")) < D("1e-20")


def test_bad_gold_inputs():
    with pytest.raises(GoldError):
        QUOTE.value_usd(D(1), "bucket")
    with pytest.raises(GoldError):
        QUOTE.value_usd(D(1), "chi", "99k")
    with pytest.raises(GoldError):
        QUOTE.value_usd(D(-1), "chi")


@pytest.mark.parametrize("price", ["0", "5", "999999", "abc", "NaN"])
def test_check_price_rejects_nonsense(price):
    with pytest.raises(RateProviderError):
        check_price(price)


def make_service(db, sources):
    clock = {"now": NOW}
    svc = GoldService(sources, db, D("3975.53"), NOW, clock=lambda: clock["now"])
    return svc, clock


def test_uses_gold_already_in_live_table(db):
    source = FakeGold()
    svc, _ = make_service(db, [source])
    table = make_table(rates={**make_table().rates, "XAU": D("1") / D("4100")})
    quote = svc.get_quote(table)
    assert round(quote.usd_per_ounce, 2) == D("4100.00")
    assert source.calls == 0


def test_falls_back_through_sources_then_saves(db):
    svc, _ = make_service(db, [FakeGold(fail=True), FakeGold(price="3900", name="B")])
    quote = svc.get_quote(make_table())
    assert quote.source == "B" and quote.status == "live"
    assert db.latest_gold().usd_per_ounce == D("3900")


def test_offline_uses_saved_then_backup(db):
    svc, _ = make_service(db, [FakeGold(fail=True)])
    assert svc.get_quote().status == "backup"
    db.save_gold(GoldQuote(D("3888"), "Earlier", NOW - timedelta(days=1)))
    svc2, _ = make_service(db, [FakeGold(fail=True)])
    quote = svc2.get_quote()
    assert quote.status == "saved" and quote.usd_per_ounce == D("3888")


def test_gold_page_and_api(client):
    html = client.get("/").get_data(as_text=True)
    assert "Gold, by the chi and damlung" in html
    assert "482.26" in html  # 1 chi at $4,000/oz
    data = client.get("/api/gold?weight=1&unit=damlung&purity=24k").get_json()
    assert data["value_usd"] == "4822.61"
    assert data["value_khr"] == "19386900"  # 4822.61... x 4020
    assert client.get("/api/gold?weight=1&unit=bucket").status_code == 400


def test_gold_is_convertible(client):
    data = client.get("/api/convert?amount=1&from=XAU&to=USD").get_json()
    assert data["result"] == "4000.00"


def test_gold_fragment(client):
    html = client.get("/fragment/gold?weight=2&unit=chi&purity=22k").get_data(as_text=True)
    assert "883.50" in html  # 2 chi x 0.916 x 482.26
