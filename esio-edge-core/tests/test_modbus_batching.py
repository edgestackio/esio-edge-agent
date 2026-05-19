"""
Tests for strict Modbus register batching.
Verifies the grouping algorithm independently of live hardware.
"""
import pytest
from pymodbus.client import ModbusTcpClient
from app.core.drivers.processors.modbus_processor import (
    _ReadItem, _group_into_batches, _get_type
)

DT_FLOAT32 = ModbusTcpClient.DATATYPE.FLOAT32
DT_UINT16  = ModbusTcpClient.DATATYPE.UINT16
DT_INT32   = ModbusTcpClient.DATATYPE.INT32


def make_items(specs):
    """Helper: specs = [(address, reg_count), ...]"""
    return [
        _ReadItem(tag={"name": f"T{i}"}, address=addr,
                  reg_count=rc, data_type=DT_FLOAT32)
        for i, (addr, rc) in enumerate(specs)
    ]


# ── Grouping algorithm ────────────────────────────────────────────────────────

def test_single_tag_is_one_batch():
    items = make_items([(0, 2)])
    batches = _group_into_batches(items)
    assert len(batches) == 1
    assert len(batches[0]) == 1


def test_three_adjacent_float32_one_batch():
    """Registers 0,2,4 (each 2 wide) → one batch: start=0, count=6."""
    items = make_items([(0, 2), (2, 2), (4, 2)])
    batches = _group_into_batches(items)
    assert len(batches) == 1
    batch = batches[0]
    assert batch[0].address == 0
    assert batch[-1].address + batch[-1].reg_count - batch[0].address == 6


def test_gap_splits_into_two_batches():
    """Registers 0,2 contiguous; then gap to 6 → two batches."""
    items = make_items([(0, 2), (2, 2), (6, 2)])
    batches = _group_into_batches(items)
    assert len(batches) == 2
    assert batches[0][0].address == 0
    assert len(batches[0]) == 2
    assert batches[1][0].address == 6
    assert len(batches[1]) == 1


def test_single_register_gap_not_bridged():
    """Registers 0(size 2) and 3(size 1): gap at 2 — strict mode, new batch."""
    items = make_items([(0, 2), (3, 1)])
    batches = _group_into_batches(items)
    assert len(batches) == 2, "Gap of 1 register must NOT be bridged in strict mode"


def test_mixed_sizes_contiguous():
    """uint16(1 reg) at 0, int32(2 regs) at 1, float32(2 regs) at 3 → one batch."""
    items = [
        _ReadItem(tag={"name": "A"}, address=0, reg_count=1, data_type=DT_UINT16),
        _ReadItem(tag={"name": "B"}, address=1, reg_count=2, data_type=DT_INT32),
        _ReadItem(tag={"name": "C"}, address=3, reg_count=2, data_type=DT_FLOAT32),
    ]
    batches = _group_into_batches(items)
    assert len(batches) == 1
    batch_start = batches[0][0].address
    batch_total = batches[0][-1].address + batches[0][-1].reg_count - batch_start
    assert batch_total == 5


def test_all_gaps_all_solo():
    """Registers 0, 3, 7 — no adjacency → three separate batches."""
    items = make_items([(0, 2), (3, 2), (7, 2)])
    batches = _group_into_batches(items)
    assert len(batches) == 3


def test_empty_input():
    assert _group_into_batches([]) == []


def test_batch_count_calculation():
    """Batch count = last.address + last.reg_count - first.address."""
    items = make_items([(10, 2), (12, 2), (14, 4)])  # float32, float32, float64
    batches = _group_into_batches(items)
    assert len(batches) == 1
    b = batches[0]
    total = b[-1].address + b[-1].reg_count - b[0].address
    assert total == 8   # 2+2+4


# ── Offset decoding ───────────────────────────────────────────────────────────

def test_register_offsets_within_batch():
    """Verify offset calculation for each tag within a batch."""
    items = [
        _ReadItem(tag={"name": "A"}, address=5, reg_count=2, data_type=DT_FLOAT32),
        _ReadItem(tag={"name": "B"}, address=7, reg_count=1, data_type=DT_UINT16),
        _ReadItem(tag={"name": "C"}, address=8, reg_count=2, data_type=DT_FLOAT32),
    ]
    batches = _group_into_batches(items)
    assert len(batches) == 1
    batch_start = batches[0][0].address   # 5
    offsets = [item.address - batch_start for item in batches[0]]
    assert offsets == [0, 2, 3]


# ── Type map ──────────────────────────────────────────────────────────────────

def test_get_type_float32():
    dt, count = _get_type("32float")
    assert dt == DT_FLOAT32
    assert count == 2

def test_get_type_variable_length_string():
    dt, count = _get_type("string")
    assert count == 0   # signals variable length → solo read

def test_get_type_unknown_defaults():
    dt, count = _get_type("mystery")
    assert dt == DT_UINT16
    assert count == 1


# ── Integration: ModbusProcessor.read() with mocked client ───────────────────

def test_read_batches_adjacent_tags():
    """Adjacent tags result in one client call, not three."""
    from unittest.mock import MagicMock, patch
    from app.core.drivers.processors.modbus_processor import ModbusTCPProcessor

    proc = ModbusTCPProcessor()
    mock_client = MagicMock()
    mock_client.connect.return_value = True

    # Simulate float32 registers: A=0x4290(72.0), B=0x4288(68.0) (approximate)
    mock_result = MagicMock()
    mock_result.isError.return_value = False
    mock_result.registers = [0x4290, 0x0000, 0x4288, 0x0000, 0x428C, 0x0000]
    mock_client.read_holding_registers.return_value = mock_result

    with patch("app.core.drivers.processors.modbus_processor.ModbusTcpClient",
               return_value=mock_client):
        proc.open({"host": "localhost"})

    tags = [
        {"name": "A", "address": "0", "type": "32float"},
        {"name": "B", "address": "2", "type": "32float"},
        {"name": "C", "address": "4", "type": "32float"},
    ]

    with patch.object(ModbusTcpClient, "convert_from_registers",
                      side_effect=[72.0, 68.0, 70.0]):
        result = proc.read(tags)

    # Three tags → ONE Modbus request (batch start=0, count=6)
    assert mock_client.read_holding_registers.call_count == 1
    call_kwargs = mock_client.read_holding_registers.call_args
    assert call_kwargs[0][0] == 0        # start address
    assert call_kwargs[1]["count"] == 6  # total registers

    assert result[0]["measurements"][0]["cooked"] == 72.0
    assert result[1]["measurements"][0]["cooked"] == 68.0
    assert result[2]["measurements"][0]["cooked"] == 70.0


def test_read_gap_produces_two_requests():
    """Gap between tags produces two separate Modbus requests."""
    from unittest.mock import MagicMock, patch
    from app.core.drivers.processors.modbus_processor import ModbusTCPProcessor

    proc = ModbusTCPProcessor()
    mock_client = MagicMock()
    mock_client.connect.return_value = True

    mock_r1 = MagicMock(); mock_r1.isError.return_value = False; mock_r1.registers = [0x4290, 0x0000]
    mock_r2 = MagicMock(); mock_r2.isError.return_value = False; mock_r2.registers = [0x4288, 0x0000]
    mock_client.read_holding_registers.side_effect = [mock_r1, mock_r2]

    with patch("app.core.drivers.processors.modbus_processor.ModbusTcpClient",
               return_value=mock_client):
        proc.open({"host": "localhost"})

    # Gap: tags at 0 and 4 (not adjacent — 0+2=2, but next is at 4)
    tags = [
        {"name": "A", "address": "0", "type": "32float"},
        {"name": "B", "address": "4", "type": "32float"},
    ]

    with patch.object(ModbusTcpClient, "convert_from_registers",
                      side_effect=[72.0, 68.0]):
        result = proc.read(tags)

    # Two separate requests
    assert mock_client.read_holding_registers.call_count == 2
    calls = mock_client.read_holding_registers.call_args_list
    assert calls[0][0][0] == 0   # first batch starts at 0
    assert calls[1][0][0] == 4   # second batch starts at 4


def test_read_writeonly_skipped():
    """Write-only tags get an error and are excluded from Modbus reads."""
    from unittest.mock import MagicMock, patch
    from app.core.drivers.processors.modbus_processor import ModbusTCPProcessor

    proc = ModbusTCPProcessor()
    mock_client = MagicMock()
    mock_client.connect.return_value = True
    mock_r = MagicMock(); mock_r.isError.return_value = False; mock_r.registers = [0x4290, 0x0000]
    mock_client.read_holding_registers.return_value = mock_r

    with patch("app.core.drivers.processors.modbus_processor.ModbusTcpClient",
               return_value=mock_client):
        proc.open({"host": "localhost"})

    tags = [
        {"name": "CMD", "address": "0", "type": "16uint", "is_writeonly": True},
        {"name": "TEMP", "address": "2", "type": "32float"},
    ]

    with patch.object(ModbusTcpClient, "convert_from_registers", return_value=72.0):
        result = proc.read(tags)

    assert "write-only" in result[0]["errors"][0]
    assert result[0]["measurements"][0]["quality"] == 0.0
    assert mock_client.read_holding_registers.call_count == 1   # only TEMP read
