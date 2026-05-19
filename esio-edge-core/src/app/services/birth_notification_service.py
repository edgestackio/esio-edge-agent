"""
BirthNotificationService — reacts to CHANNEL_UPDATED and METADATA_UPDATED events
and calls esio-spb-bridge to trigger DBIRTH or DDEATH publishes.
"""
import httpx
from app.core.config import get_settings
from app.core.events import EventBus, CHANNEL_UPDATED, METADATA_UPDATED
from app.core.helpers.logging_helpers import get_logger

log = get_logger(__name__)


class BirthNotificationService:
    def __init__(self, event_bus: EventBus):
        self._bridge_url = get_settings().spb_bridge_url
        event_bus.subscribe(CHANNEL_UPDATED, self._on_channel_updated)
        event_bus.subscribe(METADATA_UPDATED, self._on_metadata_updated)

    async def _on_channel_updated(self, payload: dict) -> None:
        action = payload.get("action")
        channel_name = payload.get("channel_name", "")
        if action in ("started", "updated"):
            await self._post_device_birth(channel_name)
        elif action in ("stopped", "deleted"):
            await self._post_device_death(channel_name)

    async def _on_metadata_updated(self, payload: dict) -> None:
        if payload.get("entity_type") == "source" and payload.get("action") == "updated":
            source_name = payload.get("entity_id", "")
            await self._post_device_birth(source_name)

    async def _post_device_birth(self, identifier: str) -> None:
        try:
            async with httpx.AsyncClient(timeout=5.0) as client:
                await client.post(f"{self._bridge_url}/api/v1/birth/device/{identifier}")
        except Exception as e:
            log.warning("Birth notification failed", identifier=identifier, error=str(e))

    async def _post_device_death(self, identifier: str) -> None:
        try:
            async with httpx.AsyncClient(timeout=5.0) as client:
                await client.post(f"{self._bridge_url}/api/v1/death/device/{identifier}")
        except Exception as e:
            log.warning("Death notification failed", identifier=identifier, error=str(e))
