# Daily Brew — "Where is my order?" Support Tool

Internal web dashboard for the Daily Brew support team to look up customer orders, draft status-aware replies for open tickets, and spot delayed shipments or repeat-ticket customers.

## Features
- **Customer & Order Search**: Search by `customer_phone`, `order_id`, or `awb` to view all of a customer's orders sorted newest-first.
- **Open Tickets Queue + Editable Suggested Replies**: Pairs every open ticket with the customer's latest order and generates an editable reply template tailored to `packed`, `shipped` (with escalation wording if `> 7` days old), `delivered`, or `returned`.
- **Operational Flags**:
  - Highlights orders `shipped` more than 7 days ago and still not delivered.
  - Highlights customers with more than 1 `open` ticket.
- **SQLite Backend**: Zero-dependency Python 3 standard library app (`sqlite3` + `http.server`).

## Quick Start

1. **Generate sample dataset (~1,000 orders + tickets)** (already generated in `data/`):
   ```powershell
   python scripts\generate_data.py
   ```

2. **Start the web server** (builds `data/support.db` automatically on first run):
   ```powershell
   python -m app.server --rebuild-db
   ```
   Open `http://127.0.0.1:8000` in your browser.

3. **Run tests**:
   ```powershell
   python -m unittest discover -s tests -v
   ```

---

## Scaling Question: What if we had 1 lakh (100,000) orders?

**Would search still be fast?**
Yes — **because we load the CSV into SQLite with indexes** rather than scanning `orders.csv` linearly on every request. Scanning 100,000 CSV rows in Python (`O(N)`) on every lookup and join would become noticeably slow under concurrent support traffic.

**Which data structure / database index is used, and why?**
SQLite uses **B-tree indexes**, which reduce lookups from `O(N)` to `O(log N)` (roughly 17 comparisons for 100,000 rows, taking `< 1 ms`):
1. `orders(order_id)` (`PRIMARY KEY`): `O(log N)` lookup by Order ID.
2. `idx_orders_phone_created ON orders(customer_phone, created_at DESC)`: Composite B-tree index that both finds all orders for a phone number in `O(log N)` **and** returns them pre-sorted newest-first without an extra sort step.
3. `idx_orders_awb ON orders(awb)`: `O(log N)` lookup by tracking number (AWB).
4. `idx_orders_status_created ON orders(status, created_at)` and `idx_tickets_status_phone ON tickets(status, customer_phone)`: Keep the `> 7 days shipped` and `> 1 open ticket` flag queries fast without full table scans.

---

## What I'd Do Next With Another Week
1. **Live courier webhook / tracking API integration**: Auto-refresh `shipped` order milestones and flag stuck-in-transit shipments based on last scan time rather than `created_at` alone.
2. **Bulk `get_open_tickets` query**: Replace the per-ticket latest-order lookup with a single SQL window function (`ROW_NUMBER() OVER (PARTITION BY customer_phone ORDER BY created_at DESC)`) for even lower latency when thousands of tickets are open.
3. **Channel send integrations + audit trail**: Wire **Send & Close Ticket** to WhatsApp Business API / SMTP email (with a dry-run toggle) and add agent attribution + ticket reopening.
