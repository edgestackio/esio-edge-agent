"""
AlarmService — evaluates alarm conditions on DATA_COLLECTED and WRITE_VERIFIED events.
"""
from typing import Any

from sqlmodel import select
from sqlalchemy.orm import selectinload

from app.core.events import EventBus, DATA_COLLECTED, WRITE_VERIFIED, ALARM_TRIGGERED
from app.models.entity_models import SourceEntity, TagEntity
from app.core.helpers.logging_helpers import get_logger

log = get_logger(__name__)

OPERATORS = {
    ">": lambda v, t: v > t,
    "<": lambda v, t: v < t,
    ">=": lambda v, t: v >= t,
    "<=": lambda v, t: v <= t,
    "==": lambda v, t: v == t,
    "!=": lambda v, t: v != t,
}


class AlarmService:
    def __init__(self, event_bus: EventBus, db_factory):
        self._event_bus = event_bus
        self._db_factory = db_factory
        self._active_alarms: dict[str, bool] = {}  # alarm_id → is_triggered

        event_bus.subscribe(DATA_COLLECTED, self._on_data)
        event_bus.subscribe(WRITE_VERIFIED, self._on_data)

    async def _on_data(self, payload: dict) -> None:
        source_name = payload.get("source_name")
        tags = payload.get("tags", [])
        if not source_name or not tags:
            return

        async with self._db_factory.session_factory() as session:
            result = await session.execute(
                select(SourceEntity).where(SourceEntity.name == source_name)
                .options(selectinload(SourceEntity.tags)
                         .selectinload(TagEntity.alarms))
            )
            source = result.scalars().first()

        if not source:
            return

        tag_map = {t.name: t for t in (source.tags or [])}
        for tag_dict in tags:
            tag_entity = tag_map.get(tag_dict.get("name"))
            if not tag_entity or not tag_entity.alarms:
                continue
            measurements = tag_dict.get("measurements", [])
            if not measurements:
                continue
            cooked = measurements[-1].get("cooked")
            if cooked is None:
                continue

            for alarm in tag_entity.alarms:
                if not alarm.operator or alarm.value is None:
                    continue
                op = OPERATORS.get(alarm.operator)
                if not op:
                    continue
                try:
                    threshold = float(alarm.value)
                    triggered = op(float(cooked), threshold)
                except (ValueError, TypeError):
                    continue

                alarm_key = alarm.id
                was_triggered = self._active_alarms.get(alarm_key, False)

                if triggered and not was_triggered:
                    self._active_alarms[alarm_key] = True
                    await self._event_bus.publish(ALARM_TRIGGERED, {
                        "alarm_id": alarm.id,
                        "alarm_name": alarm.name,
                        "source_name": source_name,
                        "source_id": payload.get("source_id"),
                        "tag_name": tag_dict.get("name"),
                        "state": "triggered",
                        "value": cooked,
                        "threshold": threshold,
                        "operator": alarm.operator,
                    })
                elif not triggered and was_triggered:
                    self._active_alarms[alarm_key] = False
                    await self._event_bus.publish(ALARM_TRIGGERED, {
                        "alarm_id": alarm.id,
                        "alarm_name": alarm.name,
                        "source_name": source_name,
                        "source_id": payload.get("source_id"),
                        "tag_name": tag_dict.get("name"),
                        "state": "cleared",
                        "value": cooked,
                    })
