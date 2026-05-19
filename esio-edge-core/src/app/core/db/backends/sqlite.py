"""SQLite database backend implementation."""
import os
from sqlalchemy import create_engine, Engine
from .base import DatabaseBackend
from app.core.helpers.logging_helpers import get_logger

log = get_logger(__name__)


class SQLiteBackend(DatabaseBackend):
    """SQLite database backend implementation.

    SQLite doesn't have the concept of creating/dropping databases,
    so these operations are simplified.
    """

    def _parse_connection_url(self) -> None:
        """Parse SQLite connection URL.

        For SQLite, the database is just a file path.
        """
        # Extract file path from sqlite:///path/to/db.db
        if '///' in self.connection_url:
            self.database_path = self.connection_url.split('///')[-1]
            # Remove query parameters if present
            if '?' in self.database_path:
                self.database_path = self.database_path.split('?')[0]
        else:
            self.database_path = ':memory:'

        self.database_name = os.path.basename(self.database_path) if self.database_path != ':memory:' else 'memory'
        self.server_url = None  # SQLite doesn't have a server

    def database_exists(self) -> bool:
        """Check if the SQLite database file exists.

        Returns:
            True if database exists or is in-memory, False otherwise
        """
        if self.database_path == ':memory:':
            return True
        return os.path.exists(self.database_path)

    def create_database(self) -> None:
        """Create the SQLite database.

        For SQLite, the database is created automatically when tables are created.
        We just ensure the directory exists.
        """
        if self.database_path != ':memory:':
            directory = os.path.dirname(self.database_path)
            if directory and not os.path.exists(directory):
                os.makedirs(directory, exist_ok=True)
                log.info(f"Created directory for SQLite database: {directory}")
        log.info(f"SQLite database will be created at: {self.database_path}")

    def drop_database(self) -> None:
        """Drop the SQLite database.

        For SQLite, this means deleting the database file.
        """
        if self.database_path != ':memory:' and os.path.exists(self.database_path):
            os.remove(self.database_path)
            log.info(f"Removed SQLite database file: {self.database_path}")
        else:
            log.info(f"SQLite database doesn't exist or is in-memory: {self.database_path}")

    def get_engine(self, **kwargs) -> Engine:
        """Get a SQLAlchemy engine for SQLite.

        Args:
            **kwargs: Additional engine configuration

        Returns:
            SQLAlchemy Engine instance
        """
        # SQLite-specific engine configuration
        connect_args = kwargs.pop('connect_args', {})
        if 'memory' in self.connection_url:
            connect_args['check_same_thread'] = False

        return create_engine(
            self.connection_url,
            connect_args=connect_args,
            echo=kwargs.pop('echo', False),
            **kwargs
        )
