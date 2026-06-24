"""
ReportService — applies deadband filtering and forwards measurements to esio-spb-bridge.

Subscribes to: DATA_COLLECTED (conditional on report_on_scan), REPORT_REQUESTED,
               WRITE_VERIFIED (unconditional — always publishes).
"""
import httpx
from typing import Optional

from sqlmodel import select
from sqlalchemy.orm import selectinload

from app.core.config import get_settings
from app.core.events import EventBus, DATA_COLLECTED, REPORT_REQUESTED, WRITE_VERIFIED
from app.models.entity_models import SourceEntity, TagEntity
from app.core.helpers.logging_helpers import get_logger

log = get_logger(__name__)


class ReportService:
    def __init__(self, event_bus: EventBus, db_factory):
        self._event_bus = event_bus
        self._db_factory = db_factory
        self._bridge_url = get_settings().spb_bridge_url
        self._last_reported: dict[str, float] = {}  # tag_key → last cooked value

        event_bus.subscribe(DATA_COLLECTED, self._on_data_collected)
        event_bus.subscribe(REPORT_REQUESTED, self._on_report_requested)
        event_bus.subscribe(WRITE_VERIFIED, self._on_write_verified)

    async def _on_data_collected(self, payload: dict) -> None:
        """Publish only if source has report_on_scan enabled and tag passes deadband."""
        source_name = payload.get("source_name")
        tags = payload.get("tags", [])
        if not source_name or not tags:
            return

        source = await self._get_source_with_tags(source_name)
        if not source:
            return

        # Check report_on_scan via parameters
        report_on_scan = (source.parameters or {}).get("report_on_scan", False)
        if not report_on_scan:
            return

        filtered = self._apply_deadband(tags, source)
        if filtered:
            await self._post_to_bridge(source.id, source.name, filtered)

    async def _on_report_requested(self, payload: dict) -> None:
        """Scheduled report — publish all tags that pass deadband."""
        source_name = payload.get("source_name")
        tags = payload.get("tags", [])
        if not source_name or not tags:
            return

        source = await self._get_source_with_tags(source_name)
        if not source:
            return

        filtered = self._apply_deadband(tags, source)
        if filtered:
            await self._post_to_bridge(source.id, source.name, filtered)

    async def _on_write_verified(self, payload: dict) -> None:
        """Write-verify — always publish regardless of deadband or schedule."""
        source_id = payload.get("source_id")
        source_name = payload.get("source_name")
        tags = payload.get("tags", [])
        if tags:
            await self._post_to_bridge(source_id, source_name, tags)

    def _apply_deadband(self, tags: list, source: SourceEntity) -> list:
        tag_map = {t.name: t for t in (source.tags or [])}
        passing = []
        for tag_dict in tags:
            tag_entity = tag_map.get(tag_dict.get("name"))
            measurements = tag_dict.get("measurements", [])
            if not measurements:
                continue
            cooked = measurements[-1].get("cooked")
            if cooked is None:
                continue

            cache_key = tag_dict.get("key", tag_dict.get("name"))
            last = self._last_reported.get(cache_key)

            if tag_entity and tag_entity.deadband:
                db = tag_entity.deadband
                if last is not None:
                    try:
                        db_value = float(db.value or 0)
                        cooked_f = float(cooked)
                        if db.type == "absolute":
                            if abs(cooked_f - last) < db_value:
                                continue
                        elif db.type == "percentage":
                            if last != 0 and abs((cooked_f - last) / last) * 100 < db_value:
                                continue
                    except (ValueError, TypeError):
                        pass

            self._last_reported[cache_key] = float(cooked) if cooked is not None else None
            passing.append(tag_dict)

        return passing

    async def _post_to_bridge(self, source_id: str, source_name: str, tags: list) -> None:
        payload = {"source_id": source_id, "source_name": source_name, "tags": tags}
        try:
            async with httpx.AsyncClient(timeout=5.0) as client:
                resp = await client.post(f"{self._bridge_url}/api/v1/publish", json=payload)
                if resp.status_code not in (200, 202):
                    log.error("Bridge publish rejected — measurements dropped",
                              status=resp.status_code, source=source_name,
                              response=resp.text[:200])
        except httpx.RequestError as e:
            log.error("Bridge unreachable — measurements dropped",
                      error=str(e), source=source_name)
        except Exception as e:
            log.error("Bridge publish failed — measurements dropped",
                      error=str(e), source=source_name)

    async def _get_source_with_tags(self, source_name: str) -> Optional[SourceEntity]:
        async with self._db_factory.session_factory() as session:
            result = await session.execute(
                select(SourceEntity).where(SourceEntity.name == source_name)
                .options(selectinload(SourceEntity.tags).selectinload(TagEntity.deadband))
            )
            return result.scalars().first()
