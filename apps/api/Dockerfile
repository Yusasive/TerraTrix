# syntax=docker/dockerfile:1.7
# Risk API image. Build from the repository root:
#   docker build -f apps/api/Dockerfile -t terratrix/risk-api .
# One image serves the API and, with another command, the Alembic migrations and the
# maintenance tasks (`python -m app.maintenance purge`).

FROM python:3.12-slim-bookworm AS build
COPY --from=ghcr.io/astral-sh/uv:0.13.0 /uv /usr/local/bin/uv
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never UV_NO_DEV=1
WORKDIR /srv

# Dependencies first, so source edits do not reinstall them. Every workspace member's
# manifest is needed for the lockfile to resolve, even though only the API is installed.
COPY pyproject.toml uv.lock ./
COPY packages/scoring/pyproject.toml packages/scoring/pyproject.toml
COPY apps/api/pyproject.toml apps/api/pyproject.toml
COPY pipeline/pyproject.toml pipeline/pyproject.toml
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --locked --package terratrix-api --no-install-workspace

COPY packages/scoring packages/scoring
COPY apps/api apps/api
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --locked --package terratrix-api --no-editable


FROM python:3.12-slim-bookworm AS runtime
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 PATH="/srv/.venv/bin:$PATH"
# libexpat1: a runtime dependency of the rasterio wheel that the slim base lacks.
RUN apt-get update \
 && apt-get install -y --no-install-recommends libexpat1 \
 && rm -rf /var/lib/apt/lists/* \
 && groupadd --system --gid 10001 app \
 && useradd --system --uid 10001 --gid app --home-dir /srv --shell /usr/sbin/nologin app
WORKDIR /srv/api
COPY --from=build --chown=app:app /srv/.venv /srv/.venv
# Migrations and their config sit beside the installed package, not inside it.
COPY --chown=app:app apps/api/alembic.ini ./alembic.ini
COPY --chown=app:app apps/api/migrations ./migrations
USER app
EXPOSE 8000
HEALTHCHECK --interval=15s --timeout=5s --start-period=30s --retries=3 \
  CMD ["python", "-c", "import os, urllib.request as u; u.urlopen('http://127.0.0.1:%s/api/v1/health' % os.environ.get('PORT', '8000'), timeout=3)"]
# Two worker processes per task (ARCHITECTURE section 19.2). The platform terminates TLS and sets
# PORT (Render uses 10000); locally it defaults to 8000.
CMD ["sh", "-c", "exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000} --workers 2 --proxy-headers --forwarded-allow-ips '*' --no-server-header --no-access-log"]
