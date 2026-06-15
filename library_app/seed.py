from __future__ import annotations

import hashlib
import sqlite3
from datetime import datetime, timedelta

import bleach
from werkzeug.security import generate_password_hash

from .config import BASE_DIR, READER_PASSWORD, SEED_PASSWORDS, UPLOAD_FOLDER
from .utils import sanitize_plain_markdown


SEED_COVER_DIR = BASE_DIR / "static" / "seed_covers"
SEED_COVER_ASSETS = {
    "Python. К вершинам мастерства": "fluent-python.jpg",
    "Проектирование данных": "fundamentals-of-data-engineering.jpg",
    "Database Internals": "database-internals.jpg",
    "Операционные системы: три простые части": "operating-systems-three-easy-pieces.jpg",
    "Высоконагруженные приложения": "designing-data-intensive-applications.jpg",
    "Чистая архитектура": "clean-architecture.jpg",
    "Site Reliability Engineering": "site-reliability-engineering.jpg",
    "Грокаем алгоритмы": "grokking-algorithms.jpg",
    "Чистый код": "clean-code.jpg",
    "Release It!": "release-it.jpg",
    "Совершенный код": "code-complete.jpg",
    "Предметно-ориентированное проектирование": "domain-driven-design.jpg",
    "Компьютерные сети. Нисходящий подход": "computer-networking-top-down.jpg",
    "Прагматичный программист": "pragmatic-programmer.jpg",
    "Рефакторинг. Улучшение существующего кода": "refactoring.jpg",
    "Алгоритмы: построение и анализ": "introduction-to-algorithms.jpg",
    "Sapiens. Краткая история человечества": "sapiens.jpg",
    "Думай медленно... решай быстро": "thinking-fast-and-slow.jpg",
    "Стив Джобс": "steve-jobs.jpg",
    "Дюна": "dune.jpg",
}
SEED_COVER_MIME_TYPES = {
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
    ".webp": "image/webp",
}


def seed_data(conn: sqlite3.Connection) -> None:
    seed_roles(conn)
    seed_genres(conn)
    user_ids = seed_users(conn)
    book_ids = seed_books(conn)
    seed_reviews(conn, book_ids, user_ids)
    seed_views(conn, book_ids, user_ids)


def seed_roles(conn: sqlite3.Connection) -> None:
    roles = [
        (
            "administrator",
            "Суперпользователь, имеет полный доступ к системе, включая создание и удаление книг.",
        ),
        ("moderator", "Может редактировать данные книг."),
        ("user", "Может оставлять рецензии."),
    ]
    conn.executemany(
        """
        INSERT INTO roles (name, description)
        VALUES (?, ?)
        ON CONFLICT(name) DO UPDATE SET description = excluded.description
        """,
        roles,
    )


def seed_genres(conn: sqlite3.Connection) -> None:
    genres = [
        "Классика",
        "Фантастика",
        "Научная литература",
        "Приключения",
        "История",
        "Программирование",
        "Биография",
        "Психология",
        "Документальная проза",
    ]
    conn.executemany(
        "INSERT OR IGNORE INTO genres (name) VALUES (?)",
        [(genre,) for genre in genres],
    )


def seed_users(conn: sqlite3.Connection) -> dict[str, int]:
    role_ids = {
        row["name"]: row["id"]
        for row in conn.execute("SELECT id, name FROM roles").fetchall()
    }
    users = [
        ("admin", "admin", "Орлова", "Елена", "Павловна", "administrator"),
        ("moderator", "moderator", "Захарова", "Ирина", "Андреевна", "moderator"),
        ("user", "user", "Смирнов", "Павел", "Олегович", "user"),
        ("nina", "user", "Кузнецова", "Нина", "Сергеевна", "user"),
        ("kirill", "user", "Васильев", "Кирилл", "Дмитриевич", "user"),
        ("marina", "user", "Морозова", "Марина", "Ильинична", "user"),
        ("dmitry", "user", "Андреев", "Дмитрий", "Романович", "user"),
        ("alisa", "user", "Белова", "Алиса", "Михайловна", "user"),
        ("roman", "user", "Соколов", "Роман", "Викторович", "user"),
        ("vera", "user", "Фролова", "Вера", "Николаевна", "user"),
        ("oleg", "user", "Егоров", "Олег", "Алексеевич", "user"),
        ("polina", "user", "Савельева", "Полина", "Игоревна", "user"),
        ("stepan", "user", "Громов", "Степан", "Львович", "user"),
        ("yana", "user", "Лебедева", "Яна", "Олеговна", "user"),
        ("timur", "user", "Каримов", "Тимур", "Русланович", "user"),
    ]
    for login, password, last_name, first_name, middle_name, role_name in users:
        password = SEED_PASSWORDS.get(login, READER_PASSWORD)
        exists = conn.execute(
            "SELECT id FROM users WHERE login = ?",
            (login,),
        ).fetchone()
        if exists:
            conn.execute(
                """
                UPDATE users
                SET password_hash = ?,
                    last_name = ?,
                    first_name = ?,
                    middle_name = ?,
                    role_id = ?
                WHERE login = ?
                """,
                (
                    generate_password_hash(password),
                    last_name,
                    first_name,
                    middle_name,
                    role_ids[role_name],
                    login,
                ),
            )
            continue
        conn.execute(
            """
            INSERT INTO users
                (login, password_hash, last_name, first_name, middle_name, role_id)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                login,
                generate_password_hash(password),
                last_name,
                first_name,
                middle_name,
                role_ids[role_name],
            ),
        )

    return {
        row["login"]: row["id"]
        for row in conn.execute("SELECT id, login FROM users").fetchall()
    }


def seed_books(conn: sqlite3.Connection) -> dict[str, int]:
    samples = get_book_samples()
    active_titles = {sample["title"] for sample in samples}
    remove_retired_seed_books(conn, active_titles)

    genre_ids = {
        row["name"]: row["id"]
        for row in conn.execute("SELECT id, name FROM genres").fetchall()
    }
    book_ids: dict[str, int] = {}
    for sample in samples:
        existing_book = conn.execute(
            "SELECT id FROM books WHERE title = ?",
            (sample["title"],),
        ).fetchone()
        if existing_book:
            book_id = existing_book["id"]
            conn.execute(
                """
                UPDATE books
                SET short_description = ?,
                    publication_year = ?,
                    publisher = ?,
                    author = ?,
                    page_count = ?
                WHERE id = ?
                """,
                (
                    sanitize_plain_markdown(sample["short_description"]),
                    sample["publication_year"],
                    sample["publisher"],
                    sample["author"],
                    sample["page_count"],
                    book_id,
                ),
            )
            conn.execute("DELETE FROM book_genres WHERE book_id = ?", (book_id,))
        else:
            cur = conn.execute(
                """
                INSERT INTO books
                    (title, short_description, publication_year, publisher, author, page_count)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    sample["title"],
                    sanitize_plain_markdown(sample["short_description"]),
                    sample["publication_year"],
                    sample["publisher"],
                    sample["author"],
                    sample["page_count"],
                ),
            )
            book_id = cur.lastrowid

        book_ids[sample["title"]] = book_id
        conn.executemany(
            "INSERT OR IGNORE INTO book_genres (book_id, genre_id) VALUES (?, ?)",
            [(book_id, genre_ids[name]) for name in sample["genres"]],
        )
        store_seed_cover(conn, book_id, sample)

    return book_ids


def remove_retired_seed_books(conn: sqlite3.Connection, active_titles: set[str]) -> None:
    retired_titles = {
        "1984",
        "451 градус по Фаренгейту",
        "Властелин колец",
        "Война и мир",
        "Гарри Поттер и философский камень",
        "Имя розы",
        "Краткая история времени",
        "Маленький принц",
        "Мастер и Маргарита",
        "Над пропастью во ржи",
        "О дивный новый мир",
        "Один день Ивана Денисовича",
        "Отцы и дети",
        "Пикник на обочине",
        "Преступление и наказание",
        "Приключения Шерлока Холмса",
        "Ружья, микробы и сталь",
        "Солярис",
        "Сто лет одиночества",
        "Таинственный остров",
        "Тихий Дон",
        "Трое в лодке, не считая собаки",
        "Трудно быть богом",
        "Убийство в Восточном экспрессе",
        "Убить пересмешника",
        "Хоббит, или Туда и обратно",
        "Цветы для Элджернона",
        "Человек в поисках смысла",
        "Черчилль. Биография",
        "Эгоистичный ген",
    } - active_titles

    for title in retired_titles:
        retired = conn.execute(
            """
            SELECT b.id, c.filename
            FROM books b
            LEFT JOIN covers c ON c.book_id = b.id
            WHERE b.title = ?
            """,
            (title,),
        ).fetchone()
        if not retired:
            continue
        conn.execute("DELETE FROM books WHERE id = ?", (retired["id"],))
        if retired["filename"]:
            retired_path = UPLOAD_FOLDER / retired["filename"]
            if retired_path.exists():
                retired_path.unlink()


def store_seed_cover(conn: sqlite3.Connection, book_id: int, sample: dict[str, object]) -> None:
    content, extension, mime_type = read_seed_cover(sample)
    digest = hashlib.md5(content).hexdigest()
    cover = conn.execute(
        "SELECT id, filename FROM covers WHERE book_id = ?",
        (book_id,),
    ).fetchone()
    previous_filename = cover["filename"] if cover else None
    if cover:
        cover_id = cover["id"]
        conn.execute(
            """
            UPDATE covers
            SET filename = ?, mime_type = ?, md5_hash = ?
            WHERE id = ?
            """,
            ("pending" + extension, mime_type, digest, cover_id),
        )
    else:
        cur = conn.execute(
            """
            INSERT INTO covers (filename, mime_type, md5_hash, book_id)
            VALUES (?, ?, ?, ?)
            """,
            ("pending" + extension, mime_type, digest, book_id),
        )
        cover_id = cur.lastrowid
    filename = f"{cover_id}{extension}"
    conn.execute("UPDATE covers SET filename = ? WHERE id = ?", (filename, cover_id))
    (UPLOAD_FOLDER / filename).write_bytes(content)
    remove_old_seed_cover(conn, book_id, previous_filename, filename)


def read_seed_cover(sample: dict[str, object]) -> tuple[bytes, str, str]:
    title = str(sample["title"])
    asset_name = SEED_COVER_ASSETS.get(title)
    if asset_name:
        asset_path = SEED_COVER_DIR / asset_name
        if asset_path.exists():
            extension = asset_path.suffix.lower()
            return (
                asset_path.read_bytes(),
                extension,
                SEED_COVER_MIME_TYPES.get(extension, "application/octet-stream"),
            )

    svg = build_seed_cover_svg(
        title,
        str(sample["author"]),
        int(sample["publication_year"]),
        str(sample["cover_bg"]),
        str(sample["cover_fg"]),
    )
    return svg.encode("utf-8"), ".svg", "image/svg+xml"


def remove_old_seed_cover(
    conn: sqlite3.Connection,
    book_id: int,
    previous_filename: str | None,
    filename: str,
) -> None:
    if not previous_filename or previous_filename == filename:
        return
    remaining = conn.execute(
        "SELECT COUNT(*) FROM covers WHERE filename = ? AND book_id <> ?",
        (previous_filename, book_id),
    ).fetchone()[0]
    if remaining:
        return
    old_path = UPLOAD_FOLDER / previous_filename
    if old_path.exists():
        old_path.unlink()


def seed_reviews(conn: sqlite3.Connection, book_ids: dict[str, int], user_ids: dict[str, int]) -> None:
    if not book_ids:
        return
    conn.execute(
        f"DELETE FROM reviews WHERE book_id IN ({','.join('?' for _ in book_ids)})",
        tuple(book_ids.values()),
    )

    review_user_logins = [
        "user",
        "nina",
        "kirill",
        "marina",
        "dmitry",
        "alisa",
        "roman",
        "vera",
        "oleg",
        "polina",
        "stepan",
        "yana",
        "timur",
        "admin",
        "moderator",
    ]
    review_templates = [
        (5, "Очень полезная книга. {positive}. После чтения осталось несколько конкретных идей, которые хочется применить в работе."),
        (4, "Хорошее чтение: {positive}. Минус для меня один — {caveat}."),
        (5, "{title} — вот это прям зашло. {positive_cap}. Рекомендую тем, кто хочет разобраться глубже."),
    ]

    samples_by_title = {sample["title"]: sample for sample in get_book_samples()}
    for book_index, (title, book_id) in enumerate(book_ids.items()):
        sample = samples_by_title[title]
        positive, caveat = review_focus(sample)
        reviews_for_book = 1 + (book_index % 3)
        for review_index, (rating, template) in enumerate(review_templates[:reviews_for_book]):
            login = review_user_logins[(book_index * 3 + review_index) % len(review_user_logins)]
            text = template.format(
                title=title,
                positive=positive,
                positive_cap=positive[:1].upper() + positive[1:],
                caveat=caveat,
            )
            conn.execute(
                """
                INSERT OR IGNORE INTO reviews (book_id, user_id, rating, text)
                VALUES (?, ?, ?, ?)
                """,
                (book_id, user_ids[login], rating, sanitize_plain_markdown(text)),
            )


def seed_views(conn: sqlite3.Connection, book_ids: dict[str, int], user_ids: dict[str, int]) -> None:
    visitor_ids = ["guest-north", "guest-mobile", "guest-reader", "guest-evening"]
    reader_logins = [
        "user",
        "nina",
        "kirill",
        "marina",
        "dmitry",
        "alisa",
        "roman",
        "vera",
        "oleg",
        "polina",
    ]
    now = datetime.now().replace(microsecond=0)
    view_events: list[tuple[int, int | None, str, str]] = []
    for index, (title, book_id) in enumerate(book_ids.items()):
        existing_views = conn.execute(
            "SELECT COUNT(*) FROM book_views WHERE book_id = ?",
            (book_id,),
        ).fetchone()[0]
        target_views = 8 + (index % 9)
        for shift in range(max(target_views - existing_views, 0)):
            viewed_at = now - timedelta(
                days=(index * 3 + shift * 5) % 89,
                hours=(8 + shift * 2) % 18,
                minutes=(index * 11 + shift * 7) % 60,
            )
            if shift % 4 == 0:
                view_events.append(
                    (
                        book_id,
                        None,
                        visitor_ids[(index + shift) % len(visitor_ids)],
                        viewed_at.strftime("%Y-%m-%d %H:%M:%S"),
                    )
                )
            else:
                login = reader_logins[(index + shift) % len(reader_logins)]
                view_events.append(
                    (
                        book_id,
                        user_ids[login],
                        f"visitor-{login}",
                        viewed_at.strftime("%Y-%m-%d %H:%M:%S"),
                    )
                )
    if view_events:
        conn.executemany(
            """
            INSERT INTO book_views (book_id, user_id, visitor_id, viewed_at)
            VALUES (?, ?, ?, ?)
            """,
            view_events,
        )


def review_focus(sample: dict[str, object]) -> tuple[str, str]:
    genres = sample["genres"]
    if "Программирование" in genres:
        return (
            "много практических наблюдений, которые легко примерить к рабочему коду",
            "местами текст плотный, лучше читать с паузами и пробовать примеры",
        )
    if "Научная литература" in genres:
        return (
            "сложные темы объясняются человеческим языком и без лишнего академизма",
            "не все выводы бесспорны, иногда хочется сверять источники",
        )
    if "Биография" in genres:
        return (
            "герой показан не картонным, с сильными решениями и заметными слабостями",
            "объём большой, поэтому отдельные периоды читаются неровно",
        )
    return (
        "идея мира раскрыта убедительно и оставляет пространство для размышлений",
        "некоторые главы требуют настроения и внимательного чтения",
    )


def build_seed_cover_svg(
    title: str,
    author: str,
    year: int,
    background: str,
    foreground: str,
) -> str:
    safe_title = bleach.clean(title, tags=[], strip=True)
    safe_author = bleach.clean(author, tags=[], strip=True)
    words = safe_title.split()
    first_line = " ".join(words[:2])
    second_line = " ".join(words[2:4])
    third_line = " ".join(words[4:6])
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="420" height="620" viewBox="0 0 420 620">
<rect width="420" height="620" fill="{background}"/>
<rect x="34" y="34" width="352" height="552" fill="none" stroke="{foreground}" stroke-width="8"/>
<circle cx="210" cy="168" r="70" fill="{foreground}" opacity="0.25"/>
<text x="210" y="292" font-family="Arial, sans-serif" font-size="34" font-weight="700" text-anchor="middle" fill="#fff">{first_line}</text>
<text x="210" y="338" font-family="Arial, sans-serif" font-size="30" font-weight="700" text-anchor="middle" fill="#fff">{second_line}</text>
<text x="210" y="382" font-family="Arial, sans-serif" font-size="26" font-weight="700" text-anchor="middle" fill="#fff">{third_line}</text>
<text x="210" y="492" font-family="Arial, sans-serif" font-size="18" text-anchor="middle" fill="{foreground}">{safe_author}</text>
<text x="210" y="528" font-family="Arial, sans-serif" font-size="18" text-anchor="middle" fill="{foreground}">{year}</text>
</svg>"""


def get_book_samples() -> list[dict[str, object]]:
    return [
        {
            "title": "Python. К вершинам мастерства",
            "short_description": "Практическое руководство по идиоматичному Python: модель данных, итераторы, функции, классы, асинхронность и метапрограммирование.",
            "publication_year": 2022,
            "publisher": "O'Reilly Media",
            "author": "Лучано Рамальо",
            "page_count": 1012,
            "genres": ["Программирование"],
            "cover_bg": "#264653",
            "cover_fg": "#e9c46a",
        },
        {
            "title": "Проектирование данных",
            "short_description": "Практическое руководство по построению хранилищ, потоков обработки и надёжных аналитических платформ.",
            "publication_year": 2022,
            "publisher": "O'Reilly Media",
            "author": "Джо Рейс, Мэтт Хаусли",
            "page_count": 448,
            "genres": ["Программирование", "Научная литература"],
            "cover_bg": "#0b525b",
            "cover_fg": "#9ef01a",
        },
        {
            "title": "Database Internals",
            "short_description": "Техническое погружение во внутреннее устройство баз данных: хранение, индексы, журналы, транзакции и распределённые алгоритмы.",
            "publication_year": 2019,
            "publisher": "O'Reilly Media",
            "author": "Алекс Петров",
            "page_count": 376,
            "genres": ["Программирование", "Научная литература"],
            "cover_bg": "#1f2937",
            "cover_fg": "#f59e0b",
        },
        {
            "title": "Операционные системы: три простые части",
            "short_description": "Учебник по операционным системам: виртуализация, конкурентность, файловые системы, память и практические инженерные компромиссы.",
            "publication_year": 2018,
            "publisher": "Arpaci-Dusseau Books",
            "author": "Ремзи Арпачи-Дюссо, Андреа Арпачи-Дюссо",
            "page_count": 714,
            "genres": ["Программирование", "Научная литература"],
            "cover_bg": "#33415c",
            "cover_fg": "#e0e1dd",
        },
        {
            "title": "Высоконагруженные приложения",
            "short_description": "Подробное руководство по надёжным распределённым системам, хранению данных, репликации, консенсусу и потоковой обработке.",
            "publication_year": 2017,
            "publisher": "O'Reilly Media",
            "author": "Мартин Клеппман",
            "page_count": 616,
            "genres": ["Программирование", "Научная литература"],
            "cover_bg": "#073b4c",
            "cover_fg": "#06d6a0",
        },
        {
            "title": "Чистая архитектура",
            "short_description": "Книга о границах компонентов, зависимостях, устойчивости архитектуры и проектировании систем, которые можно сопровождать годами.",
            "publication_year": 2017,
            "publisher": "Prentice Hall",
            "author": "Роберт Мартин",
            "page_count": 432,
            "genres": ["Программирование"],
            "cover_bg": "#0f172a",
            "cover_fg": "#38bdf8",
        },
        {
            "title": "Site Reliability Engineering",
            "short_description": "Сборник практик Google SRE о надёжности сервисов, SLO, инцидентах, автоматизации и балансе между изменениями и стабильностью.",
            "publication_year": 2016,
            "publisher": "O'Reilly Media",
            "author": "Бетси Бейер, Крис Джонс, Дженнифер Петхофф, Найл Мёрфи",
            "page_count": 552,
            "genres": ["Программирование"],
            "cover_bg": "#064e3b",
            "cover_fg": "#d1fae5",
        },
        {
            "title": "Грокаем алгоритмы",
            "short_description": "Наглядное введение в базовые алгоритмы и структуры данных с простыми примерами и иллюстрациями.",
            "publication_year": 2016,
            "publisher": "Manning Publications",
            "author": "Адитья Бхаргава",
            "page_count": 288,
            "genres": ["Программирование"],
            "cover_bg": "#0d3b66",
            "cover_fg": "#faf0ca",
        },
        {
            "title": "Чистый код",
            "short_description": "Практическое руководство по написанию понятного, поддерживаемого и аккуратного программного кода.",
            "publication_year": 2008,
            "publisher": "Prentice Hall",
            "author": "Роберт Мартин",
            "page_count": 464,
            "genres": ["Программирование"],
            "cover_bg": "#1d3557",
            "cover_fg": "#a8dadc",
        },
        {
            "title": "Release It!",
            "short_description": "Практическая книга о промышленной эксплуатации: отказоустойчивость, таймауты, каскадные сбои, мониторинг и устойчивые интеграции.",
            "publication_year": 2007,
            "publisher": "Pragmatic Bookshelf",
            "author": "Майкл Найгард",
            "page_count": 328,
            "genres": ["Программирование"],
            "cover_bg": "#3a0ca3",
            "cover_fg": "#f72585",
        },
        {
            "title": "Совершенный код",
            "short_description": "Подробное руководство по конструированию программ: проектирование, читаемость, тестирование, отладка и инженерная дисциплина.",
            "publication_year": 2004,
            "publisher": "Microsoft Press",
            "author": "Стив Макконнелл",
            "page_count": 960,
            "genres": ["Программирование"],
            "cover_bg": "#1b263b",
            "cover_fg": "#778da9",
        },
        {
            "title": "Предметно-ориентированное проектирование",
            "short_description": "Основополагающая книга о моделировании сложной предметной области, едином языке команды и архитектурных паттернах DDD.",
            "publication_year": 2003,
            "publisher": "Addison-Wesley",
            "author": "Эрик Эванс",
            "page_count": 560,
            "genres": ["Программирование"],
            "cover_bg": "#1c4532",
            "cover_fg": "#9ae6b4",
        },
        {
            "title": "Компьютерные сети. Нисходящий подход",
            "short_description": "Системное введение в сетевые протоколы, приложения, транспортный уровень, маршрутизацию, канальный уровень и безопасность.",
            "publication_year": 2000,
            "publisher": "Addison-Wesley",
            "author": "Джеймс Куроуз, Кит Росс",
            "page_count": 864,
            "genres": ["Программирование", "Научная литература"],
            "cover_bg": "#003566",
            "cover_fg": "#ffc300",
        },
        {
            "title": "Прагматичный программист",
            "short_description": "Книга о профессиональных привычках разработчика: от работы с требованиями и отладки до проектирования и поддержки кода.",
            "publication_year": 1999,
            "publisher": "Addison-Wesley",
            "author": "Эндрю Хант, Дэвид Томас",
            "page_count": 352,
            "genres": ["Программирование"],
            "cover_bg": "#003049",
            "cover_fg": "#f77f00",
        },
        {
            "title": "Рефакторинг. Улучшение существующего кода",
            "short_description": "Классическое руководство по безопасному изменению структуры кода без изменения внешнего поведения программы.",
            "publication_year": 1999,
            "publisher": "Addison-Wesley",
            "author": "Мартин Фаулер",
            "page_count": 448,
            "genres": ["Программирование"],
            "cover_bg": "#2b2d42",
            "cover_fg": "#edf2f4",
        },
        {
            "title": "Алгоритмы: построение и анализ",
            "short_description": "Фундаментальный учебник по алгоритмам и структурам данных: сортировки, графы, динамическое программирование и сложность.",
            "publication_year": 1990,
            "publisher": "MIT Press",
            "author": "Томас Кормен, Чарльз Лейзерсон, Рональд Ривест, Клиффорд Штайн",
            "page_count": 1312,
            "genres": ["Программирование", "Научная литература"],
            "cover_bg": "#111827",
            "cover_fg": "#a7f3d0",
        },
        {
            "title": "Sapiens. Краткая история человечества",
            "short_description": "Научно-популярная книга о развитии Homo sapiens, когнитивной революции, земледелии, империях и современном обществе.",
            "publication_year": 2011,
            "publisher": "Dvir Publishing House",
            "author": "Юваль Ной Харари",
            "page_count": 512,
            "genres": ["История", "Научная литература"],
            "cover_bg": "#457b9d",
            "cover_fg": "#f1faee",
        },
        {
            "title": "Думай медленно... решай быстро",
            "short_description": "Исследование двух систем мышления, когнитивных искажений и того, как люди принимают решения в неопределённости.",
            "publication_year": 2011,
            "publisher": "Farrar, Straus and Giroux",
            "author": "Даниэль Канеман",
            "page_count": 512,
            "genres": ["Психология", "Научная литература"],
            "cover_bg": "#006d77",
            "cover_fg": "#edf6f9",
        },
        {
            "title": "Стив Джобс",
            "short_description": "Биография предпринимателя, рассказанная через историю Apple, Pixar, продуктового мышления и сложного характера её героя.",
            "publication_year": 2011,
            "publisher": "Simon & Schuster",
            "author": "Уолтер Айзексон",
            "page_count": 656,
            "genres": ["Биография", "Документальная проза"],
            "cover_bg": "#343a40",
            "cover_fg": "#ced4da",
        },
        {
            "title": "Дюна",
            "short_description": "Масштабная фантастическая сага о пустынной планете Арракис, борьбе домов, экологии, религии и цене власти.",
            "publication_year": 1965,
            "publisher": "Chilton Books",
            "author": "Фрэнк Герберт",
            "page_count": 704,
            "genres": ["Фантастика", "Приключения"],
            "cover_bg": "#9a5c1f",
            "cover_fg": "#ffe8a3",
        },
    ]
