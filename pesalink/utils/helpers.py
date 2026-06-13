import secrets
import time
import hashlib


def generate_reference(prefix: str = "JNG") -> str:
    ts = time.time_ns()
    entropy = f"{ts}{secrets.token_hex(8)}".encode()
    digest = hashlib.sha256(entropy).hexdigest()[:12].upper()
    return f"{prefix}-{digest}"
