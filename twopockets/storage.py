"""SQLite storage for saved rate tables and conversion history.

Saving every successful download means the site keeps working offline,
and over several days it builds up a small rate history.
"""

import json
import logging
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path

from .gold import GoldQuote
from .providers import RateTable

log = logging.getLogger(__name__)

SCHEMA = """
CREATE TABLE IF NOT EXISTS rate_snapshots (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    source      TEXT NOT NULL,
    source_url  TEXT NOT NULL,
    updated_at  TEXT NOT NULL,
    fetched_at  TEXT NOT NULL,
    rates_json  TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS gold_prices (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    source         TEXT NOT NULL,
    usd_per_ounce  TEXT NOT NULL,
    updated_at     TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS conversions (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    created_at  TEXT NOT NULL,
    amount      TEXT NOT NULL,
    from_code   TEXT NOT NULL,
    to_code     TEXT NOT NULL,
    result      TEXT NOT NULL,
    rate        TEXT NOT NULL
);
"""


class Database:
    """Thin wrapper around one SQLite file."""

    def __init__(self, path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as conn:
            conn.executescript(SCHEMA)

    @contextmanager
    def _connect(self):
        conn = sqlite3.connect(self.path)
        conn.row_factory = sqlite3.Row
        try:
            yield conn
            conn.commit()
        finally:
            conn.close()

    # Rate snapshots -----------------------------------------------------

    def save_rates(self, table: RateTable) -> None:
        """Store a downloaded rate table, once per source update."""
        updated = table.updated_at.isoformat()
        with self._connect() as conn:
            exists = conn.execute(
                "SELECT 1 FROM rate_snapshots WHERE source = ? AND updated_at = ?",
                (table.source, updated)).fetchone()
            if exists:
                return
            conn.execute(
                "INSERT INTO rate_snapshots "
                "(source, source_url, updated_at, fetched_at, rates_json) "
                "VALUES (?, ?, ?, ?, ?)",
                (table.source, table.source_url, updated,
                 table.fetched_at.isoformat(),
                 json.dumps({k: str(v) for k, v in table.rates.items()})))
        log.info("Saved %d rates from %s", len(table.rates), table.source)

    def latest_rates(self):
        """Return the most recently updated saved table, or None."""
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM rate_snapshots "
                "ORDER BY updated_at DESC, id DESC LIMIT 1").fetchone()
        if row is None:
            return None
        return RateTable(
            rates={k: Decimal(v) for k, v in json.loads(row["rates_json"]).items()},
            source=row["source"],
            source_url=row["source_url"],
            updated_at=datetime.fromisoformat(row["updated_at"]),
            fetched_at=datetime.fromisoformat(row["fetched_at"]),
            status="saved")

    def rate_history(self, code: str, limit: int = 30):
        """Return ``[(updated_at, rate), ...]`` for one currency, oldest first.

        Keeps one value per calendar day so a site restarted many times in
        a day does not crowd the history.
        """
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT updated_at, rates_json FROM rate_snapshots "
                "ORDER BY updated_at DESC LIMIT ?", (limit * 3,)).fetchall()
        by_day = {}
        for row in rows:
            when = datetime.fromisoformat(row["updated_at"])
            rates = json.loads(row["rates_json"])
            if code in rates and when.date() not in by_day:
                by_day[when.date()] = (when, Decimal(rates[code]))
        history = sorted(by_day.values())
        return history[-limit:]

    # Gold prices ----------------------------------------------------------

    def save_gold(self, quote: GoldQuote) -> None:
        """Store a live gold quote, once per source update."""
        updated = quote.updated_at.isoformat()
        with self._connect() as conn:
            exists = conn.execute(
                "SELECT 1 FROM gold_prices WHERE source = ? AND updated_at = ?",
                (quote.source, updated)).fetchone()
            if not exists:
                conn.execute(
                    "INSERT INTO gold_prices (source, usd_per_ounce, updated_at) "
                    "VALUES (?, ?, ?)",
                    (quote.source, str(quote.usd_per_ounce), updated))

    def latest_gold(self):
        """Return the most recent saved gold quote, or None."""
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM gold_prices "
                "ORDER BY updated_at DESC, id DESC LIMIT 1").fetchone()
        if row is None:
            return None
        return GoldQuote(Decimal(row["usd_per_ounce"]), row["source"],
                         datetime.fromisoformat(row["updated_at"]), "saved")

    # Conversion history -------------------------------------------------

    def log_conversion(self, amount, from_code, to_code, result, rate) -> None:
        """Record one conversion the user made."""
        with self._connect() as conn:
            conn.execute(
                "INSERT INTO conversions "
                "(created_at, amount, from_code, to_code, result, rate) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                (datetime.now(timezone.utc).isoformat(), str(amount),
                 from_code, to_code, str(result), str(rate)))

    def recent_conversions(self, limit: int = 6):
        """Return the latest conversions as dictionaries, newest first."""
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM conversions ORDER BY id DESC LIMIT ?",
                (limit,)).fetchall()
        return [
            {
                "created_at": datetime.fromisoformat(r["created_at"]),
                "amount": Decimal(r["amount"]),
                "from_code": r["from_code"],
                "to_code": r["to_code"],
                "result": Decimal(r["result"]),
                "rate": Decimal(r["rate"]),
            }
            for r in rows
        ]

    def clear_conversions(self) -> None:
        """Delete the conversion history."""
        with self._connect() as conn:
            conn.execute("DELETE FROM conversions")
