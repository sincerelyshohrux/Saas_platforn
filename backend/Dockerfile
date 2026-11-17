FROM python:3.13-slim AS base

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

# DejaVu fonts are used by the PDF receipt (Uzbek Latin + Cyrillic glyphs).
RUN apt-get update \
    && apt-get install -y --no-install-recommends fonts-dejavu-core \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY requirements/ requirements/
RUN pip install -r requirements/prod.txt

COPY . .

# media = public product images (shared read-only with the web server); private_media = receipts and
# import files (this container only). Both are Docker volumes in production.
RUN useradd --create-home --uid 1000 app \
    && mkdir -p /app/media /app/private_media /app/staticfiles \
    && chown -R app:app /app
USER app

ENV DJANGO_SETTINGS_MODULE=config.settings.prod \
    MEDIA_ROOT=/app/media \
    PRIVATE_MEDIA_ROOT=/app/private_media \
    WEB_CONCURRENCY=3
EXPOSE 8000

# ASGI: HTTP and the dashboard WebSocket from one process group. Worker count: $WEB_CONCURRENCY.
CMD ["gunicorn", "config.asgi:application", "-k", "uvicorn.workers.UvicornWorker", \
     "-b", "0.0.0.0:8000", "--timeout", "60", "--graceful-timeout", "30", \
     "--max-requests", "2000", "--max-requests-jitter", "200", "--access-logfile", "-"]
