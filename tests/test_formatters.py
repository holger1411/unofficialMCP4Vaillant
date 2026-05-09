from __future__ import annotations

from types import SimpleNamespace

import pytest

from vaillant_mcp_server.vaillant.formatters import (
    format_devices,
    format_diagnostics,
    format_energy_report,
    format_status,
)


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


def test_format_devices_lists_all_hardware(system_fixture):
    system = _to_ns(system_fixture)
    out = format_devices(system)
    assert out["home_name"] == "Test Home"
    assert out["controller_model"] == "VR 921"
    assert out["firmware_version"] == "357.40.39"
    assert out["online_state"] == "ONLINE"
    assert out["address"]["city"] == "Exampleton"

    devices = out["devices"]
    products = {d["product_name"] for d in devices}
    assert "aroTHERM plus" in products
    assert "uniTOWER plus" in products
    for d in devices:
        assert "device_uuid" in d
        assert "device_type" in d
        assert "serial" in d


def test_format_diagnostics_splits_engineering_and_volatile(system_fixture):
    system = _to_ns(system_fixture)
    out = format_diagnostics(system)
    assert "engineering_config" in out
    assert "volatile_state" in out
    assert "heating_curve" in out["engineering_config"]
    assert "diagnostic_trouble_codes" in out["volatile_state"]


def test_format_energy_report_computes_cop_estimate():
    samples = [
        {
            "device_uuid": "d1",
            "product_name": "aroTHERM plus",
            "operation_mode": "HEATING",
            "consumed_electrical_energy_kwh": 100.0,
            "earned_environment_energy_kwh": 250.0,
            "heat_generated_kwh": 350.0,
        },
        {
            "device_uuid": "d1",
            "product_name": "aroTHERM plus",
            "operation_mode": "DOMESTIC_HOT_WATER",
            "consumed_electrical_energy_kwh": 50.0,
            "earned_environment_energy_kwh": 100.0,
            "heat_generated_kwh": 150.0,
        },
    ]
    out = format_energy_report(
        samples,
        time_range="custom",
        start_iso="2026-04-01T00:00:00+02:00",
        end_iso="2026-05-01T00:00:00+02:00",
    )
    assert out["time_range"] == "custom"
    by_mode = {(s["device_uuid"], s["operation_mode"]): s for s in out["per_device"]}
    heating = by_mode[("d1", "HEATING")]
    assert heating["cop_estimate"] == pytest.approx(3.5)
    assert heating["cop_estimate_quality"] == "ok"
    totals = out["totals"]
    assert totals["consumed_electrical_energy_kwh"] == 150.0
    assert totals["heat_generated_kwh"] == 500.0


def test_format_energy_report_suppresses_cop_when_denominator_near_zero():
    samples = [
        {
            "device_uuid": "d1",
            "product_name": "x",
            "operation_mode": "HEATING",
            "consumed_electrical_energy_kwh": 0.0,
            "earned_environment_energy_kwh": 0.0,
            "heat_generated_kwh": 0.0,
        }
    ]
    out = format_energy_report(samples, time_range="today", start_iso="x", end_iso="y")
    h = out["per_device"][0]
    assert h["cop_estimate"] is None
    assert h["cop_estimate_quality"] == "denominator_near_zero"
