"""
BridgeService — accepts payloads from esio-edge-core and routes them to PendingService.
This is the fire-and-forget acceptance layer; delivery is handled by MQTTService.
"""
from app.services.pending_service import PendingService
from app.core.helpers.logging_helpers import get_logger

log = get_logger(__name__)


class BridgeService:
    def __init__(self, pending_service: PendingService):
        self._pending = pending_service

    def accept_publish(self, source_id: str, source_name: str, tags: list) -> None:
        """Accept NDATA/DDATA payload — determine whether node or device data."""
        if tags:
            self._pending.append_ddata(source_name, tags)

    def accept_node_birth(self, sources: list) -> None:
        self._pending.append_nbirth(sources)

    def accept_device_birth(self, source: dict) -> None:
        self._pending.append_dbirth(source)

    def accept_device_death(self, device_name: str) -> None:
        self._pending.append_ddeath(device_name)
