import asyncio
import pytest
from app.core.events import EventBus, DATA_COLLECTED


@pytest.mark.asyncio
async def test_subscribe_and_publish():
    bus = EventBus()
    received = []

    async def handler(payload: dict):
        received.append(payload)

    bus.subscribe(DATA_COLLECTED, handler)
    await bus.publish(DATA_COLLECTED, {"source_name": "TEST"})
    await asyncio.sleep(0.05)  # let create_task run

    assert len(received) == 1
    assert received[0]["source_name"] == "TEST"


@pytest.mark.asyncio
async def test_multiple_subscribers():
    bus = EventBus()
    results = []

    async def handler_a(payload): results.append("A")
    async def handler_b(payload): results.append("B")

    bus.subscribe(DATA_COLLECTED, handler_a)
    bus.subscribe(DATA_COLLECTED, handler_b)
    await bus.publish(DATA_COLLECTED, {})
    await asyncio.sleep(0.05)

    assert set(results) == {"A", "B"}


@pytest.mark.asyncio
async def test_no_subscribers():
    bus = EventBus()
    # Should not raise
    await bus.publish(DATA_COLLECTED, {"test": True})
