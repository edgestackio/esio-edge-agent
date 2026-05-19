"""Tests for formatter output (smoke tests — verify no exceptions)."""
import pytest
from rich.console import Console
from io import StringIO


def make_console():
    buf = StringIO()
    return Console(file=buf, highlight=False), buf


def test_print_pull_with_data():
    import formatter
    data = {
        "source": "HVAC_UNIT_01", "channel": "HVAC_MOCK_CH",
        "tag_count": 2, "measurement_count": 2, "written_to_historian": False,
        "tags": [
            {"name": "SupplyAirTemp", "engunit": "F", "errors": [],
             "measurements": [{"cooked": 72.5, "quality": 1.0}]},
            {"name": "CompressorOn", "engunit": None, "errors": [],
             "measurements": [{"cooked": 1.0, "quality": 1.0}]},
        ],
    }
    # Should not raise
    formatter._print_pull(data)


def test_print_historian_empty():
    import formatter
    data = {"source": "TEST", "tag": "Temp", "count": 0, "entries": []}
    formatter._print_historian(data, {"args": {"source": "TEST", "tag": "Temp"}})


def test_print_historian_with_entries():
    import formatter
    data = {
        "source": "TEST", "count": 2, "entries": [
            {"tag_name": "SupplyAirTemp", "collected": "2026-05-19T15:00:00",
             "cooked": 72.5, "raw": 72.5, "quality": 1.0},
        ]
    }
    formatter._print_historian(data, {"args": {}})


def test_print_result_not_found():
    import formatter
    formatter.print_result(
        {"domain": "config", "action": "show"},
        {"status": 404, "data": {"detail": "Not found"}}
    )


def test_print_result_list():
    import formatter
    formatter.print_result(
        {"domain": "config", "action": "list"},
        {"status": 200, "data": [{"name": "HVAC_UNIT_01", "enabled": True}]}
    )
