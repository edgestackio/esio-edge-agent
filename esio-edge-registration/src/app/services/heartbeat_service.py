"""
HeartbeatService — sends periodic health reports to the cloud via ZMQ.
"""
import threading
import httpx
from datetime import datetime, timezone
from typing import Callable, Optional
from app.core.helpers.logging_helpers import get_logger

log = get_logger(__name__)


class HeartbeatService:
    def __init__(
        self,
        core_url: str,
        send_fn: Callable[[str, str, dict], None],
        interval_seconds: int = 30,
    ):
        self._core_url = core_url
        self._send = send_fn
        self._interval = interval_seconds
        self._running = False
        self._thread: Optional[threading.Thread] = None
        self._last_heartbeat_at: Optional[datetime] = None

    def start(self) -> None:
        self._running = True
        self._thread = threading.Thread(target=self._loop, daemon=True, name="heartbeat")
        self._thread.start()
        log.info("HeartbeatService started", interval=self._interval)

    def stop(self) -> None:
        self._running = False
        log.info("HeartbeatService stopped")

    def _loop(self) -> None:
        import time
        while self._running:
            time.sleep(self._interval)
            if self._running:
                self._send_heartbeat()

    def _send_heartbeat(self) -> None:
        health = {}
        try:
            resp = httpx.get(f"{self._core_url}/api/v1/health", timeout=5)
            if resp.status_code == 200:
                health = resp.json()
        except Exception as e:
            log.debug("HeartbeatService could not reach core", error=str(e))
            health = {"status": "unreachable"}

        self._send("heartbeat", "services/registration/heartbeat", {"health": health})
        self._last_heartbeat_at = datetime.now(tz=timezone.utc)
        log.debug("HeartbeatService sent heartbeat", status=health.get("status", "unknown"))

    def last_heartbeat_seconds_ago(self) -> Optional[int]:
        if not self._last_heartbeat_at:
            return None
        delta = datetime.now(tz=timezone.utc) - self._last_heartbeat_at
        return int(delta.total_seconds())
