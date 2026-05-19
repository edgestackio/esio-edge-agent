# Build stage — install dependencies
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
WORKDIR /app
COPY cli.py commands.py client.py formatter.py ./

ENV PATH="/app/.venv/bin:$PATH"
ENV VIRTUAL_ENV=/app/.venv
# Default to internal Docker service name — no host port needed
ENV CORE_URL=http://esio-edge-core:8000

# Keep the container alive so 'docker exec -it esio-edge-cli python cli.py' works
CMD ["sleep", "infinity"]
