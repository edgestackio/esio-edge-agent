"""
Transformers: convert SQLModel entities to Pydantic view models.
"""
from typing import Optional, List
from app.models.entity_models import (
    DriverEntity, ProtocolEntity, ProcessorTypeEntity, ChannelEntity,
    PrototypeEntity, SourceEntity, TagEntity, AlarmEntity, DeadbandEntity,
    NodeSettings,
)
from app.models.view_models import (
    DriverResponse, ProtocolResponse, ProcessorTypeResponse, ChannelResponse,
    PrototypeResponse, SourceResponse, TagResponse, AlarmResponse, DeadbandResponse,
    NodeSettingsResponse,
)
from app.models.transformers.transformer import BaseTransformer
from app.core.helpers.logging_helpers import get_logger

log = get_logger(__name__)


class NodeSettingsTransformer(BaseTransformer):
    def to_model(self, entity: NodeSettings, tzname: str = None) -> Optional[NodeSettingsResponse]:
        if not entity:
            return None
        return NodeSettingsResponse(
            id=entity.id,
            spb_mqtt_host=entity.spb_mqtt_host,
            spb_mqtt_port=entity.spb_mqtt_port,
            spb_mqtt_auth_strategy=entity.spb_mqtt_auth_strategy,
            spb_mqtt_username=entity.spb_mqtt_username,
            spb_mqtt_tls_ca_cert=entity.spb_mqtt_tls_ca_cert,
            spb_mqtt_tls_client_cert=entity.spb_mqtt_tls_client_cert,
            zmq_proxy_host=entity.zmq_proxy_host,
            zmq_proxy_port=entity.zmq_proxy_port,
            spb_node_id=entity.spb_node_id,
            historian_retention_days=entity.historian_retention_days,
            curve_public_key=entity.curve_public_key,
            broker_key=entity.broker_key,
            unit_id=entity.unit_id,
            registration_state=entity.registration_state,
            registered_at=entity.registered_at,
            claimed_at=entity.claimed_at,
        )


class DeadbandTransformer(BaseTransformer):
    def to_model(self, entity: DeadbandEntity, tzname: str = None) -> Optional[DeadbandResponse]:
        if not entity:
            return None
        return DeadbandResponse(
            id=entity.id, type=entity.type, value=entity.value,
            explanation=entity.explanation, parameters=entity.parameters,
        )


class AlarmTransformer(BaseTransformer):
    def to_model(self, entity: AlarmEntity, tzname: str = None) -> Optional[AlarmResponse]:
        if not entity:
            return None
        return AlarmResponse(
            id=entity.id, name=entity.name, source=entity.source, tag=entity.tag,
            type=entity.type, operator=entity.operator, value=entity.value,
            duration=entity.duration, units=entity.units, limit=entity.limit,
            explanation=entity.explanation, pre=entity.pre, parameters=entity.parameters,
        )


class TagTransformer(BaseTransformer):
    def __init__(self, tzname: str = None):
        super().__init__(tzname=tzname)
        self._alarm_transformer = AlarmTransformer()
        self._deadband_transformer = DeadbandTransformer()

    def to_model(self, entity: TagEntity, tzname: str = None) -> Optional[TagResponse]:
        if not entity:
            return None
        return TagResponse(
            id=entity.id,
            key=entity.key,
            name=entity.name,
            alias=entity.alias,
            title=entity.title,
            type=entity.type,
            address=entity.address,
            engunit=entity.engunit,
            default_value=entity.default_value,
            scan_rate=entity.scan_rate,
            report_rate=entity.report_rate,
            is_readonly=entity.is_readonly,
            is_writeonly=entity.is_writeonly,
            last_collected=entity.last_collected,
            spb_alias=entity.id,  # id IS the spb_alias
            parameters=entity.parameters,
            alarms=[self._alarm_transformer.to_model(a) for a in (entity.alarms or [])],
            deadband=self._deadband_transformer.to_model(entity.deadband) if entity.deadband else None,
        )

    def to_models(self, entities: List[TagEntity]) -> List[TagResponse]:
        return [self.to_model(e) for e in entities if e]


class DriverTransformer(BaseTransformer):
    def to_model(self, entity: DriverEntity, tzname: str = None) -> Optional[DriverResponse]:
        if not entity:
            return None
        return DriverResponse(
            id=entity.id, name=entity.name, alias=entity.alias,
            title=entity.title, parameters=entity.parameters,
        )


class ProtocolTransformer(BaseTransformer):
    def to_model(self, entity: ProtocolEntity, tzname: str = None) -> Optional[ProtocolResponse]:
        if not entity:
            return None
        return ProtocolResponse(
            id=entity.id, name=entity.name, alias=entity.alias,
            title=entity.title, parameters=entity.parameters,
        )


class ProcessorTypeTransformer(BaseTransformer):
    def to_model(self, entity: ProcessorTypeEntity, tzname: str = None) -> Optional[ProcessorTypeResponse]:
        if not entity:
            return None
        return ProcessorTypeResponse(
            id=entity.id, name=entity.name, module=entity.module,
            classname=entity.classname, alias=entity.alias,
            title=entity.title, parameters=entity.parameters,
        )


class ChannelTransformer(BaseTransformer):
    def to_model(self, entity: ChannelEntity, tzname: str = None) -> Optional[ChannelResponse]:
        if not entity:
            return None
        return ChannelResponse(
            id=entity.id, name=entity.name, enabled=entity.enabled,
            alias=entity.alias, title=entity.title, driver=entity.driver,
            protocol=entity.protocol, processor=entity.processor,
            parameters=entity.parameters,
        )


class PrototypeTransformer(BaseTransformer):
    def __init__(self, tzname: str = None):
        super().__init__(tzname=tzname)
        self._tag_transformer = TagTransformer()

    def to_model(self, entity: PrototypeEntity, tzname: str = None) -> Optional[PrototypeResponse]:
        if not entity:
            return None
        return PrototypeResponse(
            id=entity.id, name=entity.name, alias=entity.alias,
            title=entity.title, parameters=entity.parameters,
            channel=entity.channel,
            tags=self._tag_transformer.to_models(entity.tags or []),
        )


class SourceTransformer(BaseTransformer):
    def __init__(self, tzname: str = None):
        super().__init__(tzname=tzname)
        self._tag_transformer = TagTransformer()

    def to_model(self, entity: SourceEntity, tzname: str = None) -> Optional[SourceResponse]:
        if not entity:
            return None
        return SourceResponse(
            id=entity.id, name=entity.name, enabled=entity.enabled,
            alias=entity.alias, title=entity.title, real_name=entity.real_name,
            parameters=entity.parameters, prototype=entity.prototype,
            channel=entity.channel,
            tags=self._tag_transformer.to_models(entity.tags or []),
        )
