import pytest
import tempfile
import os
from app.core.db.pending_store import PendingStore


@pytest.fixture
def store():
    with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as f:
        path = f.name
    os.unlink(path)  # let PendingStore create it fresh
    s = PendingStore(db_path=path)
    s.connect()
    yield s
    s.close()
    if os.path.exists(path):
        os.unlink(path)


def test_append_and_peek(store):
    store.append("NBIRTH", "spBv1.0/g/NBIRTH/n", b"payload1")
    store.append("DDATA", "spBv1.0/g/DDATA/n/d", b"payload2")
    batch = store.peek_batch(limit=10)
    assert len(batch) == 2
    assert batch[0].msg_type == "NBIRTH"
    assert batch[1].msg_type == "DDATA"


def test_fifo_ordering(store):
    for i in range(5):
        store.append("NDATA", f"topic/{i}", f"payload{i}".encode())
    batch = store.peek_batch(limit=10)
    seqs = [m.sequence for m in batch]
    assert seqs == sorted(seqs), "Messages must be in FIFO (sequence ASC) order"


def test_delete_after_ack(store):
    msg = store.append("NBIRTH", "topic", b"data")
    assert store.count() == 1
    store.delete(msg.id)
    assert store.count() == 0


def test_sequence_monotonic(store):
    m1 = store.append("NBIRTH", "t", b"a")
    m2 = store.append("NDATA", "t", b"b")
    m3 = store.append("DDATA", "t", b"c")
    assert m1.sequence < m2.sequence < m3.sequence


def test_nbirth_before_data(store):
    """NBIRTH must always be queued before DATA messages."""
    store.append("NBIRTH", "nbirth/topic", b"birth")
    store.append("DDATA", "ddata/topic", b"data1")
    store.append("DDATA", "ddata/topic", b"data2")
    batch = store.peek_batch(limit=10)
    assert batch[0].msg_type == "NBIRTH"
    assert batch[1].msg_type == "DDATA"
    assert batch[2].msg_type == "DDATA"
