"""The Flask website: pages, HTML fragments and a small JSON API."""

import json
import logging
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path

from flask import Flask, jsonify, redirect, render_template, request, url_for

from .change import ChangeCalculator, ChangeError, NotEnoughPaid
from .converter import convert
from .currencies import FEATURED, METALS, get_currency, sort_codes
from .gold import PURITIES, UNITS, CurrencyApiGold, GoldError, GoldService, XausGold
from .money import AmountError, format_money, format_rate, parse_amount, round_money
from .providers import (CurrencyApiProvider, OpenERProvider, SnapshotProvider,
                        UnknownCurrencyError)
from .rate_service import RateService
from .storage import Database

PACKAGE_DIR = Path(__file__).resolve().parent
PHNOM_PENH = timezone(timedelta(hours=7), "ICT")  # Cambodia has no daylight saving

log = logging.getLogger(__name__)


def create_app(config=None) -> Flask:
    """Build and configure the Flask app.

    Args:
        config: Optional settings that override the defaults, e.g.
            ``{"DB_PATH": ..., "PROVIDERS": [...]}`` in tests.
    """
    app = Flask(__name__)
    app.config.update(
        DB_PATH=PACKAGE_DIR.parent / "instance" / "twopockets.db",
        PROVIDERS=None,
        GOLD_SOURCES=None,
        SNAPSHOT_PATH=PACKAGE_DIR / "snapshot_rates.json",
        DEFAULT_SHOP_RATE=4_000,
    )
    if config:
        app.config.update(config)

    logging.basicConfig(level=logging.INFO,
                        format="%(asctime)s %(levelname)s %(name)s: %(message)s")

    database = Database(app.config["DB_PATH"])
    providers = app.config["PROVIDERS"]
    if providers is None:
        providers = [OpenERProvider(), CurrencyApiProvider()]
    service = RateService(providers, SnapshotProvider(app.config["SNAPSHOT_PATH"]),
                          database)
    gold_sources = app.config["GOLD_SOURCES"]
    if gold_sources is None:
        gold_sources = [CurrencyApiGold(), XausGold()]
    snapshot = json.loads(Path(app.config["SNAPSHOT_PATH"]).read_text(encoding="utf-8"))
    gold = GoldService(
        gold_sources, database, Decimal(snapshot["gold_usd_per_ounce"]),
        datetime.strptime(snapshot["as_of"], "%Y-%m-%d").replace(tzinfo=timezone.utc))
    app.extensions["rates"] = service
    app.extensions["gold"] = gold
    app.extensions["db"] = database

    _register_filters(app)
    _register_routes(app, service, gold, database)
    return app


# Helpers ----------------------------------------------------------------

def _register_filters(app):
    app.jinja_env.filters["money"] = format_money
    app.jinja_env.filters["rate"] = format_rate
    app.jinja_env.filters["local"] = _local_time
    app.jinja_env.globals["currency"] = get_currency


def _local_time(dt, with_time=True) -> str:
    """Format a datetime in Phnom Penh time, e.g. ``30 Nov 2026, 07:00``.

    Built by hand because ``%-d`` (day without zero) fails on Windows.
    """
    local = dt.astimezone(PHNOM_PENH)
    text = f"{local.day} {local:%b %Y}"
    return f"{text}, {local:%H:%M}" if with_time else text


def _status_text(table) -> str:
    """One honest sentence about where the rates came from."""
    when = _local_time(table.updated_at, with_time=False)
    if table.status == "live":
        return f"Live rates from {table.source}, updated {when}."
    if table.status == "saved":
        return (f"Offline: showing the last saved rates from {table.source}, "
                f"updated {when}.")
    return (f"Offline: showing approximate built-in rates from {when}. "
            "Connect to the internet for live rates.")


def _gold_status(quote) -> str:
    """One honest sentence about where the gold price came from."""
    when = _local_time(quote.updated_at, with_time=False)
    price = format_money(quote.usd_per_ounce, "USD")
    if quote.status == "live":
        return f"Spot price ${price} per troy ounce from {quote.source}, updated {when}."
    if quote.status == "saved":
        return f"Offline: last saved spot price ${price} per troy ounce, from {when}."
    return (f"Offline: approximate built-in spot price ${price} per troy ounce "
            f"from {when}.")


def _current(service, gold):
    """Rates and gold together. The table's XAU always matches the quote."""
    table = service.get_table()
    quote = gold.get_quote(table)
    return table.with_rate("XAU", quote.xau_rate), quote


def _gold_from(args, quote, table):
    """Read gold-calculator fields and price the gold.

    Returns ``(values, result, error)``.
    """
    values = {
        "weight": args.get("weight", "1"),
        "unit": args.get("unit", "chi"),
        "purity": args.get("purity", "24k"),
    }
    khr = table.rates.get("KHR")
    try:
        weight = parse_amount(values["weight"])
        usd = quote.value_usd(weight, values["unit"], values["purity"])
        price_list = [
            {"label": label, "usd": quote.value_usd(Decimal(1), key, values["purity"])}
            for key, (label, _) in UNITS.items() if key in ("chi", "damlung", "gram", "ounce")
        ]
    except (AmountError, GoldError) as exc:
        return values, None, str(exc)
    for row in price_list:
        row["khr"] = row["usd"] * khr if khr else None
    result = {
        "weight": weight, "unit_label": UNITS[values["unit"]][0],
        "purity_label": PURITIES[values["purity"]][0],
        "usd": usd, "khr": usd * khr if khr else None, "price_list": price_list,
    }
    return values, result, None


def _conversion_from(args, table, *, log_it=False, database=None):
    """Read converter fields from ``args`` and convert.

    Returns ``(values, conversion, error)``.
    """
    values = {
        "amount": args.get("amount", "100"),
        "from": args.get("from", "USD").upper(),
        "to": args.get("to", "KHR").upper(),
    }
    try:
        amount = parse_amount(values["amount"])
        result = convert(amount, values["from"], values["to"], table)
    except AmountError as exc:
        return values, None, str(exc)
    except UnknownCurrencyError as exc:
        return values, None, f"{exc.args[0]} isn't available right now."
    if log_it and database is not None and amount > 0:
        database.log_conversion(amount, result.from_code, result.to_code,
                                result.result, result.rate)
    return values, result, None


def _change_from(args, table, default_rate):
    """Read change-calculator fields from ``args`` and calculate.

    Returns ``(values, result, error)``. ``values`` is None when the form
    has not been submitted yet.
    """
    if "price" not in args:
        return None, None, None
    values = {
        "price": args.get("price", ""),
        "price_currency": args.get("price_currency", "USD").upper(),
        "paid_usd": args.get("paid_usd", ""),
        "paid_khr": args.get("paid_khr", ""),
        "shop_rate": args.get("shop_rate", str(default_rate)),
        "mode": args.get("mode", "mixed"),
    }
    try:
        calc = ChangeCalculator(parse_amount(values["shop_rate"], allow_zero=False))
        result = calc.calculate(
            price=parse_amount(values["price"], allow_zero=False),
            price_currency=values["price_currency"],
            paid_usd=parse_amount(values["paid_usd"]),
            paid_khr=parse_amount(values["paid_khr"]),
            mode=values["mode"],
            market_rate=table.rates.get("KHR"))
    except NotEnoughPaid as exc:
        return values, None, (
            f"That's not enough. You still owe "
            f"{format_money(exc.short_khr, 'KHR')} riel "
            f"(${format_money(exc.short_usd, 'USD')}).")
    except (AmountError, ChangeError) as exc:
        return values, None, str(exc)
    return values, result, None


def _rate_board(table, database):
    """Rows for the rate board: featured currencies present in ``table``."""
    khr = table.rates.get("KHR")
    rows = []
    for code in FEATURED:
        if code == "USD" or code in METALS or code not in table.rates:
            continue
        per_usd = table.rates[code]
        history = database.rate_history(code, limit=8)
        trend = None
        if len(history) >= 2:
            first, last = history[0][1], history[-1][1]
            # Positive trend means the dollar buys more of this currency.
            trend = (last - first) / first * 100
        rows.append({
            "currency": get_currency(code),
            "per_usd": per_usd,
            "in_khr": (khr / per_usd) if khr and code != "KHR" else None,
            "trend": trend,
            "days": len(history),
        })
    return rows


def _options(table):
    return [get_currency(code) for code in sort_codes(table.rates)]


# Routes -----------------------------------------------------------------

def _register_routes(app, service, gold, database):

    @app.get("/")
    def index():
        table, quote = _current(service, gold)
        gold_values, gold_result, gold_error = _gold_from(request.args, quote, table)
        conv_values, conversion, conv_error = _conversion_from(
            request.args, table, log_it="amount" in request.args,
            database=database)
        change_values, change, change_error = _change_from(
            request.args, table, app.config["DEFAULT_SHOP_RATE"])
        return render_template(
            "index.html",
            table=table, status=_status_text(table), options=_options(table),
            conv=conv_values, conversion=conversion, conv_error=conv_error,
            change_values=change_values or {
                "price": "", "price_currency": "USD", "paid_usd": "",
                "paid_khr": "", "shop_rate": str(app.config["DEFAULT_SHOP_RATE"]),
                "mode": "mixed"},
            change=change, change_error=change_error,
            gold=gold_values, gold_result=gold_result, gold_error=gold_error,
            gold_status=_gold_status(quote), quote=quote,
            units=UNITS, purities=PURITIES,
            board=_rate_board(table, database),
            history=database.recent_conversions())

    @app.get("/fragment/convert")
    def convert_fragment():
        table, _ = _current(service, gold)
        _, conversion, error = _conversion_from(
            request.args, table, log_it=request.args.get("log") == "1",
            database=database)
        return render_template("_conversion.html", conversion=conversion,
                               conv_error=error, table=table)

    @app.get("/fragment/change")
    def change_fragment():
        table = service.get_table()
        _, change, error = _change_from(request.args, table,
                                        app.config["DEFAULT_SHOP_RATE"])
        return render_template("_change.html", change=change,
                               change_error=error)

    @app.get("/fragment/gold")
    def gold_fragment():
        table, quote = _current(service, gold)
        _, result, error = _gold_from(request.args, quote, table)
        return render_template("_gold.html", gold_result=result,
                               gold_error=error)

    @app.get("/fragment/history")
    def history_fragment():
        return render_template("_history.html",
                               history=database.recent_conversions())

    @app.post("/history/clear")
    def clear_history():
        database.clear_conversions()
        return redirect(url_for("index", _anchor="history"))

    # JSON API ---------------------------------------------------------

    @app.get("/api/rates")
    def api_rates():
        table, _ = _current(service, gold)
        return jsonify(
            base=table.base, source=table.source, status=table.status,
            updated_at=table.updated_at.isoformat(),
            rates={code: str(rate) for code, rate in table.rates.items()})

    @app.get("/api/convert")
    def api_convert():
        table, _ = _current(service, gold)
        _, conversion, error = _conversion_from(request.args, table)
        if error:
            return jsonify(error=error), 400
        return jsonify(
            amount=str(conversion.amount), from_code=conversion.from_code,
            to_code=conversion.to_code, rate=str(conversion.rate),
            result=str(conversion.result), source=table.source,
            status=table.status, updated_at=table.updated_at.isoformat())

    @app.get("/api/change")
    def api_change():
        table = service.get_table()
        values, change, error = _change_from(request.args, table,
                                             app.config["DEFAULT_SHOP_RATE"])
        if values is None:
            return jsonify(error="Missing 'price'."), 400
        if error:
            return jsonify(error=error), 400
        return jsonify(
            shop_rate=change.shop_rate, owed_khr=str(change.owed_khr),
            dollars=change.dollars, riel=change.riel,
            dollar_notes=change.dollar_notes, riel_notes=change.riel_notes,
            rounding_khr=change.rounding_khr,
            market_difference_khr=change.market_difference_khr)

    @app.get("/api/gold")
    def api_gold():
        table, quote = _current(service, gold)
        _, result, error = _gold_from(request.args, quote, table)
        if error:
            return jsonify(error=error), 400
        return jsonify(
            usd_per_ounce=str(quote.usd_per_ounce), source=quote.source,
            status=quote.status, updated_at=quote.updated_at.isoformat(),
            weight=str(result["weight"]), value_usd=str(round_money(result["usd"], "USD")),
            value_khr=str(round_money(result["khr"], "KHR")) if result["khr"] else None)

    @app.errorhandler(404)
    def not_found(_):
        return render_template("404.html"), 404
