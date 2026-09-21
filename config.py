# config.py
import os
import hmac
import hashlib
import time
from typing import Dict, Tuple, List, Optional
from pydantic import BaseModel

class AppConfig(BaseModel):
    pin: str = "1234"
    secret_key: str = "antigravity-pwa-secret-token"
    host: str = "127.0.0.1"
    port: int = 8000
    agy_binary: str = "/home/joyboy/.local/bin/agy"

_attempt_history: Dict[str, List[float]] = {}
_default_secret_key: Optional[str] = None

def reset_rate_limiter():
    _attempt_history.clear()

def load_config() -> AppConfig:
    global _default_secret_key
    pin = os.getenv("APP_PIN", "1234")
    secret_key = os.getenv("APP_SECRET")
    if not secret_key:
        if _default_secret_key is None:
            _default_secret_key = os.urandom(24).hex()
        secret_key = _default_secret_key
    agy_bin = os.getenv("AGY_BIN", "/home/joyboy/.local/bin/agy")
    host = os.getenv("APP_HOST", "127.0.0.1")
    port_str = os.getenv("APP_PORT") or os.getenv("PORT", "8000")
    try:
        port = int(port_str)
    except ValueError:
        port = 8000
    return AppConfig(pin=pin, secret_key=secret_key, host=host, port=port, agy_binary=agy_bin)

def create_token(secret: str) -> str:
    timestamp = str(int(time.time()))
    signature = hmac.new(secret.encode(), timestamp.encode(), hashlib.sha256).hexdigest()
    return f"{timestamp}.{signature}"

def validate_token(token: str, secret: str) -> bool:
    if not token or "." not in token:
        return False
    timestamp, signature = token.split(".", 1)
    expected_sig = hmac.new(secret.encode(), timestamp.encode(), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(signature, expected_sig):
        return False
    try:
        ts = int(timestamp)
        # Token valid for 30 days, allowing up to 5 seconds clock skew into the future
        age = time.time() - ts
        if not (-5 <= age <= 30 * 86400):
            return False
    except ValueError:
        return False
    return True

def verify_pin(pin: str, client_ip: str, config: Optional[AppConfig] = None) -> Tuple[bool, str]:
    if config is None:
        config = load_config()
    now = time.time()
    attempts = _attempt_history.get(client_ip, [])
    # Keep attempts within 60 seconds
    attempts = [t for t in attempts if now - t < 60]

    if not attempts:
        _attempt_history.pop(client_ip, None)
    else:
        _attempt_history[client_ip] = attempts

    if len(attempts) >= 5:
        return False, "Too many attempts. Please wait 60 seconds."

    if hmac.compare_digest(pin, config.pin):
        _attempt_history.pop(client_ip, None)
        token = create_token(config.secret_key)
        return True, token
    else:
        attempts.append(now)
        _attempt_history[client_ip] = attempts
        return False, "Invalid PIN"
