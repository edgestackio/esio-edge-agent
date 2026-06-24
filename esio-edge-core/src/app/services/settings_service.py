"""
SettingsService — NodeSettings singleton CRUD with bootstrap logic.

Bootstrap rule: if no NodeSettings row exists, create one from env var defaults.
After first boot, env vars are ignored — SQLite is authoritative.
"""
from typing import Optional
from sqlalchemy.ext.asyncio import AsyncSession
from sqlmodel import select

from app.core.config import get_settings
from app.core.events import EventBus, SETTINGS_UPDATED
from app.models.entity_models import NodeSettings
from app.models.view_models import NodeSettingsResponse, NodeSettingsUpdate
from app.models.transformers.entity_transformers import NodeSettingsTransformer
from app.core.helpers.logging_helpers import get_logger

log = get_logger(__name__)


class SettingsService:
    def __init__(self, session: AsyncSession, event_bus: EventBus):
        self._session = session
        self._event_bus = event_bus
        self._transformer = NodeSettingsTransformer()

    async def bootstrap(self) -> NodeSettings:
        """Create NodeSettings from env vars if no row exists. Called at startup."""
        result = await self._session.execute(select(NodeSettings).where(NodeSettings.id == 1))
        existing = result.scalars().first()
        if existing:
            log.info("NodeSettings already exists, using persisted values")
            return existing

        s = get_settings()
        settings = NodeSettings(
            id=1,
            spb_mqtt_host=s.spb_mqtt_host,
            spb_mqtt_port=s.spb_mqtt_port,
            spb_mqtt_auth_strategy=s.spb_mqtt_auth_strategy,
            zmq_proxy_host=s.zmq_proxy_host,
            zmq_proxy_port=s.zmq_proxy_port,
            historian_retention_days=s.historian_retention_days,
            spb_group_id=s.spb_group_id,
        )
        self._session.add(settings)
        await self._session.flush()
        log.info("NodeSettings bootstrapped from env vars")
        return settings

    async def get(self) -> Optional[NodeSettingsResponse]:
        result = await self._session.execute(select(NodeSettings).where(NodeSettings.id == 1))
        entity = result.scalars().first()
        return self._transformer.to_model(entity)

    async def update(self, model: NodeSettingsUpdate) -> Optional[NodeSettingsResponse]:
        result = await self._session.execute(select(NodeSettings).where(NodeSettings.id == 1))
        entity = result.scalars().first()
        if not entity:
            return None

        changed_keys = []
        for field, value in model.model_dump(exclude_none=True).items():
            if getattr(entity, field, None) != value:
                setattr(entity, field, value)
                changed_keys.append(field)

        await self._session.flush()

        if changed_keys:
            await self._event_bus.publish(SETTINGS_UPDATED, {"changed_keys": changed_keys})
            log.info("NodeSettings updated", changed_keys=changed_keys)

        return self._transformer.to_model(entity)

    async def get_entity(self) -> Optional[NodeSettings]:
        result = await self._session.execute(select(NodeSettings).where(NodeSettings.id == 1))
        return result.scalars().first()

    async def reset_commissioning(self) -> None:
        """Clear all cloud-assigned commissioning fields, returning to factory state.

        Does NOT modify operator-configured settings (MQTT host/port/auth, ZMQ proxy,
        historian retention). Only erases device identity and registration state.
        """
        result = await self._session.execute(select(NodeSettings).where(NodeSettings.id == 1))
        entity = result.scalars().first()
        if not entity:
            return

        entity.curve_public_key = ""
        entity.broker_key = None
        entity.spb_node_id = None
        entity.unit_id = None
        entity.registration_state = "unregistered"
        entity.registered_at = None
        entity.claimed_at = None
        await self._session.flush()
        await self._event_bus.publish(SETTINGS_UPDATED, {"changed_keys": ["registration_state"]})
        log.info("NodeSettings commissioning fields cleared")
