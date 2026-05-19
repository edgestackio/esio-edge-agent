"""
Async database session factory for all request-time database operations.

WHY asyncio for the database:
  FastAPI runs on an asyncio event loop. A synchronous SQLAlchemy Session blocks
  the entire event loop while waiting for the database to respond — no other
  requests can be served during that time. AsyncSession allows the event loop to
  handle other requests while the DB query is in flight, giving full concurrency
  benefits of FastAPI.

TWO ENGINE TIERS:
  AsyncDBSessionFactory — used at REQUEST time via Depends(get_db_session).
                          Created once at startup, reused for every request.
                          Owns the connection pool.

  SyncDBSessionFactory  — used at STARTUP time only (Alembic migrations,
                          SQLModel.metadata.create_all). Not used during requests.

URL TRANSFORMATION:
  The APP_DB_URL env var uses standard sync driver prefixes (sqlite://, postgresql://).
  AsyncDBSessionFactory transparently maps these to their async equivalents
  (sqlite+aiosqlite://, postgresql+asyncpg://) so callers never need to know
  which driver is in use.

CONNECTION POOL BEHAVIOUR (PostgreSQL):
  - pool_size + max_overflow: max concurrent connections per process
  - pool_recycle: prevents stale connections after server-side idle timeouts
  - pool_pre_ping: lightweight SELECT 1 before each acquired connection — adds
    < 1 ms overhead but eliminates "server has gone away" errors after network blips

CONNECTION CLEANUP:
  All sessions are created via `async with factory() as session:` which calls
  await session.close() automatically on exit, even if an exception is raised.
  The session generator in depends.py adds explicit commit/rollback before close.
"""
from typing import AsyncGenerator

from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlmodel import Session, SQLModel, create_engine

from app.core.helpers.logging_helpers import get_logger

log = get_logger(__name__)

# ---------------------------------------------------------------------------
# URL transformation
# ---------------------------------------------------------------------------

_ASYNC_DRIVER_MAP = {
    'sqlite://':             'sqlite+aiosqlite://',
    'postgresql://':         'postgresql+asyncpg://',
    'postgresql+psycopg2://': 'postgresql+asyncpg://',
}


def _make_async_url(url: str) -> str:
    """Rewrite a standard sync driver URL to its async equivalent."""
    if not url:
        raise ValueError("database_url is required — APP_DB_URL must be set")
    for sync_prefix, async_prefix in _ASYNC_DRIVER_MAP.items():
        if url.startswith(sync_prefix):
            return async_prefix + url[len(sync_prefix):]
    return url


# ---------------------------------------------------------------------------
# Async session factory — used for every request
# ---------------------------------------------------------------------------

class AsyncDBSessionFactory:
    """Creates async SQLAlchemy sessions for request-time database access.

    Constructed once at startup and cached (see app/depends.py). The internal
    connection pool is shared across all requests for the lifetime of the process.
    """

    def __init__(self, database_url: str):
        from app.core.config import get_settings
        s = get_settings()
        async_url = _make_async_url(database_url)
        log.debug(f"Creating async engine for: {async_url.split('@')[-1]}")

        if 'sqlite' in database_url:
            self._engine = create_async_engine(
                async_url,
                echo=s.db_echo,
            )
        else:
            self._engine = create_async_engine(
                async_url,
                echo=s.db_echo,
                pool_size=s.db_pool_size,
                max_overflow=s.db_max_overflow,
                pool_recycle=s.db_pool_recycle,
                pool_pre_ping=True,
            )

        self._session_factory = async_sessionmaker(
            self._engine,
            class_=AsyncSession,
            expire_on_commit=False,  # objects remain accessible after commit
        )

    @property
    def engine(self):
        return self._engine

    @property
    def session_factory(self) -> async_sessionmaker:
        return self._session_factory


# ---------------------------------------------------------------------------
# Sync session factory — startup / migrations only
# ---------------------------------------------------------------------------

class SyncDBSessionFactory:
    """Synchronous engine used exclusively for startup operations.

    Used by DatabaseManager.initialize_database() and Alembic migrations.
    Never used to serve HTTP requests.
    """

    def __init__(self, database_url: str):
        if database_url.startswith('sqlite'):
            self._engine = create_engine(
                database_url,
                connect_args={"check_same_thread": False},
                echo=False,
            )
        else:
            self._engine = create_engine(
                database_url,
                pool_recycle=3600,
                pool_size=5,
                max_overflow=0,
                echo=False,
            )

    @property
    def engine(self):
        return self._engine


# ---------------------------------------------------------------------------
# Backward-compat alias (used by manager.py + migrations)
# ---------------------------------------------------------------------------

# Keep the old name so existing imports from manager.py / migrations.py
# continue to work without change.
DBSessionFactory = SyncDBSessionFactory

# Import for backward compat with any code that imports migrate from here
from app.core.db.manager import migrate  # noqa: E402
