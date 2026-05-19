"""DuckDB historian connection and schema management."""
import duckdb
from app.core.helpers.logging_helpers import get_logger

log = get_logger(__name__)

CREATE_MEASUREMENTS = """
CREATE TABLE IF NOT EXISTS measurements (
    id          VARCHAR DEFAULT gen_random_uuid(),
    source_id   VARCHAR NOT NULL,
    source_name VARCHAR NOT NULL,
    tag_id      VARCHAR NOT NULL,
    tag_name    VARCHAR NOT NULL,
    collected   TIMESTAMPTZ NOT NULL,
    raw         DOUBLE,
    cooked      DOUBLE,
    quality     DOUBLE,
    text        VARCHAR
)
"""

CREATE_ALARM_EVENTS = """
CREATE TABLE IF NOT EXISTS alarm_events (
    id          VARCHAR DEFAULT gen_random_uuid(),
    source_id   VARCHAR NOT NULL,
    tag_name    VARCHAR NOT NULL,
    alarm_name  VARCHAR NOT NULL,
    state       VARCHAR NOT NULL,
    collected   TIMESTAMPTZ NOT NULL
)
"""


class HistorianDB:
    def __init__(self, db_path: str):
        self._db_path = db_path
        self._conn: duckdb.DuckDBPyConnection | None = None

    def connect(self) -> None:
        self._conn = duckdb.connect(self._db_path)
        self._conn.execute(CREATE_MEASUREMENTS)
        self._conn.execute(CREATE_ALARM_EVENTS)
        log.info("Historian connected", path=self._db_path)

    def close(self) -> None:
        if self._conn:
            self._conn.close()
            self._conn = None

    @property
    def conn(self) -> duckdb.DuckDBPyConnection:
        if not self._conn:
            raise RuntimeError("HistorianDB not connected")
        return self._conn
