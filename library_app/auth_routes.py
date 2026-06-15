from __future__ import annotations

import secrets
import time

from flask import render_template, request, session, flash
from werkzeug.security import check_password_hash

from .db import get_db
from .utils import safe_redirect


FAILED_LOGINS: dict[str, list[float]] = {}
LOGIN_WINDOW_SECONDS = 5 * 60
LOGIN_MAX_ATTEMPTS = 8


def register_routes(app) -> None:
    app.add_url_rule("/login", "login", login, methods=("GET", "POST"))
    app.add_url_rule("/logout", "logout", logout, methods=("POST",))


def login():
    if request.method == "POST":
        login_value = request.form.get("login", "").strip()
        password = request.form.get("password", "")
        throttle_key = f"{request.remote_addr or 'unknown'}:{login_value.lower()}"
        if too_many_login_attempts(throttle_key):
            flash("Слишком много попыток входа. Попробуйте через несколько минут.", "danger")
            return render_template("login.html", login_value=login_value), 429

        user = get_db().execute(
            """
            SELECT u.*, r.name AS role_name
            FROM users u
            JOIN roles r ON r.id = u.role_id
            WHERE u.login = ?
            """,
            (login_value,),
        ).fetchone()
        if user is None or not check_password_hash(user["password_hash"], password):
            record_failed_login(throttle_key)
            flash(
                "Невозможно аутентифицироваться с указанными логином и паролем",
                "danger",
            )
            return render_template("login.html", login_value=login_value)

        FAILED_LOGINS.pop(throttle_key, None)
        session.clear()
        session["user_id"] = user["id"]
        session["visitor_id"] = secrets.token_hex(16)
        session.permanent = request.form.get("remember") == "on"
        return safe_redirect(request.args.get("next"))

    return render_template("login.html", login_value="")


def logout():
    visitor_id = session.get("visitor_id", secrets.token_hex(16))
    session.clear()
    session["visitor_id"] = visitor_id
    return safe_redirect(request.form.get("next") or request.referrer)


def too_many_login_attempts(key: str) -> bool:
    now = time.time()
    attempts = [item for item in FAILED_LOGINS.get(key, []) if now - item < LOGIN_WINDOW_SECONDS]
    FAILED_LOGINS[key] = attempts
    return len(attempts) >= LOGIN_MAX_ATTEMPTS


def record_failed_login(key: str) -> None:
    now = time.time()
    attempts = [item for item in FAILED_LOGINS.get(key, []) if now - item < LOGIN_WINDOW_SECONDS]
    attempts.append(now)
    FAILED_LOGINS[key] = attempts
