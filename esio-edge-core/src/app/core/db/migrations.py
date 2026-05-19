"""
Database migrations management module.
Provides utilities for managing database migrations using Alembic.
"""

import sys
from pathlib import Path
from typing import Optional

from alembic import command
from alembic.config import Config

from app.core.config import get_settings
from app.core.helpers.dir_helpers import find_dir_with_file
from app.core.helpers.logging_helpers import get_logger

log = get_logger(__name__)


class MigrationManager:
    """Manages database migrations using Alembic."""

    def __init__(self, alembic_cfg_path: Optional[str] = None):
        """
        Initialize the migration manager.

        Args:
            alembic_cfg_path: Path to alembic.ini file. If None, uses default path.
        """
        if alembic_cfg_path is None:
            # Default to alembic.ini in the project root
            project_root = find_dir_with_file(str(Path(__file__).parent), 'alembic.ini')
            alembic_cfg_path = Path(project_root) / "alembic.ini"

        self.alembic_cfg_path = str(alembic_cfg_path)
        self.config = Config(self.alembic_cfg_path)

        # Set the script location to absolute path
        # This ensures Alembic can find the migrations folder regardless of working directory
        project_root = Path(alembic_cfg_path).parent
        migrations_path = project_root / "migrations"
        if migrations_path.exists():
            self.config.set_main_option("script_location", str(migrations_path))
        else:
            log.error(f"Migrations directory not found at {migrations_path}")

        # Set the database URL from centralized settings
        db_url = get_settings().app_db_url
        if db_url:
            self.config.set_main_option("sqlalchemy.url", db_url)
        else:
            log.warning("APP_DB_URL is not configured")

    def create_migration(self, message: str, autogenerate: bool = True) -> None:
        """
        Create a new migration.

        Args:
            message: Description of the migration
            autogenerate: Whether to auto-generate migration from model changes
        """
        try:
            log.info(f"Creating migration: {message}")
            if autogenerate:
                command.revision(self.config, message=message, autogenerate=True)
            else:
                command.revision(self.config, message=message)
            log.info("Migration created successfully")
        except Exception as e:
            log.error(f"Failed to create migration: {e}")
            raise

    def upgrade(self, revision: str = "head") -> None:
        """
        Upgrade database to a specific revision.

        Args:
            revision: Target revision (default: "head" for latest)
        """
        try:
            log.info(f"Upgrading database to revision: {revision}")
            command.upgrade(self.config, revision)
            log.info("Database upgrade completed successfully")
        except Exception as e:
            log.error(f"Failed to upgrade database: {e}")
            raise

    def downgrade(self, revision: str) -> None:
        """
        Downgrade database to a specific revision.

        Args:
            revision: Target revision to downgrade to
        """
        try:
            log.info(f"Downgrading database to revision: {revision}")
            command.downgrade(self.config, revision)
            log.info("Database downgrade completed successfully")
        except Exception as e:
            log.error(f"Failed to downgrade database: {e}")
            raise

    def current_revision(self) -> str:
        """Get the current database revision."""
        try:
            import io
            from contextlib import redirect_stdout

            f = io.StringIO()
            with redirect_stdout(f):
                command.current(self.config)

            output = f.getvalue().strip()
            return output
        except Exception as e:
            log.error(f"Failed to get current revision: {e}")
            raise

    def show_history(self) -> None:
        """Show migration history."""
        try:
            log.info("Migration history:")
            command.history(self.config)
        except Exception as e:
            log.error(f"Failed to show migration history: {e}")
            raise

    def stamp(self, revision: str) -> None:
        """
        Stamp the database with a specific revision without running migrations.

        Args:
            revision: Revision to stamp the database with
        """
        try:
            log.info(f"Stamping database with revision: {revision}")
            command.stamp(self.config, revision)
            log.info("Database stamped successfully")
        except Exception as e:
            log.error(f"Failed to stamp database: {e}")
            raise


def init_migrations() -> MigrationManager:
    """Initialize and return a migration manager instance."""
    return MigrationManager()


def create_initial_migration() -> None:
    """Create the initial migration for existing models."""
    manager = init_migrations()
    manager.create_migration("Initial migration with existing models")


def run_migrations() -> None:
    """Run all pending migrations."""
    manager = init_migrations()
    manager.upgrade()


if __name__ == "__main__":
    # Command line interface for migrations
    if len(sys.argv) < 2:
        print("Usage: python migrations.py <command> [args]")
        print("Commands:")
        print("  create <message>     - Create a new migration")
        print("  upgrade [revision]   - Upgrade to revision (default: head)")
        print("  downgrade <revision> - Downgrade to revision")
        print("  current              - Show current revision")
        print("  history              - Show migration history")
        print("  stamp <revision>     - Stamp database with revision")
        sys.exit(1)

    manager = init_migrations()
    command_name = sys.argv[1]

    if command_name == "create":
        if len(sys.argv) < 3:
            print("Please provide a migration message")
            sys.exit(1)
        message = " ".join(sys.argv[2:])
        manager.create_migration(message)

    elif command_name == "upgrade":
        revision = sys.argv[2] if len(sys.argv) > 2 else "head"
        manager.upgrade(revision)

    elif command_name == "downgrade":
        if len(sys.argv) < 3:
            print("Please provide a target revision")
            sys.exit(1)
        revision = sys.argv[2]
        manager.downgrade(revision)

    elif command_name == "current":
        current = manager.current_revision()
        print(f"Current revision: {current}")

    elif command_name == "history":
        manager.show_history()

    elif command_name == "stamp":
        if len(sys.argv) < 3:
            print("Please provide a revision to stamp")
            sys.exit(1)
        revision = sys.argv[2]
        manager.stamp(revision)

    else:
        print(f"Unknown command: {command_name}")
        sys.exit(1)
