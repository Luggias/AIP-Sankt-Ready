# Sankt Ready: one image for API and frontend (ADR-0001). Built for linux/amd64 (Azure).
#
#   docker build -t sankt-ready .
#   docker run --env-file .env -p 8000:8000 sankt-ready

# --- 1. Frontend -------------------------------------------------------------------------
FROM node:24-slim AS frontend
WORKDIR /frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

# --- 2. Python dependencies --------------------------------------------------------------
FROM python:3.13-slim AS deps
COPY --from=ghcr.io/astral-sh/uv:0.8.17 /uv /bin/uv
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never
WORKDIR /app
COPY pyproject.toml uv.lock ./
RUN uv sync --locked --no-dev --no-install-project

# --- 3. Runtime --------------------------------------------------------------------------
FROM python:3.13-slim
WORKDIR /app
# No root at runtime.
RUN useradd --create-home --uid 10001 app
COPY --from=deps /app/.venv /app/.venv
COPY alembic.ini ./
COPY migrations/ migrations/
COPY domain/ domain/
COPY app/ app/
COPY docker/start.sh /start.sh
COPY --from=frontend /frontend/dist/ static/
ENV PATH="/app/.venv/bin:$PATH" PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
USER app
EXPOSE 8000
CMD ["/start.sh"]
