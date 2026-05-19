"""
PendingService — high-level interface for appending SpB messages to PendingStore.
Assigns msg_type and calls SpBBuilder to serialize before storage.
"""
from app.core.db.pending_store import PendingStore, PendingMessage
from app.core.spb.spb_builder import SpBBuilder
from app.core.helpers.logging_helpers import get_logger

log = get_logger(__name__)


class PendingService:
    def __init__(self, store: PendingStore, builder: SpBBuilder):
        self._store = store
        self._builder = builder

    def append_nbirth(self, sources: list) -> PendingMessage:
        topic, payload = self._builder.nbirth(sources)
        msg = self._store.append("NBIRTH", topic, payload)
        log.info("PendingService queued NBIRTH", sequence=msg.sequence)
        return msg

    def append_dbirth(self, source: dict) -> PendingMessage:
        topic, payload = self._builder.dbirth(source)
        msg = self._store.append("DBIRTH", topic, payload)
        log.info("PendingService queued DBIRTH", device=source.get("name"), sequence=msg.sequence)
        return msg

    def append_ndata(self, source_name: str, tags: list) -> PendingMessage:
        topic, payload = self._builder.ndata(tags)
        msg = self._store.append("NDATA", topic, payload)
        log.debug("PendingService queued NDATA", source=source_name, sequence=msg.sequence)
        return msg

    def append_ddata(self, source_name: str, tags: list) -> PendingMessage:
        topic, payload = self._builder.ddata(source_name, tags)
        msg = self._store.append("DDATA", topic, payload)
        log.debug("PendingService queued DDATA", device=source_name, sequence=msg.sequence)
        return msg

    def append_ddeath(self, device_name: str) -> PendingMessage:
        topic, payload = self._builder.ddeath(device_name)
        msg = self._store.append("DDEATH", topic, payload)
        log.info("PendingService queued DDEATH", device=device_name, sequence=msg.sequence)
        return msg

    def count(self) -> int:
        return self._store.count()
