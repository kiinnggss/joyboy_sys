# tests/test_config_auth.py
import os
import sys
import time
import pytest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from config import AppConfig, verify_pin, create_token, validate_token, reset_rate_limiter, load_config

def test_token_creation_and_validation():
    secret = "test-secret-key-123"
    token = create_token(secret)
    assert validate_token(token, secret) is True
    assert validate_token("invalid-token", secret) is False
    assert validate_token(token, "wrong-secret") is False

def test_pin_verification_success():
    reset_rate_limiter()
    config = AppConfig(pin="1234", secret_key="test-secret")
    success, token = verify_pin("1234", "127.0.0.1", config)
    assert success is True
    assert len(token) > 0

def test_pin_verification_rate_limiting():
    reset_rate_limiter()
    config = AppConfig(pin="1234", secret_key="test-secret")
    client_ip = "192.168.1.100"
    for _ in range(5):
        success, msg = verify_pin("9999", client_ip, config)
        assert success is False
    success, msg = verify_pin("1234", client_ip, config)
    assert success is False
    assert "Too many attempts" in msg

def test_token_validation_edge_cases():
    secret = "secret"
    assert validate_token("", secret) is False
    assert validate_token("nodot", secret) is False
    assert validate_token("abc.def", secret) is False

    # Expired token (> 30 days)
    old_ts = str(int(time.time()) - (31 * 86400))
    import hmac, hashlib
    sig = hmac.new(secret.encode(), old_ts.encode(), hashlib.sha256).hexdigest()
    expired_token = f"{old_ts}.{sig}"
    assert validate_token(expired_token, secret) is False

def test_load_config_defaults_and_env(monkeypatch):
    monkeypatch.delenv("APP_PIN", raising=False)
    monkeypatch.delenv("APP_SECRET", raising=False)
    monkeypatch.delenv("AGY_BIN", raising=False)
    cfg = load_config()
    assert cfg.pin == "1234"
    assert len(cfg.secret_key) > 0
    assert cfg.agy_binary == "/home/joyboy/.local/bin/agy"

    monkeypatch.setenv("APP_PIN", "5678")
    monkeypatch.setenv("APP_SECRET", "custom-secret")
    monkeypatch.setenv("AGY_BIN", "/usr/bin/agy")
    cfg2 = load_config()
    assert cfg2.pin == "5678"
    assert cfg2.secret_key == "custom-secret"
    assert cfg2.agy_binary == "/usr/bin/agy"

def test_verify_pin_without_explicit_config(monkeypatch):
    reset_rate_limiter()
    monkeypatch.setenv("APP_PIN", "4321")
    monkeypatch.setenv("APP_SECRET", "env-secret")
    success, token = verify_pin("4321", "10.0.0.1")
    assert success is True
    assert validate_token(token, "env-secret") is True
