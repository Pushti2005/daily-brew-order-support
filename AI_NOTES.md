# AI Notes — Mistakes Caught & Decisions Made

## 3 Places Where the AI Got Something Wrong or Sub-Optimal (and How They Were Fixed)

1. **`UPPER(order_id)` and `UPPER(awb)` bypassed SQLite B-tree indexes**
   - **What happened:** In `app/service.py` (`_resolve_customer_phone`), the AI initially wrote `WHERE UPPER(order_id) = UPPER(?)` and `WHERE awb != '' AND UPPER(awb) = UPPER(?)`.
   - **Why it was sub-optimal:** Wrapping an indexed column in `UPPER(...)` prevents SQLite from using the `PRIMARY KEY` and `idx_orders_awb` B-tree indexes, turning `O(log N)` lookups into `O(N)` full table scans at 1 lakh+ orders.
   - **Fix:** Normalized the search input in Python (`q_upper = q.upper()`) and queried `WHERE order_id = ?` and `WHERE awb = ? AND awb != ''` directly.

2. **SQLite connections were not closed on Windows `with` block exit**
   - **What happened:** `app/db.py` returned a raw `sqlite3.Connection` from `get_connection()`, and callers used `with get_connection(db_path) as conn:`.
   - **Why it broke:** In Python's `sqlite3`, `with conn:` commits/rolls back transactions but does **not** close the connection. When running `unittest`, `TemporaryDirectory.cleanup()` failed on Windows with `PermissionError: [WinError 32]` because `support.db` remained locked.
   - **Fix:** Converted `get_connection()` in `app/db.py` into a `@contextmanager` that calls `conn.close()` in a `finally` block.

3. **Delayed-shipment age assertion failed due to rounding (`7.0` vs `> 7.0`)**
   - **What happened:** `service.py` rounded `days_since_created` to 1 decimal place (`7.001` days rounded to `7.0`), while the test asserted `self.assertGreater(o["days_since_created"], 7.0)`.
   - **Fix:** Updated the test in `tests/test_support_tool.py` to verify `self.assertTrue(o["is_delayed"])` (computed from the exact timestamp comparison) and `self.assertGreaterEqual(o["days_since_created"], 7.0)`.

---

## 1 Decision Made Against the AI's Change (and Why)

- **Keeping `"Where is my order?"` in the dashboard header (`app/static/index.html`)**:
  - When asked to remove `"internal lookup & reply desk"` from the subtitle, the AI removed the entire `<p class="subtitle">` element. I instructed it to keep `"Where is my order?"` so support agents immediately see the tool's core purpose at a glance without clutter.
