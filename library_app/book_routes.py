from __future__ import annotations

import hashlib
from datetime import datetime
from pathlib import Path

from flask import abort, flash, g, redirect, render_template, request, session, url_for

from .access import roles_required
from .config import PER_PAGE, UPLOAD_FOLDER
from .db import get_db
from .utils import (
    build_pagination,
    get_page,
    render_markdown,
    role_is,
    sanitize_plain_markdown,
)


def register_routes(app) -> None:
    app.add_url_rule("/", "index", index)
    app.add_url_rule(
        "/books/new",
        "create_book",
        roles_required("administrator")(create_book),
        methods=("GET", "POST"),
    )
    app.add_url_rule(
        "/books/<int:book_id>/edit",
        "edit_book",
        roles_required("administrator", "moderator")(edit_book),
        methods=("GET", "POST"),
    )
    app.add_url_rule("/books/<int:book_id>", "view_book", view_book)
    app.add_url_rule(
        "/books/<int:book_id>/delete",
        "delete_book",
        roles_required("administrator")(delete_book),
        methods=("POST",),
    )


def index():
    page = get_page()
    books, total = get_books(page)
    pagination = build_pagination(total, page)
    return render_template(
        "index.html",
        books=books,
        pagination=pagination,
        popular_books=get_popular_books(),
        recent_books=get_recent_books(),
    )


def get_books(page: int):
    conn = get_db()
    total = conn.execute("SELECT COUNT(*) FROM books").fetchone()[0]
    pages = max((total + PER_PAGE - 1) // PER_PAGE, 1)
    page = min(max(page, 1), pages)
    offset = (page - 1) * PER_PAGE
    rows = conn.execute(
        """
        SELECT
            b.*,
            c.filename AS cover_filename,
            (
                SELECT GROUP_CONCAT(g.name, ', ')
                FROM book_genres bg
                JOIN genres g ON g.id = bg.genre_id
                WHERE bg.book_id = b.id
            ) AS genres,
            (
                SELECT ROUND(AVG(r.rating), 1)
                FROM reviews r
                WHERE r.book_id = b.id
            ) AS average_rating,
            (
                SELECT COUNT(*)
                FROM reviews r
                WHERE r.book_id = b.id
            ) AS review_count
        FROM books b
        LEFT JOIN covers c ON c.book_id = b.id
        ORDER BY b.publication_year DESC, b.id DESC
        LIMIT ? OFFSET ?
        """,
        (PER_PAGE, offset),
    ).fetchall()
    return rows, total


def get_popular_books():
    return get_db().execute(
        """
        SELECT b.id, b.title, c.filename AS cover_filename, COUNT(v.id) AS view_count
        FROM book_views v
        JOIN books b ON b.id = v.book_id
        LEFT JOIN covers c ON c.book_id = b.id
        WHERE v.viewed_at >= datetime('now', '-3 months')
        GROUP BY b.id, b.title, c.filename
        ORDER BY view_count DESC, b.title
        LIMIT 5
        """
    ).fetchall()


def get_recent_books():
    conn = get_db()
    if g.get("user"):
        return conn.execute(
            """
            SELECT b.id, b.title, c.filename AS cover_filename, MAX(v.viewed_at) AS last_viewed
            FROM book_views v
            JOIN books b ON b.id = v.book_id
            LEFT JOIN covers c ON c.book_id = b.id
            WHERE v.user_id = ?
            GROUP BY b.id, b.title, c.filename
            ORDER BY last_viewed DESC
            LIMIT 5
            """,
            (g.user["id"],),
        ).fetchall()
    return conn.execute(
        """
        SELECT b.id, b.title, c.filename AS cover_filename, MAX(v.viewed_at) AS last_viewed
        FROM book_views v
        JOIN books b ON b.id = v.book_id
        LEFT JOIN covers c ON c.book_id = b.id
        WHERE v.visitor_id = ?
        GROUP BY b.id, b.title, c.filename
        ORDER BY last_viewed DESC
        LIMIT 5
        """,
        (session["visitor_id"],),
    ).fetchall()


def create_book():
    genres = get_db().execute("SELECT id, name FROM genres ORDER BY name").fetchall()
    if request.method == "POST":
        form, selected_genres, error = read_book_form()
        cover = request.files.get("cover")
        if not error and (cover is None or not cover.filename):
            error = "cover_required"
        if error:
            flash("При сохранении данных возникла ошибка. Проверьте корректность введённых данных.", "danger")
            return render_template(
                "book_form.html",
                form=form,
                selected_genres=selected_genres,
                genres=genres,
                include_cover=True,
                page_title="Добавление книги",
            )

        saved_path: Path | None = None
        conn = get_db()
        try:
            conn.execute("BEGIN")
            cur = conn.execute(
                """
                INSERT INTO books
                    (title, short_description, publication_year, publisher, author, page_count)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    form["title"],
                    sanitize_plain_markdown(form["short_description"]),
                    form["publication_year"],
                    form["publisher"],
                    form["author"],
                    form["page_count"],
                ),
            )
            book_id = cur.lastrowid
            conn.executemany(
                "INSERT INTO book_genres (book_id, genre_id) VALUES (?, ?)",
                [(book_id, genre_id) for genre_id in selected_genres],
            )
            saved_path = store_cover(conn, book_id, cover)
            conn.commit()
            flash("Книга успешно добавлена.", "success")
            return redirect(url_for("view_book", book_id=book_id))
        except Exception:
            conn.rollback()
            if saved_path and saved_path.exists():
                saved_path.unlink()
            flash("При сохранении данных возникла ошибка. Проверьте корректность введённых данных.", "danger")

    return render_template(
        "book_form.html",
        form={},
        selected_genres=[],
        genres=genres,
        include_cover=True,
        page_title="Добавление книги",
    )


def edit_book(book_id: int):
    conn = get_db()
    book = conn.execute("SELECT * FROM books WHERE id = ?", (book_id,)).fetchone()
    if book is None:
        abort(404)
    genres = conn.execute("SELECT id, name FROM genres ORDER BY name").fetchall()

    if request.method == "POST":
        form, selected_genres, error = read_book_form()
        if error:
            flash("При сохранении данных возникла ошибка. Проверьте корректность введённых данных.", "danger")
            return render_template(
                "book_form.html",
                form=form,
                selected_genres=selected_genres,
                genres=genres,
                include_cover=False,
                page_title="Редактирование книги",
            )
        try:
            conn.execute("BEGIN")
            conn.execute(
                """
                UPDATE books
                SET title = ?,
                    short_description = ?,
                    publication_year = ?,
                    publisher = ?,
                    author = ?,
                    page_count = ?
                WHERE id = ?
                """,
                (
                    form["title"],
                    sanitize_plain_markdown(form["short_description"]),
                    form["publication_year"],
                    form["publisher"],
                    form["author"],
                    form["page_count"],
                    book_id,
                ),
            )
            conn.execute("DELETE FROM book_genres WHERE book_id = ?", (book_id,))
            conn.executemany(
                "INSERT INTO book_genres (book_id, genre_id) VALUES (?, ?)",
                [(book_id, genre_id) for genre_id in selected_genres],
            )
            conn.commit()
            flash("Данные книги успешно обновлены.", "success")
            return redirect(url_for("view_book", book_id=book_id))
        except Exception:
            conn.rollback()
            flash("При сохранении данных возникла ошибка. Проверьте корректность введённых данных.", "danger")

    selected_genres = [
        row["genre_id"]
        for row in conn.execute(
            "SELECT genre_id FROM book_genres WHERE book_id = ?",
            (book_id,),
        ).fetchall()
    ]
    return render_template(
        "book_form.html",
        form=book,
        selected_genres=selected_genres,
        genres=genres,
        include_cover=False,
        page_title="Редактирование книги",
    )


def read_book_form():
    form = {
        "title": request.form.get("title", "").strip(),
        "short_description": request.form.get("short_description", "").strip(),
        "publication_year": request.form.get("publication_year", "").strip(),
        "publisher": request.form.get("publisher", "").strip(),
        "author": request.form.get("author", "").strip(),
        "page_count": request.form.get("page_count", "").strip(),
    }
    try:
        selected_genres = [int(value) for value in request.form.getlist("genre_ids")]
        form["publication_year"] = int(str(form["publication_year"]))
        form["page_count"] = int(str(form["page_count"]))
    except ValueError:
        return form, [], "bad_number"

    required_values = [
        form["title"],
        form["short_description"],
        form["publication_year"],
        form["publisher"],
        form["author"],
        form["page_count"],
    ]
    if not all(required_values) or not selected_genres:
        return form, selected_genres, "required"
    if int(form["publication_year"]) < 0 or int(form["page_count"]) <= 0:
        return form, selected_genres, "range"
    return form, selected_genres, None


def store_cover(conn, book_id: int, cover) -> Path | None:
    content = cover.read()
    if not content:
        raise ValueError("empty cover")
    mime_type, extension = detect_image_type(content)

    digest = hashlib.md5(content).hexdigest()
    existing = conn.execute(
        "SELECT filename, mime_type FROM covers WHERE md5_hash = ? LIMIT 1",
        (digest,),
    ).fetchone()
    if existing:
        conn.execute(
            """
            INSERT INTO covers (filename, mime_type, md5_hash, book_id)
            VALUES (?, ?, ?, ?)
            """,
            (existing["filename"], existing["mime_type"], digest, book_id),
        )
        return None

    cur = conn.execute(
        """
        INSERT INTO covers (filename, mime_type, md5_hash, book_id)
        VALUES (?, ?, ?, ?)
        """,
        ("pending", mime_type, digest, book_id),
    )
    cover_id = cur.lastrowid
    filename = f"{cover_id}{extension}"
    conn.execute("UPDATE covers SET filename = ? WHERE id = ?", (filename, cover_id))
    path = UPLOAD_FOLDER / filename
    path.write_bytes(content)
    return path


def detect_image_type(content: bytes) -> tuple[str, str]:
    if content.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png", ".png"
    if content.startswith(b"\xff\xd8\xff"):
        return "image/jpeg", ".jpg"
    if content.startswith((b"GIF87a", b"GIF89a")):
        return "image/gif", ".gif"
    if len(content) >= 12 and content[:4] == b"RIFF" and content[8:12] == b"WEBP":
        return "image/webp", ".webp"
    raise ValueError("unsupported image type")


def view_book(book_id: int):
    conn = get_db()
    book = fetch_book(book_id)
    if book is None:
        abort(404)
    record_book_view(book_id)
    reviews = [
        {
            **dict(row),
            "text_html": render_markdown(row["text"]),
            "is_current_user": bool(g.get("user") and row["user_id"] == g.user["id"]),
        }
        for row in conn.execute(
            """
            SELECT r.*, u.last_name, u.first_name, u.middle_name
            FROM reviews r
            JOIN users u ON u.id = r.user_id
            WHERE r.book_id = ?
            ORDER BY r.created_at DESC
            """,
            (book_id,),
        ).fetchall()
    ]
    user_review = None
    if g.get("user"):
        row = conn.execute(
            """
            SELECT r.*
            FROM reviews r
            WHERE r.book_id = ? AND r.user_id = ?
            """,
            (book_id, g.user["id"]),
        ).fetchone()
        if row:
            user_review = {**dict(row), "text_html": render_markdown(row["text"])}

    return render_template(
        "book_view.html",
        book=book,
        description_html=render_markdown(book["short_description"]),
        reviews=reviews,
        user_review=user_review,
    )


def fetch_book(book_id: int):
    return get_db().execute(
        """
        SELECT
            b.*,
            c.filename,
            c.mime_type,
            (
                SELECT GROUP_CONCAT(g.name, ', ')
                FROM book_genres bg
                JOIN genres g ON g.id = bg.genre_id
                WHERE bg.book_id = b.id
            ) AS genres,
            (
                SELECT ROUND(AVG(r.rating), 1)
                FROM reviews r
                WHERE r.book_id = b.id
            ) AS average_rating,
            (
                SELECT COUNT(*)
                FROM reviews r
                WHERE r.book_id = b.id
            ) AS review_count
        FROM books b
        LEFT JOIN covers c ON c.book_id = b.id
        WHERE b.id = ?
        """,
        (book_id,),
    ).fetchone()


def record_book_view(book_id: int) -> None:
    conn = get_db()
    visitor_id = session["visitor_id"]
    today = datetime.now().strftime("%Y-%m-%d")
    if g.get("user"):
        count = conn.execute(
            """
            SELECT COUNT(*)
            FROM book_views
            WHERE book_id = ? AND user_id = ? AND date(viewed_at) = ?
            """,
            (book_id, g.user["id"], today),
        ).fetchone()[0]
        if count >= 10:
            return
        conn.execute(
            "INSERT INTO book_views (book_id, user_id, visitor_id) VALUES (?, ?, ?)",
            (book_id, g.user["id"], visitor_id),
        )
    else:
        count = conn.execute(
            """
            SELECT COUNT(*)
            FROM book_views
            WHERE book_id = ? AND visitor_id = ? AND date(viewed_at) = ?
            """,
            (book_id, visitor_id, today),
        ).fetchone()[0]
        if count >= 10:
            return
        conn.execute(
            "INSERT INTO book_views (book_id, visitor_id) VALUES (?, ?)",
            (book_id, visitor_id),
        )
    conn.commit()


def delete_book(book_id: int):
    conn = get_db()
    book = conn.execute(
        """
        SELECT b.title, c.filename
        FROM books b
        LEFT JOIN covers c ON c.book_id = b.id
        WHERE b.id = ?
        """,
        (book_id,),
    ).fetchone()
    if book is None:
        abort(404)
    filename = book["filename"]
    try:
        conn.execute("BEGIN")
        conn.execute("DELETE FROM books WHERE id = ?", (book_id,))
        conn.commit()
        if filename:
            remaining = conn.execute(
                "SELECT COUNT(*) FROM covers WHERE filename = ?",
                (filename,),
            ).fetchone()[0]
            if remaining == 0:
                path = UPLOAD_FOLDER / filename
                if path.exists():
                    path.unlink()
        flash(f"Книга «{book['title']}» успешно удалена.", "success")
    except Exception:
        conn.rollback()
        flash("При удалении книги возникла ошибка.", "danger")
    return redirect(url_for("index"))
