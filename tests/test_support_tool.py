"""Unit and integration tests for the Daily Brew support tool."""

from __future__ import annotations

import csv
import json
import tempfile
import threading
import unittest
from datetime import datetime
from pathlib import Path
from urllib.request import Request, urlopen

from app.db import get_connection, init_db
from app.server import create_server
from app.service import get_flags, get_open_tickets, search_orders, send_ticket_reply, suggest_reply
from scripts.generate_data import generate_datasets


class SupportToolTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.tmp_dir = Path(self.tmp.name)
        self.orders_csv, self.tickets_csv = generate_datasets(
            self.tmp_dir,
            total_orders=1000,
            total_tickets=40,
            seed=42,
            reference_time=datetime(2026, 12, 14, 18, 0, 0),
        )
        self.db_path = self.tmp_dir / "support.db"
        init_db(self.db_path, self.orders_csv, self.tickets_csv, rebuild=True)
        self.ref_dt = datetime(2026, 12, 14, 18, 0, 0)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_generated_csv_counts_and_seed_rows(self) -> None:
        with self.orders_csv.open("r", encoding="utf-8") as f:
            rows = list(csv.DictReader(f))
        self.assertEqual(len(rows), 1000)
        order_ids = {r["order_id"] for r in rows}
        self.assertTrue({"DB10231", "DB10232", "DB10233", "DB10234"}.issubset(order_ids))

        with self.tickets_csv.open("r", encoding="utf-8") as f:
            t_rows = list(csv.DictReader(f))
        ticket_ids = {r["ticket_id"] for r in t_rows}
        self.assertTrue({"T501", "T502"}.issubset(ticket_ids))

    def test_search_by_phone_order_id_and_awb_newest_first(self) -> None:
        with get_connection(self.db_path) as conn:
            by_phone = search_orders(conn, "9876500011", reference_time=self.ref_dt)
            by_order = search_orders(conn, "db10231", reference_time=self.ref_dt)
            by_awb = search_orders(conn, "DL883201", reference_time=self.ref_dt)

        self.assertTrue(by_phone["found"])
        self.assertEqual(by_phone["matched_by"], "phone")
        self.assertEqual(by_order["matched_by"], "order_id")
        self.assertEqual(by_awb["matched_by"], "awb")

        # All three resolve to the same customer and return newest-first order history
        self.assertEqual(by_phone["orders"], by_order["orders"])
        self.assertEqual(by_phone["orders"], by_awb["orders"])
        dates = [o["created_at"] for o in by_phone["orders"]]
        self.assertEqual(dates, sorted(dates, reverse=True))

    def test_suggested_replies_for_all_statuses(self) -> None:
        ticket = {"ticket_id": "T999", "customer_phone": "9876500011"}
        base = {
            "order_id": "DB99999",
            "customer_name": "Asha R",
            "items": "Cold Brew 6-pack x1",
            "created_at": "2026-12-12T10:00:00",
            "courier": "Delhivery",
            "awb": "DL123456",
        }

        packed_reply = suggest_reply({**base, "status": "packed", "courier": "", "awb": ""}, ticket, self.ref_dt)
        self.assertIn("packed", packed_reply.lower())

        shipped_reply = suggest_reply({**base, "status": "shipped"}, ticket, self.ref_dt)
        self.assertIn("DL123456", shipped_reply)
        self.assertIn("Delhivery", shipped_reply)

        delayed_reply = suggest_reply(
            {**base, "status": "shipped", "created_at": "2026-11-20T10:00:00"},
            ticket,
            self.ref_dt,
        )
        self.assertIn("apologize for the delay", delayed_reply.lower())

        delivered_reply = suggest_reply({**base, "status": "delivered"}, ticket, self.ref_dt)
        self.assertIn("delivered", delivered_reply.lower())

        returned_reply = suggest_reply({**base, "status": "returned"}, ticket, self.ref_dt)
        self.assertIn("returned", returned_reply.lower())

    def test_flags_delayed_shipments_and_multiple_open_tickets(self) -> None:
        with get_connection(self.db_path) as conn:
            flags = get_flags(conn, reference_time=self.ref_dt)

        delayed_ids = {o["order_id"] for o in flags["delayed_orders"]}
        # DB10231 was shipped on 2026-11-20 (> 7 days before 2026-12-14)
        self.assertIn("DB10231", delayed_ids)
        # DB10232 is delivered, DB10234 is returned — neither should be flagged as delayed shipped
        self.assertNotIn("DB10232", delayed_ids)
        self.assertNotIn("DB10234", delayed_ids)
        for o in flags["delayed_orders"]:
            self.assertEqual(o["status"], "shipped")
            self.assertTrue(o["is_delayed"])
            self.assertGreaterEqual(o["days_since_created"], 7.0)

        repeat_phones = {c["customer_phone"] for c in flags["repeat_ticket_customers"]}
        self.assertIn("9876500011", repeat_phones)
        for c in flags["repeat_ticket_customers"]:
            self.assertGreater(c["open_ticket_count"], 1)

    def test_open_tickets_and_send_reply_workflow(self) -> None:
        with get_connection(self.db_path) as conn:
            open_tickets = get_open_tickets(conn, reference_time=self.ref_dt)
            self.assertGreater(len(open_tickets), 0)
            first_id = open_tickets[0]["ticket_id"]

            res = send_ticket_reply(
                conn,
                ticket_id=first_id,
                reply_text="Edited reply: checking with courier now.",
                close_ticket=True,
                sent_at=self.ref_dt,
            )
            self.assertEqual(res["status"], "closed")

            remaining_ids = {t["ticket_id"] for t in get_open_tickets(conn, reference_time=self.ref_dt)}
            self.assertNotIn(first_id, remaining_ids)

    def test_http_api_end_to_end(self) -> None:
        server = create_server(
            host="127.0.0.1",
            port=0,
            db_path=self.db_path,
            orders_csv=self.orders_csv,
            tickets_csv=self.tickets_csv,
        )
        port = server.server_address[1]
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            with urlopen(f"http://127.0.0.1:{port}/api/search?q=DB10231") as resp:
                self.assertEqual(resp.status, 200)
                search_data = json.loads(resp.read().decode("utf-8"))
                self.assertTrue(search_data["found"])
                self.assertEqual(search_data["customer_phone"], "9876500011")

            with urlopen(f"http://127.0.0.1:{port}/api/flags") as resp:
                self.assertEqual(resp.status, 200)
                flags_data = json.loads(resp.read().decode("utf-8"))
                self.assertGreater(flags_data["counts"]["delayed_orders"], 0)
                self.assertGreater(flags_data["counts"]["repeat_ticket_customers"], 0)

            req = Request(
                f"http://127.0.0.1:{port}/api/tickets/T502/reply",
                data=json.dumps({"reply_text": "We have initiated your refund."}).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urlopen(req) as resp:
                self.assertEqual(resp.status, 200)
                reply_data = json.loads(resp.read().decode("utf-8"))
                self.assertEqual(reply_data["status"], "closed")
        finally:
            server.shutdown()
            server.server_close()


if __name__ == "__main__":
    unittest.main()
