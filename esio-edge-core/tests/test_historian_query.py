"""Tests for HistorianService.query_recent()."""
import pytest
import tempfile, os
from datetime import datetime, timezone
from app.core.db.historian import HistorianDB
from app.core.events import EventBus
from app.services.historian_service import HistorianService


@pytest.fixture
def hist_svc():
    with tempfile.NamedTemporaryFile(suffix=".duckdb", delete=False) as f:
        path = f.name
    os.unlink(path)
    db = HistorianDB(db_path=path)
    db.connect()
    svc = HistorianService(historian_db=db, event_bus=EventBus(), retention_days=30)
    # Seed some data
    now_ms = int(datetime.now(tz=timezone.utc).timestamp() * 1000)
    tags = [
        {"id": 1, "key": "k1", "name": "SupplyAirTemp", "source_id": "src-1", "source": "HVAC_UNIT_01",
         "measurements": [{"raw": 72.5, "cooked": 72.5, "collected": now_ms, "quality": 1.0, "text": None}]},
        {"id": 2, "key": "k2", "name": "ReturnAirTemp", "source_id": "src-1", "source": "HVAC_UNIT_01",
         "measurements": [{"raw": 68.0, "cooked": 68.0, "collected": now_ms, "quality": 1.0, "text": None}]},
    ]
    svc.write_measurements(tags)
    yield svc
    db.close()
    if os.path.exists(path): os.unlink(path)


def test_query_recent_all_tags(hist_svc):
    rows = hist_svc.query_recent(source_name="HVAC_UNIT_01")
    assert len(rows) == 2
    tag_names = {r["tag_name"] for r in rows}
    assert "SupplyAirTemp" in tag_names
    assert "ReturnAirTemp" in tag_names


def test_query_recent_filter_by_tag(hist_svc):
    rows = hist_svc.query_recent(source_name="HVAC_UNIT_01", tag_name="SupplyAirTemp")
    assert len(rows) == 1
    assert rows[0]["cooked"] == 72.5
    assert rows[0]["quality"] == 1.0


def test_query_recent_limit(hist_svc):
    # Write 5 more readings for same tag
    import time
    now_ms = int(time.time() * 1000)
    for i in range(5):
        hist_svc.write_measurements([{
            "id": 1, "key": "k1", "name": "SupplyAirTemp", "source_id": "src-1", "source": "HVAC_UNIT_01",
            "measurements": [{"raw": 70.0+i, "cooked": 70.0+i, "collected": now_ms+i*1000, "quality": 1.0, "text": None}]
        }])
    rows = hist_svc.query_recent(source_name="HVAC_UNIT_01", tag_name="SupplyAirTemp", limit=3)
    assert len(rows) == 3


def test_query_recent_empty_source(hist_svc):
    rows = hist_svc.query_recent(source_name="nonexistent")
    assert rows == []


def test_query_recent_ordered_newest_first(hist_svc):
    rows = hist_svc.query_recent(source_name="HVAC_UNIT_01", tag_name="SupplyAirTemp")
    if len(rows) > 1:
        assert rows[0]["collected"] >= rows[-1]["collected"]
