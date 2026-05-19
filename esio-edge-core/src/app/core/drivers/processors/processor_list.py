"""
ProcessorList — manages active processor instances keyed by channel name.

Each entry is a ProcessorDelegate wrapping a Processor with its open/close
lifecycle. In es-gateway these ran in daemon threads with ZMQ loops; here
they are plain Python objects — ProcessorService handles async dispatch
via asyncio.to_thread.
"""
from typing import Optional
from dataclasses import dataclass, field
from app.core.drivers.processors.processor import Processor
from app.core.helpers.logging_helpers import get_logger

log = get_logger(__name__)


@dataclass
class ProcessorDelegate:
    """A live processor instance bound to a channel."""
    channel_name: str
    processor_type: str
    processor: Processor
    parameters: dict = field(default_factory=dict)
    is_open: bool = False

    def open(self) -> None:
        if not self.is_open:
            self.processor.open(self.parameters)
            self.is_open = True
            log.info("ProcessorDelegate opened", channel=self.channel_name,
                     type=self.processor_type)

    def close(self) -> None:
        if self.is_open:
            self.processor.close()
            self.is_open = False
            log.info("ProcessorDelegate closed", channel=self.channel_name)

    def shutdown(self) -> None:
        self.close()
        self.processor.shutdown()
        log.info("ProcessorDelegate shutdown", channel=self.channel_name)


class ProcessorList:
    """Registry of active ProcessorDelegate instances keyed by channel name."""

    def __init__(self):
        self._delegates: dict[str, ProcessorDelegate] = {}

    def add(self, delegate: ProcessorDelegate) -> None:
        if delegate.channel_name in self._delegates:
            existing = self._delegates[delegate.channel_name]
            existing.shutdown()
        delegate.open()
        self._delegates[delegate.channel_name] = delegate
        log.info("ProcessorList added", channel=delegate.channel_name,
                 type=delegate.processor_type)

    def remove(self, channel_name: str) -> None:
        delegate = self._delegates.pop(channel_name, None)
        if delegate:
            delegate.shutdown()
            log.info("ProcessorList removed", channel=channel_name)

    def get(self, channel_name: str) -> Optional[ProcessorDelegate]:
        return self._delegates.get(channel_name)

    def get_by_source(self, source_channel: str) -> Optional[ProcessorDelegate]:
        """Find the delegate serving a given channel name (same as get)."""
        return self.get(source_channel)

    def all(self) -> list[ProcessorDelegate]:
        return list(self._delegates.values())

    def channel_names(self) -> list[str]:
        return list(self._delegates.keys())

    def shutdown_all(self) -> None:
        for delegate in list(self._delegates.values()):
            delegate.shutdown()
        self._delegates.clear()
        log.info("ProcessorList shutdown all delegates")
