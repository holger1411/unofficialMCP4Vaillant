from __future__ import annotations

import pytest

from vaillant_mcp_server.config import ServerConfig
from vaillant_mcp_server.utils.errors import VaillantAuthError


def test_loads_required_fields(monkeypatch):
    monkeypatch.setenv("VAILLANT_USERNAME", "user@example.com")
    monkeypatch.setenv("VAILLANT_PASSWORD", "pw12345")
    cfg = ServerConfig.from_env()
    assert cfg.username == "user@example.com"
    assert cfg.password == "pw12345"
    assert cfg.brand == "vaillant"
    assert cfg.country == "germany"
    assert cfg.cache_enabled is True
    assert cfg.log_level == "INFO"


def test_missing_credentials_raise(monkeypatch):
    monkeypatch.delenv("VAILLANT_USERNAME", raising=False)
    monkeypatch.delenv("VAILLANT_PASSWORD", raising=False)
    with pytest.raises(VaillantAuthError):
        ServerConfig.from_env()


def test_invalid_brand_raises(monkeypatch):
    monkeypatch.setenv("VAILLANT_USERNAME", "u@x")
    monkeypatch.setenv("VAILLANT_PASSWORD", "pw")
    monkeypatch.setenv("VAILLANT_BRAND", "not-a-brand")
    with pytest.raises(VaillantAuthError, match="brand"):
        ServerConfig.from_env()


def test_invalid_country_for_brand_raises(monkeypatch):
    monkeypatch.setenv("VAILLANT_USERNAME", "u@x")
    monkeypatch.setenv("VAILLANT_PASSWORD", "pw")
    monkeypatch.setenv("VAILLANT_BRAND", "vaillant")
    monkeypatch.setenv("VAILLANT_COUNTRY", "atlantis")
    with pytest.raises(VaillantAuthError, match="country"):
        ServerConfig.from_env()


def test_cache_disabled_via_env(monkeypatch):
    monkeypatch.setenv("VAILLANT_USERNAME", "u@x")
    monkeypatch.setenv("VAILLANT_PASSWORD", "pw")
    monkeypatch.setenv("VAILLANT_CACHE_ENABLED", "false")
    cfg = ServerConfig.from_env()
    assert cfg.cache_enabled is False
