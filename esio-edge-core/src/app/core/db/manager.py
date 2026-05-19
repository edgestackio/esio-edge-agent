"""Database manager for initialization and migrations.

This module provides a clean interface for database operations following SOLID principles.
"""
import os
from typing import Optional
from sqlalchemy import Engine
from sqlmodel import SQLModel

from app.core.helpers.logging_helpers import get_logger
from .backends.factory import get_database_backend
from .backends.base import DatabaseBackend

log = get_logger(__name__)


class DatabaseManager:
    """Manages database initialization and migrations.

    This class follows the Single Responsibility Principle by focusing
    only on coordinating database operations.
    """

    def __init__(self, backend: Optional[DatabaseBackend] = None):
        """Initialize the database manager.

        Args:
            backend: Optional database backend (creates one if not provided)
        """
        self.backend = backend or get_database_backend()

    def initialize_database(self, recreate: bool = False) -> Engine:
        """Initialize the database.

        This is used for initial deployment or recreating the database.

        Args:
            recreate: If True, drop and recreate the database

        Returns:
            SQLAlchemy Engine instance
        """
        log.info(f"Initializing database (recreate={recreate})")

        if recreate:
            log.info("Recreating database...")
            self.backend.recreate_database()
        else:
            log.info("Ensuring database exists...")
            self.backend.create_database()

        # Import models to register them with SQLModel
        log.info("Importing entity models...")
        import app.models.entity_models

        # Create tables
        engine = self.backend.get_engine(echo=True)
        log.info("Creating database tables...")
        SQLModel.metadata.create_all(engine, checkfirst=True)
        log.info("Database initialization completed")

        return engine

    def _alembic_config(self):
        """Build an Alembic Config with absolute paths for ini and migrations dir.

        alembic.ini contains script_location = migrations as a relative path.
        Without an explicit override Alembic resolves that relative to the process
        working directory, which fails when the app is started from any directory
        other than the project root. Setting script_location to an absolute path
        makes migrations work from any working directory.
        """
        from alembic.config import Config

        # Find project root by locating alembic.ini — works in both local dev
        # (src/app/core/db/manager.py) and Docker (app/core/db/manager.py).
        project_root = os.environ.get("ESIO_PROJECT_ROOT", "")
        if not project_root:
            current = os.path.dirname(os.path.abspath(__file__))
            for _ in range(8):
                if os.path.exists(os.path.join(current, "alembic.ini")):
                    project_root = current
                    break
                parent = os.path.dirname(current)
                if parent == current:
                    break
                current = parent
        if not project_root:
            project_root = os.getcwd()

        alembic_cfg = Config(os.path.join(project_root, 'alembic.ini'))
        alembic_cfg.set_main_option('script_location', os.path.join(project_root, 'migrations'))
        alembic_cfg.set_main_option('sqlalchemy.url', self.backend.connection_url)
        return alembic_cfg

    def run_migrations(self) -> None:
        """Run Alembic migrations.

        This is used for applying incremental schema changes in production.
        """
        log.info("Running Alembic migrations...")
        from alembic import command
        try:
            command.upgrade(self._alembic_config(), 'head')
            log.info("Migrations completed successfully")
        except Exception as e:
            log.error(f"Migration failed: {e}")
            raise

    def create_migration(self, message: str) -> None:
        """Create a new Alembic migration.

        Args:
            message: Description of the migration
        """
        log.info(f"Creating migration: {message}")
        from alembic import command
        import app.models.entity_models  # register models before autogenerate
        command.revision(self._alembic_config(), autogenerate=True, message=message)
        log.info(f"Migration '{message}' created successfully")


def migrate(recreate_tables: bool = False, run_migrations: bool = False) -> None:
    """Main entry point for database operations.

    This function maintains backward compatibility while using the new architecture.

    Args:
        recreate_tables: If True, drop and recreate the database
        run_migrations: If True, run Alembic migrations instead of direct table creation
    """
    manager = DatabaseManager()

    if run_migrations:
        # Use Alembic for schema management
        if recreate_tables:
            # Recreate database then run all migrations from scratch
            manager.backend.recreate_database()
        else:
            # Ensure database exists
            manager.backend.create_database()
        manager.run_migrations()
    else:
        # Use SQLModel for direct table creation (initial deployment)
        manager.initialize_database(recreate=recreate_tables)
