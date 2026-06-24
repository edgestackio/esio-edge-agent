# Contributing to esio-edge-agent

Thank you for your interest. Contributions that extend protocol support, improve reliability, or make the edge agent easier to operate are especially welcome.

## What we're looking for

- **Protocol drivers** — new field device protocols (OPC-UA, EtherNet/IP, DNP3, IEC 61850)
- **Bug fixes** — especially around connection resilience, reconnect logic, and data loss scenarios
- **Documentation** — real-world configuration examples for specific hardware
- **Test coverage** — unit and integration tests for driver edge cases

## Before you start

For anything beyond a small bug fix, open an issue first and describe what you want to build. This avoids duplicate effort and lets us agree on the right approach before you write code.

## Development setup

```bash
git clone https://github.com/edgestackio/esio-edge-agent.git
cd esio-edge-agent
cp .env.example .env
docker compose up -d
```

Each service has its own `pyproject.toml`. Install dev dependencies for the service you're working on:

```bash
cd esio-edge-core
uv sync --all-groups
uv run pytest
```

## Making changes

1. Fork the repo and create a branch: `git checkout -b feat/opc-ua-driver`
2. Write the code and tests
3. Run the relevant service tests: `uv run pytest`
4. Run integration tests if your change touches cross-service behaviour:
   ```bash
   docker compose up -d
   python -m pytest tests/integration/ -v
   ```
5. Open a pull request with a clear description of what changed and why

## Code style

- Python: [Black](https://black.readthedocs.io/) formatting, [Ruff](https://docs.astral.sh/ruff/) linting
- Async: all I/O is `async`/`await` — no blocking calls in service code
- Exceptions bubble to middleware — services never catch and swallow exceptions
- No comments explaining what code does; comments only for non-obvious *why*

Run formatting before committing:

```bash
uv run black src/
uv run ruff check src/
```

## Adding a protocol driver

A driver lives in `esio-edge-core/src/app/core/drivers/processors/`. It must implement the `BaseProcessor` interface:

```python
class MyProtocolProcessor(BaseProcessor):
    async def read(self, channel: Channel, source: Source, tags: list[Tag]) -> list[TagReading]:
        ...

    async def write(self, channel: Channel, source: Source, tag: Tag, value: Any) -> None:
        ...
```

Add unit tests in `esio-edge-core/tests/drivers/` and an example configuration in `examples/`.

## Pull request checklist

- [ ] Tests pass locally (`uv run pytest`)
- [ ] New protocol drivers include at least one unit test with a mocked connection
- [ ] New examples include a `README.md` explaining the hardware and configuration
- [ ] No secrets or credentials committed

## Questions

Open a [GitHub Discussion](https://github.com/edgestackio/esio-edge-agent/discussions) for questions about architecture or implementation approach.
