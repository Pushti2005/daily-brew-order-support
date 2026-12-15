# AGENTS.md — Daily Brew Order Support Tool (Part C)

## Project Purpose
Internal "Where is my order?" support tool for Daily Brew, built with zero-dependency Python 3.13 (`sqlite3`, `http.server`, `csv`, `unittest`) and a plain HTML/CSS/JS frontend.

## Repository Structure
- `data/orders.csv` — 1,000 orders (preserving the 4 seed rows `DB10231`–`DB10234`).
- `data/tickets.csv` — 60 support tickets (preserving the 2 seed rows `T501`, `T502`).
- `scripts/generate_data.py` — Deterministic generator (`seed=42`) for `orders.csv` and `tickets.csv`.
- `app/db.py` — SQLite schema, B-tree indexes, connection context manager, and CSV ingestion.
- `app/service.py` — Search (`phone`, `order_id`, `awb`), status-based suggested replies, delayed-shipment & repeat-ticket flags, and reply persistence.
- `app/server.py` — `ThreadingHTTPServer` serving `/` and `/api/*` endpoints.
- `app/static/` — `index.html`, `styles.css`, `app.js`.
- `tests/test_support_tool.py` — Unit and end-to-end HTTP tests.

## Conventions & Constraints
- Keep zero external Python dependencies (standard library only).
- Always close SQLite connections cleanly via `with get_connection(db_path) as conn:`.
- Do not wrap indexed SQLite columns (`order_id`, `awb`, `customer_phone`) in functions like `UPPER(...)` inside `WHERE` clauses; normalize query strings in Python so B-tree indexes are used.
- Preserve existing seed rows in `orders.csv` and `tickets.csv`.
- Do not commit `data/support.db` or `__pycache__/`.

## How to Run & Verify
```powershell
python scripts\generate_data.py
python -m unittest discover -s tests -v
python -m app.server --rebuild-db
```
