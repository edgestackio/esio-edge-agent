"""
Pydantic view models for API request/response.
Read models: <Entity> — what GET returns.
Write models: <Entity>Model — what POST/PUT accepts.

WHY this file exists:
  View models define what the API returns and accepts. They are intentionally
  separate from entity models for two reasons:

  1. The API contract should not be tightly coupled to the database schema.
     Adding a column to a table (entity) should not automatically expose it in
     the API. The transformer makes that decision explicit.

  2. View models carry client-timezone-aware datetimes; entity models store UTC.
     Mixing them would cause subtle timezone bugs when reading data directly from
     the ORM and returning it to clients.

ALL ESIO SERVICES INCLUDE Health:
  The Health view model is part of the mandatory system endpoint contract. Do not
  remove it when building a service that has no user-facing resources.
"""
from typing import Optional, List, Dict, Any
from datetime import datetime
from pydantic import BaseModel


# ── Health ────────────────────────────────────────────────────────────────────

class Health(BaseModel):
    status: str = "healthy"
    service: str = "esio-edge-core"
    version: Optional[str] = "0.1.0"
    timestamp: Optional[datetime] = None

    class Config:
        from_attributes = True


# ── NodeSettings ─────────────────────────────────────────────────────────────

class NodeSettingsResponse(BaseModel):
    id: int
    spb_mqtt_host: str
    spb_mqtt_port: int
    spb_mqtt_auth_strategy: str
    spb_mqtt_username: Optional[str] = None
    # password intentionally omitted from response
    spb_mqtt_tls_ca_cert: Optional[str] = None
    spb_mqtt_tls_client_cert: Optional[str] = None
    zmq_proxy_host: str
    zmq_proxy_port: int
    spb_group_id: str = "Default"
    spb_node_id: Optional[str] = None
    historian_retention_days: int
    curve_public_key: str
    broker_key: Optional[str] = None
    unit_id: Optional[str] = None
    registration_state: str
    registered_at: Optional[datetime] = None
    claimed_at: Optional[datetime] = None


class NodeSettingsUpdate(BaseModel):
    # Operator-configurable fields
    spb_mqtt_host: Optional[str] = None
    spb_mqtt_port: Optional[int] = None
    spb_mqtt_auth_strategy: Optional[str] = None
    spb_mqtt_username: Optional[str] = None
    spb_mqtt_password: Optional[str] = None
    spb_mqtt_tls_ca_cert: Optional[str] = None
    spb_mqtt_tls_client_cert: Optional[str] = None
    spb_mqtt_tls_client_key: Optional[str] = None
    zmq_proxy_host: Optional[str] = None
    zmq_proxy_port: Optional[int] = None
    historian_retention_days: Optional[int] = None
    # Commissioning fields — set by esio-edge-registration via REGISTER_ACK / CONFIG_UPDATE
    curve_public_key: Optional[str] = None
    broker_key: Optional[str] = None
    spb_group_id: Optional[str] = None
    spb_node_id: Optional[str] = None
    unit_id: Optional[str] = None
    registration_state: Optional[str] = None


# ── Driver ───────────────────────────────────────────────────────────────────

class DriverResponse(BaseModel):
    id: str
    name: str
    alias: Optional[str] = None
    title: Optional[str] = None
    parameters: Optional[Dict[str, Any]] = None


class DriverModel(BaseModel):
    name: str
    alias: Optional[str] = None
    title: Optional[str] = None
    parameters: Optional[Dict[str, Any]] = None


# ── Protocol ─────────────────────────────────────────────────────────────────

class ProtocolResponse(BaseModel):
    id: str
    name: str
    alias: Optional[str] = None
    title: Optional[str] = None
    parameters: Optional[Dict[str, Any]] = None


class ProtocolModel(BaseModel):
    name: str
    alias: Optional[str] = None
    title: Optional[str] = None
    parameters: Optional[Dict[str, Any]] = None


# ── ProcessorType ─────────────────────────────────────────────────────────────

class ProcessorTypeResponse(BaseModel):
    id: str
    name: str
    module: Optional[str] = None
    classname: Optional[str] = None
    alias: Optional[str] = None
    title: Optional[str] = None
    parameters: Optional[Dict[str, Any]] = None


class ProcessorTypeModel(BaseModel):
    name: str
    module: Optional[str] = None
    classname: Optional[str] = None
    alias: Optional[str] = None
    title: Optional[str] = None
    parameters: Optional[Dict[str, Any]] = None


# ── Channel ───────────────────────────────────────────────────────────────────

class ChannelResponse(BaseModel):
    id: str
    name: str
    enabled: bool
    alias: Optional[str] = None
    title: Optional[str] = None
    driver: Optional[str] = None
    protocol: Optional[str] = None
    processor: Optional[str] = None
    parameters: Optional[Dict[str, Any]] = None


class ChannelModel(BaseModel):
    name: str
    enabled: bool = False
    alias: Optional[str] = None
    title: Optional[str] = None
    driver: Optional[str] = None
    protocol: Optional[str] = None
    processor: Optional[str] = None
    parameters: Optional[Dict[str, Any]] = None


# ── Deadband ──────────────────────────────────────────────────────────────────

class DeadbandResponse(BaseModel):
    id: str
    type: str
    value: Optional[str] = None
    explanation: Optional[str] = None
    parameters: Optional[Dict[str, Any]] = None


class DeadbandModel(BaseModel):
    type: str = "absolute"
    value: Optional[str] = None
    explanation: Optional[str] = None
    parameters: Optional[Dict[str, Any]] = None


# ── Alarm ─────────────────────────────────────────────────────────────────────

class AlarmResponse(BaseModel):
    id: str
    name: Optional[str] = None
    source: Optional[str] = None
    tag: Optional[str] = None
    type: str
    operator: Optional[str] = None
    value: Optional[str] = None
    duration: int
    units: str
    limit: Optional[int] = None
    explanation: Optional[str] = None
    pre: Optional[Dict[str, Any]] = None
    parameters: Optional[Dict[str, Any]] = None


class AlarmModel(BaseModel):
    name: Optional[str] = None
    type: str = "simple"
    operator: Optional[str] = None
    value: Optional[str] = None
    duration: int = 1
    units: str = "minutes"
    limit: Optional[int] = None
    explanation: Optional[str] = None
    pre: Optional[Dict[str, Any]] = None
    parameters: Optional[Dict[str, Any]] = None


# ── Tag ───────────────────────────────────────────────────────────────────────

class TagResponse(BaseModel):
    id: int
    key: str
    name: str
    alias: Optional[str] = None
    title: Optional[str] = None
    type: Optional[str] = None
    address: Optional[str] = None
    engunit: Optional[str] = None
    default_value: Optional[str] = None
    scan_rate: Optional[int] = None
    report_rate: Optional[int] = None
    is_readonly: Optional[bool] = None
    is_writeonly: Optional[bool] = None
    last_collected: Optional[int] = None
    spb_alias: Optional[int] = None
    parameters: Optional[Dict[str, Any]] = None
    alarms: List[AlarmResponse] = []
    deadband: Optional[DeadbandResponse] = None


class TagModel(BaseModel):
    name: str
    alias: Optional[str] = None
    title: Optional[str] = None
    type: Optional[str] = None
    address: Optional[str] = None
    engunit: Optional[str] = None
    default_value: Optional[str] = None
    scan_rate: Optional[int] = None
    report_rate: Optional[int] = None
    is_readonly: Optional[bool] = None
    is_writeonly: Optional[bool] = None
    parameters: Optional[Dict[str, Any]] = None


# ── Prototype ─────────────────────────────────────────────────────────────────

class PrototypeResponse(BaseModel):
    id: str
    name: str
    alias: Optional[str] = None
    title: Optional[str] = None
    parameters: Optional[Dict[str, Any]] = None
    channel: Optional[str] = None
    tags: List[TagResponse] = []


class PrototypeModel(BaseModel):
    name: str
    alias: Optional[str] = None
    title: Optional[str] = None
    parameters: Optional[Dict[str, Any]] = None
    channel: Optional[str] = None


# ── Source ────────────────────────────────────────────────────────────────────

class SourceResponse(BaseModel):
    id: str
    name: str
    enabled: bool
    alias: Optional[str] = None
    title: Optional[str] = None
    real_name: Optional[str] = None
    parameters: Optional[Dict[str, Any]] = None
    prototype: Optional[str] = None
    channel: Optional[str] = None
    tags: List[TagResponse] = []


class SourceModel(BaseModel):
    name: str
    enabled: bool = False
    alias: Optional[str] = None
    title: Optional[str] = None
    real_name: Optional[str] = None
    parameters: Optional[Dict[str, Any]] = None
    prototype: Optional[str] = None
    channel: Optional[str] = None


# ── Birth API ─────────────────────────────────────────────────────────────────

class BirthTag(BaseModel):
    id: int
    key: str
    name: str
    type: Optional[str] = None
    address: Optional[str] = None
    engunit: Optional[str] = None
    spb_alias: int
    default_value: Optional[str] = None
    value: Optional[Any] = None        # latest cooked value from historian; defaultValue if never read
    collected: Optional[int] = None    # epoch ms of last collection


class BirthSource(BaseModel):
    name: str
    alias: Optional[str] = None
    channel: Optional[str] = None
    tags: List[BirthTag] = []


class NodeBirthResponse(BaseModel):
    sources: List[BirthSource] = []


class DeviceBirthResponse(BaseModel):
    source: BirthSource


# ── Processor write ───────────────────────────────────────────────────────────

class TagWriteValue(BaseModel):
    name: str
    value: Any
    source: str


class ProcessorWriteRequest(BaseModel):
    tags: List[TagWriteValue]


class ProcessorWriteResponse(BaseModel):
    tags: List[Dict[str, Any]]
    errors: List[str] = []


# ── Processor pull ────────────────────────────────────────────────────────────

class PullRequest(BaseModel):
    source: str
    save: bool = False   # when True: fires DATA_COLLECTED → historian + alarm evaluation

class TagMeasurement(BaseModel):
    raw: Optional[Any] = None
    cooked: Optional[Any] = None
    collected: Optional[int] = None   # epoch ms
    quality: float = 0.0
    text: Optional[str] = None

class TagPullResult(BaseModel):
    name: str
    address: Optional[str] = None
    engunit: Optional[str] = None
    measurements: List[TagMeasurement] = []
    errors: List[str] = []

class PullResponse(BaseModel):
    source: str
    channel: Optional[str] = None
    tag_count: int
    measurement_count: int
    written_to_historian: bool
    tags: List[TagPullResult] = []

# ── Historian query ───────────────────────────────────────────────────────────

class HistorianEntry(BaseModel):
    source_name: str
    tag_name: str
    collected: Any          # TIMESTAMPTZ from DuckDB
    raw: Optional[float] = None
    cooked: Optional[float] = None
    quality: Optional[float] = None

class HistorianQueryResponse(BaseModel):
    source: str
    tag: Optional[str] = None
    limit: int
    count: int
    entries: List[HistorianEntry] = []


# ── Cloud status ──────────────────────────────────────────────────────────────

class DataPlaneStatus(BaseModel):
    mqtt_connected: bool = False
    pending_count: int = 0
    pending_by_type: Dict[str, int] = {}
    oldest_pending_age_seconds: Optional[int] = None
    error: Optional[str] = None

class ControlPlaneStatus(BaseModel):
    zmq_connected: bool = False
    registration_state: str = "unregistered"
    last_heartbeat_seconds_ago: Optional[int] = None
    error: Optional[str] = None

class CloudStatus(BaseModel):
    data_plane: DataPlaneStatus = DataPlaneStatus()
    control_plane: ControlPlaneStatus = ControlPlaneStatus()
