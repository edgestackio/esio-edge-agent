"""
ZMQClient — manages the ZMQ DEALER socket lifecycle.

The edge ALWAYS connects outward to the cloud ROUTER.
No inbound firewall holes required.

CurveZMQ provides mutual authentication and transport encryption.
If the server key is empty (dev mode), Curve security is disabled.
"""
import json
import threading
import time
import uuid
from datetime import datetime, timezone
from typing import Callable, Optional

import zmq

from app.core.helpers.logging_helpers import get_logger

log = get_logger(__name__)


def _envelope(mtype: str, topic: str, payload: dict) -> bytes:
    """Serialize a ZMQ message using the es-gateway envelope format."""
    msg = {
        "trxid": str(uuid.uuid4()),
        "topic": topic,
        "payload": payload,
        "mtype": mtype,
        "timestamp": datetime.now(tz=timezone.utc).isoformat(),
    }
    return json.dumps(msg).encode("utf-8")


def _parse(data: bytes) -> Optional[dict]:
    try:
        return json.loads(data.decode("utf-8"))
    except Exception as e:
        log.warning("ZMQClient failed to parse message", error=str(e))
        return None


class ZMQClient:
    """
    ZMQ DEALER socket client.
    Connects to cloud ROUTER, sends/receives JSON envelopes.
    Runs receive loop in a daemon thread.
    """

    def __init__(
        self,
        proxy_host: str,
        proxy_port: int,
        public_key: Optional[bytes] = None,
        private_key: Optional[bytes] = None,
        server_key: Optional[str] = None,
        on_message: Optional[Callable[[dict], None]] = None,
    ):
        self._host = proxy_host
        self._port = proxy_port
        self._public_key = public_key
        self._private_key = private_key
        self._server_key = server_key  # cloud proxy's public key (base85 str)
        self._on_message = on_message

        self._context: Optional[zmq.Context] = None
        self._socket: Optional[zmq.Socket] = None
        self._running = False
        self._thread: Optional[threading.Thread] = None
        self._connected = False

    @property
    def is_connected(self) -> bool:
        return self._connected

    def start(self) -> None:
        self._running = True
        self._thread = threading.Thread(target=self._run_loop, daemon=True, name="zmq-client")
        self._thread.start()
        log.info("ZMQClient started", host=self._host, port=self._port)

    def stop(self) -> None:
        self._running = False
        self._connected = False
        if self._socket:
            self._socket.close(linger=0)
        if self._context:
            self._context.term()
        log.info("ZMQClient stopped")

    def send(self, mtype: str, topic: str, payload: dict) -> None:
        """Fire-and-forget send. ZMQ queues internally if disconnected."""
        if self._socket:
            try:
                self._socket.send(_envelope(mtype, topic, payload), flags=zmq.NOBLOCK)
            except zmq.Again:
                log.warning("ZMQClient send queue full", topic=topic)
            except Exception as e:
                log.warning("ZMQClient send failed", error=str(e), topic=topic)

    def _run_loop(self) -> None:
        while self._running:
            try:
                self._connect()
                self._receive_loop()
            except Exception as e:
                log.warning("ZMQClient connection error", error=str(e))
            finally:
                self._connected = False
                if self._running:
                    log.info("ZMQClient reconnecting in 5s")
                    time.sleep(5)

    def _connect(self) -> None:
        self._context = zmq.Context()
        self._socket = self._context.socket(zmq.DEALER)
        self._socket.setsockopt(zmq.RCVTIMEO, 5000)   # 5s receive timeout
        self._socket.setsockopt(zmq.LINGER, 0)

        # CurveZMQ — only if server key is configured
        if self._server_key and self._public_key and self._private_key:
            self._socket.curve_publickey = self._public_key
            self._socket.curve_secretkey = self._private_key
            self._socket.curve_serverkey = self._server_key.encode("ascii") \
                if isinstance(self._server_key, str) else self._server_key
            log.info("ZMQClient CurveZMQ enabled")
        else:
            log.warning("ZMQClient CurveZMQ disabled — no server key configured (dev mode)")

        endpoint = f"tcp://{self._host}:{self._port}"
        self._socket.connect(endpoint)
        self._connected = True
        log.info("ZMQClient connected", endpoint=endpoint)

        # Notify on_message that we're connected (empty dict with mtype=connected)
        if self._on_message:
            self._on_message({"mtype": "connected", "payload": {}})

    def _receive_loop(self) -> None:
        while self._running:
            try:
                data = self._socket.recv()
                msg = _parse(data)
                if msg and self._on_message:
                    self._on_message(msg)
            except zmq.Again:
                continue  # timeout — normal, keep looping
            except zmq.ZMQError as e:
                if self._running:
                    log.warning("ZMQClient receive error", error=str(e))
                break
