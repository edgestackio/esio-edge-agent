"""
ProcessorFactory — maps processor type names to constructor functions.

Unlike es-gateway which used importlib for dynamic loading, this factory
uses registered constructor functions (fn pointer registry) — safe and
Rust-portable.
"""
from typing import Callable, Optional
from app.core.drivers.processors.processor import Processor
from app.core.helpers.logging_helpers import get_logger

log = get_logger(__name__)

ProcessorConstructor = Callable[[dict], Processor]


class ProcessorFactory:
    """Registry of processor type name → constructor function."""

    def __init__(self):
        self._registry: dict[str, ProcessorConstructor] = {}

    def register(self, type_name: str, constructor: ProcessorConstructor) -> None:
        """Register a processor constructor for a given type name."""
        self._registry[type_name] = constructor
        log.info("ProcessorFactory registered", type_name=type_name)

    def create(self, type_name: str, parameters: dict | None = None) -> Optional[Processor]:
        """Instantiate a processor by type name with optional parameters."""
        constructor = self._registry.get(type_name)
        if not constructor:
            log.error("ProcessorFactory unknown type", type_name=type_name,
                      known=list(self._registry.keys()))
            return None
        processor = constructor(parameters or {})
        log.info("ProcessorFactory created", type_name=type_name)
        return processor

    def registered_types(self) -> list[str]:
        return list(self._registry.keys())
