# Build stage
FROM python:3.11-slim AS builder

COPY --from=ghcr.io/astral-sh/uv:latest /uv /usr/local/bin/uv

WORKDIR /app
ENV UV_COMPILE_BYTECODE=1

COPY pyproject.toml uv.lock* ./
RUN uv sync --frozen --no-install-project --no-dev

# Runtime stage
FROM python:3.11-slim

COPY --from=builder /usr/local/bin/uv /usr/local/bin/uv
COPY --from=builder /app/.venv /app/.venv

RUN mkdir -p /app/data

COPY src/main.py /app/
COPY src/app/ /app/app/

WORKDIR /app

ENV PATH="/app/.venv/bin:$PATH"
ENV VIRTUAL_ENV=/app/.venv
ENV PORT=8002

CMD ["python", "main.py"]
