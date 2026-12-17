import re
import threading
from datetime import datetime, timedelta

import pytest
from werkzeug.security import generate_password_hash

from airline import create_app
from airline.db import create_tables, get_db, stamp


@pytest.fixture
def app(tmp_path):
    app = create_app({"TESTING": True, "SECRET_KEY": "test", "DATABASE": str(tmp_path / "test.db")})
    now = datetime.now()
    departures = {"SB1": now + timedelta(days=3), "SB2": now + timedelta(hours=1), "SB3": now - timedelta(days=1)}
    with app.app_context():
        create_tables()
        for number, departs in departures.items():
            get_db().execute(
                "INSERT INTO flights (number, origin, destination, departs_at, arrives_at, price, seat_rows)"
                " VALUES (?, 'Dubai', 'Mumbai', ?, ?, 500, 2)",
                (number, stamp(departs), stamp(departs + timedelta(hours=3))),
            )
        get_db().execute(
            "INSERT INTO users (name, email, password_hash, is_admin) VALUES ('Boss', 'boss@example.com', ?, 1)",
            (generate_password_hash("password1"),),
        )
    return app


class Visitor:
    def __init__(self, app):
        self.client = app.test_client()

    def get(self, url):
        return self.client.get(url, follow_redirects=True)

    def post(self, url, **data):
        page = self.client.get("/login").text
        data["form_token"] = re.search(r'name="form_token" value="(\w+)"', page)[1]
        return self.client.post(url, data=data, follow_redirects=True)

    def book(self, flight=1, seats=("1A",), **names):
        data = {f"name_{seat}": "Asha" for seat in seats} | names
        return self.post(f"/flights/{flight}/book", seat=list(seats), **data)


@pytest.fixture
def traveller(app):
    visitor = Visitor(app)
    visitor.post("/register", name="Asha", email="asha@example.com", password="password1")
    return visitor


@pytest.fixture
def boss(app):
    visitor = Visitor(app)
    visitor.post("/login", email="boss@example.com", password="password1")
    return visitor


def test_search_shows_only_future_flights(app):
    page = Visitor(app).get("/").text
    assert "SB1" in page and "SB2" in page and "SB3" not in page


def test_search_filters_by_city_and_date(app):
    visitor = Visitor(app)
    day = (datetime.now() + timedelta(days=3)).date()
    assert "SB1" in visitor.get(f"/?origin=Dubai&destination=Mumbai&date={day}").text
    assert "No flights match" in visitor.get("/?origin=Mumbai").text


@pytest.mark.parametrize(
    "email, password, message",
    [
        ("a@example.com", "short", "at least 8"),
        ("nope", "password1", "valid email"),
        ("BOSS@example.com", "password1", "already has an account"),
    ],
)
def test_register_rules(app, email, password, message):
    assert message in Visitor(app).post("/register", name="A", email=email, password=password).text


def test_visitor_cannot_register_as_admin(app):
    visitor = Visitor(app)
    visitor.post("/register", name="A", email="a@example.com", password="password1", is_admin="1")
    assert visitor.get("/admin/").status_code == 403


def test_wrong_password_is_refused(app):
    assert "Wrong email or password" in Visitor(app).post("/login", email="boss@example.com", password="x").text


def test_sign_out(traveller):
    traveller.post("/logout")
    assert "Please sign in" in traveller.get("/trips").text


def test_form_without_token_is_refused(app):
    assert app.test_client().post("/login", data={"email": "a", "password": "b"}).status_code == 400


def test_booking_needs_sign_in(app):
    assert "Please sign in" in Visitor(app).book().text


def test_choose_seats_then_book(traveller):
    assert "Who is flying" in traveller.post("/flights/1/passengers", seat=["1A", "1B"]).text
    page = traveller.book(seats=("1A", "1B")).text
    assert "Booked" in page and "AED 1,000" in page


@pytest.mark.parametrize("seats", [(), ("9A",), ("1Z",), ("1A", "1B", "1C", "1D", "1E", "1F", "2A")])
def test_bad_seat_choices_are_refused(traveller, seats):
    assert "Every seat needs" in traveller.book(seats=seats).text
    assert "No trips yet" in traveller.get("/trips").text


def test_blank_passenger_is_refused(traveller):
    assert "Every seat needs" in traveller.book(name_1A="  ").text


def test_past_and_unknown_flights_cannot_be_booked(traveller):
    assert traveller.book(flight=3).status_code == 400
    assert traveller.book(flight=99).status_code == 404


def test_taken_seat_saves_nothing_for_second_person(traveller, boss):
    traveller.book(seats=("1A",))
    assert "Someone just took" in boss.book(seats=("1A", "1B")).text
    assert "No trips yet" in boss.get("/trips").text


def test_two_people_booking_at_once_get_one_seat(traveller, boss):
    start, results = threading.Barrier(2), []

    def run(visitor):
        start.wait()
        results.append("Booked" in visitor.book().text)

    threads = [threading.Thread(target=run, args=(visitor,)) for visitor in (traveller, boss)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert sorted(results) == [False, True]


def test_cancel_frees_the_seat(traveller, boss):
    traveller.book()
    assert "seats are free again" in traveller.post("/trips/1/cancel").text
    assert "Booked" in boss.book().text


def test_cannot_cancel_late_or_for_someone_else(traveller, boss):
    traveller.book(flight=2)
    assert boss.post("/trips/1/cancel").status_code == 404
    assert "no longer be cancelled" in traveller.post("/trips/1/cancel").text


def test_admin_pages_are_private(app, traveller):
    assert traveller.get("/admin/").status_code == 403
    assert traveller.post("/admin/flights/1/cancel").status_code == 403
    assert "Please sign in" in Visitor(app).get("/admin/").text


def test_admin_adds_flight(boss):
    later = datetime.now() + timedelta(days=5)
    flight = {
        "number": "sb9",
        "origin": "dubai",
        "destination": "london",
        "price": "900",
        "seat_rows": "10",
        "departs_at": stamp(later),
        "arrives_at": stamp(later + timedelta(hours=7)),
    }
    assert "Flight added" in boss.post("/admin/flights", **flight).text
    assert "Check the flight" in boss.post("/admin/flights", **flight).text
    for change in ({"price": "0"}, {"destination": "Dubai"}, {"departs_at": ""}, {"seat_rows": "99"}):
        assert "Check the flight" in boss.post("/admin/flights", **(flight | {"number": "SB8"} | change)).text


def test_admin_cancels_flight_and_its_bookings(traveller, boss):
    traveller.book()
    assert "asha@example.com" in boss.get("/admin/flights/1").text
    assert "bookings cancelled" in boss.post("/admin/flights/1/cancel").text
    assert "Cancelled by airline" in traveller.get("/trips").text
    assert traveller.book(seats=("2A",)).status_code == 400


def test_names_are_escaped(traveller):
    assert "<script>" not in traveller.book(name_1A="<script>x</script>").text
