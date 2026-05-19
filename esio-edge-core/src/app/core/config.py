"""
Centralized environment variable configuration for esio-edge-core.

WHY this file exists:
  This is the ONLY place in the codebase where environment variables are read.
  All other modules obtain configuration by calling get_settings() and reading
  attributes — they never call os.getenv() directly.

  Centralizing here means:
  - Every env var the service recognizes is documented in one place.
  - Changing a default, renaming a var, or adding validation touches one file.
  - Tests can inspect Settings to understand all configuration without reading
    every source file.

SOLID ALIGNMENT:
  - Single Responsibility: Settings only holds configuration; nothing else.
  - Dependency Inversion: modules depend on the Settings interface, not os.getenv.
  - Open/Closed: add new settings by adding a field here; no other file needs
    to change to discover or use the new setting.

USAGE:
  from app.core.config import get_settings

  settings = get_settings()
  db_url = settings.app_db_url

ENV FILE LOADING:
  pydantic-settings reads .env automatically (env_file='.env'). Actual environment
  variables (e.g., set in Docker or by the shell) always take precedence over
  .env file values.

NOTE ON CACHING:
  get_settings() is cached for the process lifetime. Set all required environment
  variables before the first import of any app module. In tests, conftest.py sets
  them before any app imports are executed.
"""
import os
from typing import Optional

from pydantic_settings import BaseSettings, SettingsConfigDict

# Project root directory used to compute default paths for .env.
# config.py lives at src/app/core/config.py, so three levels up is the project root.
_PROJECT_ROOT = os.path.abspath(
    os.path.join(os.path.dirname(os.path.realpath(__file__)), '../../..')
)

# Absolute path to .env — independent of the current working directory.
# Using a relative path (env_file='.env') would only work when the process is
# started from the project root. An absolute path works from any working directory,
# including when launched by uvicorn, Docker, or an IDE run configuration.
_ENV_FILE = os.path.join(_PROJECT_ROOT, '.env')

# Load .env into os.environ so that os.getenv() calls anywhere in the process
# (including infrastructure code that runs before the DI container is built)
# see the same values that pydantic-settings reads via Settings().
# override=False means actual shell/Docker env vars always win over .env values.
import dotenv as _dotenv  # noqa: E402 (intentional late import — dotenv is only needed here)
_dotenv.load_dotenv(_ENV_FILE, override=False)

# Print at import time — logger is not yet initialised when config.py is first
# loaded, so print() is intentional here. Gives immediate visibility into whether
# the correct .env is being picked up regardless of working directory or launch method.
print(f"[config] project_root : {_PROJECT_ROOT}")
print(f"[config] env_file     : {_ENV_FILE}")
print(f"[config] env_file found: {os.path.exists(_ENV_FILE)}")


class Settings(BaseSettings):
    """
    All environment variables consumed by esio-edge-core.

    Field names use snake_case; pydantic-settings maps them to uppercase env var
    names automatically (e.g., app_db_url → APP_DB_URL).
    """
    model_config = SettingsConfigDict(
        env_file=_ENV_FILE,
        env_file_encoding='utf-8',
        extra='ignore',           # Silently ignore unknown env vars
        case_sensitive=False,     # APP_DB_URL and app_db_url both work
    )

    # -------------------------------------------------------------------------
    # Database
    # -------------------------------------------------------------------------
    app_db_url: Optional[str] = "sqlite:///./data/config.db"
    """SQLite URL for the configuration/metadata database."""

    historian_db_path: str = "./data/historian.duckdb"
    """File path to the DuckDB historian database."""

    # -------------------------------------------------------------------------
    # Database connection pool (PostgreSQL; ignored for SQLite)
    # -------------------------------------------------------------------------
    db_echo: bool = False
    """Log every SQL statement. Never True in production — use for debugging only."""

    db_pool_size: int = 20
    """Persistent connections kept in the pool per process."""

    db_max_overflow: int = 10
    """Extra connections allowed above pool_size during burst traffic."""

    db_pool_recycle: int = 3600
    """Seconds before a connection is replaced. Prevents stale connections
    after network interruptions or database server-side idle timeouts."""

    # -------------------------------------------------------------------------
    # Service identity
    # -------------------------------------------------------------------------
    service_name: str = "esio-edge-core"
    """Identifies this service in every log line."""

    log_level: str = "DEBUG"
    """Python logging level string (DEBUG, INFO, WARNING, ERROR, CRITICAL)."""

    log_format: str = "dev"
    """Output format: 'json' for production, 'dev' for human-readable colored console."""

    # -------------------------------------------------------------------------
    # Bootstrap defaults for NodeSettings (used only on first boot)
    # -------------------------------------------------------------------------
    spb_group_id: str = "Default"
    """OEM group ID — static, set by OEM at install, never stored in NodeSettings."""

    spb_mqtt_host: str = "localhost"
    """Bootstrap MQTT broker hostname (moved to NodeSettings after first boot)."""

    spb_mqtt_port: int = 1883
    """Bootstrap MQTT broker port."""

    spb_mqtt_auth_strategy: str = "none"
    """Bootstrap MQTT authentication strategy: none, basic, tls."""

    spb_mqtt_username: Optional[str] = None
    """Bootstrap MQTT username (when auth_strategy=basic)."""

    spb_mqtt_password: Optional[str] = None
    """Bootstrap MQTT password (when auth_strategy=basic)."""

    zmq_proxy_host: str = "localhost"
    """Bootstrap ZMQ proxy hostname."""

    zmq_proxy_port: int = 5555
    """Bootstrap ZMQ proxy port."""

    historian_retention_days: int = 30
    """Number of days to retain historian measurements."""

    curve_key_path: str = "./data/curve.key"
    """Path to the CurveZMQ keypair file."""

    # -------------------------------------------------------------------------
    # Sidecar URLs (Docker-internal)
    # -------------------------------------------------------------------------
    spb_bridge_url: str = "http://esio-spb-bridge:8001"
    """Internal URL of the Sparkplug B bridge sidecar."""

    registration_url: str = "http://esio-edge-registration:8002"
    """Internal URL of the edge registration sidecar."""

    # -------------------------------------------------------------------------
    # Startup behaviour (also settable via CLI flags in main.py)
    # -------------------------------------------------------------------------
    recreate_db: bool = False
    """When True, drop and recreate the database on startup. Never use in prod."""

    run_migrations: bool = False
    """When True, run Alembic migrations on startup. Standard for production."""

    run_seed: bool = False
    """When True, run dev seed data after DB init. Never use in prod."""


def get_settings() -> Settings:
    """Return a Settings instance populated from the current environment.

    Not cached intentionally: pydantic-settings construction is microsecond-fast,
    and callers that need singleton behaviour (e.g. @cache-decorated DI functions)
    apply their own caching. Keeping this uncached lets tests that patch os.environ
    (LOG_LEVEL, APP_DB_URL, etc.) always see the correct values.
    """
    return Settings()
