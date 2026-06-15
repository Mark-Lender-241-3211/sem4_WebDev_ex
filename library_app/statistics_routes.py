from __future__ import annotations

from datetime import datetime

from flask import render_template, request

from .access import roles_required
from .config import PER_PAGE
from .db import get_db
from .utils import build_pagination, csv_download, full_name, get_page


def register_routes(app) -> None:
    app.add_url_rule(
        "/statistics",
        "statistics",
        roles_required("administrator")(statistics),
    )
    app.add_url_rule(
        "/statistics/log.csv",
        "export_action_log",
        roles_required("administrator")(export_action_log),
    )
    app.add_url_rule(
        "/statistics/views.csv",
        "export_view_stats",
        roles_required("administrator")(export_view_stats),
    )


def statistics():
    active_tab = request.args.get("tab", "log")
    if active_tab not in {"log", "views"}:
        active_tab = "log"
    log_page = get_page("log_page")
    views_page = get_page("views_page")
    log_rows, log_total = get_action_log(log_page)
    view_rows, view_total = get_view_statistics(views_page)
    return render_template(
        "statistics.html",
        active_tab=active_tab,
        log_rows=log_rows,
        log_pagination=build_pagination(log_total, log_page),
        view_rows=view_rows,
        view_pagination=build_pagination(view_total, views_page),
        date_from=request.args.get("date_from", "").strip(),
        date_to=request.args.get("date_to", "").strip(),
    )


def get_action_log(page: int, all_rows: bool = False):
    conn = get_db()
    total = conn.execute("SELECT COUNT(*) FROM book_views").fetchone()[0]
    limit_sql = "" if all_rows else "LIMIT ? OFFSET ?"
    params: list[object] = []
    if not all_rows:
        params.extend([PER_PAGE, (page - 1) * PER_PAGE])
    rows = conn.execute(
        f"""
        SELECT v.*, b.title AS book_title, u.last_name, u.first_name, u.middle_name
        FROM book_views v
        JOIN books b ON b.id = v.book_id
        LEFT JOIN users u ON u.id = v.user_id
        ORDER BY v.viewed_at DESC
        {limit_sql}
        """,
        params,
    ).fetchall()
    return rows, total


def date_filter_sql() -> tuple[str, list[object]]:
    clauses = ["v.user_id IS NOT NULL"]
    params: list[object] = []
    date_from = request.args.get("date_from", "").strip()
    date_to = request.args.get("date_to", "").strip()
    if date_from:
        clauses.append("date(v.viewed_at) >= ?")
        params.append(date_from)
    if date_to:
        clauses.append("date(v.viewed_at) <= ?")
        params.append(date_to)
    return " WHERE " + " AND ".join(clauses), params


def get_view_statistics(page: int, all_rows: bool = False):
    conn = get_db()
    where_sql, params = date_filter_sql()
    total = conn.execute(
        f"""
        SELECT COUNT(*)
        FROM (
            SELECT b.id
            FROM book_views v
            JOIN books b ON b.id = v.book_id
            {where_sql}
            GROUP BY b.id
        ) grouped
        """,
        params,
    ).fetchone()[0]
    limit_sql = "" if all_rows else "LIMIT ? OFFSET ?"
    query_params = list(params)
    if not all_rows:
        query_params.extend([PER_PAGE, (page - 1) * PER_PAGE])
    rows = conn.execute(
        f"""
        SELECT b.title AS book_title, COUNT(v.id) AS view_count
        FROM book_views v
        JOIN books b ON b.id = v.book_id
        {where_sql}
        GROUP BY b.id, b.title
        ORDER BY view_count DESC, b.title
        {limit_sql}
        """,
        query_params,
    ).fetchall()
    return rows, total


def export_action_log():
    rows, _ = get_action_log(1, all_rows=True)
    data = [["№", "ФИО пользователя", "Название книги", "Дата и время просмотра"]]
    for index, row in enumerate(rows, start=1):
        data.append(
            [
                index,
                full_name(row) if row["user_id"] else "Неаутентифицированный пользователь",
                row["book_title"],
                row["viewed_at"],
            ]
        )
    filename = f"action-log-{datetime.now().strftime('%Y-%m-%d')}.csv"
    return csv_download(filename, data)


def export_view_stats():
    rows, _ = get_view_statistics(1, all_rows=True)
    data = [["№", "Название книги", "Количество просмотров"]]
    for index, row in enumerate(rows, start=1):
        data.append([index, row["book_title"], row["view_count"]])
    filename = f"book-view-statistics-{datetime.now().strftime('%Y-%m-%d')}.csv"
    return csv_download(filename, data)
