"""SQLite persistence and reservation rules for the airline demo."""

from __future__ import annotations

import secrets
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timedelta
from pathlib import Path
from typing import Iterator


BASE_DIR = Path(__file__).resolve().parent


class ReservationError(Exception):
    def __init__(self, message: str, status_code: int = 400) -> None:
        super().__init__(message)
        self.status_code = status_code


@contextmanager
def connect(database_path: str | Path) -> Iterator[sqlite3.Connection]:
    connection = sqlite3.connect(database_path, timeout=10)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    try:
        with connection:
            yield connection
    finally:
        connection.close()


def initialize_database(database_path: str | Path, seed: bool = True) -> None:
    path = Path(database_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with connect(path) as connection:
        connection.executescript((BASE_DIR / "schema.sql").read_text(encoding="utf-8"))
        if seed and connection.execute("SELECT COUNT(*) FROM flights").fetchone()[0] == 0:
            _seed_demo_data(connection)


def _seed_demo_data(connection: sqlite3.Connection) -> None:
    airports = [
        ("DEL", "New Delhi"),
        ("BOM", "Mumbai"),
        ("BLR", "Bengaluru"),
        ("GOI", "Goa"),
    ]
    connection.executemany(
        "INSERT INTO airports (code, city) VALUES (?, ?)", airports
    )

    now = datetime.now().replace(second=0, microsecond=0)
    schedule = [
        ("SK101", "DEL", "BOM", 1, 8, 1, 10, 549900),
        ("SK204", "BOM", "BLR", 1, 12, 1, 14, 429900),
        ("SK310", "DEL", "BLR", 2, 9, 2, 11, 689900),
        ("SK415", "BOM", "GOI", 2, 15, 2, 16, 319900),
        ("SK520", "DEL", "GOI", 3, 7, 3, 9, 759900),
    ]
    for number, origin, destination, day, dep_hour, arr_day, arr_hour, fare in schedule:
        departure = (now + timedelta(days=day)).replace(
            hour=dep_hour, minute=0
        )
        arrival = (now + timedelta(days=arr_day)).replace(
            hour=arr_hour, minute=0
        )
        cursor = connection.execute(
            """
            INSERT INTO flights (
                flight_number, origin_code, destination_code,
                departure_at, arrival_at, base_fare_cents
            ) VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                number,
                origin,
                destination,
                departure.isoformat(timespec="minutes"),
                arrival.isoformat(timespec="minutes"),
                fare,
            ),
        )
        flight_id = cursor.lastrowid
        seats = [
            (flight_id, f"{row}{seat}")
            for row in ("A", "B", "C", "D", "E")
            for seat in range(1, 5)
        ]
        connection.executemany(
            "INSERT INTO seats (flight_id, seat_number) VALUES (?, ?)", seats
        )


def list_airports(database_path: str | Path) -> list[dict[str, str]]:
    with connect(database_path) as connection:
        rows = connection.execute(
            "SELECT code, city FROM airports ORDER BY city"
        ).fetchall()
    return [dict(row) for row in rows]


def search_flights(
    database_path: str | Path, origin: str, destination: str, travel_date: str
) -> list[dict[str, object]]:
    try:
        datetime.strptime(travel_date, "%Y-%m-%d")
    except ValueError as exc:
        raise ReservationError("Enter a valid travel date.") from exc

    with connect(database_path) as connection:
        rows = connection.execute(
            """
            SELECT f.flight_id, f.flight_number, f.origin_code, oa.city AS origin_city,
                   f.destination_code, da.city AS destination_city,
                   f.departure_at, f.arrival_at, f.base_fare_cents,
                   COUNT(s.seat_id) - COUNT(b.booking_id) AS seats_available
            FROM flights f
            JOIN airports oa ON oa.code = f.origin_code
            JOIN airports da ON da.code = f.destination_code
            JOIN seats s ON s.flight_id = f.flight_id
            LEFT JOIN bookings b
                ON b.seat_id = s.seat_id AND b.status = 'CONFIRMED'
            WHERE f.origin_code = ?
              AND f.destination_code = ?
              AND date(f.departure_at) = ?
            GROUP BY f.flight_id
            ORDER BY f.departure_at
            """,
            (origin.upper(), destination.upper(), travel_date),
        ).fetchall()
    return [dict(row) for row in rows]


def list_seats(database_path: str | Path, flight_id: int) -> list[dict[str, object]]:
    with connect(database_path) as connection:
        flight = connection.execute(
            "SELECT flight_id FROM flights WHERE flight_id = ?", (flight_id,)
        ).fetchone()
        if flight is None:
            raise ReservationError("Flight not found.", 404)
        rows = connection.execute(
            """
            SELECT s.seat_number,
                   CASE WHEN b.booking_id IS NULL THEN 1 ELSE 0 END AS available
            FROM seats s
            LEFT JOIN bookings b
                ON b.seat_id = s.seat_id AND b.status = 'CONFIRMED'
            WHERE s.flight_id = ?
            ORDER BY s.seat_number
            """,
            (flight_id,),
        ).fetchall()
    return [dict(row) for row in rows]


def reserve_seat(
    database_path: str | Path,
    flight_id: int,
    seat_number: str,
    full_name: str,
    email: str,
) -> dict[str, object]:
    full_name = full_name.strip()
    email = email.strip()
    seat_number = seat_number.strip().upper()
    if not full_name or len(full_name) > 100:
        raise ReservationError("Enter a name between 1 and 100 characters.")
    if len(email) > 254 or "@" not in email or "." not in email.rsplit("@", 1)[-1]:
        raise ReservationError("Enter a valid email address.")
    if not seat_number or len(seat_number) > 5:
        raise ReservationError("Choose a valid seat.")

    with connect(database_path) as connection:
        connection.execute("BEGIN IMMEDIATE")
        flight = connection.execute(
            "SELECT departure_at FROM flights WHERE flight_id = ?", (flight_id,)
        ).fetchone()
        if flight is None:
            raise ReservationError("Flight not found.", 404)
        if datetime.fromisoformat(flight["departure_at"]) <= datetime.now():
            raise ReservationError("This flight has already departed.", 409)

        seat = connection.execute(
            """
            SELECT s.seat_id FROM seats s
            WHERE s.flight_id = ? AND s.seat_number = ?
              AND NOT EXISTS (
                  SELECT 1 FROM bookings b
                  WHERE b.seat_id = s.seat_id AND b.status = 'CONFIRMED'
              )
            """,
            (flight_id, seat_number),
        ).fetchone()
        if seat is None:
            exists = connection.execute(
                "SELECT 1 FROM seats WHERE flight_id = ? AND seat_number = ?",
                (flight_id, seat_number),
            ).fetchone()
            message = "That seat is already booked." if exists else "Seat not found."
            raise ReservationError(message, 409 if exists else 404)

        connection.execute(
            """
            INSERT INTO passengers (full_name, email) VALUES (?, ?)
            ON CONFLICT(email) DO NOTHING
            """,
            (full_name, email),
        )
        passenger = connection.execute(
            "SELECT passenger_id FROM passengers WHERE email = ?", (email,)
        ).fetchone()
        reference = secrets.token_urlsafe(8).replace("-", "").replace("_", "").upper()
        cursor = connection.execute(
            """
            INSERT INTO bookings (
                booking_reference, passenger_id, flight_id, seat_id, booked_at
            ) VALUES (?, ?, ?, ?, ?)
            """,
            (
                reference,
                passenger["passenger_id"],
                flight_id,
                seat["seat_id"],
                datetime.now().isoformat(timespec="seconds"),
            ),
        )
        booking_id = cursor.lastrowid
    return get_booking(database_path, reference)


def get_booking(database_path: str | Path, reference: str) -> dict[str, object]:
    with connect(database_path) as connection:
        row = connection.execute(
            """
            SELECT b.booking_reference, b.status, b.booked_at, p.full_name, p.email,
                   f.flight_number, f.origin_code, f.destination_code,
                   f.departure_at, f.arrival_at, s.seat_number
            FROM bookings b
            JOIN passengers p ON p.passenger_id = b.passenger_id
            JOIN flights f ON f.flight_id = b.flight_id
            JOIN seats s ON s.seat_id = b.seat_id
            WHERE b.booking_reference = ?
            """,
            (reference.strip().upper(),),
        ).fetchone()
    if row is None:
        raise ReservationError("Booking not found.", 404)
    return dict(row)


def cancel_booking(database_path: str | Path, reference: str) -> dict[str, object]:
    with connect(database_path) as connection:
        connection.execute("BEGIN IMMEDIATE")
        booking = connection.execute(
            """
            SELECT b.status, f.departure_at
            FROM bookings b JOIN flights f ON f.flight_id = b.flight_id
            WHERE b.booking_reference = ?
            """,
            (reference.strip().upper(),),
        ).fetchone()
        if booking is None:
            raise ReservationError("Booking not found.", 404)
        if booking["status"] != "CONFIRMED":
            raise ReservationError("This booking is already cancelled.", 409)
        if datetime.fromisoformat(booking["departure_at"]) <= datetime.now():
            raise ReservationError("A departed flight cannot be cancelled.", 409)
        connection.execute(
            "UPDATE bookings SET status = 'CANCELLED' WHERE booking_reference = ?",
            (reference.strip().upper(),),
        )
    return get_booking(database_path, reference)
