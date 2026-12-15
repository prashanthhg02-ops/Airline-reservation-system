PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS airports (
    code TEXT PRIMARY KEY CHECK (length(code) = 3),
    city TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS flights (
    flight_id INTEGER PRIMARY KEY,
    flight_number TEXT NOT NULL,
    origin_code TEXT NOT NULL REFERENCES airports(code),
    destination_code TEXT NOT NULL REFERENCES airports(code),
    departure_at TEXT NOT NULL,
    arrival_at TEXT NOT NULL,
    base_fare_cents INTEGER NOT NULL CHECK (base_fare_cents > 0),
    CHECK (origin_code <> destination_code),
    CHECK (arrival_at > departure_at)
);

CREATE TABLE IF NOT EXISTS seats (
    seat_id INTEGER PRIMARY KEY,
    flight_id INTEGER NOT NULL REFERENCES flights(flight_id) ON DELETE CASCADE,
    seat_number TEXT NOT NULL,
    UNIQUE (flight_id, seat_number),
    UNIQUE (flight_id, seat_id)
);

CREATE TABLE IF NOT EXISTS passengers (
    passenger_id INTEGER PRIMARY KEY,
    full_name TEXT NOT NULL,
    email TEXT NOT NULL COLLATE NOCASE UNIQUE
);

CREATE TABLE IF NOT EXISTS bookings (
    booking_id INTEGER PRIMARY KEY,
    booking_reference TEXT NOT NULL UNIQUE,
    passenger_id INTEGER NOT NULL REFERENCES passengers(passenger_id),
    flight_id INTEGER NOT NULL,
    seat_id INTEGER NOT NULL,
    booked_at TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'CONFIRMED'
        CHECK (status IN ('CONFIRMED', 'CANCELLED')),
    FOREIGN KEY (flight_id, seat_id) REFERENCES seats(flight_id, seat_id)
);

CREATE UNIQUE INDEX IF NOT EXISTS one_active_booking_per_seat
    ON bookings(seat_id) WHERE status = 'CONFIRMED';

CREATE INDEX IF NOT EXISTS flights_route_departure
    ON flights(origin_code, destination_code, departure_at);

CREATE INDEX IF NOT EXISTS bookings_passenger_status
    ON bookings(passenger_id, status);
