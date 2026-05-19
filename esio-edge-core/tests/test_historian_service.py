import pytest
import tempfile
import os
from datetime import datetime, timezone

from app.core.db.historian import HistorianDB
from app.core.events import EventBus
from app.services.historian_service import HistorianService


@pytest.fixture
def historian_db():
    # Generate a temp path without creating the file — DuckDB must create it fresh
    with tempfile.NamedTemporaryFile(suffix=".duckdb", delete=True) as f:
        path = f.name
    db = HistorianDB(db_path=path)
    db.connect()
    yield db
    db.close()
    if os.path.exists(path):
        os.unlink(path)


def test_write_and_read_measurements(historian_db):
    bus = EventBus()
    svc = HistorianService(historian_db=historian_db, event_bus=bus, retention_days=30)

    now_ms = int(datetime.now(tz=timezone.utc).timestamp() * 1000)
    tags = [{
        "id": 1, "key": "abc-123", "name": "TestTag",
        "source_id": "src-1",
        "measurements": [{"raw": 42.0, "cooked": 42.0, "collected": now_ms, "quality": 1.0, "text": None}],
    }]
    svc.write_measurements(tags)

    result = historian_db.conn.execute(
        "SELECT cooked FROM measurements WHERE tag_name = 'TestTag'"
    ).fetchone()
    assert result is not None
    assert result[0] == 42.0


def test_get_latest_value(historian_db):
    bus = EventBus()
    svc = HistorianService(historian_db=historian_db, event_bus=bus)

    now_ms = int(datetime.now(tz=timezone.utc).timestamp() * 1000)
    tags = [{
        "id": 2, "key": "xyz", "name": "Tag2", "source_id": "src-2",
        "measurements": [{"raw": 99.9, "cooked": 99.9, "collected": now_ms, "quality": 1.0, "text": None}],
    }]
    svc.write_measurements(tags)

    latest = svc.get_latest_value("src-2", "2")
    assert latest is not None
    assert latest["cooked"] == 99.9


def test_retention_sweep(historian_db):
    bus = EventBus()
    svc = HistorianService(historian_db=historian_db, event_bus=bus, retention_days=1)

    # Insert an old record
    historian_db.conn.execute(
        "INSERT INTO measurements (source_id, source_name, tag_id, tag_name, collected, cooked, quality) "
        "VALUES ('s1', 'src-1', 't1', 'old_tag', TIMESTAMPTZ '2000-01-01 00:00:00+00', 1.0, 1.0)"
    )
    deleted = svc.run_retention_sweep()
    assert deleted >= 1
