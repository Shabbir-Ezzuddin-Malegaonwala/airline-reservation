CREATE TABLE users (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    email TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    is_admin INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE flights (
    id INTEGER PRIMARY KEY,
    number TEXT NOT NULL,
    origin TEXT NOT NULL,
    destination TEXT NOT NULL,
    departs_at TEXT NOT NULL,
    arrives_at TEXT NOT NULL,
    price INTEGER NOT NULL CHECK (price > 0),
    seat_rows INTEGER NOT NULL CHECK (seat_rows BETWEEN 1 AND 60),
    status TEXT NOT NULL DEFAULT 'scheduled' CHECK (status IN ('scheduled', 'cancelled')),
    CHECK (origin <> destination),
    CHECK (arrives_at > departs_at),
    UNIQUE (number, departs_at)
);

CREATE INDEX flights_by_route ON flights (origin, destination, departs_at);

CREATE TABLE bookings (
    id INTEGER PRIMARY KEY,
    reference TEXT NOT NULL UNIQUE,
    user_id INTEGER NOT NULL REFERENCES users (id),
    flight_id INTEGER NOT NULL REFERENCES flights (id),
    total INTEGER NOT NULL,
    status TEXT NOT NULL DEFAULT 'confirmed' CHECK (status IN ('confirmed', 'cancelled'))
);

CREATE TABLE tickets (
    id INTEGER PRIMARY KEY,
    booking_id INTEGER NOT NULL REFERENCES bookings (id),
    flight_id INTEGER NOT NULL REFERENCES flights (id),
    seat TEXT NOT NULL,
    passenger TEXT NOT NULL,
    active INTEGER NOT NULL DEFAULT 1
);

-- The database itself refuses to sell one seat twice.
CREATE UNIQUE INDEX one_active_ticket_per_seat ON tickets (flight_id, seat) WHERE active = 1;
