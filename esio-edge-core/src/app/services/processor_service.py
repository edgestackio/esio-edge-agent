"""
ProcessorService — handles SCAN_REQUESTED and processor write operations.
Blocking processor.read()/write() calls are dispatched via asyncio.to_thread.
"""
import asyncio
import time
from typing import Optional

from sqlmodel import select
from sqlalchemy.orm import selectinload

from app.core.drivers.processors.processor_list import ProcessorList
from app.core.events import EventBus, SCAN_REQUESTED, DATA_COLLECTED, WRITE_VERIFIED
from app.models.entity_models import SourceEntity, TagEntity
from app.models.view_models import ProcessorWriteRequest, ProcessorWriteResponse
from app.core.helpers.logging_helpers import get_logger

log = get_logger(__name__)


class ProcessorService:
    def __init__(self, processor_list: ProcessorList, event_bus: EventBus,
                 db_factory):
        self._processor_list = processor_list
        self._event_bus = event_bus
        self._db_factory = db_factory
        event_bus.subscribe(SCAN_REQUESTED, self._on_scan_requested)

    async def _on_scan_requested(self, payload: dict) -> None:
        source_name = payload.get("source_name")
        if not source_name:
            log.warning("SCAN_REQUESTED missing source_name")
            return

        async with self._db_factory.session_factory() as session:
            result = await session.execute(
                select(SourceEntity).where(SourceEntity.name == source_name)
                .options(selectinload(SourceEntity.tags))
            )
            source = result.scalars().first()

        if not source or not source.enabled or not source.channel:
            return

        delegate = self._processor_list.get(source.channel)
        if not delegate:
            log.warning("No processor delegate for channel",
                        channel=source.channel, source=source_name)
            return

        tags = self._build_tag_dicts(source)
        try:
            tags = await asyncio.to_thread(delegate.processor.read, tags)
        except Exception as e:
            log.error("Processor read failed", source=source_name, error=str(e))
            return

        await self._event_bus.publish(DATA_COLLECTED, {
            "source_id": source.id,
            "source_name": source.name,
            "channel": source.channel,
            "tags": tags,
        })

    async def write(self, request: ProcessorWriteRequest) -> ProcessorWriteResponse:
        """Handle DCMD write: write → read back → publish WRITE_VERIFIED."""
        errors = []
        all_tags = []

        # Group by source
        sources_by_name: dict[str, list] = {}
        for tw in request.tags:
            sources_by_name.setdefault(tw.source, []).append(tw)

        for source_name, write_vals in sources_by_name.items():
            async with self._db_factory.session_factory() as session:
                result = await session.execute(
                    select(SourceEntity).where(SourceEntity.name == source_name)
                    .options(selectinload(SourceEntity.tags))
                )
                source = result.scalars().first()

            if not source:
                errors.append(f"Source not found: {source_name}")
                continue

            delegate = self._processor_list.get(source.channel or "")
            if not delegate:
                errors.append(f"No processor for channel: {source.channel}")
                continue

            tags = self._build_tag_dicts(source)
            for tw in write_vals:
                for tag in tags:
                    if tag["name"] == tw.name:
                        tag["value"] = tw.value
                        break

            # Write
            try:
                tags = await asyncio.to_thread(delegate.processor.write, tags)
            except Exception as e:
                errors.append(f"Write failed for {source_name}: {e}")
                continue

            # Read back
            try:
                tags = await asyncio.to_thread(delegate.processor.read, tags)
            except Exception as e:
                errors.append(f"Readback failed for {source_name}: {e}")
                continue

            all_tags.extend(tags)
            await self._event_bus.publish(WRITE_VERIFIED, {
                "source_id": source.id,
                "source_name": source.name,
                "tags": tags,
            })

        return ProcessorWriteResponse(tags=all_tags, errors=errors)

    async def pull(self, source_name: str, save: bool = False) -> dict:
        """
        Immediately read all tags for a source and return the raw tag results.
        Called from POST /api/v1/processor/pull.
        Only fires DATA_COLLECTED (historian + alarm evaluation) when save=True.
        """
        async with self._db_factory.session_factory() as session:
            result = await session.execute(
                select(SourceEntity).where(SourceEntity.name == source_name)
                .options(selectinload(SourceEntity.tags))
            )
            source = result.scalars().first()

        if not source:
            raise ValueError(f"Source '{source_name}' not found")
        if not source.enabled:
            raise ValueError(f"Source '{source_name}' is disabled")
        if not source.channel:
            raise ValueError(f"Source '{source_name}' has no channel assigned")

        delegate = self._processor_list.get(source.channel)
        if not delegate:
            raise ValueError(
                f"No active processor for channel '{source.channel}'. "
                f"Is the channel enabled?"
            )

        tags = self._build_tag_dicts(source)
        try:
            tags = await asyncio.to_thread(delegate.processor.read, tags)
        except Exception as e:
            log.error("Pull read failed", source=source_name, error=str(e))
            raise

        if save:
            await self._event_bus.publish(DATA_COLLECTED, {
                "source_id": source.id,
                "source_name": source.name,
                "channel": source.channel,
                "tags": tags,
            })

        return {
            "source_id": source.id,
            "source_name": source.name,
            "channel": source.channel,
            "tags": tags,
            "saved": save,
        }

    def _build_tag_dicts(self, source: SourceEntity) -> list:
        return [
            {
                "id": tag.id,
                "key": tag.key,
                "name": tag.name,
                "type": tag.type,
                "address": tag.address,
                "engunit": tag.engunit,
                "source": source.name,
                "source_id": source.id,
                "channel": source.channel,
                "parameters": tag.parameters or {},
                "is_readonly": tag.is_readonly,
                "is_writeonly": tag.is_writeonly,
                "measurements": [],
                "errors": [],
            }
            for tag in (source.tags or [])
        ]
