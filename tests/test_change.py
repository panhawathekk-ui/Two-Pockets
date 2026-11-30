from decimal import Decimal as D

import pytest

from twopockets.change import (KHR_NOTES, USD_NOTES, ChangeCalculator,
                               ChangeError, NotEnoughPaid, break_into_notes)


@pytest.fixture
def calc():
    return ChangeCalculator(4000)


def test_classic_coffee(calc):
    # $7.35 paid with $10: $2 and 2,600 riel back.
    r = calc.calculate(D("7.35"), "USD", D("10"), D("0"))
    assert (r.dollars, r.riel) == (2, 2600)
    assert r.dollar_notes == [(1, 2)]
    assert r.riel_notes == [(2000, 1), (500, 1), (100, 1)]
    assert r.rounding_khr == 0


def test_riel_price_paid_with_mixed_cash(calc):
    # 23,500 riel bill paid with $5 and 5,000 riel = 25,000 riel.
    r = calc.calculate(D("23500"), "KHR", D("5"), D("5000"))
    assert (r.dollars, r.riel) == (0, 1500)


def test_rounds_to_nearest_100_riel(calc):
    # $1.99 paid with $5: owed $3.01 = 3 dollars + 40 riel -> 0 riel.
    r = calc.calculate(D("1.99"), "USD", D("5"), D("0"))
    assert (r.dollars, r.riel) == (3, 0)
    assert r.rounding_khr == -40
    # $1.24 paid with $2: owed 3,040 riel -> 3,000.
    r = calc.calculate(D("1.24"), "USD", D("2"), D("0"))
    assert (r.dollars, r.riel) == (0, 3000)


def test_half_rounds_up(calc):
    # owed 3,050 riel -> 3,100
    r = calc.calculate(D("950"), "KHR", D("1"), D("0"))
    assert r.riel == 3100


def test_rounding_carries_into_a_dollar(calc):
    # owed $1.995 = 1 dollar + 3,980 riel, which rounds to 4,000 = 1 more dollar.
    r = calc.calculate(D("0.005"), "USD", D("2"), D("0"))
    assert (r.dollars, r.riel) == (2, 0)


def test_all_riel_mode(calc):
    r = calc.calculate(D("7.35"), "USD", D("10"), D("0"), mode="riel")
    assert (r.dollars, r.riel) == (0, 10600)
    assert r.riel_notes == [(10000, 1), (500, 1), (100, 1)]


def test_exact_payment(calc):
    r = calc.calculate(D("5"), "USD", D("5"), D("0"))
    assert r.is_exact_payment


def test_not_enough_paid(calc):
    with pytest.raises(NotEnoughPaid) as err:
        calc.calculate(D("12"), "USD", D("10"), D("4000"))
    assert err.value.short_khr == D("4000")
    assert err.value.short_usd == D("1")


def test_market_difference(calc):
    # At market 4,020 the 0.65 dollar remainder is 2,613 riel; shop gives 2,600.
    r = calc.calculate(D("7.35"), "USD", D("10"), D("0"), market_rate=D("4020"))
    assert r.market_difference_khr == 13


def test_shop_rate_validation():
    for bad in ("abc", 50, 4000.5, 20000):
        with pytest.raises(ChangeError):
            ChangeCalculator(bad)


def test_bad_inputs(calc):
    with pytest.raises(ChangeError):
        calc.calculate(D("0"), "USD", D("1"), D("0"))
    with pytest.raises(ChangeError):
        calc.calculate(D("1"), "THB", D("1"), D("0"))
    with pytest.raises(ChangeError):
        calc.calculate(D("1"), "USD", D("2"), D("0"), mode="coins")


def test_riel_notes_always_add_up():
    # Every multiple of 100 riel up to 200,000 can be paid exactly.
    for amount in range(0, 200_001, 100):
        notes = break_into_notes(amount, KHR_NOTES)
        assert sum(n * c for n, c in notes) == amount


def test_dollar_notes():
    assert break_into_notes(187, USD_NOTES) == [(100, 1), (50, 1), (20, 1),
                                                (10, 1), (5, 1), (1, 2)]


def test_notes_reject_impossible_amount():
    with pytest.raises(ChangeError):
        break_into_notes(150, KHR_NOTES)
