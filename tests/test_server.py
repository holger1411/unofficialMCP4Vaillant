from __future__ import annotations

from contextlib import asynccontextmanager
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


class StubApi:
    def __init__(self, buckets):
        self._buckets = buckets

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        pass

    async def get_data_by_device(self, device, data_from=None, data_to=None, **kw):
        for b in self._buckets:
            yield b


class StubClient:
    def __init__(self, system, energy_buckets=None):
        self._system = system
        self._buckets = energy_buckets or []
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

    def api(self):
        @asynccontextmanager
        async def _cm():
            yield StubApi(self._buckets)

        return _cm()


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


@pytest.mark.asyncio
async def test_get_energy_report_aggregates_kwh(monkeypatch, system_fixture):
    monkeypatch.setenv("VAILLANT_USERNAME", "u@x")
    monkeypatch.setenv("VAILLANT_PASSWORD", "pw")
    cfg = ServerConfig.from_env()
    # Two DeviceData-like buckets for the primary_heat_generator
    # (device_uuid "00000000-0000-0000-0000-000000000002")
    buckets = [
        SimpleNamespace(
            operation_mode="HEATING",
            value_type="CONSUMED_ELECTRICAL_ENERGY",
            unit="kWh",
            data=[{"value": 60.0}, {"value": 40.0}],
        ),
        SimpleNamespace(
            operation_mode="HEATING",
            value_type="HEAT_GENERATED",
            unit="kWh",
            data=[{"value": 250.0}, {"value": 100.0}],
        ),
    ]
    client = StubClient(_to_ns(system_fixture), energy_buckets=buckets)
    tools = VaillantTools(client=client, cache=CacheManager(enabled=False), cfg=cfg)
    # Filter to the primary heat generator only so totals are unambiguous
    out = await tools.get_energy_report(
        time_range="today",
        device_uuid="00000000-0000-0000-0000-000000000002",
    )
    assert out["totals"]["consumed_electrical_energy_kwh"] == pytest.approx(100.0)
    assert out["totals"]["heat_generated_kwh"] == pytest.approx(350.0)
    heating = next(s for s in out["per_device"] if s["operation_mode"] == "HEATING")
    assert heating["cop_estimate"] == pytest.approx(3.5)


@pytest.mark.asyncio
async def test_get_energy_report_uses_system_devices_list(monkeypatch):
    """Reproduces the live bug where current_system was a dict (no attr access)
    but system.devices is a properly parsed Device list.
    """
    monkeypatch.setenv("VAILLANT_USERNAME", "u@x")
    monkeypatch.setenv("VAILLANT_PASSWORD", "pw")
    cfg = ServerConfig.from_env()

    heat_pump = SimpleNamespace(
        device_uuid="hp-1",
        device_type="HEATPUMP",
        product_name="aroTHERM plus",
    )
    backup = SimpleNamespace(
        device_uuid="bk-1",
        device_type="ELECTRIC_AUXILIARY_HEATER",
        product_name="uniTOWER plus",
    )
    # current_system is a plain dict to mimic the live shape — must not be used.
    system = SimpleNamespace(
        devices=[heat_pump, backup],
        current_system={"primary_heat_generator": None},
        timezone="Europe/Berlin",
    )

    buckets = [
        SimpleNamespace(
            operation_mode="HEATING",
            value_type="CONSUMED_ELECTRICAL_ENERGY",
            unit="kWh",
            data=[SimpleNamespace(value=10.0)],
        ),
        SimpleNamespace(
            operation_mode="HEATING",
            value_type="HEAT_GENERATED",
            unit="kWh",
            data=[SimpleNamespace(value=35.0)],
        ),
    ]
    client = StubClient(system, energy_buckets=buckets)
    tools = VaillantTools(client=client, cache=CacheManager(enabled=False), cfg=cfg)
    out = await tools.get_energy_report(time_range="today", device_uuid="hp-1")
    assert out["per_device"], "per_device must not be empty when system.devices has heat-generators"
    heating = out["per_device"][0]
    assert heating["device_uuid"] == "hp-1"
    assert heating["cop_estimate"] == pytest.approx(3.5)
