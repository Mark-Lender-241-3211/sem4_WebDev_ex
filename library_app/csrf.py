from __future__ import annotations

import secrets

from flask import abort, request, session


def csrf_token() -> str:
    token = session.get("_csrf_token")
    if not token:
        token = secrets.token_urlsafe(32)
        session["_csrf_token"] = token
    return token


def validate_csrf() -> None:
    if request.method != "POST":
        return
    expected = session.get("_csrf_token")
    received = request.form.get("_csrf_token") or request.headers.get("X-CSRFToken")
    if not expected or not received or not secrets.compare_digest(expected, received):
        abort(400)
