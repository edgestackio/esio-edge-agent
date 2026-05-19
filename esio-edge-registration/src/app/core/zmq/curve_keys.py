"""
CurveKeys — manages the Curve25519 keypair for ZMQ authentication.

On first boot: generates a keypair, writes private key to CURVE_KEY_PATH,
registers public key in NodeSettings via esio-edge-core API.
On subsequent boots: loads the existing keypair from disk.

The private key NEVER leaves this file path. The public key IS the device's
permanent cryptographic identity.
"""
import os
import json
from typing import Optional
from dataclasses import dataclass

import zmq.auth

from app.core.helpers.logging_helpers import get_logger

log = get_logger(__name__)


@dataclass
class CurveKeyPair:
    public_key: bytes   # 40-byte CurveZMQ public key
    private_key: bytes  # 40-byte CurveZMQ private key
    public_key_b64: str # base85-encoded (ZMQ's "printable" format)


class CurveKeys:
    def __init__(self, key_path: str):
        self._key_path = key_path
        self._keypair: Optional[CurveKeyPair] = None

    def load_or_generate(self) -> CurveKeyPair:
        """Load existing keypair or generate a new one on first boot."""
        if os.path.exists(self._key_path):
            self._keypair = self._load()
            log.info("CurveKeys loaded existing keypair", path=self._key_path)
        else:
            self._keypair = self._generate()
            log.info("CurveKeys generated new keypair", path=self._key_path,
                     public_key=self._keypair.public_key_b64)
        return self._keypair

    @property
    def keypair(self) -> Optional[CurveKeyPair]:
        return self._keypair

    def _generate(self) -> CurveKeyPair:
        os.makedirs(os.path.dirname(self._key_path) if os.path.dirname(self._key_path) else ".", exist_ok=True)
        public_key, private_key = zmq.curve_keypair()
        # Store as JSON with base85 encoding (ZMQ's native printable format)
        data = {
            "public_key": public_key.decode("ascii") if isinstance(public_key, bytes) else public_key,
            "private_key": private_key.decode("ascii") if isinstance(private_key, bytes) else private_key,
        }
        with open(self._key_path, "w") as f:
            json.dump(data, f)
        os.chmod(self._key_path, 0o600)  # owner read/write only
        pub_b64 = public_key.decode("ascii") if isinstance(public_key, bytes) else str(public_key)
        return CurveKeyPair(
            public_key=public_key,
            private_key=private_key,
            public_key_b64=pub_b64,
        )

    def _load(self) -> CurveKeyPair:
        with open(self._key_path) as f:
            data = json.load(f)
        public_key = data["public_key"]
        private_key = data["private_key"]
        # Convert to bytes if needed
        if isinstance(public_key, str):
            public_key_bytes = public_key.encode("ascii")
            private_key_bytes = private_key.encode("ascii")
        else:
            public_key_bytes = public_key
            private_key_bytes = private_key
        return CurveKeyPair(
            public_key=public_key_bytes,
            private_key=private_key_bytes,
            public_key_b64=data["public_key"],
        )
