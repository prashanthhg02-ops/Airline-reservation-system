"""Local HTTP server for the airline reservation demo."""

from __future__ import annotations

import json
import os
import re
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlparse

import database


BASE_DIR = Path(__file__).resolve().parent
STATIC_DIR = BASE_DIR / "static"
DATABASE_PATH = Path(os.environ.get("AIRLINE_DB_PATH", BASE_DIR / "airline.db"))


class AirlineRequestHandler(BaseHTTPRequestHandler):
    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        if parsed.path == "/api/airports":
            self._send_json(200, database.list_airports(DATABASE_PATH))
        elif parsed.path == "/api/flights":
            self._get_flights(parse_qs(parsed.query))
        elif parsed.path.startswith("/api/flights/") and parsed.path.endswith("/seats"):
            self._get_seats(parsed.path)
        elif parsed.path == "/api/bookings":
            self._get_booking(parse_qs(parsed.query))
        elif parsed.path in ("/", "/index.html", "/app.js", "/styles.css"):
            self._send_static(parsed.path)
        else:
            self._send_json(404, {"error": "Not found."})

    def do_POST(self) -> None:
        parsed = urlparse(self.path)
        if parsed.path == "/api/bookings":
            self._create_booking()
            return
        match = re.fullmatch(r"/api/bookings/([^/]+)/cancel", parsed.path)
        if match:
            self._cancel_booking(unquote(match.group(1)))
            return
        self._send_json(404, {"error": "Not found."})

    def _get_flights(self, query: dict[str, list[str]]) -> None:
        origin = query.get("origin", [""])[0].strip().upper()
        destination = query.get("destination", [""])[0].strip().upper()
        travel_date = query.get("date", [""])[0].strip()
        if not origin or not destination or not travel_date:
            self._send_json(
                400, {"error": "Origin, destination, and date are required."}
            )
            return
        try:
            flights = database.search_flights(
                DATABASE_PATH, origin, destination, travel_date
            )
        except database.ReservationError as error:
            self._send_json(error.status_code, {"error": str(error)})
            return
        self._send_json(200, flights)

    def _get_seats(self, path: str) -> None:
        match = re.fullmatch(r"/api/flights/(\d+)/seats", path)
        if not match:
            self._send_json(404, {"error": "Not found."})
            return
        try:
            seats = database.list_seats(DATABASE_PATH, int(match.group(1)))
        except database.ReservationError as error:
            self._send_json(error.status_code, {"error": str(error)})
            return
        self._send_json(200, seats)

    def _get_booking(self, query: dict[str, list[str]]) -> None:
        reference = query.get("reference", [""])[0].strip()
        if not reference:
            self._send_json(400, {"error": "Booking reference is required."})
            return
        try:
            booking = database.get_booking(DATABASE_PATH, reference)
        except database.ReservationError as error:
            self._send_json(error.status_code, {"error": str(error)})
            return
        self._send_json(200, booking)

    def _create_booking(self) -> None:
        try:
            body = self._read_json()
            flight_id = body.get("flight_id")
            if isinstance(flight_id, bool) or not isinstance(flight_id, int):
                raise database.ReservationError("Choose a valid flight.")
            booking = database.reserve_seat(
                DATABASE_PATH,
                flight_id,
                str(body.get("seat_number", "")),
                str(body.get("full_name", "")),
                str(body.get("email", "")),
            )
        except (ValueError, json.JSONDecodeError) as error:
            self._send_json(400, {"error": "Request body must be valid JSON."})
            return
        except database.ReservationError as error:
            self._send_json(error.status_code, {"error": str(error)})
            return
        self._send_json(201, booking)

    def _cancel_booking(self, reference: str) -> None:
        try:
            booking = database.cancel_booking(DATABASE_PATH, reference)
        except database.ReservationError as error:
            self._send_json(error.status_code, {"error": str(error)})
            return
        self._send_json(200, booking)

    def _read_json(self) -> dict[str, object]:
        try:
            content_length = int(self.headers.get("Content-Length", "0"))
        except ValueError as error:
            raise ValueError("Invalid Content-Length.") from error
        if content_length < 1 or content_length > 16_384:
            raise ValueError("Request body size is invalid.")
        data = json.loads(self.rfile.read(content_length))
        if not isinstance(data, dict):
            raise ValueError("Request JSON must be an object.")
        return data

    def _send_static(self, request_path: str) -> None:
        filename = "index.html" if request_path in ("/", "/index.html") else request_path[1:]
        content_types = {
            "index.html": "text/html; charset=utf-8",
            "app.js": "text/javascript; charset=utf-8",
            "styles.css": "text/css; charset=utf-8",
        }
        content = (STATIC_DIR / filename).read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", content_types[filename])
        self.send_header("Content-Length", str(len(content)))
        self.end_headers()
        self.wfile.write(content)

    def _send_json(self, status_code: int, payload: object) -> None:
        content = json.dumps(payload).encode("utf-8")
        self.send_response(status_code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(content)))
        self.end_headers()
        self.wfile.write(content)

    def log_message(self, format_string: str, *args: object) -> None:
        print("%s - %s" % (self.address_string(), format_string % args))


def main() -> None:
    database.initialize_database(DATABASE_PATH)
    server = ThreadingHTTPServer(("127.0.0.1", 8000), AirlineRequestHandler)
    print("Airline reservation system running at http://127.0.0.1:8000")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopping server.")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
