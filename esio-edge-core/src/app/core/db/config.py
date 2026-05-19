"""
Database configuration utilities — low-level connection helpers.

WHY this file exists:
  Provides standalone utility functions for database connectivity checks and
  table creation that can be called from main.py startup logic or management
  scripts without pulling in the full DI stack. These functions read APP_DB_URL
  through Settings (config.py) — never directly via os.getenv.
"""

from sqlalchemy import create_engine, text
from sqlmodel import SQLModel

from app.core.config import get_settings
from app.core.helpers.logging_helpers import get_logger

log = get_logger(__name__)


def get_database_url() -> str:
    """Get the database URL from centralized settings."""
    db_url = get_settings().app_db_url
    if not db_url:
        raise ValueError("APP_DB_URL environment variable is required")
    return db_url


def create_database_engine(echo: bool = False):
    """Create and return a database engine."""
    database_url = get_database_url()
    return create_engine(database_url, echo=echo)


def create_tables(engine=None, drop_first: bool = False):
    """
    Create all tables in the database.

    Args:
        engine: SQLAlchemy engine. If None, creates a new one.
        drop_first: Whether to drop existing tables first.
    """
    if engine is None:
        engine = create_database_engine()

    if drop_first:
        log.warning("Dropping all existing tables")
        SQLModel.metadata.drop_all(engine)

    log.info("Creating database tables")
    SQLModel.metadata.create_all(engine)
    log.info("Database tables created successfully")


def check_database_connection():
    """Check if database connection is working."""
    try:
        engine = create_database_engine()
        with engine.connect() as connection:
            result = connection.execute(text("SELECT 1"))
            result.fetchone()
        log.info("Database connection successful")
        return True
    except Exception as e:
        log.error(f"Database connection failed: {e}")
        return False


def get_database_info():
    """Get information about the database."""
    try:
        engine = create_database_engine()
        with engine.connect() as connection:
            # Get database version
            result = connection.execute(text("SELECT version()"))
            version = result.fetchone()[0]

            # Get current database name
            result = connection.execute(text("SELECT current_database()"))
            db_name = result.fetchone()[0]

            # Get current user
            result = connection.execute(text("SELECT current_user"))
            user = result.fetchone()[0]

            return {
                "version": version,
                "database": db_name,
                "user": user,
                "url": get_database_url()
            }
    except Exception as e:
        log.error(f"Failed to get database info: {e}")
        return None
