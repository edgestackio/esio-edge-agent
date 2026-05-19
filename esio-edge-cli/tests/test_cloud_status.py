"""Tests for cloud status command parsing and formatting."""
import pytest
from commands import parse, HELP_TEXT


def test_parse_cloud_status():
    cmd = parse("cloud status")
    assert cmd["type"] == "http"
    assert cmd["domain"] == "cloud"
    assert cmd["action"] == "status"


def test_parse_cloud_help():
    cmd = parse("cloud status -?")
    assert cmd["type"] == "help"
    assert cmd["topic"] == "cloud.status"


def test_parse_cloud_alone():
    cmd = parse("cloud")
    assert cmd["type"] == "help"
    assert cmd["topic"] == "cloud"


def test_parse_cloud_dash_help():
    cmd = parse("cloud -?")
    assert cmd["type"] == "help"
    assert cmd["topic"] == "cloud"


def test_cloud_help_text_exists():
    assert "cloud" in HELP_TEXT
    assert "cloud.status" in HELP_TEXT


def test_fmt_age():
    from formatter import _fmt_age
    assert _fmt_age(None) == "—"
    assert _fmt_age(0) == "0s ago"
    assert _fmt_age(45) == "45s ago"
    assert _fmt_age(90) == "1m 30s ago"
    assert _fmt_age(3742) == "1h 2m ago"


def test_print_cloud_status_no_error(capsys):
    from formatter import _print_cloud_status
    _print_cloud_status({
        "data_plane": {
            "mqtt_connected": True,
            "pending_count": 0,
            "pending_by_type": {},
            "oldest_pending_age_seconds": None,
        },
        "control_plane": {
            "zmq_connected": True,
            "registration_state": "claimed",
            "last_heartbeat_seconds_ago": 15,
        },
    })
    # Should not raise


def test_print_cloud_status_with_pending(capsys):
    from formatter import _print_cloud_status
    _print_cloud_status({
        "data_plane": {
            "mqtt_connected": False,
            "pending_count": 47,
            "pending_by_type": {"NBIRTH": 1, "DBIRTH": 3, "DDATA": 43},
            "oldest_pending_age_seconds": 3742,
        },
        "control_plane": {
            "zmq_connected": True,
            "registration_state": "pending",
            "last_heartbeat_seconds_ago": 28,
        },
    })


def test_print_cloud_status_sidecar_error(capsys):
    from formatter import _print_cloud_status
    _print_cloud_status({
        "data_plane": {"error": "Connection refused"},
        "control_plane": {"error": "Connection refused"},
    })
