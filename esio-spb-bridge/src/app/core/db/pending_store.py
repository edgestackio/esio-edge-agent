"""
PendingStore — SQLite FIFO queue for SpB messages awaiting MQTT delivery.

Messages are ordered by sequence number (monotonic, never reused).
Records are deleted only after confirmed QoS 1 MQTT ACK.
"""
import sqlite3
import uuid
from datetime import datetime, timezone
from typing import Optional
from dataclasses import dataclass

CREATE_TABLE = """
CREATE TABLE IF NOT EXISTS pending_messages (
    id         TEXT PRIMARY KEY,
    sequence   INTEGER NOT NULL,
    msg_type   TEXT NOT NULL,
    topic      TEXT NOT NULL,
    payload    BLOB NOT NULL,
    created_at TEXT NOT NULL,
    attempts   INTEGER DEFAULT 0
)
"""
CREATE_SEQ_TABLE = """
CREATE TABLE IF NOT EXISTS sequence_counter (
    id  INTEGER PRIMARY KEY CHECK (id = 1),
    val INTEGER NOT NULL DEFAULT 0
)
"""


@dataclass
class PendingMessage:
    id: str
    sequence: int
    msg_type: str
    topic: str
    payload: bytes
    created_at: str
    attempts: int


class PendingStore:
    def __init__(self, db_path: str):
        self._db_path = db_path
        self._conn: Optional[sqlite3.Connection] = None

    def connect(self) -> None:
        import os; os.makedirs(os.path.dirname(self._db_path) if os.path.dirname(self._db_path) else ".", exist_ok=True)
        self._conn = sqlite3.connect(self._db_path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._conn.execute(CREATE_TABLE)
        self._conn.execute(CREATE_SEQ_TABLE)
        # Ensure counter row exists
        self._conn.execute("INSERT OR IGNORE INTO sequence_counter (id, val) VALUES (1, 0)")
        self._conn.commit()

    def close(self) -> None:
        if self._conn:
            self._conn.close()
            self._conn = None

    def _next_sequence(self) -> int:
        self._conn.execute("UPDATE sequence_counter SET val = val + 1 WHERE id = 1")
        row = self._conn.execute("SELECT val FROM sequence_counter WHERE id = 1").fetchone()
        return row[0]

    def append(self, msg_type: str, topic: str, payload: bytes) -> PendingMessage:
        seq = self._next_sequence()
        msg_id = str(uuid.uuid4())
        now = datetime.now(tz=timezone.utc).isoformat()
        self._conn.execute(
            "INSERT INTO pending_messages (id, sequence, msg_type, topic, payload, created_at, attempts) "
            "VALUES (?, ?, ?, ?, ?, ?, 0)",
            [msg_id, seq, msg_type, topic, payload, now]
        )
        self._conn.commit()
        return PendingMessage(id=msg_id, sequence=seq, msg_type=msg_type,
                              topic=topic, payload=payload, created_at=now, attempts=0)

    def peek_batch(self, limit: int = 50) -> list[PendingMessage]:
        """Return next batch FIFO (sequence ASC) without removing."""
        rows = self._conn.execute(
            "SELECT id, sequence, msg_type, topic, payload, created_at, attempts "
            "FROM pending_messages ORDER BY sequence ASC LIMIT ?",
            [limit]
        ).fetchall()
        return [PendingMessage(
            id=r["id"], sequence=r["sequence"], msg_type=r["msg_type"],
            topic=r["topic"], payload=bytes(r["payload"]), created_at=r["created_at"],
            attempts=r["attempts"]
        ) for r in rows]

    def delete(self, msg_id: str) -> None:
        """Remove after confirmed MQTT ACK."""
        self._conn.execute("DELETE FROM pending_messages WHERE id = ?", [msg_id])
        self._conn.commit()

    def increment_attempts(self, msg_id: str) -> None:
        self._conn.execute(
            "UPDATE pending_messages SET attempts = attempts + 1 WHERE id = ?", [msg_id]
        )
        self._conn.commit()

    def count(self) -> int:
        row = self._conn.execute("SELECT COUNT(*) FROM pending_messages").fetchone()
        return row[0]

    def clear(self) -> None:
        self._conn.execute("DELETE FROM pending_messages")
        self._conn.commit()

    def get_cloud_status(self) -> dict:
        """Return pending message summary for cloud status reporting."""
        from datetime import datetime, timezone
        rows = self._conn.execute(
            "SELECT msg_type, COUNT(*) as cnt, MIN(created_at) as oldest "
            "FROM pending_messages GROUP BY msg_type ORDER BY msg_type"
        ).fetchall()

        total = sum(r[1] for r in rows)
        by_type = {r[0]: r[1] for r in rows}

        oldest_str = min((r[2] for r in rows if r[2]), default=None)
        oldest_age_seconds = None
        if oldest_str:
            try:
                oldest_dt = datetime.fromisoformat(oldest_str.replace("Z", "+00:00"))
                oldest_age_seconds = int(
                    (datetime.now(tz=timezone.utc) - oldest_dt).total_seconds()
                )
            except Exception:
                pass

        return {
            "pending_count": total,
            "pending_by_type": by_type,
            "oldest_pending_age_seconds": oldest_age_seconds,
        }
