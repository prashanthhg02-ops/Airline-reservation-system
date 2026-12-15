# Skylane Airline Reservation Demo

A small, database-backed airline reservation web app built with Python's standard
library and SQLite. It supports searching sample flights, choosing an available
seat, placing a reservation, looking up a booking reference, and cancelling a
reservation.

## Run locally

From this folder in PowerShell:

```powershell
.\.venv\Scripts\python.exe server.py
```

Open [http://127.0.0.1:8000](http://127.0.0.1:8000). The first run creates
`airline.db` and seeds a small schedule for the demo. Stop the server with
Ctrl+C. Set `AIRLINE_DB_PATH` to use a different SQLite file.

## Database design

`schema.sql` defines the normalized tables: `airports`, `flights`, `seats`,
`passengers`, and `bookings`. Foreign keys connect flights to airports, seats
to flights, and bookings to passengers and seats. A partial unique index makes
it impossible for two confirmed bookings to claim the same seat. Booking
operations use SQLite write transactions so concurrent requests cannot both
reserve a seat.

## Tests

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

The sample schedule and locally stored reservation data are for demonstration,
not live airline inventory. This starter app does not process payments or
provide production-grade identity verification.
