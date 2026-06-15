from __future__ import annotations

from flask import abort, flash, redirect, render_template, request, url_for, g

from .access import login_required
from .config import RATING_CHOICES
from .db import get_db
from .utils import sanitize_plain_markdown


def register_routes(app) -> None:
    app.add_url_rule(
        "/books/<int:book_id>/reviews/new",
        "create_review",
        login_required(create_review),
        methods=("GET", "POST"),
    )


def create_review(book_id: int):
    conn = get_db()
    book = conn.execute("SELECT id, title FROM books WHERE id = ?", (book_id,)).fetchone()
    if book is None:
        abort(404)
    existing = conn.execute(
        "SELECT id FROM reviews WHERE book_id = ? AND user_id = ?",
        (book_id, g.user["id"]),
    ).fetchone()
    if existing:
        flash("Вы уже оставляли рецензию на эту книгу.", "info")
        return redirect(url_for("view_book", book_id=book_id))

    if request.method == "POST":
        rating_raw = request.form.get("rating", "5")
        text = request.form.get("text", "").strip()
        try:
            rating = int(rating_raw)
            if rating not in dict(RATING_CHOICES):
                raise ValueError
            if not text:
                raise ValueError
            conn.execute(
                """
                INSERT INTO reviews (book_id, user_id, rating, text)
                VALUES (?, ?, ?, ?)
                """,
                (book_id, g.user["id"], rating, sanitize_plain_markdown(text)),
            )
            conn.commit()
            flash("Рецензия успешно добавлена.", "success")
            return redirect(url_for("view_book", book_id=book_id))
        except Exception:
            conn.rollback()
            flash("При сохранении рецензии возникла ошибка. Проверьте корректность введённых данных.", "danger")
            return render_template(
                "review_form.html",
                book=book,
                rating_choices=RATING_CHOICES,
                rating=int(rating_raw) if rating_raw.isdigit() else 5,
                text=text,
            )

    return render_template(
        "review_form.html",
        book=book,
        rating_choices=RATING_CHOICES,
        rating=5,
        text="",
    )
