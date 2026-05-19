import pytest
import pytest_asyncio
from unittest.mock import AsyncMock, MagicMock, patch
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from sqlalchemy.orm import sessionmaker
from sqlmodel import SQLModel

from app.core.events import EventBus
from app.models.entity_models import NodeSettings
from app.services.settings_service import SettingsService


@pytest_asyncio.fixture
async def session():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(SQLModel.metadata.create_all)
    async_session = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    async with async_session() as s:
        yield s
    await engine.dispose()


@pytest.mark.asyncio
async def test_bootstrap_creates_settings(session):
    bus = EventBus()
    svc = SettingsService(session=session, event_bus=bus)
    with patch("app.services.settings_service.get_settings") as mock_settings:
        mock_settings.return_value = MagicMock(
            spb_mqtt_host="testhost", spb_mqtt_port=1883,
            spb_mqtt_auth_strategy="none", zmq_proxy_host="localhost",
            zmq_proxy_port=5555, historian_retention_days=30,
        )
        result = await svc.bootstrap()
    assert result.spb_mqtt_host == "testhost"
    assert result.id == 1


@pytest.mark.asyncio
async def test_bootstrap_idempotent(session):
    bus = EventBus()
    svc = SettingsService(session=session, event_bus=bus)
    with patch("app.services.settings_service.get_settings") as mock_settings:
        mock_settings.return_value = MagicMock(
            spb_mqtt_host="first", spb_mqtt_port=1883,
            spb_mqtt_auth_strategy="none", zmq_proxy_host="localhost",
            zmq_proxy_port=5555, historian_retention_days=30,
        )
        await svc.bootstrap()
        # Second call should return existing
        mock_settings.return_value.spb_mqtt_host = "second"
        result = await svc.bootstrap()
    assert result.spb_mqtt_host == "first"


@pytest.mark.asyncio
async def test_update_publishes_event(session):
    bus = EventBus()
    svc = SettingsService(session=session, event_bus=bus)
    published = []

    async def capture(payload):
        published.append(payload)

    bus.subscribe("SETTINGS_UPDATED", capture)

    with patch("app.services.settings_service.get_settings") as mock_settings:
        mock_settings.return_value = MagicMock(
            spb_mqtt_host="localhost", spb_mqtt_port=1883,
            spb_mqtt_auth_strategy="none", zmq_proxy_host="localhost",
            zmq_proxy_port=5555, historian_retention_days=30,
        )
        await svc.bootstrap()
        from app.models.view_models import NodeSettingsUpdate
        await svc.update(NodeSettingsUpdate(historian_retention_days=60))

    import asyncio; await asyncio.sleep(0.05)
    assert any("historian_retention_days" in p.get("changed_keys", []) for p in published)
