from typing import Optional
from app.core.db.pending_store import PendingStore
from app.core.spb.spb_builder import SpBBuilder
from app.services.pending_service import PendingService
from app.services.bridge_service import BridgeService
from app.services.mqtt_service import MQTTService
from app.services.health_service import HealthService

_store: Optional[PendingStore] = None
_builder: Optional[SpBBuilder] = None
_pending_service: Optional[PendingService] = None
_bridge_service: Optional[BridgeService] = None
_mqtt_service: Optional[MQTTService] = None


def set_store(s: PendingStore): global _store; _store = s
def set_builder(b: SpBBuilder): global _builder; _builder = b
def set_pending_service(s: PendingService): global _pending_service; _pending_service = s
def set_bridge_service(s: BridgeService): global _bridge_service; _bridge_service = s
def set_mqtt_service(s: MQTTService): global _mqtt_service; _mqtt_service = s


def get_store() -> PendingStore:
    if not _store: raise RuntimeError("PendingStore not initialized")
    return _store

def get_builder() -> SpBBuilder:
    if not _builder: raise RuntimeError("SpBBuilder not initialized")
    return _builder

def get_pending_service() -> PendingService:
    if not _pending_service: raise RuntimeError("PendingService not initialized")
    return _pending_service

def get_bridge_service() -> BridgeService:
    if not _bridge_service: raise RuntimeError("BridgeService not initialized")
    return _bridge_service

def get_mqtt_service() -> MQTTService:
    if not _mqtt_service: raise RuntimeError("MQTTService not initialized")
    return _mqtt_service

def get_health_service() -> HealthService:
    count = _store.count() if _store else 0
    connected = _mqtt_service.is_connected if _mqtt_service else False
    return HealthService(pending_count=count, mqtt_connected=connected)
