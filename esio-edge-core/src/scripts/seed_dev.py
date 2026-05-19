"""
Development seed — HVAC unit matching the cloud platform seed structure.

Creates:
  1. mock processor type + channel (HVAC_MOCK_CH) + source (HVAC_UNIT_01) — mock tags
  2. modbus_tcp processor type + channel (HVAC_MODBUS_CH) + source (HVAC_MODBUS_01) — 0-based addresses
  3. bacnet processor type + channel (BACNET_CH) + source (HVAC_BACNET_01) — BACnet object addresses
"""
import asyncio
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession
from sqlalchemy.orm import sessionmaker
from sqlmodel import SQLModel

from app.core.config import get_settings


# ── Mock tags (unchanged) ─────────────────────────────────────────────────────

MOCK_HVAC_TAGS = [
    {"name": "SupplyAirTemp",      "type": "32float", "address": "40001", "engunit": "F",      "default_value": "72.0",  "scan_rate": 5000,  "report_rate": 60000},
    {"name": "ReturnAirTemp",      "type": "32float", "address": "40002", "engunit": "F",      "default_value": "68.0",  "scan_rate": 5000,  "report_rate": 60000},
    {"name": "Setpoint",           "type": "32float", "address": "40003", "engunit": "F",      "default_value": "70.0",  "scan_rate": 5000,  "report_rate": 60000},
    {"name": "CompressorOn",       "type": "bool",    "address": "00001", "engunit": None,     "default_value": "false", "scan_rate": 5000,  "report_rate": 60000},
    {"name": "FanSpeed",           "type": "32float", "address": "40004", "engunit": "RPM",    "default_value": "0.0",   "scan_rate": 5000,  "report_rate": 60000},
    {"name": "Humidity",           "type": "32float", "address": "40005", "engunit": "%RH",    "default_value": "45.0",  "scan_rate": 10000, "report_rate": 60000},
    {"name": "FilterPressureDrop", "type": "32float", "address": "40006", "engunit": "inH2O",  "default_value": "0.1",   "scan_rate": 30000, "report_rate": 300000},
]

# ── Modbus tags — 0-based register addresses matching modbus_server.json ──────

HVAC_TAGS = [
    {"name": "SupplyAirTemp",      "type": "32float", "address": "0",  "engunit": "F",     "default_value": "72.0",  "scan_rate": 5000,  "report_rate": 60000},
    {"name": "ReturnAirTemp",      "type": "32float", "address": "2",  "engunit": "F",     "default_value": "68.0",  "scan_rate": 5000,  "report_rate": 60000},
    {"name": "Setpoint",           "type": "32float", "address": "4",  "engunit": "F",     "default_value": "70.0",  "scan_rate": 5000,  "report_rate": 60000},
    {"name": "CompressorOn",       "type": "16uint",  "address": "6",  "engunit": None,    "default_value": "0",     "scan_rate": 5000,  "report_rate": 60000},
    {"name": "FanSpeed",           "type": "32float", "address": "7",  "engunit": "RPM",   "default_value": "0.0",   "scan_rate": 5000,  "report_rate": 60000},
    {"name": "Humidity",           "type": "32float", "address": "9",  "engunit": "%RH",   "default_value": "45.0",  "scan_rate": 10000, "report_rate": 60000},
    {"name": "FilterPressureDrop", "type": "32float", "address": "11", "engunit": "inH2O", "default_value": "0.1",   "scan_rate": 30000, "report_rate": 300000},
]

# ── BACnet tags — BACnet object address format ────────────────────────────────

BACNET_TAGS = [
    {"name": "SupplyAirTemp",      "type": "32float", "address": "analogInput:1",  "engunit": "F",     "default_value": "72.5",  "scan_rate": 5000,  "report_rate": 60000},
    {"name": "ReturnAirTemp",      "type": "32float", "address": "analogInput:2",  "engunit": "F",     "default_value": "68.0",  "scan_rate": 5000,  "report_rate": 60000},
    {"name": "Humidity",           "type": "32float", "address": "analogInput:3",  "engunit": "%RH",   "default_value": "45.0",  "scan_rate": 10000, "report_rate": 60000},
    {"name": "FilterPressureDrop", "type": "32float", "address": "analogInput:4",  "engunit": "inH2O", "default_value": "0.1",   "scan_rate": 30000, "report_rate": 300000},
    {"name": "Setpoint",           "type": "32float", "address": "analogValue:1",  "engunit": "F",     "default_value": "70.0",  "scan_rate": 5000,  "report_rate": 60000},
    {"name": "FanSpeed",           "type": "32float", "address": "analogValue:2",  "engunit": "%",     "default_value": "75.0",  "scan_rate": 5000,  "report_rate": 60000},
    {"name": "CompressorOn",       "type": "bool",    "address": "binaryValue:1",  "engunit": None,    "default_value": "false", "scan_rate": 5000,  "report_rate": 60000},
]


async def _seed_tags(session, tag_defs: list, source_id: int) -> None:
    from app.models.entity_models import TagEntity
    from sqlmodel import select

    for tag_def in tag_defs:
        tag = TagEntity(
            name=tag_def["name"],
            type=tag_def["type"],
            address=tag_def["address"],
            engunit=tag_def.get("engunit"),
            default_value=tag_def.get("default_value"),
            scan_rate=tag_def.get("scan_rate"),
            report_rate=tag_def.get("report_rate"),
            source_id=source_id,
        )
        session.add(tag)

    await session.flush()

    result = await session.execute(
        select(TagEntity).where(TagEntity.source_id == source_id)
    )
    for tag in result.scalars().all():
        tag.spb_alias = tag.id


async def run_seed() -> None:
    s = get_settings()
    url = s.app_db_url or "sqlite:///./data/config.db"
    if url.startswith("sqlite:///"):
        async_url = url.replace("sqlite:///", "sqlite+aiosqlite:///")
    else:
        async_url = url

    engine = create_async_engine(async_url)
    async_session = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

    async with async_session() as session:
        from sqlmodel import select
        from app.models.entity_models import (
            ProcessorTypeEntity, ChannelEntity, SourceEntity, TagEntity
        )

        # ── 1. Mock source (idempotent) ───────────────────────────────────────
        result = await session.execute(
            select(SourceEntity).where(SourceEntity.name == "HVAC_UNIT_01")
        )
        if result.scalars().first():
            print("[seed] HVAC_UNIT_01 already exists — skipping mock source")
        else:
            proc_type = ProcessorTypeEntity(
                name="mock",
                module="app.core.drivers.processors.mock_processor",
                classname="MockProcessor",
                title="Mock Processor",
                parameters={"min": "0", "max": "100"},
            )
            session.add(proc_type)
            await session.flush()

            channel = ChannelEntity(
                name="HVAC_MOCK_CH",
                enabled=True,
                title="HVAC Mock Channel",
                processor="mock",
                parameters={"min": "0", "max": "150"},
            )
            session.add(channel)
            await session.flush()

            source = SourceEntity(
                name="HVAC_UNIT_01",
                enabled=True,
                title="HVAC Unit 01",
                alias="hvac_1",
                channel="HVAC_MOCK_CH",
                parameters={"report_on_scan": False, "scan_rate": 5000, "report_rate": 60000},
            )
            session.add(source)
            await session.flush()

            await _seed_tags(session, MOCK_HVAC_TAGS, source.id)
            print(f"[seed] Created HVAC_UNIT_01 with {len(MOCK_HVAC_TAGS)} mock tags")

        # ── 2. Modbus source (idempotent) ─────────────────────────────────────
        result = await session.execute(
            select(SourceEntity).where(SourceEntity.name == "HVAC_MODBUS_01")
        )
        if result.scalars().first():
            print("[seed] HVAC_MODBUS_01 already exists — skipping modbus source")
        else:
            modbus_proc_type = ProcessorTypeEntity(
                name="modbus_tcp",
                module="app.core.drivers.processors.modbus_processor",
                classname="ModbusTCPProcessor",
                title="Modbus TCP Processor",
                parameters={},
            )
            session.add(modbus_proc_type)
            await session.flush()

            modbus_channel = ChannelEntity(
                name="HVAC_MODBUS_CH",
                enabled=False,   # disabled until operator configures real host/port
                title="HVAC Modbus Channel",
                processor="modbus_tcp",
                parameters={
                    "host": "esio-modbus-sim",
                    "port": "5020",
                    "device_id": "1",
                    "timeout": "5",
                },
            )
            session.add(modbus_channel)
            await session.flush()

            modbus_source = SourceEntity(
                name="HVAC_MODBUS_01",
                enabled=False,   # disabled until channel is enabled
                title="HVAC Modbus Unit 01",
                alias="hvac_modbus_1",
                channel="HVAC_MODBUS_CH",
                parameters={"report_on_scan": False, "scan_rate": 5000, "report_rate": 60000},
            )
            session.add(modbus_source)
            await session.flush()

            await _seed_tags(session, HVAC_TAGS, modbus_source.id)
            print(f"[seed] Created HVAC_MODBUS_01 with {len(HVAC_TAGS)} modbus tags")

        # ── 3. BACnet source (idempotent) ─────────────────────────────────────
        result = await session.execute(
            select(SourceEntity).where(SourceEntity.name == "HVAC_BACNET_01")
        )
        if result.scalars().first():
            print("[seed] HVAC_BACNET_01 already exists — skipping bacnet source")
        else:
            bacnet_proc_type = ProcessorTypeEntity(
                name="bacnet",
                module="app.core.drivers.processors.bacnet_processor",
                classname="BACnetProcessor",
                title="BACnet/IP Processor",
                parameters={},
            )
            session.add(bacnet_proc_type)
            await session.flush()

            bacnet_channel = ChannelEntity(
                name="BACNET_CH",
                enabled=False,   # disabled until operator configures real device_address
                title="BACnet Channel",
                processor="bacnet",
                parameters={
                    "device_address": "esio-bacnet-sim",
                    "device_id": "1001",
                    "local_address": "0.0.0.0",
                    "local_device_id": "599",
                    "local_device_name": "esio-edge-core",
                    "read_timeout": "10",
                    "write_priority": "8",
                },
            )
            session.add(bacnet_channel)
            await session.flush()

            bacnet_source = SourceEntity(
                name="HVAC_BACNET_01",
                enabled=False,   # disabled until channel is enabled
                title="HVAC BACnet Unit 01",
                alias="hvac_bacnet_1",
                channel="BACNET_CH",
                parameters={"report_on_scan": False, "scan_rate": 5000, "report_rate": 60000},
            )
            session.add(bacnet_source)
            await session.flush()

            await _seed_tags(session, BACNET_TAGS, bacnet_source.id)
            print(f"[seed] Created HVAC_BACNET_01 with {len(BACNET_TAGS)} bacnet tags")

        await session.commit()


if __name__ == "__main__":
    asyncio.run(run_seed())
