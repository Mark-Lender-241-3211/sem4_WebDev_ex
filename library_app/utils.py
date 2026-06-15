from __future__ import annotations

import csv
import io
import sqlite3
from urllib.parse import urlencode

import bleach
from flask import Response, g, redirect, request, url_for
from markdown import markdown
from markupsafe import Markup

from .config import (
    ALLOWED_HTML_ATTRIBUTES,
    ALLOWED_HTML_TAGS,
    PER_PAGE,
    RATING_CHOICES,
)


def sanitize_plain_markdown(value: str) -> str:
    return bleach.clean(value or "", tags=[], strip=True).strip()


def render_markdown(value: str) -> Markup:
    html = markdown(value or "", extensions=["extra", "sane_lists"])
    cleaned = bleach.clean(
        html,
        tags=ALLOWED_HTML_TAGS,
        attributes=ALLOWED_HTML_ATTRIBUTES,
        protocols=["http", "https", "mailto"],
        strip=True,
    )
    return Markup(cleaned)


def get_page(name: str = "page") -> int:
    try:
        return max(int(request.args.get(name, "1")), 1)
    except ValueError:
        return 1


def build_pagination(total: int, page: int, per_page: int = PER_PAGE) -> dict[str, int | list[int]]:
    pages = max((total + per_page - 1) // per_page, 1)
    page = min(max(page, 1), pages)
    return {
        "total": total,
        "page": page,
        "pages": pages,
        "per_page": per_page,
        "iter_pages": list(range(1, pages + 1)),
    }


def make_page_url(endpoint: str, page_param: str, page: int, **overrides: object) -> str:
    values = {key: list(value) for key, value in request.args.lists()}
    values[page_param] = [str(page)]
    for key, value in overrides.items():
        if value is None:
            values.pop(key, None)
        elif isinstance(value, (list, tuple)):
            values[key] = [str(item) for item in value]
        else:
            values[key] = [str(value)]
    query = urlencode(values, doseq=True)
    return f"{url_for(endpoint)}?{query}" if query else url_for(endpoint)


def full_name(user: sqlite3.Row | dict[str, object] | None) -> str:
    if not user:
        return "Неаутентифицированный пользователь"
    parts = [user["last_name"], user["first_name"], user["middle_name"]]
    return " ".join(str(part) for part in parts if part)


def role_is(*names: str) -> bool:
    return bool(g.get("user") and g.get("role_name") in names)


def rating_label(value: int) -> str | int:
    return dict(RATING_CHOICES).get(value, value)


def csv_download(filename: str, rows: list[list[object]]) -> Response:
    output = io.StringIO()
    output.write("\ufeff")
    writer = csv.writer(output, delimiter=";")
    writer.writerows(rows)
    return Response(
        output.getvalue(),
        mimetype="text/csv; charset=utf-8",
        headers={"Content-Disposition": f"attachment; filename={filename}"},
    )


def safe_redirect(target: str | None, fallback_endpoint: str = "index") -> Response:
    if target and target.startswith("/") and not target.startswith("//"):
        return redirect(target)
    return redirect(url_for(fallback_endpoint))
