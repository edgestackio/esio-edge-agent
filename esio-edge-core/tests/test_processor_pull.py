"""Tests for processor pull endpoint and service method."""
import pytest
from contextlib import asynccontextmanager
from unittest.mock import AsyncMock, MagicMock, patch
from app.models.view_models import PullRequest


def make_mock_factory(mock_session):
    """Returns a mock db_factory whose session_factory() yields mock_session."""
    factory = MagicMock()

    @asynccontextmanager
    async def _session_ctx():
        yield mock_session

    factory.session_factory = _session_ctx
    return factory


@pytest.mark.asyncio
async def test_pull_fires_data_collected():
    """pull() should fire DATA_COLLECTED after reading."""
    from app.services.processor_service import ProcessorService
    from app.core.events import EventBus, DATA_COLLECTED

    bus = EventBus()
    published = []
    async def capture(payload): published.append(payload)
    bus.subscribe(DATA_COLLECTED, capture)

    mock_session = AsyncMock()

    # Mock source entity
    from app.models.entity_models import SourceEntity, TagEntity
    source = MagicMock(spec=SourceEntity)
    source.id = "src-1"
    source.name = "TEST_SOURCE"
    source.channel = "TEST_CH"
    source.enabled = True
    source.tags = []

    mock_session.execute = AsyncMock(
        return_value=MagicMock(scalars=MagicMock(
            return_value=MagicMock(first=MagicMock(return_value=source))
        ))
    )

    mock_delegate = MagicMock()
    mock_delegate.processor.read = MagicMock(return_value=[])

    mock_plist = MagicMock()
    mock_plist.get.return_value = mock_delegate

    mock_factory = make_mock_factory(mock_session)
    svc = ProcessorService(processor_list=mock_plist, event_bus=bus, db_factory=mock_factory)
    result = await svc.pull("TEST_SOURCE", save=True)

    import asyncio; await asyncio.sleep(0.05)
    assert len(published) == 1
    assert published[0]["source_name"] == "TEST_SOURCE"
    assert result["source_name"] == "TEST_SOURCE"


@pytest.mark.asyncio
async def test_pull_raises_for_missing_source():
    from app.services.processor_service import ProcessorService
    from app.core.events import EventBus

    mock_session = AsyncMock()
    mock_session.execute = AsyncMock(
        return_value=MagicMock(scalars=MagicMock(
            return_value=MagicMock(first=MagicMock(return_value=None))
        ))
    )
    mock_factory = make_mock_factory(mock_session)
    svc = ProcessorService(processor_list=MagicMock(), event_bus=EventBus(), db_factory=mock_factory)

    with pytest.raises(ValueError, match="not found"):
        await svc.pull("MISSING_SOURCE")


@pytest.mark.asyncio
async def test_pull_raises_for_no_delegate():
    from app.services.processor_service import ProcessorService
    from app.core.events import EventBus
    from app.models.entity_models import SourceEntity

    source = MagicMock(spec=SourceEntity)
    source.id = "s1"; source.name = "S"; source.channel = "CH"
    source.enabled = True; source.tags = []

    mock_session = AsyncMock()
    mock_session.execute = AsyncMock(
        return_value=MagicMock(scalars=MagicMock(
            return_value=MagicMock(first=MagicMock(return_value=source))
        ))
    )
    mock_plist = MagicMock()
    mock_plist.get.return_value = None   # no active delegate

    mock_factory = make_mock_factory(mock_session)
    svc = ProcessorService(processor_list=mock_plist, event_bus=EventBus(), db_factory=mock_factory)
    with pytest.raises(ValueError, match="No active processor"):
        await svc.pull("S")


@pytest.mark.asyncio
async def test_pull_without_save_does_not_write_historian():
    """pull(save=False) should NOT fire DATA_COLLECTED."""
    from app.services.processor_service import ProcessorService
    from app.core.events import EventBus, DATA_COLLECTED
    from app.models.entity_models import SourceEntity

    bus = EventBus()
    published = []
    async def capture(payload): published.append(payload)
    bus.subscribe(DATA_COLLECTED, capture)

    source = MagicMock(spec=SourceEntity)
    source.id = "src-1"; source.name = "S"; source.channel = "CH"
    source.enabled = True; source.tags = []

    mock_session = AsyncMock()
    mock_session.execute = AsyncMock(
        return_value=MagicMock(scalars=MagicMock(
            return_value=MagicMock(first=MagicMock(return_value=source))
        ))
    )
    mock_delegate = MagicMock()
    mock_delegate.processor.read = MagicMock(return_value=[])
    mock_plist = MagicMock()
    mock_plist.get.return_value = mock_delegate

    mock_factory = make_mock_factory(mock_session)
    svc = ProcessorService(processor_list=mock_plist, event_bus=bus, db_factory=mock_factory)
    result = await svc.pull("S", save=False)

    import asyncio; await asyncio.sleep(0.05)
    assert published == [], "DATA_COLLECTED should not fire when save=False"
    assert result["saved"] is False


@pytest.mark.asyncio
async def test_pull_with_save_writes_historian():
    """pull(save=True) MUST fire DATA_COLLECTED."""
    from app.services.processor_service import ProcessorService
    from app.core.events import EventBus, DATA_COLLECTED
    from app.models.entity_models import SourceEntity

    bus = EventBus()
    published = []
    async def capture(payload): published.append(payload)
    bus.subscribe(DATA_COLLECTED, capture)

    source = MagicMock(spec=SourceEntity)
    source.id = "src-2"; source.name = "S2"; source.channel = "CH"
    source.enabled = True; source.tags = []

    mock_session = AsyncMock()
    mock_session.execute = AsyncMock(
        return_value=MagicMock(scalars=MagicMock(
            return_value=MagicMock(first=MagicMock(return_value=source))
        ))
    )
    mock_delegate = MagicMock()
    mock_delegate.processor.read = MagicMock(return_value=[])
    mock_plist = MagicMock()
    mock_plist.get.return_value = mock_delegate

    mock_factory = make_mock_factory(mock_session)
    svc = ProcessorService(processor_list=mock_plist, event_bus=bus, db_factory=mock_factory)
    result = await svc.pull("S2", save=True)

    import asyncio; await asyncio.sleep(0.05)
    assert len(published) == 1
    assert result["saved"] is True
