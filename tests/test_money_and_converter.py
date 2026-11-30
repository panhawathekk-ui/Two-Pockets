from decimal import Decimal

import pytest

from twopockets.converter import convert
from twopockets.money import (AmountError, format_money, format_rate,
                              parse_amount)
from twopockets.providers import UnknownCurrencyError


@pytest.mark.parametrize("text, expected", [
    ("100", Decimal("100")),
    ("1,250.50", Decimal("1250.50")),
    ("$20", Decimal("20")),
    ("40 000", Decimal("40000")),
    ("  7.35 ", Decimal("7.35")),
    ("", Decimal("0")),
    (None, Decimal("0")),
])
def test_parse_amount_accepts_common_inputs(text, expected):
    assert parse_amount(text) == expected


@pytest.mark.parametrize("text", ["abc", "-5", "NaN", "Infinity", "1e13", "1.2.3"])
def test_parse_amount_rejects_bad_inputs(text):
    with pytest.raises(AmountError):
        parse_amount(text)


def test_parse_amount_can_reject_zero():
    with pytest.raises(AmountError):
        parse_amount("0", allow_zero=False)


def test_decimal_avoids_float_error():
    # 0.1 + 0.2 != 0.3 with floats; with Decimal it is exact.
    assert parse_amount("0.1") + parse_amount("0.2") == Decimal("0.3")


def test_usd_to_khr(table):
    result = convert(Decimal("100"), "USD", "KHR", table)
    assert result.result == Decimal("402000")
    assert result.rate == Decimal("4020")


def test_khr_to_usd_rounds_to_cents(table):
    result = convert(Decimal("10000"), "KHR", "USD", table)
    # 10000 / 4020 = 2.48756...
    assert result.result == Decimal("2.49")


def test_cross_rate_goes_through_usd(table):
    result = convert(Decimal("1"), "EUR", "KHR", table)
    assert result.rate == Decimal("4020") / Decimal("0.8955")
    assert result.result == Decimal("4489")  # riel shown without decimals


def test_zero_decimal_currency(table):
    result = convert(Decimal("3"), "USD", "JPY", table)
    assert result.result == Decimal("467")  # 466.5 rounds half up


def test_same_currency_is_identity(table):
    result = convert(Decimal("12.34"), "THB", "thb", table)
    assert result.result == Decimal("12.34")
    assert result.rate == 1


def test_round_trip_is_consistent(table):
    there = convert(Decimal("250"), "USD", "THB", table)
    back = convert(there.exact, "THB", "USD", table)
    assert back.result == Decimal("250.00")


def test_unknown_currency(table):
    with pytest.raises(UnknownCurrencyError):
        convert(Decimal("1"), "USD", "XYZ", table)


def test_format_money_and_rate():
    assert format_money(Decimal("402000"), "KHR") == "402,000"
    assert format_money(Decimal("2.5"), "USD") == "2.50"
    assert format_money(2600, "KHR") == "2,600"
    assert format_rate(Decimal("4020")) == "4,020"
    assert format_rate(Decimal("33.6200")) == "33.62"
    assert format_rate(Decimal("0.000248756")) == "0.0002488"
