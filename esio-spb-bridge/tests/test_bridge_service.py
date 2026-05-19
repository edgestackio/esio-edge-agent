import pytest
from unittest.mock import MagicMock, patch
from app.core.db.pending_store import PendingStore
from app.core.spb.spb_builder import SpBBuilder
from app.services.pending_service import PendingService
from app.services.bridge_service import BridgeService
import tempfile, os


@pytest.fixture
def store():
    with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as f:
        path = f.name
    os.unlink(path)
    s = PendingStore(db_path=path)
    s.connect()
    yield s
    s.close()
    if os.path.exists(path):
        os.unlink(path)


@pytest.fixture
def bridge(store):
    builder = SpBBuilder(group_id="TestGroup", node_id="TestNode")
    pending = PendingService(store=store, builder=builder)
    return BridgeService(pending_service=pending), store


def test_accept_publish_queues_ddata(bridge):
    svc, store = bridge
    tags = [{"name": "SupplyAirTemp", "id": 1, "spb_alias": 1, "type": "32float",
              "measurements": [{"cooked": 72.4}]}]
    svc.accept_publish("src-1", "HVAC_UNIT_01", tags)
    assert store.count() == 1
    batch = store.peek_batch()
    assert batch[0].msg_type == "DDATA"


def test_accept_node_birth_queues_nbirth(bridge):
    svc, store = bridge
    sources = [{"name": "HVAC_UNIT_01", "tags": [
        {"name": "Temp", "id": 1, "spb_alias": 1, "type": "32float", "default_value": "70.0"}
    ]}]
    svc.accept_node_birth(sources)
    assert store.count() == 1
    assert store.peek_batch()[0].msg_type == "NBIRTH"


def test_accept_device_death_queues_ddeath(bridge):
    svc, store = bridge
    svc.accept_device_death("HVAC_UNIT_01")
    assert store.count() == 1
    assert store.peek_batch()[0].msg_type == "DDEATH"


def test_spb_builder_topics():
    builder = SpBBuilder(group_id="EdgeStack", node_id="edge-001")
    # NBIRTH topic
    sources = [{"name": "DEV1", "tags": []}]
    topic, payload = builder.nbirth(sources)
    assert "NBIRTH" in topic
    assert len(payload) > 0
    # DDEATH topic
    topic, payload = builder.ddeath("DEV1")
    assert "DDEATH" in topic
    assert "DEV1" in topic
