# SkyBook: Airline Reservation System

A flight booking website. Travellers search flights, pick seats on a cabin map,
book for up to six people and cancel trips. Admins add and cancel flights and
see who is on board.

## Features

- Search by city and date, with live seats left
- Seat map that works with mouse, touch and keyboard
- Two people can never book the same seat: the database refuses it
- Cancel up to 2 hours before departure, which frees the seats
- Admin area for flights, passenger lists and income
- Hashed passwords, protected forms and private admin pages

## Tech stack

Python, Flask, SQLite, HTML and CSS. No JavaScript is needed.

## Structure

```
airline/
  __init__.py    app setup and form protection
  auth.py        accounts and sign-in
  booking.py     search, seats, booking and trips
  admin.py       flight management
  db.py          database and setup commands
  schema.sql     tables
  templates/     pages
  static/        styles
tests/           automated tests
```

## Run locally

```
pip install -r requirements.txt
flask --app airline init-db
flask --app airline create-admin
flask --app airline run
```

Open http://127.0.0.1:5000. Set `SECRET_KEY` to keep people signed in after a
restart, and `COOKIE_SECURE=1` when the site uses HTTPS.

## Test

```
pip install -r requirements-dev.txt
pytest
```

## Known limits

Demo project: no real flights, payments or emails. All times are treated as
being in one time zone, and sign-in attempts are not limited yet.

## Copyright

Copyright (c) 2026 Shabbir Ezzuddin Malegaonwala. All rights reserved. See [LICENSE](LICENSE).
