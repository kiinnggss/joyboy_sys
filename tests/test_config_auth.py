# tests/test_config_auth.py
import os
import sys
import time
import hmac
import hashlib
import pytest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

import config
from config import AppConfig, verify_pin, create_token, validate_token, reset_rate_limiter, load_config

def test_token_creation_and_validation():
    secret = "test-secret-key-123"
    token = create_token(secret)
    assert validate_token(token, secret) is True
    assert validate_token("invalid-token", secret) is False
    assert validate_token(token, "wrong-secret") is False

def test_pin_verification_success():
    reset_rate_limiter()
    cfg = AppConfig(pin="1234", secret_key="test-secret")
    success, token = verify_pin("1234", "127.0.0.1", cfg)
    assert success is True
    assert len(token) > 0
    # IP should be pruned from attempt history on success
    assert "127.0.0.1" not in config._attempt_history

def test_pin_verification_rate_limiting():
    reset_rate_limiter()
    cfg = AppConfig(pin="1234", secret_key="test-secret")
    client_ip = "192.168.1.100"
    for _ in range(5):
        success, msg = verify_pin("9999", client_ip, cfg)
        assert success is False
    success, msg = verify_pin("1234", client_ip, cfg)
    assert success is False
    assert "Too many attempts" in msg

def test_attempt_history_pruning_on_expiry():
    reset_rate_limiter()
    cfg = AppConfig(pin="1234", secret_key="test-secret")
    client_ip = "192.168.1.200"
    # Seed an old attempt from 70 seconds ago
    config._attempt_history[client_ip] = [time.time() - 70]
    # Calling verify_pin with correct PIN should prune old attempts and succeed
    success, _ = verify_pin("1234", client_ip, cfg)
    assert success is True
    assert client_ip not in config._attempt_history

def test_token_validation_edge_cases():
    secret = "secret"
    assert validate_token("", secret) is False
    assert validate_token("nodot", secret) is False
    assert validate_token("abc.def", secret) is False

    # Expired token (> 30 days)
    old_ts = str(int(time.time()) - (31 * 86400))
    sig = hmac.new(secret.encode(), old_ts.encode(), hashlib.sha256).hexdigest()
    expired_token = f"{old_ts}.{sig}"
    assert validate_token(expired_token, secret) is False

    # Future token beyond 5 seconds clock skew
    future_ts = str(int(time.time()) + 10)
    future_sig = hmac.new(secret.encode(), future_ts.encode(), hashlib.sha256).hexdigest()
    assert validate_token(f"{future_ts}.{future_sig}", secret) is False

    # Future token within 5 seconds clock skew (e.g. +2s)
    skew_ts = str(int(time.time()) + 2)
    skew_sig = hmac.new(secret.encode(), skew_ts.encode(), hashlib.sha256).hexdigest()
    assert validate_token(f"{skew_ts}.{skew_sig}", secret) is True

def test_load_config_defaults_and_env(monkeypatch):
    monkeypatch.delenv("APP_PIN", raising=False)
    monkeypatch.delenv("APP_SECRET", raising=False)
    monkeypatch.delenv("AGY_BIN", raising=False)
    monkeypatch.delenv("APP_HOST", raising=False)
    monkeypatch.delenv("APP_PORT", raising=False)
    monkeypatch.delenv("PORT", raising=False)
    config._default_secret_key = None

    cfg = load_config()
    assert cfg.pin == "1234"
    assert len(cfg.secret_key) > 0
    assert cfg.host == "127.0.0.1"
    assert cfg.port == 8000
    assert cfg.agy_binary == "/home/joyboy/.local/bin/agy"

    # Verify fallback secret key is cached across calls
    cfg_again = load_config()
    assert cfg_again.secret_key == cfg.secret_key

    monkeypatch.setenv("APP_PIN", "5678")
    monkeypatch.setenv("APP_SECRET", "custom-secret")
    monkeypatch.setenv("AGY_BIN", "/usr/bin/agy")
    monkeypatch.setenv("APP_HOST", "0.0.0.0")
    monkeypatch.setenv("APP_PORT", "9090")
    cfg2 = load_config()
    assert cfg2.pin == "5678"
    assert cfg2.secret_key == "custom-secret"
    assert cfg2.agy_binary == "/usr/bin/agy"
    assert cfg2.host == "0.0.0.0"
    assert cfg2.port == 9090

def test_load_config_port_fallback(monkeypatch):
    monkeypatch.delenv("APP_PORT", raising=False)
    monkeypatch.setenv("PORT", "5000")
    cfg = load_config()
    assert cfg.port == 5000

    monkeypatch.setenv("PORT", "invalid")
    cfg_invalid = load_config()
    assert cfg_invalid.port == 8000

def test_verify_pin_without_explicit_config(monkeypatch):
    reset_rate_limiter()
    monkeypatch.setenv("APP_PIN", "4321")
    monkeypatch.setenv("APP_SECRET", "env-secret")
    success, token = verify_pin("4321", "10.0.0.1")
    assert success is True
    assert validate_token(token, "env-secret") is True
