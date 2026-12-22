# syntax=docker/dockerfile:1
# SmartStock backend — Django + DRF, Celery worker and beat share this image.
FROM python:3.13.18-slim AS base

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app

# curl for the container healthcheck; nothing else is needed (psycopg ships binary wheels).
RUN apt-get update \
    && apt-get install -y --no-install-recommends curl \
    && rm -rf /var/lib/apt/lists/*

# Non-root user that owns the application files.
RUN groupadd --system app && useradd --system --gid app --home-dir /home/app --create-home app

# Dependencies first: this layer is rebuilt only when the requirements change.
# REQUIREMENTS=dev (default, local stack and CI) or base (production image).
ARG REQUIREMENTS=dev
COPY requirements/ requirements/
RUN pip install -r requirements/${REQUIREMENTS}.txt

COPY --chown=app:app . .

USER app

EXPOSE 8000

# Production default; docker-compose.yml overrides it with the dev server.
CMD ["gunicorn", "config.wsgi:application", "--bind", "0.0.0.0:8000", "--workers", "3", "--access-logfile", "-"]
