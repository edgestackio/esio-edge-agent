"""Database backend factory."""
from typing import Optional
from .base import DatabaseBackend
from .sqlite import SQLiteBackend
from .postgresql import PostgreSQLBackend
from app.core.helpers.logging_helpers import get_logger

log = get_logger(__name__)


class DatabaseBackendFactory:
    """Factory for creating database backend instances.

    Follows the Factory pattern to decouple backend selection from usage.
    """

    @staticmethod
    def create(connection_url: str, **kwargs) -> DatabaseBackend:
        """Create a database backend based on the connection URL.

        Args:
            connection_url: Database connection URL
            **kwargs: Additional backend-specific parameters

        Returns:
            Appropriate DatabaseBackend implementation

        Raises:
            ValueError: If database type is not supported
        """
        if connection_url.startswith('sqlite'):
            log.info("Creating SQLite backend")
            return SQLiteBackend(connection_url)
        elif connection_url.startswith('postgresql'):
            log.info("Creating PostgreSQL backend")
            # Allow injection of psycopg2 for testing
            psycopg2_factory = kwargs.get('psycopg2_factory')
            return PostgreSQLBackend(connection_url, psycopg2_factory=psycopg2_factory)
        else:
            # Extract database type from URL for better error message
            db_type = connection_url.split(':')[0] if ':' in connection_url else 'unknown'
            raise ValueError(f"Unsupported database type: {db_type}")


def get_database_backend(connection_url: Optional[str] = None, **kwargs) -> DatabaseBackend:
    """Get a database backend instance.

    Used by database initialization scripts and DatabaseManager — contexts where
    the full DI container may not be set up yet. Reads APP_DB_URL through
    get_settings() so all configuration flows through the same source.

    Args:
        connection_url: Database connection URL. When None, falls back to
                        Settings.app_db_url (which reads APP_DB_URL from
                        os.environ or the .env file via config.py).
        **kwargs: Additional backend-specific parameters

    Returns:
        DatabaseBackend instance

    Raises:
        ValueError: If connection URL is not provided and APP_DB_URL is not configured
    """
    if connection_url is None:
        from app.core.config import get_settings
        connection_url = get_settings().app_db_url
        if not connection_url:
            raise ValueError("Database connection URL not provided and APP_DB_URL is not configured")

    return DatabaseBackendFactory.create(connection_url, **kwargs)
