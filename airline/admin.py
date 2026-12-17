import sqlite3
from datetime import datetime

from flask import Blueprint, abort, flash, redirect, render_template, request, url_for

from .auth import admin_required
from .booking import SEAT_LETTERS
from .db import get_db, stamp

bp = Blueprint("admin", __name__, url_prefix="/admin")


@bp.get("/")
@admin_required
def flights():
    rows = get_db().execute(
        "SELECT f.*, COUNT(t.id) AS sold, COUNT(t.id) * f.price AS income FROM flights f"
        " LEFT JOIN tickets t ON t.flight_id = f.id AND t.active = 1"
        " WHERE f.departs_at > ? GROUP BY f.id ORDER BY f.departs_at",
        (stamp(datetime.now()),),
    ).fetchall()
    return render_template("admin/flights.html", flights=rows, seats_per_row=len(SEAT_LETTERS))


@bp.post("/flights")
@admin_required
def add_flight():
    form = request.form
    try:
        departs = datetime.fromisoformat(form.get("departs_at", ""))
        arrives = datetime.fromisoformat(form.get("arrives_at", ""))
        values = (
            form.get("number", "").strip().upper(),
            form.get("origin", "").strip().title(),
            form.get("destination", "").strip().title(),
            stamp(departs),
            stamp(arrives),
            int(form.get("price", "")),
            int(form.get("seat_rows", "")),
        )
        if not all(values) or stamp(departs) <= stamp(datetime.now()):
            raise ValueError
        get_db().execute(
            "INSERT INTO flights (number, origin, destination, departs_at, arrives_at, price, seat_rows)"
            " VALUES (?, ?, ?, ?, ?, ?, ?)",
            values,
        )
    except (ValueError, sqlite3.IntegrityError):
        flash("Check the flight: future dates, different cities, a price, 1 to 60 rows and a new number for that time.")
    else:
        flash("Flight added.")
    return redirect(url_for("admin.flights"))


@bp.get("/flights/<int:flight_id>")
@admin_required
def passengers(flight_id):
    db = get_db()
    flight = db.execute("SELECT * FROM flights WHERE id = ?", (flight_id,)).fetchone()
    if flight is None:
        abort(404)
    rows = db.execute(
        "SELECT t.seat, t.passenger, b.reference, u.email FROM tickets t JOIN bookings b ON b.id = t.booking_id"
        " JOIN users u ON u.id = b.user_id WHERE t.flight_id = ? AND t.active = 1"
        " ORDER BY CAST(t.seat AS INTEGER), t.seat",
        (flight_id,),
    ).fetchall()
    return render_template("admin/passengers.html", flight=flight, passengers=rows)


@bp.post("/flights/<int:flight_id>/cancel")
@admin_required
def cancel_flight(flight_id):
    db = get_db()
    with db:
        db.execute("BEGIN IMMEDIATE")
        db.execute("UPDATE flights SET status = 'cancelled' WHERE id = ?", (flight_id,))
        db.execute("UPDATE tickets SET active = 0 WHERE flight_id = ?", (flight_id,))
        db.execute("UPDATE bookings SET status = 'cancelled' WHERE flight_id = ?", (flight_id,))
    flash("Flight and its bookings cancelled.")
    return redirect(url_for("admin.flights"))
