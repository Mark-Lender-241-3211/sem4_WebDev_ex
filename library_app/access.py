from __future__ import annotations

import secrets
from functools import wraps

from flask import flash, g, redirect, request, session, url_for

from .db import get_db


def load_logged_in_user() -> None:
    if "visitor_id" not in session:
        session["visitor_id"] = secrets.token_hex(16)

    user_id = session.get("user_id")
    g.user = None
    g.role_name = None
    if user_id is None:
        return

    user = get_db().execute(
        """
        SELECT u.*, r.name AS role_name
        FROM users u
        JOIN roles r ON r.id = u.role_id
        WHERE u.id = ?
        """,
        (user_id,),
    ).fetchone()
    if user is None:
        session.pop("user_id", None)
        return
    g.user = user
    g.role_name = user["role_name"]


def login_required(view):
    @wraps(view)
    def wrapped_view(*args, **kwargs):
        if g.get("user") is None:
            flash(
                "Для выполнения данного действия необходимо пройти процедуру аутентификации",
                "warning",
            )
            return redirect(url_for("login", next=request.full_path))
        return view(*args, **kwargs)

    return wrapped_view


def roles_required(*roles: str, include_admin: bool = True):
    def decorator(view):
        @wraps(view)
        @login_required
        def wrapped_view(*args, **kwargs):
            role_name = g.get("role_name")
            has_access = role_name in roles or (include_admin and role_name == "administrator")
            if not has_access:
                flash("У вас недостаточно прав для выполнения данного действия", "danger")
                return redirect(url_for("index"))
            return view(*args, **kwargs)

        return wrapped_view

    return decorator
