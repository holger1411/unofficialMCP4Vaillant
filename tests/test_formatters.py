from __future__ import annotations

from types import SimpleNamespace

from vaillant_mcp_server.vaillant.formatters import format_status


def _to_ns(obj):
    if isinstance(obj, dict):
        return SimpleNamespace(**{k: _to_ns(v) for k, v in obj.items()})
    if isinstance(obj, list):
        return [_to_ns(x) for x in obj]
    return obj


def test_format_status_extracts_outdoor_and_pressure(system_fixture):
    system = _to_ns(system_fixture)
    out = format_status(system)
    assert out["outdoor_temperature_c"] == system_fixture["state"]["system"]["outdoor_temperature"]
    assert out["system_water_pressure_bar"] == system_fixture["state"]["system"]["system_water_pressure"]
    assert out["energy_manager_state"] == "STANDBY"


def test_format_status_emits_zone_with_stable_identifiers(system_fixture):
    system = _to_ns(system_fixture)
    out = format_status(system)
    assert len(out["zones"]) == 1
    zone = out["zones"][0]
    assert zone["zone_index"] == 0
    assert zone["zone_name"] == "Zone 1"
    assert "current_room_temperature_c" in zone
    assert "current_room_humidity_percent" in zone


def test_format_status_emits_dhw_with_units(system_fixture):
    system = _to_ns(system_fixture)
    out = format_status(system)
    dhw = out["domestic_hot_water"][0]
    assert dhw["dhw_index"] == 255
    assert dhw["current_dhw_temperature_c"] == 56.0


def test_format_status_marks_partial_when_section_missing():
    system = SimpleNamespace(
        state=SimpleNamespace(system=SimpleNamespace(), zones=[], dhw=[], circuits=[], ventilation=[]),
        configuration=SimpleNamespace(zones=[], dhw=[], circuits=[], system=SimpleNamespace()),
    )
    out = format_status(system)
    assert out["partial"] is False
    assert out["outdoor_temperature_c"] is None
