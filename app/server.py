"""Lightweight HTTP server for the Daily Brew support dashboard."""

from __future__ import annotations

import argparse
import json
import mimetypes
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlparse

from app.db import get_connection, init_db
from app.service import get_flags, get_open_tickets, search_orders, send_ticket_reply

BASE_DIR = Path(__file__).resolve().parent.parent
STATIC_DIR = Path(__file__).resolve().parent / "static"


class SupportRequestHandler(BaseHTTPRequestHandler):
    """Serve static frontend assets and JSON API endpoints."""

    db_path: Path = BASE_DIR / "data" / "support.db"

    def log_message(self, format: str, *args: Any) -> None:
        # Keep console output concise
        print(f"[http] {self.address_string()} - {format % args}")

    def _send_json(self, status: int, payload: Any) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _send_file(self, file_path: Path) -> None:
        if not file_path.is_file():
            self._send_json(HTTPStatus.NOT_FOUND, {"error": "Not found"})
            return
        mime, _ = mimetypes.guess_type(str(file_path))
        content_type = mime or "application/octet-stream"
        if content_type.startswith("text/") or content_type == "application/javascript":
            content_type = f"{content_type}; charset=utf-8"
        data = file_path.read_bytes()
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        path = parsed.path

        if path == "/":
            self._send_file(STATIC_DIR / "index.html")
            return

        if path.startswith("/static/"):
            rel = path[len("/static/"):]
            target = (STATIC_DIR / rel).resolve()
            if not str(target).startswith(str(STATIC_DIR.resolve())):
                self._send_json(HTTPStatus.FORBIDDEN, {"error": "Forbidden"})
                return
            self._send_file(target)
            return

        if path == "/api/search":
            params = parse_qs(parsed.query)
            query = params.get("q", [""])[0]
            with get_connection(self.db_path) as conn:
                result = search_orders(conn, query)
            self._send_json(HTTPStatus.OK, result)
            return

        if path == "/api/tickets":
            with get_connection(self.db_path) as conn:
                tickets = get_open_tickets(conn)
            self._send_json(HTTPStatus.OK, {"tickets": tickets, "count": len(tickets)})
            return

        if path == "/api/flags":
            with get_connection(self.db_path) as conn:
                flags = get_flags(conn)
            self._send_json(HTTPStatus.OK, flags)
            return

        self._send_json(HTTPStatus.NOT_FOUND, {"error": "Endpoint not found"})

    def do_POST(self) -> None:
        parsed = urlparse(self.path)
        path = parsed.path

        if path.startswith("/api/tickets/") and path.endswith("/reply"):
            parts = path.strip("/").split("/")
            if len(parts) != 4:
                self._send_json(HTTPStatus.BAD_REQUEST, {"error": "Invalid ticket path"})
                return
            ticket_id = parts[2]
            length = int(self.headers.get("Content-Length", "0"))
            raw_body = self.rfile.read(length) if length > 0 else b"{}"
            try:
                data = json.loads(raw_body.decode("utf-8"))
            except json.JSONDecodeError:
                self._send_json(HTTPStatus.BAD_REQUEST, {"error": "Invalid JSON body"})
                return

            reply_text = str(data.get("reply_text", ""))
            close_ticket = bool(data.get("close_ticket", True))
            try:
                with get_connection(self.db_path) as conn:
                    result = send_ticket_reply(
                        conn,
                        ticket_id=ticket_id,
                        reply_text=reply_text,
                        close_ticket=close_ticket,
                    )
                self._send_json(HTTPStatus.OK, result)
            except ValueError as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
            except KeyError as exc:
                self._send_json(HTTPStatus.NOT_FOUND, {"error": str(exc)})
            return

        self._send_json(HTTPStatus.NOT_FOUND, {"error": "Endpoint not found"})


def create_server(
    host: str = "127.0.0.1",
    port: int = 8000,
    db_path: Path | None = None,
    orders_csv: Path | None = None,
    tickets_csv: Path | None = None,
    rebuild_db: bool = False,
) -> ThreadingHTTPServer:
    """Initialize SQLite DB and return a configured ThreadingHTTPServer."""
    data_dir = BASE_DIR / "data"
    resolved_db = db_path or (data_dir / "support.db")
    resolved_orders = orders_csv or (data_dir / "orders.csv")
    resolved_tickets = tickets_csv or (data_dir / "tickets.csv")

    init_db(resolved_db, resolved_orders, resolved_tickets, rebuild=rebuild_db)

    class Handler(SupportRequestHandler):
        db_path = resolved_db

    return ThreadingHTTPServer((host, port), Handler)


def main() -> None:
    parser = argparse.ArgumentParser(description="Daily Brew Order Support Tool")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--rebuild-db", action="store_true", help="Reload CSVs into SQLite")
    args = parser.parse_args()

    server = create_server(host=args.host, port=args.port, rebuild_db=args.rebuild_db)
    print(f"Daily Brew Support Tool running at http://{args.host}:{args.port}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down...")
        server.server_close()


if __name__ == "__main__":
    main()
