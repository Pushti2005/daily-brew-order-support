"""SQLite database schema, indexes, and CSV ingestion helpers."""

from __future__ import annotations

import csv
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS orders (
    order_id TEXT PRIMARY KEY,
    customer_phone TEXT NOT NULL,
    customer_name TEXT NOT NULL,
    created_at TEXT NOT NULL,
    status TEXT NOT NULL,
    courier TEXT NOT NULL DEFAULT '',
    awb TEXT NOT NULL DEFAULT '',
    pincode TEXT NOT NULL DEFAULT '',
    items TEXT NOT NULL,
    total INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS tickets (
    ticket_id TEXT PRIMARY KEY,
    customer_phone TEXT NOT NULL,
    created_at TEXT NOT NULL,
    channel TEXT NOT NULL,
    message TEXT NOT NULL,
    status TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS ticket_replies (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ticket_id TEXT NOT NULL,
    reply_text TEXT NOT NULL,
    sent_at TEXT NOT NULL,
    FOREIGN KEY (ticket_id) REFERENCES tickets(ticket_id)
);

CREATE INDEX IF NOT EXISTS idx_orders_phone_created
    ON orders(customer_phone, created_at DESC);

CREATE INDEX IF NOT EXISTS idx_orders_awb
    ON orders(awb);

CREATE INDEX IF NOT EXISTS idx_orders_status_created
    ON orders(status, created_at);

CREATE INDEX IF NOT EXISTS idx_tickets_status_phone
    ON tickets(status, customer_phone);
"""


@contextmanager
def get_connection(db_path: Path) -> Iterator[sqlite3.Connection]:
    """Yield a SQLite connection with row access and close it on exit."""
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
    finally:
        conn.close()


def init_db(
    db_path: Path,
    orders_csv: Path,
    tickets_csv: Path,
    rebuild: bool = False,
) -> None:
    """Create schema/indexes and load CSVs if empty or rebuild=True."""
    db_path.parent.mkdir(parents=True, exist_ok=True)
    with get_connection(db_path) as conn:
        conn.executescript(SCHEMA_SQL)

        existing_orders = conn.execute("SELECT COUNT(*) FROM orders").fetchone()[0]
        if not rebuild and existing_orders > 0:
            return

        if rebuild:
            conn.execute("DELETE FROM ticket_replies")
            conn.execute("DELETE FROM tickets")
            conn.execute("DELETE FROM orders")

        with orders_csv.open("r", newline="", encoding="utf-8") as f:
            orders_rows = [
                (
                    row["order_id"].strip(),
                    row["customer_phone"].strip(),
                    row["customer_name"].strip(),
                    row["created_at"].strip(),
                    row["status"].strip().lower(),
                    row["courier"].strip(),
                    row["awb"].strip(),
                    row["pincode"].strip(),
                    row["items"].strip(),
                    int(row["total"]),
                )
                for row in csv.DictReader(f)
            ]

        with tickets_csv.open("r", newline="", encoding="utf-8") as f:
            ticket_rows = [
                (
                    row["ticket_id"].strip(),
                    row["customer_phone"].strip(),
                    row["created_at"].strip(),
                    row["channel"].strip().lower(),
                    row["message"].strip(),
                    row["status"].strip().lower(),
                )
                for row in csv.DictReader(f)
            ]

        conn.executemany(
            """
            INSERT INTO orders (
                order_id, customer_phone, customer_name, created_at,
                status, courier, awb, pincode, items, total
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            orders_rows,
        )
        conn.executemany(
            """
            INSERT INTO tickets (
                ticket_id, customer_phone, created_at, channel, message, status
            ) VALUES (?, ?, ?, ?, ?, ?)
            """,
            ticket_rows,
        )
        conn.commit()
