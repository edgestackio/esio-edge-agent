"""Base database backend interface."""
from abc import ABC, abstractmethod
from typing import Optional
from sqlalchemy import Engine


class DatabaseBackend(ABC):
    """Abstract base class for database backend operations.

    Follows the Open/Closed Principle - new database types can be added
    without modifying existing code.
    """

    def __init__(self, connection_url: str):
        """Initialize the backend with a connection URL.

        Args:
            connection_url: Full database connection URL
        """
        self.connection_url = connection_url
        self._parse_connection_url()

    @abstractmethod
    def _parse_connection_url(self) -> None:
        """Parse the connection URL to extract components.

        Should set:
        - self.database_name
        - self.server_url (connection URL without database name)
        """
        pass

    @abstractmethod
    def database_exists(self) -> bool:
        """Check if the database exists.

        Returns:
            True if database exists, False otherwise
        """
        pass

    @abstractmethod
    def create_database(self) -> None:
        """Create the database if it doesn't exist."""
        pass

    @abstractmethod
    def drop_database(self) -> None:
        """Drop the database if it exists."""
        pass

    @abstractmethod
    def get_engine(self, **kwargs) -> Engine:
        """Get a SQLAlchemy engine for this database.

        Args:
            **kwargs: Additional engine configuration

        Returns:
            SQLAlchemy Engine instance
        """
        pass

    def recreate_database(self) -> None:
        """Drop and recreate the database.

        This is a template method that uses the abstract methods.
        """
        self.drop_database()
        self.create_database()
