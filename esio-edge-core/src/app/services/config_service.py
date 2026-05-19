"""
ConfigService — CRUD for all six configuration entity types plus tags, alarms, deadbands.
Each operation publishes the appropriate EventBus event after persisting.
"""
from typing import Optional, List
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload
from sqlmodel import select

from app.core.events import (
    EventBus, METADATA_UPDATED, SCHEDULE_UPDATED, CHANNEL_UPDATED,
)
from app.models.entity_models import (
    DriverEntity, ProtocolEntity, ProcessorTypeEntity, ChannelEntity,
    PrototypeEntity, SourceEntity, TagEntity, AlarmEntity, DeadbandEntity,
)
from app.models.view_models import (
    DriverModel, DriverResponse,
    ProtocolModel, ProtocolResponse,
    ProcessorTypeModel, ProcessorTypeResponse,
    ChannelModel, ChannelResponse,
    PrototypeModel, PrototypeResponse,
    SourceModel, SourceResponse,
    TagModel, TagResponse,
    AlarmModel, AlarmResponse,
    DeadbandModel, DeadbandResponse,
)
from app.models.transformers.entity_transformers import (
    DriverTransformer, ProtocolTransformer, ProcessorTypeTransformer,
    ChannelTransformer, PrototypeTransformer, SourceTransformer,
    TagTransformer, AlarmTransformer, DeadbandTransformer,
)
from app.core.helpers.logging_helpers import get_logger

log = get_logger(__name__)


class ConfigService:
    def __init__(self, session: AsyncSession, event_bus: EventBus):
        self._session = session
        self._event_bus = event_bus
        self._driver_tx = DriverTransformer()
        self._protocol_tx = ProtocolTransformer()
        self._processor_tx = ProcessorTypeTransformer()
        self._channel_tx = ChannelTransformer()
        self._prototype_tx = PrototypeTransformer()
        self._source_tx = SourceTransformer()
        self._tag_tx = TagTransformer()
        self._alarm_tx = AlarmTransformer()
        self._deadband_tx = DeadbandTransformer()

    # ── Drivers ───────────────────────────────────────────────────────────────

    async def list_drivers(self) -> List[DriverResponse]:
        result = await self._session.execute(select(DriverEntity))
        return [self._driver_tx.to_model(e) for e in result.scalars().all()]

    async def get_driver(self, name: str) -> Optional[DriverResponse]:
        result = await self._session.execute(select(DriverEntity).where(DriverEntity.name == name))
        return self._driver_tx.to_model(result.scalars().first())

    async def create_driver(self, model: DriverModel) -> DriverResponse:
        entity = DriverEntity(name=model.name, alias=model.alias, title=model.title, parameters=model.parameters)
        self._session.add(entity)
        await self._session.flush()
        await self._event_bus.publish(METADATA_UPDATED, {"entity_type": "driver", "action": "created", "entity_id": entity.id})
        return self._driver_tx.to_model(entity)

    async def update_driver(self, name: str, model: DriverModel) -> Optional[DriverResponse]:
        result = await self._session.execute(select(DriverEntity).where(DriverEntity.name == name))
        entity = result.scalars().first()
        if not entity:
            return None
        entity.alias = model.alias
        entity.title = model.title
        entity.parameters = model.parameters
        await self._session.flush()
        await self._event_bus.publish(METADATA_UPDATED, {"entity_type": "driver", "action": "updated", "entity_id": entity.id})
        return self._driver_tx.to_model(entity)

    async def delete_driver(self, name: str) -> bool:
        result = await self._session.execute(select(DriverEntity).where(DriverEntity.name == name))
        entity = result.scalars().first()
        if not entity:
            return False
        await self._session.delete(entity)
        await self._event_bus.publish(METADATA_UPDATED, {"entity_type": "driver", "action": "deleted", "entity_id": entity.id})
        return True

    # ── Protocols ─────────────────────────────────────────────────────────────

    async def list_protocols(self) -> List[ProtocolResponse]:
        result = await self._session.execute(select(ProtocolEntity))
        return [self._protocol_tx.to_model(e) for e in result.scalars().all()]

    async def get_protocol(self, name: str) -> Optional[ProtocolResponse]:
        result = await self._session.execute(select(ProtocolEntity).where(ProtocolEntity.name == name))
        return self._protocol_tx.to_model(result.scalars().first())

    async def create_protocol(self, model: ProtocolModel) -> ProtocolResponse:
        entity = ProtocolEntity(name=model.name, alias=model.alias, title=model.title, parameters=model.parameters)
        self._session.add(entity)
        await self._session.flush()
        await self._event_bus.publish(METADATA_UPDATED, {"entity_type": "protocol", "action": "created", "entity_id": entity.id})
        return self._protocol_tx.to_model(entity)

    async def update_protocol(self, name: str, model: ProtocolModel) -> Optional[ProtocolResponse]:
        result = await self._session.execute(select(ProtocolEntity).where(ProtocolEntity.name == name))
        entity = result.scalars().first()
        if not entity:
            return None
        entity.alias = model.alias
        entity.title = model.title
        entity.parameters = model.parameters
        await self._session.flush()
        await self._event_bus.publish(METADATA_UPDATED, {"entity_type": "protocol", "action": "updated", "entity_id": entity.id})
        return self._protocol_tx.to_model(entity)

    async def delete_protocol(self, name: str) -> bool:
        result = await self._session.execute(select(ProtocolEntity).where(ProtocolEntity.name == name))
        entity = result.scalars().first()
        if not entity:
            return False
        await self._session.delete(entity)
        await self._event_bus.publish(METADATA_UPDATED, {"entity_type": "protocol", "action": "deleted", "entity_id": entity.id})
        return True

    # ── ProcessorTypes ────────────────────────────────────────────────────────

    async def list_processor_types(self) -> List[ProcessorTypeResponse]:
        result = await self._session.execute(select(ProcessorTypeEntity))
        return [self._processor_tx.to_model(e) for e in result.scalars().all()]

    async def get_processor_type(self, name: str) -> Optional[ProcessorTypeResponse]:
        result = await self._session.execute(select(ProcessorTypeEntity).where(ProcessorTypeEntity.name == name))
        return self._processor_tx.to_model(result.scalars().first())

    async def create_processor_type(self, model: ProcessorTypeModel) -> ProcessorTypeResponse:
        entity = ProcessorTypeEntity(**model.model_dump())
        self._session.add(entity)
        await self._session.flush()
        await self._event_bus.publish(METADATA_UPDATED, {"entity_type": "processor_type", "action": "created", "entity_id": entity.id})
        return self._processor_tx.to_model(entity)

    async def update_processor_type(self, name: str, model: ProcessorTypeModel) -> Optional[ProcessorTypeResponse]:
        result = await self._session.execute(select(ProcessorTypeEntity).where(ProcessorTypeEntity.name == name))
        entity = result.scalars().first()
        if not entity:
            return None
        for k, v in model.model_dump().items():
            setattr(entity, k, v)
        await self._session.flush()
        await self._event_bus.publish(METADATA_UPDATED, {"entity_type": "processor_type", "action": "updated", "entity_id": entity.id})
        return self._processor_tx.to_model(entity)

    async def delete_processor_type(self, name: str) -> bool:
        result = await self._session.execute(select(ProcessorTypeEntity).where(ProcessorTypeEntity.name == name))
        entity = result.scalars().first()
        if not entity:
            return False
        await self._session.delete(entity)
        await self._event_bus.publish(METADATA_UPDATED, {"entity_type": "processor_type", "action": "deleted", "entity_id": entity.id})
        return True

    # ── Channels ──────────────────────────────────────────────────────────────

    async def list_channels(self) -> List[ChannelResponse]:
        result = await self._session.execute(select(ChannelEntity))
        return [self._channel_tx.to_model(e) for e in result.scalars().all()]

    async def get_channel(self, name: str) -> Optional[ChannelResponse]:
        result = await self._session.execute(select(ChannelEntity).where(ChannelEntity.name == name))
        return self._channel_tx.to_model(result.scalars().first())

    async def create_channel(self, model: ChannelModel) -> ChannelResponse:
        entity = ChannelEntity(**model.model_dump())
        self._session.add(entity)
        await self._session.flush()
        action = "started" if entity.enabled else "created"
        await self._event_bus.publish(CHANNEL_UPDATED, {"channel_id": entity.id, "channel_name": entity.name, "action": action})
        return self._channel_tx.to_model(entity)

    async def update_channel(self, name: str, model: ChannelModel) -> Optional[ChannelResponse]:
        result = await self._session.execute(select(ChannelEntity).where(ChannelEntity.name == name))
        entity = result.scalars().first()
        if not entity:
            return None
        was_enabled = entity.enabled
        for k, v in model.model_dump().items():
            setattr(entity, k, v)
        await self._session.flush()
        action = "started" if entity.enabled and not was_enabled else \
                 "stopped" if not entity.enabled and was_enabled else "updated"
        await self._event_bus.publish(CHANNEL_UPDATED, {"channel_id": entity.id, "channel_name": entity.name, "action": action})
        return self._channel_tx.to_model(entity)

    async def delete_channel(self, name: str) -> bool:
        result = await self._session.execute(select(ChannelEntity).where(ChannelEntity.name == name))
        entity = result.scalars().first()
        if not entity:
            return False
        await self._event_bus.publish(CHANNEL_UPDATED, {"channel_id": entity.id, "channel_name": entity.name, "action": "deleted"})
        await self._session.delete(entity)
        return True

    # ── Prototypes ────────────────────────────────────────────────────────────

    async def list_prototypes(self) -> List[PrototypeResponse]:
        result = await self._session.execute(
            select(PrototypeEntity).options(selectinload(PrototypeEntity.tags).selectinload(TagEntity.alarms),
                                            selectinload(PrototypeEntity.tags).selectinload(TagEntity.deadband))
        )
        return [self._prototype_tx.to_model(e) for e in result.scalars().all()]

    async def get_prototype(self, name: str) -> Optional[PrototypeResponse]:
        result = await self._session.execute(
            select(PrototypeEntity).where(PrototypeEntity.name == name)
            .options(selectinload(PrototypeEntity.tags).selectinload(TagEntity.alarms),
                     selectinload(PrototypeEntity.tags).selectinload(TagEntity.deadband))
        )
        return self._prototype_tx.to_model(result.scalars().first())

    async def create_prototype(self, model: PrototypeModel) -> PrototypeResponse:
        entity = PrototypeEntity(**model.model_dump())
        entity.tags = []  # initialize relationship — prevents async lazy-load on return
        self._session.add(entity)
        await self._session.flush()
        await self._event_bus.publish(METADATA_UPDATED, {"entity_type": "prototype", "action": "created", "entity_id": entity.id})
        return self._prototype_tx.to_model(entity)

    async def update_prototype(self, name: str, model: PrototypeModel) -> Optional[PrototypeResponse]:
        result = await self._session.execute(select(PrototypeEntity).where(PrototypeEntity.name == name))
        entity = result.scalars().first()
        if not entity:
            return None
        for k, v in model.model_dump().items():
            setattr(entity, k, v)
        await self._session.flush()
        await self._event_bus.publish(METADATA_UPDATED, {"entity_type": "prototype", "action": "updated", "entity_id": entity.id})
        return self._prototype_tx.to_model(entity)

    async def delete_prototype(self, name: str) -> bool:
        result = await self._session.execute(select(PrototypeEntity).where(PrototypeEntity.name == name))
        entity = result.scalars().first()
        if not entity:
            return False
        await self._session.delete(entity)
        await self._event_bus.publish(METADATA_UPDATED, {"entity_type": "prototype", "action": "deleted", "entity_id": entity.id})
        return True

    # ── Sources ───────────────────────────────────────────────────────────────

    async def list_sources(self) -> List[SourceResponse]:
        result = await self._session.execute(
            select(SourceEntity).options(selectinload(SourceEntity.tags).selectinload(TagEntity.alarms),
                                         selectinload(SourceEntity.tags).selectinload(TagEntity.deadband))
        )
        return [self._source_tx.to_model(e) for e in result.scalars().all()]

    async def get_source(self, name: str) -> Optional[SourceResponse]:
        result = await self._session.execute(
            select(SourceEntity).where(SourceEntity.name == name)
            .options(selectinload(SourceEntity.tags).selectinload(TagEntity.alarms),
                     selectinload(SourceEntity.tags).selectinload(TagEntity.deadband))
        )
        return self._source_tx.to_model(result.scalars().first())

    async def get_source_entity(self, name: str) -> Optional[SourceEntity]:
        result = await self._session.execute(
            select(SourceEntity).where(SourceEntity.name == name)
            .options(selectinload(SourceEntity.tags).selectinload(TagEntity.alarms),
                     selectinload(SourceEntity.tags).selectinload(TagEntity.deadband))
        )
        return result.scalars().first()

    async def create_source(self, model: SourceModel) -> SourceResponse:
        entity = SourceEntity(**model.model_dump())
        entity.tags = []  # initialize relationship — prevents async lazy-load on return
        self._session.add(entity)
        await self._session.flush()
        await self._event_bus.publish(METADATA_UPDATED, {"entity_type": "source", "action": "created", "entity_id": entity.id})
        if entity.enabled:
            await self._event_bus.publish(SCHEDULE_UPDATED, {"source_id": entity.id, "source_name": entity.name})
        return self._source_tx.to_model(entity)

    async def update_source(self, name: str, model: SourceModel) -> Optional[SourceResponse]:
        result = await self._session.execute(select(SourceEntity).where(SourceEntity.name == name))
        entity = result.scalars().first()
        if not entity:
            return None
        for k, v in model.model_dump().items():
            setattr(entity, k, v)
        await self._session.flush()
        await self._event_bus.publish(METADATA_UPDATED, {"entity_type": "source", "action": "updated", "entity_id": entity.id})
        await self._event_bus.publish(SCHEDULE_UPDATED, {"source_id": entity.id, "source_name": entity.name})
        return self._source_tx.to_model(entity)

    async def delete_source(self, name: str) -> bool:
        result = await self._session.execute(select(SourceEntity).where(SourceEntity.name == name))
        entity = result.scalars().first()
        if not entity:
            return False
        await self._event_bus.publish(METADATA_UPDATED, {"entity_type": "source", "action": "deleted", "entity_id": entity.id})
        await self._session.delete(entity)
        return True

    # ── Tags ──────────────────────────────────────────────────────────────────

    async def list_tags(self, source_name: str) -> List[TagResponse]:
        source = await self.get_source_entity(source_name)
        if not source:
            return []
        return self._tag_tx.to_models(source.tags or [])

    async def get_tag(self, source_name: str, tag_name: str) -> Optional[TagResponse]:
        source = await self.get_source_entity(source_name)
        if not source:
            return None
        tag = next((t for t in (source.tags or []) if t.name == tag_name), None)
        return self._tag_tx.to_model(tag)

    async def create_tag(self, source_name: str, model: TagModel) -> Optional[TagResponse]:
        source = await self.get_source_entity(source_name)
        if not source:
            return None
        entity = TagEntity(**model.model_dump(), source_id=source.id)
        entity.alarms = []   # initialize relationships — prevents async lazy-load on return
        entity.deadband = None
        self._session.add(entity)
        await self._session.flush()
        entity.spb_alias = entity.id  # id IS the spb_alias
        await self._session.flush()
        await self._event_bus.publish(METADATA_UPDATED, {"entity_type": "tag", "action": "created",
                                                          "entity_id": str(entity.id), "source_name": source_name})
        if source.enabled and source.channel:
            await self._event_bus.publish(SCHEDULE_UPDATED, {"source_id": source.id, "source_name": source.name})
        return self._tag_tx.to_model(entity)

    async def delete_tag(self, source_name: str, tag_name: str) -> bool:
        source = await self.get_source_entity(source_name)
        if not source:
            return False
        tag = next((t for t in (source.tags or []) if t.name == tag_name), None)
        if not tag:
            return False
        await self._session.delete(tag)
        await self._event_bus.publish(METADATA_UPDATED, {"entity_type": "tag", "action": "deleted",
                                                          "entity_id": str(tag.id), "source_name": source_name})
        return True

    # ── Alarms ────────────────────────────────────────────────────────────────

    async def create_alarm(self, source_name: str, tag_name: str, model: AlarmModel) -> Optional[AlarmResponse]:
        source = await self.get_source_entity(source_name)
        if not source:
            return None
        tag = next((t for t in (source.tags or []) if t.name == tag_name), None)
        if not tag:
            return None
        entity = AlarmEntity(**model.model_dump(), tag_id=tag.key, source=source_name, tag=tag_name)
        self._session.add(entity)
        await self._session.flush()
        await self._event_bus.publish(METADATA_UPDATED, {"entity_type": "alarm", "action": "created", "entity_id": entity.id})
        return self._alarm_tx.to_model(entity)

    async def delete_alarm(self, alarm_id: str) -> bool:
        result = await self._session.execute(select(AlarmEntity).where(AlarmEntity.id == alarm_id))
        entity = result.scalars().first()
        if not entity:
            return False
        await self._session.delete(entity)
        await self._event_bus.publish(METADATA_UPDATED, {"entity_type": "alarm", "action": "deleted", "entity_id": alarm_id})
        return True

    # ── Deadbands ─────────────────────────────────────────────────────────────

    async def set_deadband(self, source_name: str, tag_name: str, model: DeadbandModel) -> Optional[DeadbandResponse]:
        source = await self.get_source_entity(source_name)
        if not source:
            return None
        tag = next((t for t in (source.tags or []) if t.name == tag_name), None)
        if not tag:
            return None
        # Replace existing deadband
        if tag.deadband:
            await self._session.delete(tag.deadband)
            await self._session.flush()
        entity = DeadbandEntity(**model.model_dump(), tag_id=tag.key)
        self._session.add(entity)
        await self._session.flush()
        await self._event_bus.publish(METADATA_UPDATED, {"entity_type": "deadband", "action": "updated",
                                                          "entity_id": entity.id, "source_name": source_name})
        return self._deadband_tx.to_model(entity)

    async def delete_deadband(self, source_name: str, tag_name: str) -> bool:
        source = await self.get_source_entity(source_name)
        if not source:
            return False
        tag = next((t for t in (source.tags or []) if t.name == tag_name), None)
        if not tag or not tag.deadband:
            return False
        await self._session.delete(tag.deadband)
        await self._event_bus.publish(METADATA_UPDATED, {"entity_type": "deadband", "action": "deleted",
                                                          "entity_id": tag.deadband.id})
        return True
