from __future__ import annotations

from types import SimpleNamespace

import pytest

from vaillant_mcp_server.cache.manager import CacheManager
from vaillant_mcp_server.config import ServerConfig
from vaillant_mcp_server.server import VaillantTools


def _to_ns(obj):
    if isinstance(obj, dict):
        return SimpleNamespace(**{k: _to_ns(v) for k, v in obj.items()})
    if isinstance(obj, list):
        return [_to_ns(x) for x in obj]
    return obj


class StubClient:
    def __init__(self, system):
        self._system = system
        self.calls: list[tuple[str, str | None]] = []

    async def resolve_system(self, system_id=None):
        self.calls.append(("resolve_system", system_id))
        return self._system

    async def list_systems(self):
        return [self._system]

    async def with_retry(self, fn, **kw):
        return await fn()

    async def run_with_reauth(self, fn):
        return await fn()


@pytest.fixture
def tools(monkeypatch, system_fixture):
    monkeypatch.setenv("VAILLANT_USERNAME", "u@x")
    monkeypatch.setenv("VAILLANT_PASSWORD", "pw")
    cfg = ServerConfig.from_env()
    client = StubClient(_to_ns(system_fixture))
    cache = CacheManager(enabled=False)
    return VaillantTools(client=client, cache=cache, cfg=cfg)


@pytest.mark.asyncio
async def test_get_status_returns_flat_dict(tools):
    out = await tools.get_status(system_id=None)
    assert "outdoor_temperature_c" in out
    assert "zones" in out


@pytest.mark.asyncio
async def test_get_devices_returns_hardware_inventory(tools):
    out = await tools.get_devices(system_id=None)
    assert out["controller_model"] == "VR 921"
    assert any(d["product_name"] == "aroTHERM plus" for d in out["devices"])


@pytest.mark.asyncio
async def test_get_diagnostics_returns_split_sections(tools):
    out = await tools.get_diagnostics(system_id=None)
    assert "engineering_config" in out
    assert "volatile_state" in out
