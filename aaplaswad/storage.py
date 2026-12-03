import json
import sqlite3
from contextlib import contextmanager
from datetime import date, datetime, timezone
from pathlib import Path

from .validation import ValidationError, canonical, normalize_orders, rows_to_orders


class Store:
    def __init__(self, settings):
        self.settings = settings
        Path(settings.database).parent.mkdir(parents=True, exist_ok=True)
        with self.connect() as connection:
            connection.executescript("""
                PRAGMA journal_mode=WAL;
                CREATE TABLE IF NOT EXISTS metadata (key TEXT PRIMARY KEY, value TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS orders (
                    order_id TEXT PRIMARY KEY, day TEXT NOT NULL,
                    customer_id TEXT NOT NULL, status TEXT NOT NULL, payload TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS orders_day ON orders(day);
                CREATE TABLE IF NOT EXISTS coverage (day TEXT PRIMARY KEY, imported_at TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS reports (
                    id TEXT PRIMARY KEY, day TEXT NOT NULL,
                    fingerprint TEXT NOT NULL, payload TEXT NOT NULL, created_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS reports_day ON reports(day);
                CREATE TABLE IF NOT EXISTS deliveries (
                    id TEXT PRIMARY KEY, report_id TEXT NOT NULL, status TEXT NOT NULL,
                    payload TEXT NOT NULL, provider_id TEXT, updated_at TEXT NOT NULL
                );
            """)
            for key, value in (("currency", settings.currency), ("timezone", settings.timezone)):
                existing = connection.execute("SELECT value FROM metadata WHERE key=?", (key,)).fetchone()
                if existing and existing["value"] != value:
                    raise ValidationError(f"Database {key} differs from configuration; use a new database and reimport source data")
                connection.execute("INSERT OR IGNORE INTO metadata VALUES (?, ?)", (key, value))

    @contextmanager
    def connect(self):
        connection = sqlite3.connect(self.settings.database, timeout=30)
        connection.row_factory = sqlite3.Row
        try:
            with connection:
                yield connection
        finally:
            connection.close()

    def ingest(self, payload):
        if not isinstance(payload, dict) or (("orders" in payload) == ("rows" in payload)):
            raise ValidationError("Provide exactly one of orders or rows")
        orders = rows_to_orders(payload["rows"]) if "rows" in payload else payload["orders"]
        orders, duplicates = normalize_orders(orders, self.settings)
        covered_dates = payload.get("covered_dates", [])
        if not isinstance(covered_dates, list):
            raise ValidationError("covered_dates must be a list of YYYY-MM-DD dates")
        try:
            days = {date.fromisoformat(day).isoformat() for day in covered_dates}
        except (ValueError, TypeError) as error:
            raise ValidationError("covered_dates must contain YYYY-MM-DD dates") from error
        days.update(order["date"] for order in orders)
        inserted = updated = unchanged = 0
        with self.connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            for order in orders:
                existing = connection.execute("SELECT payload FROM orders WHERE order_id=?",
                                              (order["order_id"],)).fetchone()
                serialized = canonical(order)
                if existing and existing["payload"] == serialized:
                    unchanged += 1
                    continue
                updated += int(existing is not None)
                inserted += int(existing is None)
                connection.execute("INSERT INTO orders VALUES (?, ?, ?, ?, ?) ON CONFLICT(order_id) "
                                   "DO UPDATE SET day=excluded.day, customer_id=excluded.customer_id, "
                                   "status=excluded.status, payload=excluded.payload",
                                   (order["order_id"], order["date"], order["customer_id"],
                                    order["status"], serialized))
            for day in days:
                connection.execute("INSERT OR REPLACE INTO coverage VALUES (?, ?)", (day, now()))
        return {"inserted": inserted, "updated": updated, "unchanged": unchanged,
                "duplicate_orders": duplicates, "covered_dates": sorted(days)}

    def snapshot(self, through):
        with self.connect() as connection:
            connection.execute("BEGIN")
            orders = [json.loads(row["payload"]) for row in connection.execute(
                "SELECT payload FROM orders WHERE day<=? ORDER BY day, order_id", (through,))]
            coverage = {row["day"] for row in connection.execute("SELECT day FROM coverage WHERE day<=?", (through,))}
        return orders, coverage

    def report(self, report_id):
        with self.connect() as connection:
            row = connection.execute("SELECT payload FROM reports WHERE id=?", (report_id,)).fetchone()
        return json.loads(row["payload"]) if row else None

    def save_report(self, report):
        with self.connect() as connection:
            connection.execute("INSERT OR IGNORE INTO reports VALUES (?, ?, ?, ?, ?)", (
                report["id"], report["date"], report["fingerprint"], canonical(report), report["created_at"]))
        return self.report(report["id"])

    def recent_reports(self, limit=30):
        with self.connect() as connection:
            return [json.loads(row["payload"]) for row in connection.execute(
                "SELECT payload FROM reports ORDER BY day DESC, created_at DESC LIMIT ?", (limit,))]


def now():
    return datetime.now(timezone.utc).isoformat()
