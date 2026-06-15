# Электронная библиотека

Flask-приложение для каталога книг, рецензий и статистики просмотров.

Лендер Марк Сергеевич, 241-3211.

## Запуск

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python app.py
```

Локально приложение откроется на `http://127.0.0.1:5000`.

## Waitress, порт 34600

```bash
SECRET_KEY="replace-with-64-plus-random-chars" \
ADMIN_PASSWORD="replace-with-strong-admin-password" \
MODERATOR_PASSWORD="replace-with-strong-moderator-password" \
USER_PASSWORD="replace-with-strong-user-password" \
READER_PASSWORD="replace-with-strong-reader-password" \
.venv/bin/waitress-serve --host=0.0.0.0 --port=34600 app:app
```

База `library.sqlite3` создаётся при первом запуске. Начальные данные добавляются автоматически.

## Docker

```bash
cp .env.example .env
docker compose up -d --build
```

База и загруженные обложки хранятся в Docker volumes `exam-lender-data` и `exam-lender-covers`.

Для переноса существующей базы:

```bash
docker compose up -d --build
docker compose stop exam-lender
docker compose cp library.sqlite3 exam-lender:/data/library.sqlite3
docker compose cp static/covers/. exam-lender:/app/static/covers/
docker compose run --rm --user root --entrypoint chown exam-lender -R exam-lender:exam-lender /data /app/static/covers
docker compose up -d
```

## Тестовые пользователи

| Логин | Пароль | Роль |
| --- | --- | --- |
| `admin` | `Adm!n-4vN9qL2sX8pT` | администратор |
| `moderator` | `Mod-7gP4!rK2zQm6` | модератор |
| `user` | `User-5mD9!vR3xLq8` | пользователь |

## Возможности

- каталог из 20 книг с жанрами, обложками и пагинацией;
- добавление, редактирование и удаление книг с учётом ролей;
- Markdown в описаниях и рецензиях, очистка HTML через Bleach;
- загрузка обложек с MD5-проверкой дублей;
- рецензии пользователей;
- популярные и недавно просмотренные книги;
- страница статистики для администратора;
- журнал просмотров, статистика по книгам и экспорт CSV.
