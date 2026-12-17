import os
import secrets
from datetime import datetime

from flask import Flask, abort, render_template, request, session
from markupsafe import Markup

from . import admin, auth, booking, db


def create_app(config=None):
    app = Flask(__name__, instance_relative_config=True)
    app.config.update(
        SECRET_KEY=os.environ.get("SECRET_KEY") or secrets.token_hex(32),
        DATABASE=os.path.join(app.instance_path, "airline.db"),
        SESSION_COOKIE_SAMESITE="Lax",
        SESSION_COOKIE_SECURE=os.environ.get("COOKIE_SECURE") == "1",
    )
    app.config.update(config or {})
    os.makedirs(app.instance_path, exist_ok=True)

    db.init_app(app)
    for module in (auth, booking, admin):
        app.register_blueprint(module.bp)

    @app.before_request
    def check_form_token():
        if request.method == "POST":
            expected = session.get("form_token", "")
            if not expected or not secrets.compare_digest(expected, request.form.get("form_token", "")):
                abort(400, "This form has expired. Go back, refresh the page and try again.")

    @app.template_global()
    def form_token():
        token = session.setdefault("form_token", secrets.token_hex(16))
        return Markup('<input type="hidden" name="form_token" value="{}">').format(token)

    @app.template_filter()
    def when(value):
        return datetime.fromisoformat(value).strftime("%a %d %b %Y, %H:%M")

    @app.template_filter()
    def money(value):
        return f"AED {value:,}"

    @app.errorhandler(400)
    @app.errorhandler(403)
    @app.errorhandler(404)
    def show_error(error):
        return render_template("error.html", error=error), error.code

    return app
