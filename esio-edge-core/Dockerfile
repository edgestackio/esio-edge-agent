# Build stage
FROM python:3.11-slim AS builder

# Install uv
COPY --from=ghcr.io/astral-sh/uv:latest /uv /usr/local/bin/uv

# Set working directory
WORKDIR /app

# Enable bytecode compilation
ENV UV_COMPILE_BYTECODE=1

# Copy uv configuration files
COPY pyproject.toml uv.lock* ./

# Install dependencies using uv
RUN uv sync --frozen --no-install-project --no-dev

# Runtime stage
FROM python:3.11-slim

LABEL authors=["Hank Haines"]

# Copy uv and the virtual environment from builder
COPY --from=builder /usr/local/bin/uv /usr/local/bin/uv
COPY --from=builder /app/.venv /app/.venv

# Create necessary directories
RUN mkdir -p /esio_edge_core/app \
    && mkdir -p /esio_edge_core/migrations \
    && mkdir -p /esio_edge_core/scripts \
    && mkdir -p /app/data

# Copy application files
COPY src/main.py /esio_edge_core/
COPY src/app/ /esio_edge_core/app/
COPY alembic.ini /esio_edge_core/
COPY migrations/ /esio_edge_core/migrations/
COPY src/scripts/ /esio_edge_core/scripts/

WORKDIR /esio_edge_core

# Set Python path to use the virtual environment
ENV PATH="/app/.venv/bin:$PATH"
ENV VIRTUAL_ENV=/app/.venv
ENV UV_PROJECT_ENVIRONMENT=/app/.venv

ENV PORT=8000
ENV RUN_MIGRATIONS=1

CMD ["python", "main.py"]
