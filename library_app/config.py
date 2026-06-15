from __future__ import annotations

import os
import secrets
from pathlib import Path


def env_path(*names: str, default: Path) -> Path:
    for name in names:
        value = os.environ.get(name)
        if value:
            return Path(value).expanduser()
    return default


def env_bool(*names: str, default: bool = False) -> bool:
    for name in names:
        value = os.environ.get(name)
        if value is not None:
            return value.lower() in {"1", "true", "yes", "on"}
    return default


BASE_DIR = Path(__file__).resolve().parent.parent
DATABASE = env_path("EXAM_LENDER_DB", "DATABASE", default=BASE_DIR / "library.sqlite3")
UPLOAD_FOLDER = env_path(
    "EXAM_LENDER_UPLOAD_FOLDER",
    "UPLOAD_FOLDER",
    default=BASE_DIR / "static" / "covers",
)
PER_PAGE = 10
SECRET_KEY = (
    os.environ.get("EXAM_LENDER_SECRET_KEY")
    or os.environ.get("SECRET_KEY")
    or secrets.token_urlsafe(32)
)
MAX_CONTENT_LENGTH = 8 * 1024 * 1024
SESSION_COOKIE_SECURE = env_bool(
    "EXAM_LENDER_COOKIE_SECURE",
    "SESSION_COOKIE_SECURE",
)

SEED_PASSWORDS = {
    "admin": os.environ.get("EXAM_LENDER_ADMIN_PASSWORD")
    or os.environ.get("ADMIN_PASSWORD", "Adm!n-4vN9qL2sX8pT"),
    "moderator": os.environ.get("EXAM_LENDER_MODERATOR_PASSWORD")
    or os.environ.get("MODERATOR_PASSWORD", "Mod-7gP4!rK2zQm6"),
    "user": os.environ.get("EXAM_LENDER_USER_PASSWORD")
    or os.environ.get("USER_PASSWORD", "User-5mD9!vR3xLq8"),
}
READER_PASSWORD = (
    os.environ.get("EXAM_LENDER_READER_PASSWORD")
    or os.environ.get("READER_PASSWORD", "Reader-8xK2!pQ7nLm4")
)

ROLE_LABELS = {
    "administrator": "Администратор",
    "moderator": "Модератор",
    "user": "Пользователь",
}

RATING_CHOICES = [
    (5, "отлично"),
    (4, "хорошо"),
    (3, "удовлетворительно"),
    (2, "неудовлетворительно"),
    (1, "плохо"),
    (0, "ужасно"),
]

ALLOWED_HTML_TAGS = [
    "a",
    "abbr",
    "blockquote",
    "br",
    "code",
    "em",
    "h1",
    "h2",
    "h3",
    "h4",
    "h5",
    "h6",
    "hr",
    "li",
    "ol",
    "p",
    "pre",
    "strong",
    "ul",
]

ALLOWED_HTML_ATTRIBUTES = {"a": ["href", "title", "rel"], "abbr": ["title"]}
