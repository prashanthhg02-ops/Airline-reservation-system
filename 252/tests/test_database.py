import tempfile
import unittest
from datetime import datetime
from pathlib import Path

import database


class ReservationDatabaseTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.database_path = Path(self.temp_dir.name) / "test.sqlite"
        database.initialize_database(self.database_path)
        with database.connect(self.database_path) as connection:
            self.flight_id = connection.execute(
                "SELECT flight_id FROM flights ORDER BY flight_id LIMIT 1"
            ).fetchone()["flight_id"]

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_booking_reserves_seat_and_cancellation_releases_it(self):
        booking = database.reserve_seat(
            self.database_path, self.flight_id, "A1", "Alex Traveler", "alex@example.com"
        )
        seats = database.list_seats(self.database_path, self.flight_id)
        self.assertEqual(booking["status"], "CONFIRMED")
        self.assertFalse(next(seat for seat in seats if seat["seat_number"] == "A1")["available"])

        cancelled = database.cancel_booking(
            self.database_path, booking["booking_reference"]
        )
        seats = database.list_seats(self.database_path, self.flight_id)
        self.assertEqual(cancelled["status"], "CANCELLED")
        self.assertTrue(next(seat for seat in seats if seat["seat_number"] == "A1")["available"])

    def test_cannot_book_a_seat_twice(self):
        database.reserve_seat(
            self.database_path, self.flight_id, "B2", "Alex Traveler", "alex@example.com"
        )
        with self.assertRaisesRegex(database.ReservationError, "already booked"):
            database.reserve_seat(
                self.database_path, self.flight_id, "B2", "Sam Traveler", "sam@example.com"
            )

    def test_search_filters_by_route_and_date(self):
        with database.connect(self.database_path) as connection:
            flight = connection.execute(
                "SELECT origin_code, destination_code, departure_at FROM flights WHERE flight_id = ?",
                (self.flight_id,),
            ).fetchone()
        travel_date = datetime.fromisoformat(flight["departure_at"]).date().isoformat()
        flights = database.search_flights(
            self.database_path,
            flight["origin_code"],
            flight["destination_code"],
            travel_date,
        )
        self.assertEqual([item["flight_id"] for item in flights], [self.flight_id])

    def test_rejects_invalid_email(self):
        with self.assertRaisesRegex(database.ReservationError, "valid email"):
            database.reserve_seat(
                self.database_path, self.flight_id, "C3", "Alex Traveler", "not-an-email"
            )


if __name__ == "__main__":
    unittest.main()
