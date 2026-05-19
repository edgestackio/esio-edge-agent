"""
Processor ABC — the field device adapter interface.
Modeled after Linux kernel drivers: open/close/shutdown/read/write/control.

All concrete processors must implement every method.
Blocking I/O (Modbus, serial) must be called via asyncio.to_thread in ProcessorService.
"""
from abc import ABC, abstractmethod
from typing import Any
from app.core.helpers.logging_helpers import get_logger

log = get_logger(__name__)


class Processor(ABC):
    """Abstract base for all field device processors."""

    @abstractmethod
    def open(self, parameters: dict) -> None:
        """Initialize connection using channel/driver/protocol config."""

    @abstractmethod
    def close(self) -> None:
        """Tear down connection gracefully."""

    @abstractmethod
    def shutdown(self) -> None:
        """Final teardown — called after close during service stop."""

    @abstractmethod
    def read(self, tags: list) -> list:
        """
        Pull current values from the device.

        Populates each tag dict with:
          tag['measurements'] = [{
              'raw': value,
              'cooked': value,       # scaled/converted
              'collected': int,      # Unix ms timestamp
              'quality': float,      # 0.0–1.0
              'text': str | None,
          }]
          tag['errors'] = []         # error strings if read failed

        Returns the modified tags list.
        """

    @abstractmethod
    def write(self, tags: list) -> list:
        """
        Push values to the device.
        Each tag dict must have a 'value' key with the value to write.
        Returns tags with 'errors' populated.
        """

    @abstractmethod
    def control(self, parameters: dict) -> dict:
        """
        Runtime control — modify processor behaviour without restart.
        Returns a dict describing the result.
        """
