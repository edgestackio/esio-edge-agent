import pytest
import tempfile
import os
from app.core.zmq.curve_keys import CurveKeys


def test_generate_new_keypair():
    with tempfile.TemporaryDirectory() as tmpdir:
        path = os.path.join(tmpdir, "curve.key")
        ck = CurveKeys(key_path=path)
        kp = ck.load_or_generate()
        assert kp.public_key is not None
        assert kp.private_key is not None
        assert len(kp.public_key_b64) > 0
        assert os.path.exists(path)


def test_load_existing_keypair():
    with tempfile.TemporaryDirectory() as tmpdir:
        path = os.path.join(tmpdir, "curve.key")
        ck1 = CurveKeys(key_path=path)
        kp1 = ck1.load_or_generate()

        # Load again — should be identical
        ck2 = CurveKeys(key_path=path)
        kp2 = ck2.load_or_generate()

        assert kp1.public_key_b64 == kp2.public_key_b64


def test_keypair_file_permissions():
    with tempfile.TemporaryDirectory() as tmpdir:
        path = os.path.join(tmpdir, "curve.key")
        ck = CurveKeys(key_path=path)
        ck.load_or_generate()
        mode = oct(os.stat(path).st_mode)[-3:]
        assert mode == "600", f"Expected 600, got {mode}"


def test_idempotent_generation():
    with tempfile.TemporaryDirectory() as tmpdir:
        path = os.path.join(tmpdir, "curve.key")
        ck = CurveKeys(key_path=path)
        kp1 = ck.load_or_generate()
        kp2 = ck.load_or_generate()  # second call should load, not generate
        assert kp1.public_key_b64 == kp2.public_key_b64
