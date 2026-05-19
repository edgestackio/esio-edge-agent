"""PostgreSQL database backend implementation."""
from typing import Optional, Dict, Any
from sqlalchemy import create_engine, Engine, text
from .base import DatabaseBackend
from app.core.helpers.logging_helpers import get_logger

log = get_logger(__name__)


class PostgreSQLBackend(DatabaseBackend):
    """PostgreSQL database backend implementation.

    Handles database creation/dropping using PostgreSQL-specific commands.
    """

    def __init__(self, connection_url: str, psycopg2_factory=None):
        """Initialize PostgreSQL backend.

        Args:
            connection_url: Full database connection URL
            psycopg2_factory: Optional factory for psycopg2 (for testing)
        """
        self.psycopg2_factory = psycopg2_factory
        super().__init__(connection_url)

    def _parse_connection_url(self) -> None:
        """Parse PostgreSQL connection URL.

        Extracts database name and server URL (without any database).
        """
        # Split URL to extract database name
        url_parts = self.connection_url.split('/')
        self.database_name = url_parts[-1]

        # Remove query parameters from database name
        if '?' in self.database_name:
            query_params = '?' + self.database_name.split('?')[1]
            self.database_name = self.database_name.split('?')[0]
        else:
            query_params = ''

        # Build server URL WITHOUT any database name
        # We'll append the appropriate database when needed
        self.server_url = '/'.join(url_parts[:-1])
        self.query_params = query_params

    def _get_admin_url(self) -> str:
        """Get connection URL for admin operations.

        Returns:
            Connection URL with 'postgres' database for admin operations
        """
        return self.server_url + '/postgres'

    def _get_psycopg2(self):
        """Get psycopg2 module (allows injection for testing).

        Returns:
            psycopg2 module
        """
        if self.psycopg2_factory:
            return self.psycopg2_factory()

        import psycopg2
        return psycopg2

    def database_exists(self) -> bool:
        """Check if the PostgreSQL database exists.

        Returns:
            True if database exists, False otherwise
        """
        admin_url = self._get_admin_url()
        try:
            engine = create_engine(admin_url, isolation_level='AUTOCOMMIT')
            with engine.connect() as conn:
                result = conn.execute(
                    text(f"SELECT 1 FROM pg_database WHERE datname = '{self.database_name}'")
                ).first()
                exists = result is not None
                log.info(f"Database '{self.database_name}' exists: {exists}")
                return exists
        except Exception as e:
            log.error(f"Error checking if database exists using postgres database: {e}")
            # If we can't connect to postgres database, try template1
            try:
                admin_url_template1 = self.server_url + '/template1'
                engine = create_engine(admin_url_template1, isolation_level='AUTOCOMMIT')
                with engine.connect() as conn:
                    result = conn.execute(
                        text(f"SELECT 1 FROM pg_database WHERE datname = '{self.database_name}'")
                    ).first()
                    exists = result is not None
                    log.info(f"Database '{self.database_name}' exists: {exists}")
                    return exists
            except Exception as e2:
                log.error(f"Failed to check database existence: {e2}")
                raise

    def create_database(self) -> None:
        """Create the PostgreSQL database if it doesn't exist."""
        if self.database_exists():
            log.info(f"Database '{self.database_name}' already exists")
            return

        log.info(f"Creating database '{self.database_name}'...")

        # Use psycopg2 directly for database creation (SQLAlchemy can't do this)
        psycopg2 = self._get_psycopg2()
        from psycopg2.extensions import ISOLATION_LEVEL_AUTOCOMMIT

        # psycopg2.connect() accepts a DSN string or URL
        # Use the admin URL with postgres database
        admin_url = self._get_admin_url()
        conn = psycopg2.connect(admin_url)
        conn.set_isolation_level(ISOLATION_LEVEL_AUTOCOMMIT)

        try:
            cursor = conn.cursor()
            # Use psycopg2.sql to avoid SQL injection
            from psycopg2 import sql
            cursor.execute(
                sql.SQL("CREATE DATABASE {}").format(sql.Identifier(self.database_name))
            )
            log.info(f"Database '{self.database_name}' created successfully")
        finally:
            cursor.close()
            conn.close()

    def drop_database(self) -> None:
        """Drop the PostgreSQL database if it exists."""
        if not self.database_exists():
            log.info(f"Database '{self.database_name}' doesn't exist, nothing to drop")
            return

        log.info(f"Dropping database '{self.database_name}'...")

        # Use psycopg2 directly for database dropping
        psycopg2 = self._get_psycopg2()
        from psycopg2.extensions import ISOLATION_LEVEL_AUTOCOMMIT

        # psycopg2.connect() accepts a DSN string or URL
        # Use the admin URL with postgres database
        admin_url = self._get_admin_url()
        conn = psycopg2.connect(admin_url)
        conn.set_isolation_level(ISOLATION_LEVEL_AUTOCOMMIT)

        try:
            cursor = conn.cursor()
            # Terminate existing connections to the database
            cursor.execute(
                f"""
                SELECT pg_terminate_backend(pg_stat_activity.pid)
                FROM pg_stat_activity
                WHERE pg_stat_activity.datname = '{self.database_name}'
                  AND pid <> pg_backend_pid()
                """
            )
            # Drop the database
            from psycopg2 import sql
            cursor.execute(
                sql.SQL("DROP DATABASE IF EXISTS {}").format(sql.Identifier(self.database_name))
            )
            log.info(f"Database '{self.database_name}' dropped successfully")
        finally:
            cursor.close()
            conn.close()

    def get_engine(self, **kwargs) -> Engine:
        """Get a SQLAlchemy engine for PostgreSQL.

        Args:
            **kwargs: Additional engine configuration

        Returns:
            SQLAlchemy Engine instance
        """
        # PostgreSQL-specific engine configuration
        return create_engine(
            self.connection_url,
            pool_recycle=kwargs.pop('pool_recycle', 3600),
            pool_size=kwargs.pop('pool_size', 100),
            max_overflow=kwargs.pop('max_overflow', 0),
            echo=kwargs.pop('echo', False),
            **kwargs
        )
