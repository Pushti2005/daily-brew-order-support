"""Core business logic for Daily Brew order lookup, suggested replies, and flags."""

from __future__ import annotations

import sqlite3
from datetime import datetime, timedelta
from typing import Any

DELAY_THRESHOLD_DAYS = 7


def _now(reference_time: datetime | None = None) -> datetime:
    return reference_time or datetime.now()


def _parse_iso(ts: str) -> datetime:
    return datetime.fromisoformat(ts)


def _format_order(row: sqlite3.Row, ref_dt: datetime) -> dict[str, Any]:
    order = dict(row)
    created_dt = _parse_iso(order["created_at"])
    age_days = (ref_dt - created_dt).total_seconds() / 86400.0
    order["days_since_created"] = round(age_days, 1)
    order["is_delayed"] = order["status"] == "shipped" and created_dt < (
        ref_dt - timedelta(days=DELAY_THRESHOLD_DAYS)
    )
    return order


def suggest_reply(
    order: dict[str, Any] | None,
    ticket: dict[str, Any],
    reference_time: datetime | None = None,
) -> str:
    """Build an editable, status-based suggested reply for an open ticket."""
    if order is None:
        return (
            f"Hi! Thanks for reaching out to Daily Brew (Ticket {ticket['ticket_id']}). "
            f"We couldn't find an order linked to {ticket['customer_phone']}. "
            "Could you please share your Order ID (e.g., DB10231) so we can check right away?"
        )

    name = order["customer_name"]
    order_id = order["order_id"]
    items = order["items"]
    status = order["status"]
    courier = order.get("courier") or "our courier partner"
    awb = order.get("awb") or "pending"
    date_str = order["created_at"][:10]
    ref_dt = _now(reference_time)
    is_delayed = order.get("is_delayed")
    if is_delayed is None:
        is_delayed = status == "shipped" and _parse_iso(order["created_at"]) < (
            ref_dt - timedelta(days=DELAY_THRESHOLD_DAYS)
        )

    if status == "packed":
        return (
            f"Hi {name}, your Daily Brew order {order_id} ({items}) placed on {date_str} "
            "is packed and ready for courier pickup. We'll share your tracking AWB as soon as it's dispatched!"
        )

    if status == "shipped":
        if is_delayed:
            return (
                f"Hi {name}, we sincerely apologize for the delay on your order {order_id} ({items}). "
                f"It was shipped via {courier} (AWB: {awb}) on {date_str} and has been in transit longer than expected. "
                "We've flagged this with our courier team for priority follow-up and will update you shortly."
            )
        return (
            f"Hi {name}, your Daily Brew order {order_id} ({items}) was shipped via {courier} "
            f"on {date_str}. You can track it using AWB {awb}."
        )

    if status == "delivered":
        return (
            f"Hi {name}, our records show your order {order_id} ({items}) was delivered by {courier} "
            f"(AWB: {awb}). Could you please check with your building security or family members? "
            "If you still haven't received it, reply here and we'll investigate immediately."
        )

    if status == "returned":
        return (
            f"Hi {name}, your order {order_id} ({items}, AWB: {awb}) was marked as returned to our warehouse. "
            "Would you prefer a full refund or a free reshipment to your address? Let us know and we'll process it right away."
        )

    return (
        f"Hi {name}, we are checking the status of your order {order_id} ({items}) "
        "and will get back to you with an update shortly."
    )


def _resolve_customer_phone(conn: sqlite3.Connection, query: str) -> tuple[str | None, str | None]:
    """Resolve a phone, order_id, or AWB query to (customer_phone, matched_by)."""
    q = query.strip()
    if not q:
        return None, None

    row = conn.execute(
        "SELECT customer_phone FROM orders WHERE customer_phone = ? LIMIT 1",
        (q,),
    ).fetchone()
    if row:
        return row["customer_phone"], "phone"

    q_upper = q.upper()
    row = conn.execute(
        "SELECT customer_phone FROM orders WHERE order_id = ? LIMIT 1",
        (q_upper,),
    ).fetchone()
    if row:
        return row["customer_phone"], "order_id"

    row = conn.execute(
        "SELECT customer_phone FROM orders WHERE awb = ? AND awb != '' LIMIT 1",
        (q_upper,),
    ).fetchone()
    if row:
        return row["customer_phone"], "awb"

    row = conn.execute(
        "SELECT customer_phone FROM tickets WHERE customer_phone = ? LIMIT 1",
        (q,),
    ).fetchone()
    if row:
        return row["customer_phone"], "phone"

    return None, None


def search_orders(
    conn: sqlite3.Connection,
    query: str,
    reference_time: datetime | None = None,
) -> dict[str, Any]:
    """Search by phone, order ID, or AWB and return all customer orders newest-first."""
    ref_dt = _now(reference_time)
    phone, matched_by = _resolve_customer_phone(conn, query)
    if not phone:
        return {
            "found": False,
            "query": query.strip(),
            "matched_by": None,
            "customer_phone": None,
            "customer_name": None,
            "open_ticket_count": 0,
            "has_multiple_open_tickets": False,
            "orders": [],
            "tickets": [],
        }

    order_rows = conn.execute(
        """
        SELECT * FROM orders
        WHERE customer_phone = ?
        ORDER BY created_at DESC
        """,
        (phone,),
    ).fetchall()
    orders = [_format_order(r, ref_dt) for r in order_rows]

    ticket_rows = conn.execute(
        """
        SELECT * FROM tickets
        WHERE customer_phone = ?
        ORDER BY created_at DESC
        """,
        (phone,),
    ).fetchall()
    tickets = [dict(t) for t in ticket_rows]
    open_ticket_count = sum(1 for t in tickets if t["status"] == "open")

    return {
        "found": True,
        "query": query.strip(),
        "matched_by": matched_by,
        "customer_phone": phone,
        "customer_name": orders[0]["customer_name"] if orders else None,
        "open_ticket_count": open_ticket_count,
        "has_multiple_open_tickets": open_ticket_count > 1,
        "orders": orders,
        "tickets": tickets,
    }


def get_open_tickets(
    conn: sqlite3.Connection,
    reference_time: datetime | None = None,
) -> list[dict[str, Any]]:
    """Return open tickets paired with each customer's latest order and suggested reply."""
    ref_dt = _now(reference_time)
    open_counts = {
        r["customer_phone"]: r["cnt"]
        for r in conn.execute(
            """
            SELECT customer_phone, COUNT(*) AS cnt
            FROM tickets
            WHERE status = 'open'
            GROUP BY customer_phone
            """
        ).fetchall()
    }

    ticket_rows = conn.execute(
        """
        SELECT * FROM tickets
        WHERE status = 'open'
        ORDER BY created_at DESC
        """
    ).fetchall()

    results: list[dict[str, Any]] = []
    for t_row in ticket_rows:
        ticket = dict(t_row)
        latest_row = conn.execute(
            """
            SELECT * FROM orders
            WHERE customer_phone = ?
            ORDER BY created_at DESC
            LIMIT 1
            """,
            (ticket["customer_phone"],),
        ).fetchone()
        latest_order = _format_order(latest_row, ref_dt) if latest_row else None
        open_count = open_counts.get(ticket["customer_phone"], 1)

        results.append(
            {
                **ticket,
                "open_ticket_count": open_count,
                "has_multiple_open_tickets": open_count > 1,
                "latest_order": latest_order,
                "suggested_reply": suggest_reply(latest_order, ticket, ref_dt),
            }
        )

    return results


def get_flags(
    conn: sqlite3.Connection,
    reference_time: datetime | None = None,
) -> dict[str, Any]:
    """Return orders shipped >7 days ago (not delivered) and customers with >1 open ticket."""
    ref_dt = _now(reference_time)
    cutoff_iso = (ref_dt - timedelta(days=DELAY_THRESHOLD_DAYS)).strftime("%Y-%m-%dT%H:%M:%S")

    delayed_rows = conn.execute(
        """
        SELECT * FROM orders
        WHERE status = 'shipped' AND created_at < ?
        ORDER BY created_at ASC
        """,
        (cutoff_iso,),
    ).fetchall()
    delayed_orders = [_format_order(r, ref_dt) for r in delayed_rows]

    repeat_rows = conn.execute(
        """
        SELECT
            t.customer_phone,
            COUNT(*) AS open_ticket_count,
            GROUP_CONCAT(t.ticket_id, ', ') AS ticket_ids,
            (
                SELECT o.customer_name
                FROM orders o
                WHERE o.customer_phone = t.customer_phone
                ORDER BY o.created_at DESC
                LIMIT 1
            ) AS customer_name
        FROM tickets t
        WHERE t.status = 'open'
        GROUP BY t.customer_phone
        HAVING COUNT(*) > 1
        ORDER BY open_ticket_count DESC, t.customer_phone ASC
        """
    ).fetchall()
    repeat_customers = [dict(r) for r in repeat_rows]

    return {
        "delayed_orders": delayed_orders,
        "repeat_ticket_customers": repeat_customers,
        "counts": {
            "delayed_orders": len(delayed_orders),
            "repeat_ticket_customers": len(repeat_customers),
        },
    }


def send_ticket_reply(
    conn: sqlite3.Connection,
    ticket_id: str,
    reply_text: str,
    close_ticket: bool = True,
    sent_at: datetime | None = None,
) -> dict[str, Any]:
    """Persist an edited reply for a ticket and optionally mark it closed."""
    clean_text = reply_text.strip()
    if not clean_text:
        raise ValueError("Reply text cannot be empty.")

    ticket = conn.execute(
        "SELECT * FROM tickets WHERE ticket_id = ?",
        (ticket_id,),
    ).fetchone()
    if ticket is None:
        raise KeyError(f"Ticket '{ticket_id}' not found.")

    timestamp = _now(sent_at).strftime("%Y-%m-%dT%H:%M:%S")
    conn.execute(
        "INSERT INTO ticket_replies (ticket_id, reply_text, sent_at) VALUES (?, ?, ?)",
        (ticket_id, clean_text, timestamp),
    )
    if close_ticket:
        conn.execute(
            "UPDATE tickets SET status = 'closed' WHERE ticket_id = ?",
            (ticket_id,),
        )
    conn.commit()

    return {
        "ticket_id": ticket_id,
        "status": "closed" if close_ticket else ticket["status"],
        "reply_text": clean_text,
        "sent_at": timestamp,
    }
