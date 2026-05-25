# syntax=docker/dockerfile:1.7

# ---- Stage 1: builder ----
FROM python:3.13-slim AS builder

# Install uv
COPY --from=ghcr.io/astral-sh/uv:latest /uv /uvx /bin/

WORKDIR /app

# Copy dependency manifests first for build-cache friendliness
COPY pyproject.toml uv.lock ./

# Sync production dependencies into a project venv
RUN uv sync --frozen --no-dev --no-install-project

# Copy source and install the project itself
COPY src/ ./src/
RUN uv sync --frozen --no-dev

# ---- Stage 2: runtime ----
FROM python:3.13-slim AS runtime

# curl-cffi needs libcurl at runtime
RUN apt-get update && apt-get install -y --no-install-recommends \
    libcurl4 \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Copy the venv and source from the builder
COPY --from=builder /app/.venv /app/.venv
COPY --from=builder /app/src /app/src

# Persistent volume for SQLite
RUN mkdir -p /data
VOLUME ["/data"]

ENV PATH="/app/.venv/bin:$PATH" \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    DATABASE_URL="sqlite+aiosqlite:////data/stocks.db"

EXPOSE 8000

CMD ["uvicorn", "stocks_api.main:app", "--host", "0.0.0.0", "--port", "8000"]
