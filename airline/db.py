import sqlite3
from datetime import datetime, timedelta

import click
from flask import current_app, g
from werkzeug.security import generate_password_hash

# number, from, to, departure hour, flight minutes, price
SAMPLE_ROUTES = [
    ("SB101", "Dubai", "Mumbai", 8, 190, 640),
    ("SB102", "Mumbai", "Dubai", 14, 195, 610),
    ("SB205", "Dubai", "London", 9, 455, 1850),
    ("SB206", "London", "Dubai", 20, 410, 1790),
    ("SB310", "Dubai", "Singapore", 22, 440, 1480),
    ("SB412", "Mumbai", "Singapore", 11, 330, 1120),
]


def get_db():
    if "db" not in g:
        g.db = sqlite3.connect(current_app.config["DATABASE"], isolation_level=None)
        g.db.row_factory = sqlite3.Row
        g.db.execute("PRAGMA foreign_keys = ON")
    return g.db


def close_db(_error=None):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def stamp(moment):
    return moment.strftime("%Y-%m-%dT%H:%M")


def create_tables():
    with current_app.open_resource("schema.sql", "r") as schema:
        get_db().executescript(schema.read())


def add_sample_flights(days=14):
    today = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)
    for day in range(1, days + 1):
        for number, origin, destination, hour, minutes, price in SAMPLE_ROUTES:
            departs = today + timedelta(days=day, hours=hour)
            arrives = departs + timedelta(minutes=minutes)
            get_db().execute(
                "INSERT INTO flights (number, origin, destination, departs_at, arrives_at, price, seat_rows)"
                " VALUES (?, ?, ?, ?, ?, ?, 20)",
                (number, origin, destination, stamp(departs), stamp(arrives), price),
            )


@click.command("init-db")
def init_db_command():
    """Create the tables and add sample flights."""
    create_tables()
    add_sample_flights()
    click.echo("Database ready.")


@click.command("create-admin")
@click.option("--name", prompt=True)
@click.option("--email", prompt=True)
@click.password_option()
def create_admin_command(name, email, password):
    """Create an admin account."""
    get_db().execute(
        "INSERT INTO users (name, email, password_hash, is_admin) VALUES (?, ?, ?, 1)",
        (name, email.strip().lower(), generate_password_hash(password)),
    )
    click.echo("Admin created.")


def init_app(app):
    app.teardown_appcontext(close_db)
    app.cli.add_command(init_db_command)
    app.cli.add_command(create_admin_command)
