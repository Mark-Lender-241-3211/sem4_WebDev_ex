FROM python:3.13-slim AS build

ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1

WORKDIR /build

RUN python -m venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH"

COPY requirements.txt .
RUN pip install --upgrade pip \
	&& pip install --no-cache-dir -r requirements.txt

FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1
ENV PATH="/opt/venv/bin:$PATH"
ENV EXAM_LENDER_DB=/data/library.sqlite3
ENV EXAM_LENDER_UPLOAD_FOLDER=/app/static/covers
ENV EXAM_LENDER_COOKIE_SECURE=0

RUN addgroup --system exam-lender \
	&& adduser --system --ingroup exam-lender --home /app --no-create-home exam-lender \
	&& mkdir -p /data /app/static/covers \
	&& chown -R exam-lender:exam-lender /data /app

WORKDIR /app

COPY --from=build /opt/venv /opt/venv
COPY --chown=exam-lender:exam-lender . .

EXPOSE 8080
VOLUME ["/data", "/app/static/covers"]
USER exam-lender

HEALTHCHECK --interval=30s --timeout=3s --start-period=10s --retries=3 \
	CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8080/', timeout=2).read()" || exit 1

CMD ["waitress-serve", "--host=0.0.0.0", "--port=8080", "app:app"]
