"""
HistorianService — writes and queries the DuckDB time-series historian.
Retention sweep deletes records older than NodeSettings.historian_retention_days.
"""
import time
from typing import Any, Optional
from datetime import datetime, timedelta, timezone

from app.core.db.historian import HistorianDB
from app.core.events import (
    EventBus, SETTINGS_UPDATED, DATA_COLLECTED, WRITE_VERIFIED, ALARM_TRIGGERED,
)
from app.core.helpers.logging_helpers import get_logger

log = get_logger(__name__)


class HistorianService:
    def __init__(self, historian_db: HistorianDB, event_bus: EventBus, retention_days: int = 30):
        self._db = historian_db
        self._event_bus = event_bus
        self._retention_days = retention_days
        # Subscribe to all events that produce data to persist
        event_bus.subscribe(DATA_COLLECTED, self._on_data)
        event_bus.subscribe(WRITE_VERIFIED, self._on_data)
        event_bus.subscribe(ALARM_TRIGGERED, self._on_alarm_triggered)
        event_bus.subscribe(SETTINGS_UPDATED, self._on_settings_updated)

    async def _on_data(self, payload: dict) -> None:
        """Write tag measurements from DATA_COLLECTED or WRITE_VERIFIED."""
        tags = payload.get("tags", [])
        if tags:
            self.write_measurements(tags)

    async def _on_alarm_triggered(self, payload: dict) -> None:
        """Write alarm events from ALARM_TRIGGERED."""
        source_id = payload.get("source_id", "")
        tag_name = payload.get("tag_name", "")
        alarm_name = payload.get("alarm_name", "")
        state = payload.get("state", "")
        if source_id and tag_name and alarm_name and state:
            self.write_alarm_event(source_id, tag_name, alarm_name, state)

    async def _on_settings_updated(self, payload: dict) -> None:
        if "historian_retention_days" in payload.get("changed_keys", []):
            from app.depends import get_settings_service_singleton
            days = await get_settings_service_singleton()
            self._retention_days = days
            log.info("HistorianService retention updated", days=self._retention_days)

    def write_measurements(self, tags: list) -> None:
        """Write tag measurements to DuckDB. Called from ProcessorService after read()."""
        rows = []
        for tag in tags:
            source_id = tag.get("source_id", "")
            source_name = tag.get("source", tag.get("source_name", ""))
            tag_id = str(tag.get("id", tag.get("key", "")))
            tag_name = tag.get("name", "")
            for m in tag.get("measurements", []):
                rows.append((
                    source_id, source_name, tag_id, tag_name,
                    datetime.fromtimestamp(m["collected"] / 1000, tz=timezone.utc),
                    m.get("raw"), m.get("cooked"), m.get("quality"), m.get("text"),
                ))
        if rows:
            self._db.conn.executemany(
                "INSERT INTO measurements "
                "(source_id, source_name, tag_id, tag_name, collected, raw, cooked, quality, text) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                rows,
            )
            log.debug("HistorianService wrote measurements", count=len(rows))

    def write_alarm_event(self, source_id: str, tag_name: str, alarm_name: str, state: str) -> None:
        now = datetime.now(tz=timezone.utc)
        self._db.conn.execute(
            "INSERT INTO alarm_events (source_id, tag_name, alarm_name, state, collected) VALUES (?, ?, ?, ?, ?)",
            [source_id, tag_name, alarm_name, state, now],
        )

    def get_latest_value(self, source_id: str, tag_id: str) -> Optional[dict]:
        """Return most recent measurement for a tag, or None.

        Uses epoch_ms(collected) instead of returning a TIMESTAMPTZ column directly
        to avoid a DuckDB dependency on pytz when converting timezone-aware timestamps
        to Python datetime objects.
        """
        result = self._db.conn.execute(
            "SELECT cooked, raw, epoch_ms(collected) FROM measurements "
            "WHERE source_id = ? AND tag_id = ? ORDER BY collected DESC LIMIT 1",
            [source_id, tag_id],
        ).fetchone()
        if not result:
            return None
        return {"cooked": result[0], "raw": result[1], "collected": result[2]}

    def query_recent(
        self,
        source_name: str,
        tag_name: Optional[str] = None,
        limit: int = 20,
    ) -> list:
        """
        Return recent measurements for a source, optionally filtered by tag.
        Filters by source_id (which carries the source name/identifier).
        Returns list of dicts with: source_name, tag_name, collected, raw, cooked, quality.
        """
        conditions = ["source_name = ?"]
        params: list = [source_name]

        if tag_name:
            conditions.append("tag_name = ?")
            params.append(tag_name)

        where = "WHERE " + " AND ".join(conditions)
        params.append(limit)

        rows = self._db.conn.execute(
            f"SELECT source_name, tag_name, epoch_ms(collected), raw, cooked, quality "
            f"FROM measurements {where} "
            f"ORDER BY collected DESC LIMIT ?",
            params,
        ).fetchall()

        return [
            {
                "source_name": r[0],
                "tag_name": r[1],
                "collected": r[2],
                "raw": r[3],
                "cooked": r[4],
                "quality": r[5],
            }
            for r in rows
        ]

    def run_retention_sweep(self) -> int:
        """Delete records older than retention_days. Returns count deleted.

        DuckDB's cursor.rowcount is always -1, so we count matching rows before
        deletion and return that count instead.
        """
        cutoff = datetime.now(tz=timezone.utc) - timedelta(days=self._retention_days)
        count_result = self._db.conn.execute(
            "SELECT count(*) FROM measurements WHERE collected < ?", [cutoff]
        ).fetchone()
        deleted = count_result[0] if count_result else 0
        if deleted:
            self._db.conn.execute(
                "DELETE FROM measurements WHERE collected < ?", [cutoff]
            )
            log.info("HistorianService retention sweep", deleted=deleted, cutoff=str(cutoff))
        return deleted
