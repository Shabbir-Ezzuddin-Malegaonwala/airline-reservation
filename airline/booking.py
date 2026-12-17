import secrets
import sqlite3
from datetime import datetime, timedelta

from flask import Blueprint, abort, flash, g, redirect, render_template, request, url_for

from .auth import login_required
from .db import get_db, stamp

bp = Blueprint("booking", __name__)

SEAT_LETTERS = "ABCDEF"
MAX_SEATS = 6
CANCEL_BEFORE = timedelta(hours=2)
REFERENCE_LETTERS = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"  # no 0/O or 1/I


@bp.get("/")
def search():
    db = get_db()
    chosen = {field: request.args.get(field, "") for field in ("origin", "destination", "date")}
    query = (
        "SELECT f.*, f.seat_rows * ? - (SELECT COUNT(*) FROM tickets t WHERE t.flight_id = f.id AND t.active = 1)"
        " AS seats_left FROM flights f WHERE f.status = 'scheduled' AND f.departs_at > ?"
    )
    values = [len(SEAT_LETTERS), stamp(datetime.now())]
    columns = {"origin": "f.origin", "destination": "f.destination", "date": "date(f.departs_at)"}
    for field, column in columns.items():
        if chosen[field]:
            query += f" AND {column} = ?"
            values.append(chosen[field])

    return render_template(
        "search.html",
        flights=db.execute(query + " ORDER BY f.departs_at LIMIT 30", values).fetchall(),
        cities=[row[0] for row in db.execute("SELECT origin FROM flights UNION SELECT destination FROM flights")],
        chosen=chosen,
        today=datetime.now().date().isoformat(),
    )


def open_flight(flight_id):
    flight = get_db().execute("SELECT * FROM flights WHERE id = ?", (flight_id,)).fetchone()
    if flight is None:
        abort(404)
    if flight["status"] != "scheduled" or flight["departs_at"] <= stamp(datetime.now()):
        abort(400, "This flight can no longer be booked.")
    return flight


def chosen_seats(flight):
    """Return the seats in the form, or an empty list if any of them is not valid."""
    chosen = list(dict.fromkeys(request.form.getlist("seat")))
    valid = {f"{row}{letter}" for row in range(1, flight["seat_rows"] + 1) for letter in SEAT_LETTERS}
    return chosen if 1 <= len(chosen) <= MAX_SEATS and valid.issuperset(chosen) else []


@bp.get("/flights/<int:flight_id>")
def seats(flight_id):
    flight = open_flight(flight_id)
    taken = get_db().execute("SELECT seat FROM tickets WHERE flight_id = ? AND active = 1", (flight_id,))
    return render_template(
        "seats.html",
        flight=flight,
        taken={row["seat"] for row in taken},
        letters=SEAT_LETTERS,
        max_seats=MAX_SEATS,
    )


@bp.post("/flights/<int:flight_id>/passengers")
@login_required
def passengers(flight_id):
    flight = open_flight(flight_id)
    chosen = chosen_seats(flight)
    if not chosen:
        flash(f"Choose between 1 and {MAX_SEATS} seats.")
        return redirect(url_for("booking.seats", flight_id=flight_id))
    return render_template("passengers.html", flight=flight, seats=chosen)


@bp.post("/flights/<int:flight_id>/book")
@login_required
def book(flight_id):
    flight = open_flight(flight_id)
    names = {seat: request.form.get(f"name_{seat}", "").strip() for seat in chosen_seats(flight)}
    if not names or not all(names.values()):
        flash("Every seat needs a passenger name.")
        return redirect(url_for("booking.seats", flight_id=flight_id))

    db = get_db()
    reference = "".join(secrets.choice(REFERENCE_LETTERS) for _ in range(6))
    try:
        with db:
            db.execute("BEGIN IMMEDIATE")
            open_flight(flight_id)  # an admin may have cancelled it a moment ago
            booking_id = db.execute(
                "INSERT INTO bookings (reference, user_id, flight_id, total) VALUES (?, ?, ?, ?)",
                (reference, g.user["id"], flight_id, flight["price"] * len(names)),
            ).lastrowid
            db.executemany(
                "INSERT INTO tickets (booking_id, flight_id, seat, passenger) VALUES (?, ?, ?, ?)",
                [(booking_id, flight_id, seat, name) for seat, name in names.items()],
            )
    except sqlite3.IntegrityError:
        flash("Someone just took one of those seats. Please choose again.")
        return redirect(url_for("booking.seats", flight_id=flight_id))

    flash(f"Booked. Your reference is {reference}.")
    return redirect(url_for("booking.trips"))


@bp.get("/trips")
@login_required
def trips():
    rows = get_db().execute(
        "SELECT b.*, f.number, f.origin, f.destination, f.departs_at, f.status AS flight_status,"
        " (SELECT GROUP_CONCAT(t.seat || ' ' || t.passenger, ', ') FROM tickets t WHERE t.booking_id = b.id) AS people"
        " FROM bookings b JOIN flights f ON f.id = b.flight_id WHERE b.user_id = ? ORDER BY f.departs_at DESC",
        (g.user["id"],),
    ).fetchall()
    return render_template("trips.html", trips=rows, cancel_limit=stamp(datetime.now() + CANCEL_BEFORE))


@bp.post("/trips/<int:booking_id>/cancel")
@login_required
def cancel(booking_id):
    trip = get_db().execute(
        "SELECT b.status, f.departs_at FROM bookings b JOIN flights f ON f.id = b.flight_id"
        " WHERE b.id = ? AND b.user_id = ?",
        (booking_id, g.user["id"]),
    ).fetchone()
    if trip is None:
        abort(404)
    if trip["status"] != "confirmed" or trip["departs_at"] <= stamp(datetime.now() + CANCEL_BEFORE):
        flash("This booking can no longer be cancelled.")
    else:
        db = get_db()
        with db:
            db.execute("BEGIN IMMEDIATE")
            db.execute("UPDATE tickets SET active = 0 WHERE booking_id = ?", (booking_id,))
            db.execute("UPDATE bookings SET status = 'cancelled' WHERE id = ?", (booking_id,))
        flash("Booking cancelled. The seats are free again.")
    return redirect(url_for("booking.trips"))
