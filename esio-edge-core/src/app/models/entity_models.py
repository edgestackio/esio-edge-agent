"""
SQLModel ORM entities for esio-edge-core.
Field names match es-gateway/esgw/services/config/config_model.py exactly.
"""
import uuid
from typing import Optional, List
from datetime import datetime
from sqlalchemy import Column, JSON, Text
from sqlmodel import SQLModel, Field, Relationship


def _uuid() -> str:
    return str(uuid.uuid4())


class NodeSettings(SQLModel, table=True):
    __tablename__ = "node_settings"
    id: int = Field(default=1, primary_key=True)  # singleton — always row id=1

    # Cloud MQTT broker (esio-spb-bridge data plane)
    spb_mqtt_host: str = Field(default="localhost")
    spb_mqtt_port: int = Field(default=1883)
    spb_mqtt_auth_strategy: str = Field(default="none")  # none|username_password|tls|tls_mutual
    spb_mqtt_username: Optional[str] = Field(default=None)
    spb_mqtt_password: Optional[str] = Field(default=None)
    spb_mqtt_tls_ca_cert: Optional[str] = Field(default=None, sa_column=Column(Text))
    spb_mqtt_tls_client_cert: Optional[str] = Field(default=None, sa_column=Column(Text))
    spb_mqtt_tls_client_key: Optional[str] = Field(default=None, sa_column=Column(Text))

    # ZMQ proxy (esio-edge-registration control plane)
    zmq_proxy_host: str = Field(default="localhost")
    zmq_proxy_port: int = Field(default=5555)

    # SpB identity
    # spb_group_id: bootstrapped from SPB_GROUP_ID env var; updated via CONFIG_UPDATE
    #   when the cloud assigns the device to a specific tenant.org group.
    spb_group_id: str = Field(default="Default")
    spb_node_id: Optional[str] = Field(default=None)

    # Historian
    historian_retention_days: int = Field(default=30)

    # Device identity — set by cloud commissioning, never by operator
    curve_public_key: str = Field(default="")
    broker_key: Optional[str] = Field(default=None)
    unit_id: Optional[str] = Field(default=None)
    registration_state: str = Field(default="unregistered")  # unregistered|pending|registered|claimed
    registered_at: Optional[datetime] = Field(default=None)
    claimed_at: Optional[datetime] = Field(default=None)


class DriverEntity(SQLModel, table=True):
    __tablename__ = "drivers"
    id: str = Field(default_factory=_uuid, primary_key=True)
    name: str = Field(index=True, unique=True)
    alias: Optional[str] = Field(default=None)
    title: Optional[str] = Field(default=None)
    parameters: Optional[dict] = Field(default=None, sa_column=Column(JSON))

    channels: List["ChannelEntity"] = Relationship(back_populates="driver_rel")


class ProtocolEntity(SQLModel, table=True):
    __tablename__ = "protocols"
    id: str = Field(default_factory=_uuid, primary_key=True)
    name: str = Field(index=True, unique=True)
    alias: Optional[str] = Field(default=None)
    title: Optional[str] = Field(default=None)
    parameters: Optional[dict] = Field(default=None, sa_column=Column(JSON))

    channels: List["ChannelEntity"] = Relationship(back_populates="protocol_rel")


class ProcessorTypeEntity(SQLModel, table=True):
    """Processor type registration — maps a name to a Python class."""
    __tablename__ = "processor_types"
    id: str = Field(default_factory=_uuid, primary_key=True)
    name: str = Field(index=True, unique=True)
    module: Optional[str] = Field(default=None)
    classname: Optional[str] = Field(default=None)
    alias: Optional[str] = Field(default=None)
    title: Optional[str] = Field(default=None)
    parameters: Optional[dict] = Field(default=None, sa_column=Column(JSON))

    channels: List["ChannelEntity"] = Relationship(back_populates="processor_type_rel")


class ChannelEntity(SQLModel, table=True):
    __tablename__ = "channels"
    id: str = Field(default_factory=_uuid, primary_key=True)
    name: str = Field(index=True, unique=True)
    enabled: bool = Field(default=False)
    alias: Optional[str] = Field(default=None)
    title: Optional[str] = Field(default=None)
    driver: Optional[str] = Field(default=None, foreign_key="drivers.name")
    protocol: Optional[str] = Field(default=None, foreign_key="protocols.name")
    processor: Optional[str] = Field(default=None, foreign_key="processor_types.name")
    parameters: Optional[dict] = Field(default=None, sa_column=Column(JSON))

    driver_rel: Optional[DriverEntity] = Relationship(back_populates="channels")
    protocol_rel: Optional[ProtocolEntity] = Relationship(back_populates="channels")
    processor_type_rel: Optional[ProcessorTypeEntity] = Relationship(back_populates="channels")
    sources: List["SourceEntity"] = Relationship(back_populates="channel_rel")
    prototypes: List["PrototypeEntity"] = Relationship(back_populates="channel_rel")


class PrototypeEntity(SQLModel, table=True):
    __tablename__ = "prototypes"
    id: str = Field(default_factory=_uuid, primary_key=True)
    name: str = Field(index=True, unique=True)
    alias: Optional[str] = Field(default=None)
    title: Optional[str] = Field(default=None)
    parameters: Optional[dict] = Field(default=None, sa_column=Column(JSON))
    channel: Optional[str] = Field(default=None, foreign_key="channels.name")

    channel_rel: Optional[ChannelEntity] = Relationship(back_populates="prototypes")
    tags: List["TagEntity"] = Relationship(back_populates="prototype_rel")


class SourceEntity(SQLModel, table=True):
    __tablename__ = "sources"
    id: str = Field(default_factory=_uuid, primary_key=True)
    name: str = Field(index=True, unique=True)
    enabled: bool = Field(default=False)
    alias: Optional[str] = Field(default=None)
    title: Optional[str] = Field(default=None)
    real_name: Optional[str] = Field(default=None)  # realName in es-gateway
    parameters: Optional[dict] = Field(default=None, sa_column=Column(JSON))
    prototype: Optional[str] = Field(default=None, foreign_key="prototypes.name")
    channel: Optional[str] = Field(default=None, foreign_key="channels.name")

    channel_rel: Optional[ChannelEntity] = Relationship(back_populates="sources")
    tags: List["TagEntity"] = Relationship(back_populates="source_rel")


class TagEntity(SQLModel, table=True):
    __tablename__ = "tags"
    id: Optional[int] = Field(default=None, primary_key=True)  # auto-increment = SpB alias
    key: str = Field(default_factory=_uuid, index=True, unique=True)
    name: str = Field(index=True)
    alias: Optional[str] = Field(default=None)
    title: Optional[str] = Field(default=None)
    type: Optional[str] = Field(default=None)          # 32float, int32, bool, etc.
    address: Optional[str] = Field(default=None)        # protocol address (Modbus register, MQTT topic)
    engunit: Optional[str] = Field(default=None)        # engineering unit: F, psi, etc.
    default_value: Optional[str] = Field(default=None)  # defaultValue in es-gateway
    scan_rate: Optional[int] = Field(default=None)      # milliseconds; scanRate in es-gateway
    report_rate: Optional[int] = Field(default=None)    # milliseconds; reportRate in es-gateway
    is_readonly: Optional[bool] = Field(default=None)   # isReadonly in es-gateway
    is_writeonly: Optional[bool] = Field(default=None)  # isWriteonly in es-gateway
    last_collected: Optional[int] = Field(default=None) # epoch ms; lastCollected in es-gateway
    spb_alias: Optional[int] = Field(default=None)      # same as id; stored explicitly for clarity
    parameters: Optional[dict] = Field(default=None, sa_column=Column(JSON))

    # Relationships
    source_id: Optional[str] = Field(default=None, foreign_key="sources.id")
    prototype_id: Optional[str] = Field(default=None, foreign_key="prototypes.id")
    source_rel: Optional[SourceEntity] = Relationship(back_populates="tags")
    prototype_rel: Optional[PrototypeEntity] = Relationship(back_populates="tags")

    alarms: List["AlarmEntity"] = Relationship(back_populates="tag_rel")
    deadband: Optional["DeadbandEntity"] = Relationship(back_populates="tag_rel")


class AlarmEntity(SQLModel, table=True):
    __tablename__ = "alarms"
    id: str = Field(default_factory=_uuid, primary_key=True)
    name: Optional[str] = Field(default=None)
    source: Optional[str] = Field(default=None)
    tag: Optional[str] = Field(default=None)
    type: str = Field(default="simple")
    operator: Optional[str] = Field(default=None)  # >, <, ==, >=, <=, !=
    value: Optional[str] = Field(default=None)
    duration: int = Field(default=1)
    units: str = Field(default="minutes")
    limit: Optional[int] = Field(default=None)
    explanation: Optional[str] = Field(default=None)
    parameters: Optional[dict] = Field(default=None, sa_column=Column(JSON))

    # Precondition stored as JSON
    pre: Optional[dict] = Field(default=None, sa_column=Column(JSON))

    tag_id: Optional[str] = Field(default=None, foreign_key="tags.key")
    tag_rel: Optional[TagEntity] = Relationship(back_populates="alarms")


class DeadbandEntity(SQLModel, table=True):
    __tablename__ = "deadbands"
    id: str = Field(default_factory=_uuid, primary_key=True)
    type: str = Field(default="absolute")   # absolute|percentage
    value: Optional[str] = Field(default=None)
    explanation: Optional[str] = Field(default=None)
    parameters: Optional[dict] = Field(default=None, sa_column=Column(JSON))

    tag_id: Optional[str] = Field(default=None, foreign_key="tags.key", unique=True)
    tag_rel: Optional[TagEntity] = Relationship(back_populates="deadband")
