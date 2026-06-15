from __future__ import annotations

from flask import Flask

from . import auth_routes, book_routes, review_routes, statistics_routes
from .access import load_logged_in_user
from .config import MAX_CONTENT_LENGTH, ROLE_LABELS, SECRET_KEY, SESSION_COOKIE_SECURE
from .csrf import csrf_token, validate_csrf
from .db import close_db, init_db
from .utils import full_name, make_page_url, rating_label, role_is


def create_app() -> Flask:
    app = Flask(
        __name__,
        template_folder="../templates",
        static_folder="../static",
    )
    app.config["SECRET_KEY"] = SECRET_KEY
    app.config["MAX_CONTENT_LENGTH"] = MAX_CONTENT_LENGTH
    app.config["SESSION_COOKIE_HTTPONLY"] = True
    app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
    app.config["SESSION_COOKIE_SECURE"] = SESSION_COOKIE_SECURE

    app.teardown_appcontext(close_db)
    app.before_request(load_logged_in_user)
    app.before_request(validate_csrf)
    register_context(app)
    register_security_headers(app)
    register_routes(app)
    init_db()
    return app


def register_context(app: Flask) -> None:
    @app.context_processor
    def inject_helpers() -> dict[str, object]:
        return {
            "full_name": full_name,
            "role_is": role_is,
            "role_label": lambda name: ROLE_LABELS.get(name, name),
            "rating_label": rating_label,
            "page_url": make_page_url,
            "csrf_token": csrf_token,
        }


def register_routes(app: Flask) -> None:
    auth_routes.register_routes(app)
    book_routes.register_routes(app)
    review_routes.register_routes(app)
    statistics_routes.register_routes(app)


def register_security_headers(app: Flask) -> None:
    @app.after_request
    def set_security_headers(response):
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "same-origin")
        response.headers.setdefault(
            "Content-Security-Policy",
            "; ".join(
                [
                    "default-src 'self'",
                    "script-src 'self' https://cdn.jsdelivr.net",
                    "style-src 'self' https://cdn.jsdelivr.net 'unsafe-inline'",
                    "img-src 'self' data:",
                    "font-src 'self' https://cdn.jsdelivr.net",
                    "object-src 'none'",
                    "base-uri 'self'",
                    "form-action 'self'",
                    "frame-ancestors 'none'",
                ]
            ),
        )
        return response
