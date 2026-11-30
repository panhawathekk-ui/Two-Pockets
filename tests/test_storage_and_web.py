from datetime import datetime, timedelta, timezone
from decimal import Decimal

from .conftest import make_table


def test_save_and_load_rates_keeps_exact_digits(db):
    db.save_rates(make_table())
    loaded = db.latest_rates()
    assert loaded.rate("INR") == Decimal("93.9351")
    assert loaded.status == "saved"


def test_same_update_is_not_saved_twice(db):
    db.save_rates(make_table())
    db.save_rates(make_table())
    assert len(db.rate_history("KHR")) == 1


def test_rate_history_one_per_day(db):
    start = datetime(2026, 11, 24, tzinfo=timezone.utc)
    for day in range(5):
        rates = {**make_table().rates, "KHR": Decimal(4000 + day * 10)}
        db.save_rates(make_table(rates=rates, updated=start + timedelta(days=day)))
    history = db.rate_history("KHR")
    assert [r for _, r in history] == [Decimal(4000), Decimal(4010),
                                        Decimal(4020), Decimal(4030), Decimal(4040)]


def test_conversion_log(db):
    db.log_conversion(Decimal("100"), "USD", "KHR", Decimal("402000"), Decimal("4020"))
    recent = db.recent_conversions()
    assert recent[0]["result"] == Decimal("402000")
    db.clear_conversions()
    assert db.recent_conversions() == []


# Web --------------------------------------------------------------------

def test_home_page(client):
    page = client.get("/")
    assert page.status_code == 200
    html = page.get_data(as_text=True)
    assert "402,000" in html          # default 100 USD to KHR
    assert "What the shop hands back" in html


def test_api_convert(client):
    data = client.get("/api/convert?amount=100&from=USD&to=KHR").get_json()
    assert data["result"] == "402000"


def test_api_convert_errors(client):
    assert client.get("/api/convert?amount=abc&from=USD&to=KHR").status_code == 400
    assert client.get("/api/convert?amount=1&from=USD&to=ZZZ").status_code == 400


def test_api_change(client):
    data = client.get("/api/change?price=7.35&paid_usd=10").get_json()
    assert data["dollars"] == 2 and data["riel"] == 2600


def test_api_change_short_payment(client):
    response = client.get("/api/change?price=12&paid_usd=10")
    assert response.status_code == 400
    assert "still owe" in response.get_json()["error"]


def test_fragments_render(client):
    assert "2,600" in client.get(
        "/fragment/change?price=7.35&paid_usd=10").get_data(as_text=True)
    assert "4,020" in client.get(
        "/fragment/convert?amount=1&from=USD&to=KHR").get_data(as_text=True)


def test_logging_conversions_shows_in_history(client):
    client.get("/fragment/convert?amount=5&from=USD&to=THB&log=1")
    html = client.get("/fragment/history").get_data(as_text=True)
    assert "168.10" in html  # 5 * 33.62
    client.post("/history/clear")
    assert "Nothing yet" in client.get("/fragment/history").get_data(as_text=True)


def test_api_rates(client):
    data = client.get("/api/rates").get_json()
    assert data["base"] == "USD" and data["rates"]["KHR"] == "4020"


def test_404(client):
    assert client.get("/nope").status_code == 404
