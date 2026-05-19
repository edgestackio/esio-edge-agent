"""EventBus and topic constants for esio-edge-core internal pub/sub."""
import asyncio
from collections import defaultdict
from typing import Callable, Awaitable
from app.core.helpers.logging_helpers import get_logger

log = get_logger(__name__)

# Topic constants
SCAN_REQUESTED = "SCAN_REQUESTED"
DATA_COLLECTED = "DATA_COLLECTED"
REPORT_REQUESTED = "REPORT_REQUESTED"
WRITE_VERIFIED = "WRITE_VERIFIED"
ALARM_TRIGGERED = "ALARM_TRIGGERED"
METADATA_UPDATED = "METADATA_UPDATED"
SCHEDULE_UPDATED = "SCHEDULE_UPDATED"
CHANNEL_UPDATED = "CHANNEL_UPDATED"
SETTINGS_UPDATED = "SETTINGS_UPDATED"


class EventBus:
    def __init__(self):
        self._subscribers: dict[str, list[Callable[[dict], Awaitable[None]]]] = defaultdict(list)

    def subscribe(self, topic: str, handler: Callable[[dict], Awaitable[None]]) -> None:
        self._subscribers[topic].append(handler)
        log.debug("EventBus subscriber registered", topic=topic, handler=handler.__qualname__)

    async def publish(self, topic: str, payload: dict) -> None:
        handlers = self._subscribers.get(topic, [])
        for handler in handlers:
            asyncio.create_task(handler(payload))
        if handlers:
            log.debug("EventBus published", topic=topic, subscriber_count=len(handlers))
