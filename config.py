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

def reset_rate_limiter():
    _attempt_history.clear()

def load_config() -> AppConfig:
    pin = os.getenv("APP_PIN", "1234")
    secret_key = os.getenv("APP_SECRET", os.urandom(24).hex())
    agy_bin = os.getenv("AGY_BIN", "/home/joyboy/.local/bin/agy")
    return AppConfig(pin=pin, secret_key=secret_key, agy_binary=agy_bin)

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
        # Token valid for 30 days
        if time.time() - ts > 30 * 86400:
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
    _attempt_history[client_ip] = attempts

    if len(attempts) >= 5:
        return False, "Too many attempts. Please wait 60 seconds."

    if pin == config.pin:
        _attempt_history[client_ip] = []
        token = create_token(config.secret_key)
        return True, token
    else:
        attempts.append(now)
        _attempt_history[client_ip] = attempts
        return False, "Invalid PIN"
