from typing import Optional, List, Dict, Any
from pydantic import BaseModel



class PublishPayload(BaseModel):
    source_id: str
    source_name: str
    tags: List[Dict[str, Any]] = []


class NodeBirthPayload(BaseModel):
    sources: List[Dict[str, Any]] = []


class DeviceBirthPayload(BaseModel):
    source: Dict[str, Any]


class Health(BaseModel):
    status: str = "healthy"
    service: str = "esio-spb-bridge"
    version: str = "0.1.0"
    pending_count: int = 0
    mqtt_connected: bool = False


class SpbCloudStatus(BaseModel):
    mqtt_connected: bool = False
    pending_count: int = 0
    pending_by_type: Dict[str, int] = {}
    oldest_pending_age_seconds: Optional[int] = None
